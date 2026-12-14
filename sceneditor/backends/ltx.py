from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

import imageio_ffmpeg
import numpy as np

from ..config import LTX_MODEL
from ..jobs import JobCancelled
from ..model_cache import model_dir
from .base import GenerationRequest, VideoBackend


# Errors that mean the weights on disk are truncated rather than missing.
_DAMAGED_HINTS = (
    "invalid header",
    "header too large",
    "unexpected end of file",
    "unexpected eof",
    "truncated",
    "could not parse modelproto",
    "error while deserializing",
)

# transformers >= 5 reads a binary .model file with a text BPE reader when the
# sentencepiece extraction fails for any reason (missing backend, or a
# protobuf runtime that rejects sentencepiece's generated code), which fails
# on the very first byte.
_TOKENIZER_HINTS = (
    "error parsing line",
    "tiktoken",
    "spiece.model",
    "sentencepiece",
)


def _cache_is_damaged(error: Exception) -> bool:
    text = str(error).lower()
    return any(hint in text for hint in _DAMAGED_HINTS)


def _tokenizer_backend_broken(error: Exception) -> bool:
    text = str(error).lower()
    return any(hint in text for hint in _TOKENIZER_HINTS)


def _tokenizer_message(error: Exception) -> str:
    return (
        "The T5 tokenizer could not be read: the sentencepiece/protobuf pair "
        f"is missing or mismatched ({error}). transformers hides the real "
        "failure and falls back to a text reader, which cannot parse the "
        "binary spiece.model. Reinstall the matched pair (a plain install "
        "will not upgrade an already-satisfied protobuf) and restart the "
        'editor: pip install -U "sentencepiece>=0.2.3" "protobuf>=7.36,<8" '
        '(or pip install -U -e ".[gpu]").'
    )


def _damaged_message(error: Exception) -> str:
    return (
        f"The downloaded {LTX_MODEL} weights are damaged ({error}). "
        "An interrupted download or a full disk leaves half-written files in "
        f"{model_dir()}. Run `sceneditor --reset-models`, start the editor again "
        "and render: the weights are fetched fresh (about 14 GB)."
    )


def _nearest_frame_count(seconds: float, fps: int, minimum: int = 9, maximum: int = 257) -> int:
    """LTX-Video needs a frame count of the form 8n+1."""
    target = max(minimum, int(round(seconds * fps)))
    frames = max(1, round((target - 1) / 8)) * 8 + 1
    return max(minimum, min(maximum, frames))


