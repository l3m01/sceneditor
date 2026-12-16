"""Modal deployment: the whole Scene Editor app as one serverless GPU service.

Deploy with:  modal deploy deploy/modal_app.py
That gives a permanent HTTPS URL. Containers scale to zero when idle
(billing stops), spin up on the next request, and the model cache +
project data persist in Modal Volumes. First request after a cold start
downloads the LTX weights into the models volume (~14 GB, a few minutes).

Create a secret named "sceneditor" with TOKEN=<random-string> and open
the URL with ?k=<that-string> once; the UI stores it and sends it on API
calls, so the public URL cannot be used to spend your credits.
"""

import modal

app = modal.App("sceneditor")

vol_models = modal.Volume.from_name("sceneditor-models", create_if_missing=True)
vol_data = modal.Volume.from_name("sceneditor-data", create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("libgomp1", "git")
    .pip_install(
        "torch>=2.3",
        "diffusers>=0.32",
        "transformers>=4.44",
        "accelerate>=0.33",
        "safetensors>=0.4",
        "sentencepiece>=0.2.3",
        "protobuf>=7.36,<8",
        "fastapi>=0.110",
        "uvicorn>=0.29",
        "pydantic>=2.6",
        "numpy>=1.26",
        "pillow>=10.0",
        "imageio-ffmpeg>=0.5.1",
    )
    .add_local_dir("sceneditor", remote_path="/app/sceneditor")
    .add_local_dir("web", remote_path="/app/web")
    .env(
        {
            "HF_HOME": "/models",
            "SCENEDITOR_DATA_DIR": "/data",
            "PYTHONUNBUFFERED": "1",
        }
    )
    .workdir("/app")
)


@app.cls(
    image=image,
    gpu="T4",
    memory=32768,
    timeout=7200,
    scaledown_window=600,
    volumes={"/models": vol_models, "/data": vol_data},
    secrets=[modal.Secret.from_name("sceneditor", required=False)],
)
class Server:
    @modal.asgi_app()
    def serve(self):
        import os

        token = os.environ.get("TOKEN", "")
        if token:
            os.environ.setdefault("SCENEDITOR_TOKEN", token)

        from sceneditor.main import app as fastapi_app

        return fastapi_app
