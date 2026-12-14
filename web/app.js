const state = {
  project: null,
  index: 0,
  job: null,
  jobId: null,
  pollTimer: null,
  saveTimer: null,
  busy: false,
  noBackend: false,
  lastDuration: 6,
};

const DURATIONS = [5, 6, 8, 10];
const $ = (selector) => document.querySelector(selector);

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail || detail;
    } catch (_) {
      /* non-JSON error */
    }
    throw new Error(detail);
  }
  return response.json();
}

function sceneId() {
  const raw = crypto.randomUUID ? crypto.randomUUID() : String(Math.random());
  return raw.replace(/-/g, "").slice(0, 8);
}

function slug(text) {
  return (
    text
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || "film"
  );
}

function fit(element) {
  element.style.height = "auto";
  element.style.height = `${element.scrollHeight + 2}px`;
}

function saveSoon() {
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveNow, 500);
}

async function saveNow() {
  clearTimeout(state.saveTimer);
  if (!state.project) return;
  try {
    await api("/api/project", {
      method: "PUT",
      body: JSON.stringify(state.project),
    });
  } catch (error) {
    setStatus(`Could not save: ${error.message}`, "error");
  }
}

function setStatus(text, kind = "") {
  const status = $("#status");
  status.textContent = text;
  status.className = kind ? `status ${kind}` : "status";
}

function setProgress(value) {
  const clamped = Math.min(1, Math.max(0, value));
  $("#progress-bar").style.width = `${Math.round(clamped * 100)}%`;
}

function showProgress(visible) {
  $("#progress").hidden = !visible;
}

function updateRenderButton() {
  const button = $("#render");
  button.disabled =
    state.busy || state.noBackend || !state.project.scenes.length;
  button.textContent = state.busy ? "Rendering…" : "Render film";
}

function setBusy(busy) {
  state.busy = busy;
  $("#cancel").hidden = !busy;
  $("#render").disabled = busy;
  updateRenderButton();
}

function renderScene() {
  const scenes = state.project.scenes;
  const scene = scenes[state.index];
  const empty = !scene;

  const prompt = $("#prompt");
  prompt.disabled = empty;
  if (empty) {
    prompt.value = "";
    prompt.placeholder = "Add your first scene below…";
  } else {
    prompt.placeholder = "Describe this scene…";
    if (prompt.value !== scene.prompt) prompt.value = scene.prompt;
  }

  $("#counter").textContent = empty
    ? "No scenes yet"
    : `Scene ${state.index + 1} of ${scenes.length}`;
  $("#prev").disabled = empty || state.index === 0;
  $("#next").disabled = empty || state.index >= scenes.length - 1;
  $("#delete").disabled = empty;

  renderDurations(empty ? null : scene.duration);
  renderClip();
  fit(prompt);
  updateRenderButton();
}

function renderDurations(active) {
  const wrap = $("#durations");
  wrap.innerHTML = "";
  for (const seconds of DURATIONS) {
    const chip = document.createElement("button");
    chip.type = "button";
    chip.className =
      "chip" + (active !== null && Math.abs(active - seconds) < 0.01 ? " active" : "");
    chip.textContent = `${seconds}s`;
    chip.disabled = active === null;
    chip.setAttribute("aria-pressed", chip.classList.contains("active") ? "true" : "false");
    chip.addEventListener("click", () => {
      const scene = state.project.scenes[state.index];
      if (!scene) return;
      scene.duration = seconds;
      state.lastDuration = seconds;
      renderDurations(seconds);
      saveSoon();
    });
    wrap.appendChild(chip);
  }
}

function renderClip() {
  const result =
    state.job && state.job.scenes
      ? state.job.scenes.find((scene) => scene.index === state.index)
      : null;
  const video = $("#clip");
  const clip = result && result.clip;

  if (clip) {
    if (video.dataset.src !== clip) {
      video.src = clip;
      video.dataset.src = clip;
    }
    $("#clip-wrap").hidden = false;
  } else {
    video.pause();
    video.removeAttribute("src");
    video.dataset.src = "";
    $("#clip-wrap").hidden = true;
  }
}

function invalidateResults() {
  if (state.job && !["queued", "running"].includes(state.job.status)) {
    state.job = null;
    renderClip();
  }
}

function addScene() {
  const draft = $("#draft");
  const prompt = draft.value.trim();
  if (!prompt) {
    draft.focus();
    return;
  }

  state.project.scenes.push({
    id: sceneId(),
    prompt,
    duration: state.lastDuration,
    seed: null,
  });
  state.index = state.project.scenes.length - 1;
  draft.value = "";
  fit(draft);
  invalidateResults();
  renderScene();
  saveSoon();
  if (!state.noBackend) setStatus("");
  draft.focus();
}

function deleteScene() {
  const scene = state.project.scenes[state.index];
  if (!scene) return;
  if (scene.prompt.trim() && !window.confirm("Delete this scene?")) return;

  state.project.scenes.splice(state.index, 1);
  state.index = Math.min(state.index, state.project.scenes.length - 1);
  if (state.index < 0) state.index = 0;
  invalidateResults();
  renderScene();
  saveSoon();
}

