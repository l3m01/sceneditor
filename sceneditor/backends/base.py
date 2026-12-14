from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass
class GenerationRequest:
    prompt: str
    negative_prompt: str
    duration: float
    fps: int
    width: int
    height: int
    conditioning_image: Path | None
    seed: int
    steps: int
    guidance: float
    cpu_offload: bool
    out_path: Path
    progress_cb: Callable[[float], None] | None = None
    cancelled: Callable[[], bool] | None = None


class VideoBackend(ABC):
    """A local video generator. Add new engines by subclassing this."""

    name: str = "base"
    label: str = "Base"
    description: str = ""

    @property
    @abstractmethod
    def available(self) -> bool:
        """True when the backend's dependencies and hardware are usable."""

    @abstractmethod
    def generate(self, req: GenerationRequest) -> Path:
        """Render a single scene clip to ``req.out_path`` and return it."""
