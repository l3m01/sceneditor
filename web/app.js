const state = {
  project: null,
  backends: [],
  job: null,
  jobId: null,
  pollTimer: null,
  saveTimer: null,
  savedTimer: null,
};

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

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

function setPath(object, path, value) {
  const parts = path.split(".");
  let current = object;
  for (const part of parts.slice(0, -1)) current = current[part];
  current[parts[parts.length - 1]] = value;
}

function clamp(value, min, max) {
  return Math.min(max, Math.max(min, value));
}

function slug(text) {
  return (
    text
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || "film"
  );
}

function scheduleSave() {
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(saveProject, 600);
}

async function saveProject() {
  if (!state.project) return;
  try {
    await api("/api/project", {
      method: "PUT",
      body: JSON.stringify(state.project),
    });
    const badge = $("#save-badge");
    badge.classList.add("show");
    clearTimeout(state.savedTimer);
    state.savedTimer = setTimeout(() => badge.classList.remove("show"), 1200);
  } catch (error) {
    setStage(`Could not save project: ${error.message}`, true);
  }
}

function buildBackends() {
  const select = $("#backend");
  select.innerHTML = "";
  for (const backend of state.backends) {
    const option = document.createElement("option");
    option.value = backend.name;
    option.textContent = backend.available
      ? backend.label
      : `${backend.label} — unavailable`;
    option.disabled = !backend.available;
    select.appendChild(option);
  }

  const wanted = state.project.settings.backend;
  select.value = wanted;
  if (select.value !== wanted) {
    const fallback = state.backends.find((backend) => backend.available);
    if (fallback) {
      select.value = fallback.name;
      state.project.settings.backend = fallback.name;
    }
  }

  select.addEventListener("change", () => {
    state.project.settings.backend = select.value;
    updateBackendHint();
    scheduleSave();
  });
  updateBackendHint();
}

function updateBackendHint() {
  const backend = state.backends.find(
    (item) => item.name === state.project.settings.backend,
  );
  $("#backend-hint").textContent = backend ? backend.description : "";
  const badge = $("#backend-badge");
  badge.textContent = backend
    ? backend.available
      ? backend.label
      : "Backend unavailable"
    : "No backend";
  badge.style.color = backend && backend.available ? "var(--accent-2)" : "var(--danger)";
}

function bindControls() {
  $("#project-name").addEventListener("input", (event) => {
    state.project.name = event.target.value;
    scheduleSave();
  });

  const numberFields = [
    ["#width", "settings.width", true],
    ["#height", "settings.height", true],
    ["#fps", "settings.fps", true],
    ["#seed", "settings.base_seed", true],
    ["#steps", "settings.steps", true],
    ["#guidance", "settings.guidance", false],
  ];
  for (const [selector, path, isInteger] of numberFields) {
    const input = $(selector);
    input.addEventListener("input", () => {
      const value = Number(input.value);
      if (!Number.isFinite(value)) return;
      setPath(state.project, path, isInteger ? Math.round(value) : value);
      scheduleSave();
    });
  }

  $("#negative").addEventListener("input", (event) => {
    state.project.settings.negative_prompt = event.target.value;
    scheduleSave();
  });

  $("#enhance").addEventListener("change", (event) => {
    state.project.settings.enhance_prompts = event.target.checked;
    scheduleSave();
  });

  $("#generate").addEventListener("click", generate);
  $("#add-scene").addEventListener("click", addScene);
  $("#cancel").addEventListener("click", cancelJob);
}

function renderProject() {
  const settings = state.project.settings;
  $("#project-name").value = state.project.name;
  $("#width").value = settings.width;
  $("#height").value = settings.height;
  $("#fps").value = settings.fps;
  $("#seed").value = settings.base_seed;
  $("#steps").value = settings.steps;
  $("#guidance").value = settings.guidance;
  $("#negative").value = settings.negative_prompt;
  $("#enhance").checked = Boolean(settings.enhance_prompts);
  renderScenes();
}