function move(delta) {
  const target = state.index + delta;
  if (target < 0 || target >= state.project.scenes.length) return;
  state.index = target;
  renderScene();
}

async function renderFilm() {
  if (state.busy) return;
  const scenes = state.project.scenes;
  if (!scenes.length) {
    setStatus("Add a scene first.", "error");
    $("#draft").focus();
    return;
  }

  const emptyIndex = scenes.findIndex((scene) => !scene.prompt.trim());
  if (emptyIndex !== -1) {
    state.index = emptyIndex;
    renderScene();
    setStatus("Every scene needs a prompt.", "error");
    $("#prompt").focus();
    return;
  }

  await saveNow();
  closeFilm();
  state.job = null;
  state.jobId = null;
  renderClip();
  showProgress(true);
  setProgress(0);
  setBusy(true);
  setStatus("Starting…");

  try {
    const response = await api("/api/generate", {
      method: "POST",
      body: JSON.stringify(state.project),
    });
    state.jobId = response.job_id;
    state.job = response.job;
    pollJob();
  } catch (error) {
    setBusy(false);
    showProgress(false);
    setStatus(error.message, "error");
  }
}

async function pollJob() {
  if (!state.jobId) return;
  try {
    const job = await api(`/api/jobs/${state.jobId}`);
    state.job = job;
    renderJob(job);
    if (["queued", "running"].includes(job.status)) {
      state.pollTimer = setTimeout(pollJob, 900);
    }
  } catch (error) {
    setBusy(false);
    showProgress(false);
    setStatus(error.message, "error");
  }
}

function renderJob(job) {
  setProgress(job.progress || 0);

  if (job.status === "done") {
    setStatus("Ready", "ready");
    setBusy(false);
    showProgress(false);
    openFilm(job);
  } else if (job.status === "error") {
    setStatus(job.error || "Render failed.", "error");
    setBusy(false);
    showProgress(false);
  } else if (job.status === "cancelled") {
    setStatus("Cancelled");
    setBusy(false);
    showProgress(false);
  } else {
    setStatus(job.stage || "Rendering…");
  }

  renderClip();
}

async function cancelRender() {
  if (!state.jobId) return;
  try {
    await api(`/api/jobs/${state.jobId}/cancel`, { method: "POST" });
    setStatus("Cancelling…");
  } catch (error) {
    setStatus(error.message, "error");
  }
}

function openFilm(job) {
  if (!job.video) return;
  const video = $("#final");
  video.src = job.video;
  const link = $("#download");
  link.href = job.video;
  link.download = `${slug(state.project.name)}.mp4`;
  $("#film").hidden = false;
  $(".film-inner .ghost").focus();
}

function closeFilm() {
  const film = $("#film");
  if (film.hidden) return;
  $("#final").pause();
  film.hidden = true;
}

function bind() {
  $("#prompt").addEventListener("input", (event) => {
    const scene = state.project.scenes[state.index];
    if (!scene) return;
    scene.prompt = event.target.value;
    fit(event.target);
    saveSoon();
    if ($("#status").classList.contains("error")) setStatus("");
  });

  $("#draft").addEventListener("input", (event) => fit(event.target));
  $("#draft").addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey && !event.isComposing) {
      event.preventDefault();
      addScene();
    }
  });

  $("#composer-form").addEventListener("submit", (event) => {
    event.preventDefault();
    addScene();
  });

  $("#delete").addEventListener("click", deleteScene);
  $("#prev").addEventListener("click", () => move(-1));
  $("#next").addEventListener("click", () => move(1));
  $("#render").addEventListener("click", renderFilm);
  $("#cancel").addEventListener("click", cancelRender);
  $("#close-film").addEventListener("click", closeFilm);

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      closeFilm();
      return;
    }

    const tag = (event.target.tagName || "").toLowerCase();
    const typing =
      tag === "textarea" ||
      tag === "input" ||
      tag === "select" ||
      event.target.isContentEditable;
    const emptyComposer = event.target === $("#draft") && !event.target.value;
    if (typing && !emptyComposer) return;

    if (event.key === "ArrowLeft") {
      event.preventDefault();
      move(-1);
    } else if (event.key === "ArrowRight") {
      event.preventDefault();
      move(1);
    }
  });
}

async function init() {
  try {
    const [project, backendsResponse] = await Promise.all([
      api("/api/project"),
      api("/api/backends"),
    ]);

    state.project = project;
    if (!Array.isArray(state.project.scenes)) state.project.scenes = [];

    const available = backendsResponse.backends.filter((backend) => backend.available);
    const preferred = available.find((backend) => backend.name === "ltx") || available[0];
    if (preferred && state.project.settings.backend !== preferred.name) {
      state.project.settings.backend = preferred.name;
      saveSoon();
    }
    if (!available.length) {
      state.noBackend = true;
      setStatus("GPU backend not found — see README", "warn");
    }

    bind();
    renderScene();
    fit($("#draft"));
    $("#draft").focus();
  } catch (error) {
    document.body.innerHTML = "";
    const fatal = document.createElement("pre");
    fatal.className = "fatal";
    fatal.textContent = `Could not reach the Scene Editor server.\n\n${error.message}`;
    document.body.appendChild(fatal);
  }
}

init();
