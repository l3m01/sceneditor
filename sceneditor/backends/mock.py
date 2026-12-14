from __future__ import annotations

import colorsys
import math
from pathlib import Path

import imageio_ffmpeg
import numpy as np
from PIL import Image, ImageDraw

from ..jobs import JobCancelled
from .base import GenerationRequest, VideoBackend


class MockBackend(VideoBackend):
    """Renders colourful placeholder clips with zero ML dependencies.

    It exists so the editor, the chaining pipeline and the tests work on any
    machine. When it receives a conditioning image it tints the new scene from
    that image's dominant colour, which makes the last-frame chaining visible.
    """

    name = "mock"
    label = "Mock (offline demo)"
    description = (
        "Generates colourful test clips without a GPU. Use it to try the "
        "editor and to test the pipeline end to end."
    )

    @property
    def available(self) -> bool:
        return True

    def generate(self, req: GenerationRequest) -> Path:
        width = max(64, req.width - req.width % 2)
        height = max(64, req.height - req.height % 2)
        fps = max(4, req.fps)
        frame_count = max(2, int(round(req.duration * fps)))

        if req.conditioning_image and req.conditioning_image.exists():
            hue = self._hue_from_image(req.conditioning_image)
        else:
            hue = (req.seed * 0.137) % 1.0

        req.out_path.parent.mkdir(parents=True, exist_ok=True)
        writer = imageio_ffmpeg.write_frames(
            str(req.out_path),
            (width, height),
            fps=fps,
            codec="libx264",
            pix_fmt_in="rgb24",
            pix_fmt_out="yuv420p",
            macro_block_size=1,
            quality=7,
        )
        writer.send(None)
        try:
            for index in range(frame_count):
                if req.cancelled and req.cancelled():
                    raise JobCancelled()
                frame = self._frame(index, frame_count, width, height, hue, req.prompt)
                writer.send(np.asarray(frame, dtype=np.uint8).tobytes())
                if req.progress_cb:
                    req.progress_cb((index + 1) / frame_count)
        finally:
            writer.close()
        return req.out_path

    @staticmethod
    def _hue_from_image(path: Path) -> float:
        pixel = Image.open(path).convert("RGB").resize((1, 1)).getpixel((0, 0))
        red, green, blue = (channel / 255 for channel in pixel)
        return colorsys.rgb_to_hsv(red, green, blue)[0]

    @staticmethod
    def _frame(
        index: int,
        total: int,
        width: int,
        height: int,
        hue: float,
        prompt: str,
    ) -> Image.Image:
        progress = index / max(1, total - 1)
        ramp = np.linspace(0.0, 1.0, height, dtype=np.float32)[:, None]
        top = np.array(colorsys.hsv_to_rgb(hue, 0.62, 0.88), dtype=np.float32) * 255
        bottom = np.array(
            colorsys.hsv_to_rgb((hue + 0.22) % 1.0, 0.78, 0.32), dtype=np.float32
        ) * 255
        gradient = top[None, :] * (1.0 - ramp) + bottom[None, :] * ramp
        pixels = np.repeat(gradient[:, None, :], width, axis=1)
        pixels += 8.0 * np.sin(np.linspace(0, 2 * math.pi, width))[None, :, None]
        image = Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8), "RGB")

        draw = ImageDraw.Draw(image)
        radius = max(6, int(min(width, height) * 0.09))
        center_x = int(width * (0.16 + 0.68 * progress))
        center_y = int(height * (0.5 + 0.14 * math.sin(progress * math.pi * 3)))
        draw.ellipse(
            [
                center_x - radius,
                center_y - radius,
                center_x + radius,
                center_y + radius,
            ],
            fill=(255, 255, 255),
        )
        draw.text((8, 8), f"mock scene · {index + 1}/{total}", fill=(255, 255, 255))
        if prompt:
            draw.text((8, height - 16), prompt[:72], fill=(255, 255, 255))
        return image
