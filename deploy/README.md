# Running Scene Editor on a GPU machine

Scene Editor runs the video model in-process, so it needs a machine with a real
GPU. This page is the shortest path from a fresh cloud GPU to a working editor.

> **Vercel and Runway are not options here.**
>
> - **Vercel** runs serverless functions on CPUs with short time limits and no
>   persistent disk. `diffusers` + a 2B transformer + `ffmpeg` cannot run there.
> - **Runway** is a hosted video API, not a VM. You cannot `pip install` into it.
>   Using it would mean writing a new backend that calls their API and paying
>   per clip.
>
> What you want is a **GPU VM/pod**: RunPod, Vast.ai, Lambda, PaperSpace, or a
> free Colab/Kaggle notebook. They all give you a normal Linux box with an
> NVIDIA GPU where this repo installs exactly as it does on a desktop.

## What the machine needs

| | Minimum | Comfortable |
|---|---|---|
| GPU | 8 GB VRAM (slow, sequential offload) | 12–24 GB VRAM |
| RAM | 16 GB | 32 GB |
| Disk | 30 GB free | 50 GB free |
| OS | Linux + NVIDIA driver | same |
| Python | 3.10+ | 3.11 or 3.12 |

The first render downloads roughly 14 GB of model weights. Later runs reuse the
cache.

## Option 1 — RunPod / Vast.ai with the Docker image

The repo ships a `Dockerfile` that already contains the GPU extras.

```bash
docker build -t yourname/sceneditor:latest .
docker push yourname/sceneditor:latest
```

On RunPod, create a pod from `yourname/sceneditor:latest` and:

- expose HTTP port **8765**
- mount a volume at `/models` (model cache, ~14 GB)
- mount a volume at `/data` (projects and rendered clips)

Open the pod's HTTP proxy URL for port 8765. On Vast.ai, publish
`-p 8765:8765` instead.

If you would rather not build an image, use any **PyTorch 2.x + CUDA 12** pod:

```bash
git clone https://github.com/l3m01/sceneditor.git
cd sceneditor
pip install -e ".[gpu]"
sceneditor --check
sceneditor --host 0.0.0.0 --no-browser
```

`sceneditor --check` prints the GPU, VRAM, package versions and free disk, and
tells you what is missing.

## Option 2 — free Colab / Kaggle GPU

Open `deploy/sceneditor_colab.ipynb` in
[Google Colab](https://colab.research.google.com/), choose **Runtime → Change
runtime type → T4 GPU**, and run the cells. It installs the app, starts it, and
prints a temporary `*.trycloudflare.com` URL you can open in your browser.

Kaggle works the same way with a T4/P100 accelerator; paste the notebook cells
into a Kaggle notebook.

Free T4 timings are roughly 3–8 minutes per 5-second scene at 480×320. A paid
RTX 4090 pod is closer to 30–90 seconds per scene.

## First test render

You do not need to wait for a full film to know it works:

1. Delete the extra scenes so one scene remains.
2. Set the duration to **5s**.
3. Keep **480 × 320** in the project settings (the default).
4. Press **Render film** and watch the progress bar.

The first run spends its time downloading the model. The second run is the one
that tells you the real speed.

## Security

The editor has **no login**. Binding it to `0.0.0.0` or opening a public proxy
URL lets anyone who has the link read, edit, render and delete the project.

Prefer an SSH tunnel:

```bash
# on your laptop
ssh -N -L 8765:localhost:8765 user@gpu-host
# then open http://127.0.0.1:8765 locally
```

If you use a provider proxy instead, stop the pod when you are done. Rendered
files live in `/data` and disappear with the instance unless you mounted a
volume.

## A broken download

A render that fails with `ValueError: Error parsing line ... spiece.model`, or
with `invalid header` while loading safetensors, is a truncated weight download
(a killed cell, a pod that ran out of disk). Delete the weights and refetch:

```bash
sceneditor --reset-models
sceneditor --check      # shows how much is cached now
```

`--reset-models` removes only the `Lightricks/LTX-Video` folder from the Hugging
Face cache; any other models you downloaded stay put. Delete the half-written
`spiece.model` from `/models` too if you mounted that volume.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `Error parsing line ... spiece.model` | The weight download was cut short, so a cache file is half-written. Run `sceneditor --reset-models` (or just delete the folder it names), then render again. |
| `invalid header` / `unexpected end of file` loading safetensors | Same cause, same fix. Check `df -h` first: a full disk truncates the download. |
| `sceneditor --check` says no GPU | The driver is missing or the pod has no GPU attached. Recreate the pod with a GPU. |
| CUDA out of memory | Lower resolution to 320×192, keep `cpu_offload` on, and use a card with more VRAM. |
| Very slow first scene | Normal: the 14 GB download plus model load. Later scenes reuse both. |
| `enable_sequential_cpu_offload` slow | Expected on 8 GB cards. Use a 12 GB+ GPU for normal speed. |
| Web page loads but Render is disabled | The server was started before the GPU packages were installed. Restart it and re-run `sceneditor --check`. |
| 404 on `/media/...` clips | The container's `/data` volume was not persisted across a restart. |