function renderScenes() {
  const container = $("#scenes");
  container.innerHTML = "";
  const scenes = state.project.scenes;
  if (!scenes.length) {
    const empty = document.createElement("div");
    empty.className = "empty";
    empty.textContent = "No scenes yet. Add one to start building your film.";
    container.appendChild(empty);
    return;
  }
  scenes.forEach((scene, index) => {
    container.appendChild(buildSceneCard(scene, index));
  });
}

function buildSceneCard(scene, index) {
  const fragment = $("#scene-template").content.cloneNode(true);
  const card = fragment.querySelector(".scene-card");
  card.dataset.id = scene.id;
  card.querySelector(".scene-index").textContent = `Scene ${index + 1}`;

  const prompt = card.querySelector(".scene-prompt");
  prompt.value = scene.prompt;
  prompt.addEventListener("input", () => {
    scene.prompt = prompt.value;
    scheduleSave();
  });

  const slider = card.querySelector(".scene-duration");
  const value = card.querySelector(".duration-value");
  const shown = clamp(Number(scene.duration) || 5, 5, 10);
  slider.value = String(shown);
  value.textContent = `${shown.toFixed(1)}s`;
  slider.addEventListener("input", () => {
    const duration = Number(slider.value);
    value.textContent = `${duration.toFixed(1)}s`;
    scene.duration = duration;
    scheduleSave();
  });

  card.querySelector("[data-remove]").addEventListener("click", () => {
    removeScene(index);
  });
  card
    .querySelector('[data-move="up"]')
    .addEventListener("click", () => moveScene(index, -1));
  card
    .querySelector('[data-move="down"]')
    .addEventListener("click", () => moveScene(index, 1));
  card
    .querySelector(".enhance-btn")
    .addEventListener("click", (event) =>
      enhanceScene(event.currentTarget, prompt, scene),
    );

  return card;
}

function addScene() {
  state.project.scenes.push({
    id: Math.random().toString(36).slice(2, 10),
    prompt: "",
    duration: 5,
    seed: null,
  });
  renderScenes();
  scheduleSave();
  const cards = $$(".scene-card");
  const last = cards[cards.length - 1];
  if (last) last.querySelector(".scene-prompt").focus();
}

function moveScene(index, delta) {
  const target = index + delta;
  const scenes = state.project.scenes;
  if (target < 0 || target >= scenes.length) return;
  [scenes[index], scenes[target]] = [scenes[target], scenes[index]];
  renderScenes();
  scheduleSave();
}

function removeScene(index) {
  state.project.scenes.splice(index, 1);
  renderScenes();
  scheduleSave();
}

async function enhanceScene(button, promptElement, scene) {
  if (!scene.prompt.trim()) return;
  const original = button.textContent;
  button.disabled = true;
  button.textContent = "Enhancing…";
  try {
    const result = await api("/api/enhance", {
      method: "POST",
      body: JSON.stringify({ prompt: scene.prompt, style: "cinematic" }),
    });
    scene.prompt = result.prompt;
    promptElement.value = result.prompt;
    scheduleSave();
  } catch (error) {
    alert(
      `Prompt enhancer unavailable.\n\n${error.message}\n\n` +
        "Install Ollama from ollama.com, run `ollama pull llama3.2`, then try again.",
    );
  } finally {
    button.disabled = false;
    button.textContent = original;
  }
}

function setProgress(value) {
  $("#progress-bar").style.width = `${Math.round(clamp(value, 0, 1) * 100)}%`;
}

function setStage(text, isError = false) {
  const stage = $("#stage");
  stage.textContent = text;
  stage.classList.toggle("error", Boolean(isError));
}