class LTXBackend(VideoBackend):
    """Lightricks LTX-Video running in-process through diffusers.

    Text-to-video is used for the first scene; every later scene is generated
    with image-to-video from the previous scene's last frame.
    """

    name = "ltx"
    label = "LTX-Video (local GPU)"
    description = (
        "Runs LTX-Video in-process with diffusers. Needs a CUDA or Apple "
        "Silicon GPU plus the [gpu] extras (pip install -e '.[gpu]')."
    )

    _pipes: dict[bool, Any] = {}
    _gpu: bool | None = None

    @property
    def available(self) -> bool:
        if (
            importlib.util.find_spec("diffusers") is None
            or importlib.util.find_spec("torch") is None
        ):
            return False
        if LTXBackend._gpu is None:
            import torch

            mps = getattr(torch.backends, "mps", None)
            LTXBackend._gpu = bool(
                torch.cuda.is_available() or (mps is not None and mps.is_available())
            )
        return LTXBackend._gpu

    def _load(self, needs_image: bool, cpu_offload: bool):
        import gc

        import torch
        from diffusers import LTXImageToVideoPipeline, LTXPipeline

        if needs_image in self._pipes:
            return self._pipes[needs_image]

        # Only one pipeline at a time: each one carries a 2B transformer and a
        # T5-XXL text encoder.
        if self._pipes:
            self._pipes.clear()
            gc.collect()
            if torch.cuda.is_available():
                torch.cuda.empty_cache()

        pipeline_cls = LTXImageToVideoPipeline if needs_image else LTXPipeline
        if torch.cuda.is_available():
            # T4 / older cards do not do bfloat16 natively; fp16 is much faster.
            major = torch.cuda.get_device_capability(0)[0]
            dtype = torch.bfloat16 if major >= 8 else torch.float16
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            # float32 would need ~27 GB of unified memory for both models.
            dtype = torch.float16
        else:
            dtype = torch.float32
        try:
            pipe = pipeline_cls.from_pretrained(LTX_MODEL, torch_dtype=dtype)
        except (ValueError, OSError, ImportError) as error:
            # A broken/missing sentencepiece backend and a half-written cache
            # file both surface as parse errors; say which one it is.
            if _tokenizer_backend_broken(error):
                raise RuntimeError(_tokenizer_message(error)) from error
            if not _cache_is_damaged(error):
                raise
            raise RuntimeError(_damaged_message(error)) from error
        pipe.set_progress_bar_config(disable=True)
        if torch.cuda.is_available():
            if cpu_offload:
                vram = torch.cuda.get_device_properties(0).total_memory / 1024**3
                if vram < 12:
                    # The T5-XXL encoder alone is ~9 GB in bf16, so on small
                    # cards only one block can live on the GPU at a time.
                    pipe.enable_sequential_cpu_offload()
                else:
                    pipe.enable_model_cpu_offload()
            else:
                pipe.to("cuda")
        elif getattr(torch.backends, "mps", None) and torch.backends.mps.is_available():
            pipe.to("mps")
        else:
            pipe.to("cpu")

        if hasattr(pipe, "vae") and hasattr(pipe.vae, "enable_tiling"):
            pipe.vae.enable_tiling()
        self._pipes[needs_image] = pipe
        return pipe

    def generate(self, req: GenerationRequest) -> Path:
        import torch
        from diffusers.utils import load_image

        width = max(128, (req.width // 32) * 32)
        height = max(128, (req.height // 32) * 32)
        frame_count = _nearest_frame_count(req.duration, req.fps)
        needs_image = bool(req.conditioning_image and req.conditioning_image.exists())

        pipe = self._load(needs_image, req.cpu_offload)
        generator = torch.Generator(device="cpu").manual_seed(req.seed)

        def on_step(pipeline, step, timestep, kwargs):
            if req.cancelled and req.cancelled():
                raise JobCancelled()
            if req.progress_cb:
                req.progress_cb(step / max(1, req.steps))
            return kwargs

        call_kwargs: dict[str, Any] = {
            "prompt": req.prompt,
            "negative_prompt": req.negative_prompt or None,
            "width": width,
            "height": height,
            "num_frames": frame_count,
            "num_inference_steps": max(1, req.steps),
            "guidance_scale": req.guidance,
            "generator": generator,
            "callback_on_step_end": on_step,
        }
        if needs_image:
            call_kwargs["image"] = load_image(str(req.conditioning_image))

        result = pipe(**call_kwargs)
        self._write_video(result.frames[0], req.out_path, req.fps)
        return req.out_path

    @staticmethod
    def _write_video(frames: Any, out_path: Path, fps: int) -> None:
        array = frames[0] if isinstance(frames[0], np.ndarray) else np.asarray(frames[0])
        height, width = array.shape[:2]
        out_path.parent.mkdir(parents=True, exist_ok=True)
        writer = imageio_ffmpeg.write_frames(
            str(out_path),
            (width, height),
            fps=fps,
            codec="libx264",
            pix_fmt_in="rgb24",
            pix_fmt_out="yuv420p",
            macro_block_size=1,
            quality=8,
        )
        writer.send(None)
        try:
            for frame in frames:
                data = frame if isinstance(frame, np.ndarray) else np.asarray(frame)
                writer.send(data.astype(np.uint8).tobytes())
        finally:
            writer.close()
