<p align="center">
  <img src="web/logo.svg" alt="Scene Editor" width="92" height="92" />
</p>

# Scene Editor

**Prompt-driven, scene-by-scene AI video that runs on your own laptop. Free, local, open source.**

[![CI](https://github.com/l3m01/sceneditor/actions/workflows/ci.yml/badge.svg)](https://github.com/l3m01/sceneditor/actions/workflows/ci.yml)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://www.python.org/)

---

Most AI video tools give you one 5-second clip per prompt and leave the editing
to you. Scene Editor instead treats a film as a **sequence of short
scenes** — each one 5–10 seconds — and renders them in order. Every new scene
starts from the **last frame of the scene before it**, so light, motion,
characters and camera direction carry over. The result is a single, coherent
video instead of a pile of unrelated clips.

It is a small local web app: a FastAPI server, a dependency-free browser
editor, `ffmpeg` for stitching, and [LTX-Video](https://github.com/Lightricks/LTX-Video)
running in-process through `diffusers`. No accounts, no cloud, no per-second
billing, no telemetry.

> **Status:** alpha. The pipeline, API, editor and tests are functional today.
> Expect rough edges, and expect model quality to depend heavily on your GPU.

---

## Why this exists

- **Scene-first, not clip-first.** You write a film as a list of scenes, not as
  a slot machine. The editor shows exactly how scene _N+1_ continues scene _N_.
- **True continuity.** The next scene is generated as image-to-video from the
  previous scene's final frame, rather than being cross-faded after the fact.
- **Free and private.** Free open models run on your machine. Nothing is
  uploaded, nothing is metered.
- **Simple but powerful.** One scene at a time, a clock in the chat box for
  3–10 second scenes, one Generate button per scene. The complexity lives in
  the renderer, not the UI.
- **Hackable.** One abstract backend class; adding a new local video model is a
  single file.

## Features

- **Chat-simple UI.** One scene box in the middle, two arrows either side, a chat
  box at the bottom. Type a scene, press Enter, use ← → to move between scenes.
  No timeline, no settings panel, no clutter. The finished clip appears next to
  the prompt as it renders.
- One real backend: Lightricks **LTX-Video** via `diffusers` — text-to-video for
  the first scene, image-to-video for every scene after it. No placeholder clips.
- Pluggable: one abstract backend class, so another local model is a single file.
- Automatic last-frame chaining so each scene starts where the previous ended.
- Scene-by-scene generation: generate a scene, watch its clip, tweak the prompt
  and regenerate just that scene. Earlier clips are kept and reused;
  regenerating a scene invalidates the ones after it. Once every scene has a
  clip, **Finish film** stitches them into the final cut.
- One-click final cut, automatically stitched and re-encoded with `ffmpeg`.
- Three- to ten-second scenes, chosen with the clock button in the chat box.
- Autosaving project file, cancellable renders and live progress.
- Tests and CI that exercise the whole pipeline end to end with a stub backend
  that lives in `tests/` and is never selectable in the app.

## How it works

```
 scene 1 prompt ──► text-to-video ──► clip 1 ──► last frame 1
                                                     │
 scene 2 prompt ──► image-to-video ◄─────────────────┘
                        │
                        ├──► clip 2 ──► last frame 2
                        │                    │
 scene 3 prompt ──► image-to-video ◄─────────┘
                        │
                        └──► clip 3
                                │
        clip 1 + clip 2 + clip 3 ──► ffmpeg concat ──► final.mp4
```

1. The first scene is text-to-video (or image-to-video if you provide a
   `start_image`).
2. Its final frame is extracted with `ffmpeg`.
3. That frame conditions the next scene (image-to-video).
4. Repeat for every scene, then concatenate the clips into one film.

Because each clip is generated from the previous clip's actual pixels, the
scenes share colour, lighting and composition instead of merely being cut
together.

## Quickstart

Requires Python 3.10+, `git`, and a GPU with enough VRAM (see the table below).

```bash
git clone https://github.com/l3m01/sceneditor.git
cd sceneditor

python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -e ".[gpu]"

sceneditor
```

Your browser opens at <http://127.0.0.1:8765> with a three-scene starter film.
The first render downloads the LTX-Video weights from Hugging Face (several GB);
later renders reuse the cache.

`sceneditor --check` prints the Python version, package versions, GPU, VRAM and
free disk, and tells you what is missing before you try to render.

If the `sceneditor` command is not on your `PATH` (a half-finished install, a
runtime that lost `/usr/local/bin`), `python -m sceneditor` runs the same app.

`ffmpeg` is bundled through [`imageio-ffmpeg`](https://github.com/imageio/imageio-ffmpeg),
so there is nothing else to install.

**No local GPU?** The same commands work on a cloud GPU pod. See
[`deploy/README.md`](deploy/README.md) for RunPod / Vast.ai instructions, the
bundled `Dockerfile`, and a free Colab notebook. Vercel and Runway are not an
option: Vercel has no GPU or persistent disk, and Runway is a hosted API rather
than a machine you can install into.

## Hardware

LTX-Video runs in-process through `diffusers`. There is no placeholder backend:
if the GPU stack is missing, the render button tells you exactly what to install
instead of filling your project with fake clips.

**Reasonable starting points** (defaults live in the project file):

| Hardware            | Resolution | Frames | Steps | Notes                          |
| ------------------- | ---------- | ------ | ----- | ------------------------------ |
| 16 GB+ VRAM         | 704 × 480  | 121    | 30    | Closest to LTX defaults        |
| 12 GB VRAM          | 480 × 320  | 121    | 25–30 | Keep CPU offload on (default)  |
| 8 GB VRAM           | 384 × 256  | 97     | 15–20 | Slower, softer motion          |
| CPU-only            | —          | —      | —     | Not supported: generation needs a GPU |

**Model selection.** The default is `Lightricks/LTX-Video` — the compact 2B
model, which needs roughly 10 GB of VRAM and is the best fit for laptops.
Other checkpoints are available, but note that the newest ones use a different
diffusers pipeline class:

- `Lightricks/LTX-Video-0.9.5` — 13B, better quality, much more VRAM. It loads
  through the same `LTXPipeline` this backend uses.
- `Lightricks/LTX-Video-0.9.7-distilled` and
  `Lightricks/LTX-Video-0.9.8-13B-distilled` — faster distilled checkpoints
  that require `LTXConditionPipeline`. **Not supported by this backend yet**
  (see roadmap). If you run a guidance-distilled checkpoint, set guidance to
  `1.0` and steps to 4–10.

To use another compatible checkpoint:

```bash
# Windows (PowerShell)
$env:SCENEDITOR_LTX_MODEL = "Lightricks/LTX-Video-0.9.5"
# macOS / Linux
export SCENEDITOR_LTX_MODEL="Lightricks/LTX-Video-0.9.5"
```

Other settings that matter:

- **Frame counts** follow LTX's `8n+1` rule automatically, so a 6-second scene
  at 24 fps becomes 145 frames.
- **Resolution** is snapped to multiples of 32.
- **CPU offload** (on by default) lets a smaller GPU run bigger models at the
  cost of speed. Turn it off if you have headroom.
- **Seeds** are derived from the project's base seed plus the scene index, so a
  render is reproducible and each scene still varies.

## Prompt enhancement (optional, API only)

The shipped UI is deliberately minimal. If you want richer prompts, the API can
rewrite a scene through a free local [Ollama](https://ollama.com) model:

```bash
ollama pull llama3.2
curl -X POST http://127.0.0.1:8765/api/enhance \
  -H "Content-Type: application/json" \
  -d '{"prompt": "hiker on a ridge at sunrise"}'
```

Set `SCENEDITOR_OLLAMA_MODEL` and `SCENEDITOR_OLLAMA_URL` to change the model or
endpoint.

## Project format

Projects are plain JSON, saved to `data/project.json` and easy to version,
share or generate:

```json
{
  "name": "Ridge at sunrise",
  "scenes": [
    {
      "id": "a1b2c3d4",
      "prompt": "A lone hiker reaches a misty ridge at sunrise, wide cinematic shot",
      "duration": 6.0,
      "seed": null
    },
    {
      "id": "e5f6a7b8",
      "prompt": "Close-up of the hiker's face, wind in hair, golden hour",
      "duration": 5.0,
      "seed": null
    }
  ],
  "settings": {
    "backend": "ltx",
    "width": 480,
    "height": 320,
    "fps": 24,
    "steps": 30,
    "guidance": 3.0,
    "negative_prompt": "low quality, blurry, distorted, watermark, text",
    "base_seed": 42,
    "enhance_prompts": false,
    "cpu_offload": true
  },
  "start_image": null
}
```

Set `start_image` to an image path to open the film on a specific frame instead
of a text-only first scene. A ready-made example lives in
[`examples/demo.project.json`](examples/demo.project.json).

## HTTP API

The editor is a thin client over a small JSON API, so you can script it:

| Method | Path                      | Purpose                                  |
| ------ | ------------------------- | ---------------------------------------- |
| GET    | `/api/health`             | Version and Python info                  |
| GET    | `/api/project`            | Load the saved project                   |
| PUT    | `/api/project`            | Save a project                           |
| GET    | `/api/backends`           | List backends and availability           |
| POST   | `/api/enhance`            | Enhance one prompt via local Ollama      |
| POST   | `/api/generate`           | Start a render, returns `job_id`         |
| GET    | `/api/jobs/{id}`          | Job status, progress, per-scene results  |
| POST   | `/api/jobs/{id}/cancel`   | Cancel a running render                  |

Rendered files are served from `/media/{job_id}/…`.

## Configuration

| Variable          | Default                     | Purpose                          |
| ----------------- | --------------------------- | -------------------------------- |
| `SCENEDITOR_DATA_DIR`    | `./data`                    | Projects, renders, temp frames   |
| `SCENEDITOR_LTX_MODEL`   | `Lightricks/LTX-Video`      | HF model id for the LTX backend  |
| `SCENEDITOR_OLLAMA_URL`  | `http://localhost:11434`    | Local LLM endpoint               |
| `SCENEDITOR_OLLAMA_MODEL`| `llama3.2`                  | Ollama model for enhancement     |

## Roadmap

- [ ] Wan 2.2 and Open-Sora backends (same interface, more choice).
- [ ] Support newer LTX `LTXConditionPipeline` checkpoints (0.9.7/0.9.8
      distilled).
- [ ] Optional 0.25–0.5s crossfade at scene seams in addition to last-frame
      conditioning.
- [x] Per-scene generate/regenerate with clip reuse (later scenes are
      invalidated when an earlier one changes).
- [ ] "Lock" a scene so re-renders skip it entirely.
- [ ] Model manager in the UI (download, quantise, pick checkpoints).
- [ ] Optional power-user panel (model, resolution, seeds) for people who want
      it, without complicating the default flow.
- [ ] Audio: ambient beds, generated stings, and scene-level ducking.
- [ ] Export an EDL/XML so the result can be finished in Resolve or Premiere.
- [ ] One-command Docker image and a Windows installer.

## Design notes and prior art

Being honest about the landscape makes the project better:

- [ComfyUI](https://github.com/comfyanonymous/ComfyUI), [Open-Sora](https://github.com/hpcaitech/Open-Sora)
  and the [LTX-Video](https://github.com/Lightricks/LTX-Video) repo can all
  produce chained clips, but they are node graphs or research code. You have to
  know the workflow before you can make a film.
- Closed products (Runway, Pika, Google Flow, and editor-style tools such as
  Diffusion Studio or Memo) offer polished multi-scene generation, but they are
  hosted, metered and closed.
- What is missing is a **small, local, free, scene-first app** that treats
  continuity as the core primitive, runs on a laptop, and stays hackable. That
  is the gap this project aims at.

Design principles:

1. **Continuity is a pipeline property, not a UI feature.** Chaining happens in
   the renderer, so any backend that supports image-to-video gets it for free.
2. **Every render is reproducible.** Seeds are explicit; project files are the
   source of truth.
3. **Real output only.** No placeholder backend ships with the app; the test
   suite registers a synthetic one from `tests/`, which is never selectable.
4. **No lock-in.** Plain JSON projects, plain MP4 outputs, one backend class to
   extend.

## Development

```bash
pip install -e ".[dev]"
pytest
```

The test suite renders real MP4s through a synthetic backend defined in
`tests/fake_backend.py`, checks the chaining artefacts, stitches a final cut, and
exercises the HTTP API — no GPU required. CI runs it on every push.

Project layout:

```
sceneditor/
  backends/     # backend interface + LTX implementation
  pipeline.py   # scene loop, chaining, progress
  stitch.py     # ffmpeg last-frame extraction and concatenation
  main.py       # FastAPI app and JSON API
  jobs.py       # background render jobs
web/            # dependency-free browser editor
tests/          # end-to-end pipeline and API tests
```

Contributions are welcome, especially new backends and tests on real GPUs.
Open an issue before starting a large change so we can agree on the shape, and
read [CONTRIBUTING.md](CONTRIBUTING.md) first — it explains the lightweight CLA.

## License

`sceneditor` is free software under the **GNU AGPL-3.0-or-later** — see
[LICENSE](LICENSE) for the unmodified license text and [NOTICE](NOTICE) for the
copyright notice. In short: use it, self-host it, modify it, sell it, but if
you distribute or host a modified version, publish its source under the same
license.

That keeps the project open while protecting it from closed-source repackaging.
If the AGPL does not fit your organization (closed-source embedding, a hosted
service that must stay private, or you need support and indemnity), a
**commercial license** is available — see [COMMERCIAL.md](COMMERCIAL.md).

Model weights keep their own licenses; check the model card before commercial
use.

If you host a modified copy for other people, AGPL section 13 requires that its
users can get the corresponding source. Linking back to this repository is only
enough if your version is unmodified.
