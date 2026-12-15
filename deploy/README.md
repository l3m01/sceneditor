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
runtime type → T4 GPU**, and run the cells. It installs the app, starts it on
loopback, and prints a `*.prod.r.colab.dev` URL from Colab's own proxy cell.
Open that URL in the browser where you are signed in to the same Google
account; nobody else can reach it, and no tunnel is involved.

Cloudflare quick tunnels are only a fallback: on shared Colab IPs they are
rate limited and usually answer `429 [10000] Tunnelstore request failed`.

Kaggle is the recommended free option: sessions run up to 12 hours
server-side (you do not need to keep the browser tab focused, unlike Colab),
with 30 GPU-hours per week on T4/P100. Open
`deploy/sceneditor_kaggle.ipynb` via **Code → New Notebook → Import** in
[Kaggle](https://www.kaggle.com/code), then in notebook Settings choose
**Accelerator → GPU T4 x2** (or P100) and turn **Internet ON**, and run all
cells. The launch cell starts the editor and prints a temporary
`*.trycloudflare.com` URL; weights are cached in
`/tmp/.hf_cache` (the `/kaggle/working` quota is only ~20 GB, too small for
the weights plus download reconstruction). A Kaggle account with phone
verification is required.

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

## `Error parsing line ... spiece.model`

This one is not a download problem. `spiece.model` is a binary SentencePiece
model; transformers 5 only knows how to read it when `sentencepiece` and
`protobuf` are importable **at matched versions**. sentencepiece 0.2.3 ships
protobuf generated code (protoc 7.36) that refuses to import under any other
protobuf major, and transformers hides that failure: it falls back to a text
reader, which dies on the first byte (`b'\x0e'`) of a perfectly good file.

```bash
pip install -U "sentencepiece>=0.2.3" "protobuf>=7.36,<8"
sceneditor --check      # also probes the generated-code import
```

The `-U` matters: on an environment that already has protobuf 6.x, a plain
`pip install "protobuf>=4.25"` is satisfied and changes nothing. Restart the
editor afterwards: the tokenizer is built while the server starts.
`pip install -e ".[gpu]"` pins the matched pair, so a fresh checkout does
not hit this.

## A broken download

A render that fails with `invalid header` or `unexpected end of file` while
loading safetensors has a truncated weight download (a killed cell, a pod that
ran out of disk). Delete the weights and refetch:

```bash
sceneditor --reset-models
sceneditor --check      # shows how much is cached now
```

`--reset-models` removes only the `Lightricks/LTX-Video` folder from the Hugging
Face cache; any other models you downloaded stay put.

## Troubleshooting

| Symptom | Fix |
|---|---|
| `ValueError: Error parsing line ... spiece.model` | `sentencepiece`/`protobuf` are missing **or version-mismatched** (sentencepiece 0.2.3's generated code needs protobuf 7.x), so transformers 5 falls back to a text parser. Run `pip install -U "sentencepiece>=0.2.3" "protobuf>=7.36,<8"` (note the `-U`), verify with `sceneditor --check`, then restart the editor. |
| `invalid header` / `unexpected end of file` loading safetensors | The weight download was truncated. Run `sceneditor --reset-models`, then render again. Check `df -h` first: a full disk truncates downloads. |
| `No URL yet` / the tunnel never prints an address | Read `/tmp/tunnel.log`. QUIC is often blocked on Colab networks, so the notebook starts cloudflared with `--protocol http2`. A `429` there means Cloudflare is throttling quick tunnels on that shared IP: wait a minute and run the cell again. |
| `FileNotFoundError ... 'sceneditor'` / `command not found` | The console script is not on `PATH` (a runtime restart, or an install that did not finish). Run `python -m sceneditor --check` from the repo, or `pip install -e .` again. |
| `sceneditor --check` says no GPU | The driver is missing or the pod has no GPU attached. Recreate the pod with a GPU. |
| Render dies / the editor server disappears during the first load (Colab T4) | System RAM (~12.7 GB) is smaller than the staged fp16 weights (~17 GB), so the kernel OOM-kills the server mid-load (browser shows a 502 / dead session; GPU RAM stays at 0). Add a swapfile first — the Colab notebook has a swap cell — or use a machine with 32 GB+ RAM. |
| CUDA out of memory | Lower resolution to 320×192, keep `cpu_offload` on, and use a card with more VRAM. |
| Very slow first scene | Normal: the 14 GB download plus model load. Later scenes reuse both. |
| `enable_sequential_cpu_offload` slow | Expected on 8 GB cards. Use a 12 GB+ GPU for normal speed. |
| Web page loads but Render is disabled | The server was started before the GPU packages were installed. Restart it and re-run `sceneditor --check`. |
| 404 on `/media/...` clips | The container's `/data` volume was not persisted across a restart. |
