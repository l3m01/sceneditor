const state = {
  project: null,
  index: 0,
  job: null,
  jobId: null,
  jobMode: null,
  pollTimer: null,
  saveTimer: null,
  busy: false,
  noBackend: false,
  lastDuration: 6,
};

const DURATIONS = [3, 4, 5, 6, 7, 8, 9, 10];
const $ = (selector) => document.querySelector(selector);

function sceneToken() {
  try {
    return localStorage.getItem("sceneToken") || "";
  } catch (_) {
    return "";
  }
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
  const token = sceneToken();
  if (token) headers["X-Scene-Token"] = token;
  const response = await fetch(path, {
    headers,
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

function allClipsReady() {
  const scenes = state.project ? state.project.scenes : [];
  return scenes.length > 0 && scenes.every((scene) => scene.clip);
}

function themeSakugaButtons() {
  // Sakuga's default "Classic Paper" theme is periwinkle blue (shadow,
  // shaded puffs). Its live-tune API is exposed as window.SakugaFX.tune:
  // switch to the grey "Manga Ink" palette with our accent, then clear
  // the offset shadow entirely via the root --sk-soft variable.
  const fx = window.SakugaFX;
  if (fx && fx.tune && typeof fx.applyTune === "function") {
    fx.tune.theme = "Manga Ink";
    fx.tune.accent = "#c8452a";
    fx.tune.sfxSize = 0; // no sound-effect word (e.g. ドン) on press
    fx.applyTune();
  }
  const root = document.documentElement.style;
  root.setProperty("--sk-soft", "transparent");
  root.setProperty("--sk-pri", "#c8452a");
  root.setProperty("--sk-dim", "#857e70");
  root.setProperty("--sk-track", "#e0d9cb");
  document.querySelectorAll("sakuga-button").forEach((el) => {
    el.style.setProperty("--sk-soft", "transparent");
    el.style.setProperty("--sk-pri", "#c8452a");
  });
}

function setDisabled(element, value) {
  if (!element) return;
  element.disabled = value;
  element.toggleAttribute("disabled", value);
}

function updateRenderButton() {
  const button = $("#render");
  setDisabled(
    button,
    state.busy || state.noBackend || !state.project.scenes.length
  );
  button.textContent = state.busy
    ? "Rendering…"
    : allClipsReady()
      ? "Finish film"
      : "Render film";
}

function updateGenerateButton() {
  const button = $("#generate");
  if (!button) return;
  const scene = state.project ? state.project.scenes[state.index] : null;
  button.disabled = state.busy || state.noBackend || !scene;
  button.textContent =
    scene && scene.clip ? "Regenerate scene" : "Generate this scene";
}

function setBusy(busy) {
  state.busy = busy;
  $("#cancel").hidden = !busy;
  setDisabled($("#render"), busy);
  updateRenderButton();
  updateGenerateButton();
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

  $("#prev").disabled = empty || state.index === 0;
  $("#next").disabled = empty || state.index >= scenes.length - 1;
  $("#delete").disabled = empty;

  renderSeconds(empty ? null : scene.duration);
  if (empty) setSecondsMenu(false);
  renderClip();
  updateGenerateButton();
  fit(prompt);
  updateRenderButton();
}

function setSecondsMenu(open) {
  $("#seconds").setAttribute("aria-expanded", open ? "true" : "false");
  $("#seconds-menu").hidden = !open;
}

function buildSecondsMenu() {
  const menu = $("#seconds-menu");
  const title = document.createElement("span");
  title.className = "menu-title";
  title.textContent = "Seconds";
  menu.appendChild(title);

  for (const seconds of DURATIONS) {
    const item = document.createElement("button");
    item.type = "button";
    item.dataset.seconds = String(seconds);
    item.textContent = `${seconds}s`;
    item.setAttribute("role", "menuitemradio");
    item.addEventListener("click", () => {
      const scene = state.project.scenes[state.index];
      if (!scene) return;
      scene.duration = seconds;
      state.lastDuration = seconds;
      renderSeconds(seconds);
      saveSoon();
      setSecondsMenu(false);
      $("#draft").focus();
    });
    menu.appendChild(item);
  }
}

function renderSeconds(active) {
  const empty = active === null || active === undefined;
  const button = $("#seconds");
  button.disabled = empty;
  if (!empty) state.lastDuration = active;
  $("#seconds-label").textContent = `${Math.round(
    empty ? state.lastDuration : active
  )}s`;

  for (const item of $("#seconds-menu").querySelectorAll("button")) {
    const value = Number(item.dataset.seconds);
    const on = !empty && Math.abs(active - value) < 0.01;
    item.classList.toggle("active", on);
    item.setAttribute("aria-pressed", on ? "true" : "false");
  }
}

function renderClip() {
  const result =
    state.job && state.job.scenes
      ? state.job.scenes.find((scene) => scene.index === state.index)
      : null;
  const current = state.project ? state.project.scenes[state.index] : null;
  const video = $("#clip");
  const clip = (result && result.clip) || (current && current.clip) || null;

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
    clip: null,
    last_frame: null,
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
  // Clips are stored by scene position, so deleting shifts meanings:
  // everything from here on must be generated again.
  for (let i = state.index; i < state.project.scenes.length; i++) {
    state.project.scenes[i].clip = null;
    state.project.scenes[i].last_frame = null;
  }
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

async function generateScene() {
  if (state.busy) return;
  const scene = state.project.scenes[state.index];
  if (!scene) return;
  if (!scene.prompt.trim()) {
    setStatus("This scene needs a prompt.", "error");
    $("#prompt").focus();
    return;
  }
  if (state.index > 0 && !state.project.scenes[state.index - 1].clip) {
    setStatus(`Generate scene ${state.index} first.`, "error");
    state.index -= 1;
    renderScene();
    return;
  }

  await saveNow();
  closeFilm();
  state.job = null;
  state.jobId = null;
  state.jobMode = "scene";
  renderClip();
  showProgress(true);
  setProgress(0);
  setBusy(true);
  setStatus("Starting…");

  try {
    const response = await api("/api/generate-scene", {
      method: "POST",
      body: JSON.stringify({ project: state.project, index: state.index }),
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

  const missing = scenes.findIndex((scene) => !scene.clip);
  if (missing !== -1) {
    state.index = missing;
    renderScene();
    setStatus(`Generate scene ${missing + 1} first.`, "error");
    $("#generate").focus();
    return;
  }

  await saveNow();
  closeFilm();
  state.job = null;
  state.jobId = null;
  state.jobMode = "stitch";
  renderClip();
  showProgress(true);
  setProgress(0.97);
  setBusy(true);
  setStatus("Stitching…");

  try {
    const response = await api("/api/stitch", {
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
    setBusy(false);
    showProgress(false);
    if (job.video) {
      const renderButton = $("#render");
      if (renderButton && typeof renderButton.done === "function") {
        renderButton.done();
      }
    }
    if (state.jobMode === "scene") {
      const entry = job.scenes && job.scenes[0];
      if (entry && entry.clip) {
        const scene = state.project.scenes[entry.index];
        if (scene) {
          scene.clip = entry.clip;
          scene.last_frame = entry.last_frame;
          for (let i = entry.index + 1; i < state.project.scenes.length; i++) {
            state.project.scenes[i].clip = null;
            state.project.scenes[i].last_frame = null;
          }
          saveSoon();
        }
      }
      renderClip();
      updateGenerateButton();
      updateRenderButton();
      if (job.video) {
        setStatus("Ready", "ready");
        openFilm(job);
      } else {
        const doneIndex = entry ? entry.index : state.index;
        setStatus(`Scene ${doneIndex + 1} ready`, "ready");
      }
    } else {
      setStatus("Ready", "ready");
      openFilm(job);
    }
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
  buildSecondsMenu();

  $("#seconds").addEventListener("click", () => {
    if ($("#seconds").disabled) return;
    const open = $("#seconds-menu").hidden;
    setSecondsMenu(open);
    if (open) {
      const active = $("#seconds-menu button.active");
      (active || $("#seconds-menu button")).focus();
    }
  });

  $("#seconds-menu").addEventListener("keydown", (event) => {
    const items = [...$("#seconds-menu").querySelectorAll("button")];
    const index = items.indexOf(document.activeElement);
    if (index === -1) return;
    const steps = {
      ArrowRight: 1,
      ArrowLeft: -1,
      ArrowDown: 4,
      ArrowUp: -4,
    };
    const step = steps[event.key];
    if (step === undefined) return;
    event.preventDefault();
    event.stopPropagation();
    const next = Math.max(0, Math.min(items.length - 1, index + step));
    items[next].focus();
  });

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
  $("#generate").addEventListener("click", generateScene);
  $("#cancel").addEventListener("click", cancelRender);
  $("#close-film").addEventListener("click", closeFilm);

  document.addEventListener("pointerdown", (event) => {
    if ($("#seconds-menu").hidden) return;
    if (!(event.target instanceof Element)) return;
    if (event.target.closest("#seconds-menu") || event.target.closest("#seconds")) {
      return;
    }
    setSecondsMenu(false);
  });

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape") {
      if (!$("#seconds-menu").hidden) {
        setSecondsMenu(false);
        $("#seconds").focus();
        return;
      }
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
    themeSakugaButtons();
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