async function generate() {
  if (state.job && ["queued", "running"].includes(state.job.status)) return;
  if (!state.project.scenes.length) {
    $("#results-panel").hidden = false;
    setStage("Add at least one scene first.", true);
    return;
  }
  if (state.project.scenes.some((scene) => !scene.prompt.trim())) {
    $("#results-panel").hidden = false;
    setStage("Every scene needs a prompt.", true);
    return;
  }

  await saveProject();
  $("#results-panel").hidden = false;
  $("#final-video").hidden = true;
  $("#final-video").removeAttribute("src");
  $("#download").hidden = true;
  $("#scene-results").innerHTML = "";
  $("#generate").disabled = true;
  setProgress(0);
  setStage("Starting…");

  try {
    const response = await api("/api/generate", {
      method: "POST",
      body: JSON.stringify(state.project),
    });
    state.jobId = response.job_id;
    state.job = response.job;
    pollJob();
  } catch (error) {
    setStage(`Could not start render: ${error.message}`, true);
    $("#generate").disabled = false;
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
    } else {
      $("#generate").disabled = false;
    }
  } catch (error) {
    setStage(`Lost connection to the render job: ${error.message}`, true);
    $("#generate").disabled = false;
  }
}

function renderJob(job) {
  setProgress(job.progress || 0);
  if (job.status === "done") {
    setStage("Render complete.");
  } else if (job.status === "error") {
    setStage(job.error || "Render failed.", true);
  } else if (job.status === "cancelled") {
    setStage("Render cancelled.");
  } else {
    setStage(job.stage || job.status);
  }

  const list = $("#scene-results");
  for (const scene of job.scenes || []) {
    let entry = list.querySelector(`[data-scene="${scene.index}"]`);
    if (!entry) {
      entry = document.createElement("div");
      entry.className = "scene-result";
      entry.dataset.scene = String(scene.index);
      list.appendChild(entry);
    }
    const signature = `${scene.status}|${scene.clip}|${scene.last_frame}`;
    if (entry.dataset.signature === signature) continue;
    entry.dataset.signature = signature;
    entry.innerHTML = "";

    const head = document.createElement("div");
    head.className = "scene-result-head";
    head.textContent = `Scene ${scene.index + 1} · ${scene.status}`;

    const prompt = document.createElement("p");
    prompt.className = "scene-result-prompt";
    prompt.textContent = scene.prompt;
    entry.append(head, prompt);

    if (scene.clip) {
      const video = document.createElement("video");
      video.controls = true;
      video.preload = "metadata";
      video.src = scene.clip;
      entry.appendChild(video);
    }

    if (scene.last_frame) {
      const figure = document.createElement("figure");
      figure.className = "last-frame";
      const image = document.createElement("img");
      image.src = scene.last_frame;
      image.alt = `Last frame of scene ${scene.index + 1}`;
      const caption = document.createElement("figcaption");
      caption.textContent = "Next scene continues from this frame";
      figure.append(image, caption);
      entry.appendChild(figure);
    }
  }

  if (job.video) {
    const video = $("#final-video");
    video.hidden = false;
    if (video.dataset.src !== job.video) {
      video.src = job.video;
      video.dataset.src = job.video;
    }
    const link = $("#download");
    link.hidden = false;
    link.href = job.video;
    link.download = `${slug(state.project.name)}.mp4`;
  }
}

async function cancelJob() {
  if (!state.jobId) return;
  try {
    await api(`/api/jobs/${state.jobId}/cancel`, { method: "POST" });
    setStage("Cancelling…");
  } catch (error) {
    setStage(`Could not cancel: ${error.message}`, true);
  }
}

async function init() {
  try {
    const [project, backendsResponse] = await Promise.all([
      api("/api/project"),
      api("/api/backends"),
    ]);
    state.project = project;
    state.backends = backendsResponse.backends;
    buildBackends();
    bindControls();
    renderProject();
  } catch (error) {
    document.body.innerHTML = "";
    const fatal = document.createElement("pre");
    fatal.className = "fatal";
    fatal.textContent = `Could not reach the Scene Editor server.\n\n${error.message}`;
    document.body.appendChild(fatal);
  }
}

init();
