from __future__ import annotations

from uuid import uuid4

from pydantic import BaseModel, Field


def _new_id() -> str:
    return uuid4().hex[:8]


class Scene(BaseModel):
    id: str = Field(default_factory=_new_id)
    prompt: str = ""
    duration: float = Field(default=5.0, ge=1.0, le=20.0)
    seed: int | None = None
    # Media URLs (under /media/project/...) once this scene has been generated.
    # Kept on the scene itself so clips survive reloads and are reused instead
    # of being re-rendered when a later scene is generated.
    clip: str | None = None
    last_frame: str | None = None


class RenderSettings(BaseModel):
    backend: str = "ltx"
    width: int = Field(default=480, ge=64, le=1920)
    height: int = Field(default=320, ge=64, le=1080)
    fps: int = Field(default=24, ge=4, le=30)
    steps: int = Field(default=30, ge=1, le=100)
    guidance: float = Field(default=3.0, ge=0.0, le=20.0)
    negative_prompt: str = (
        "low quality, blurry, distorted, watermark, text, subtitles, extra fingers"
    )
    base_seed: int = 42
    enhance_prompts: bool = False
    cpu_offload: bool = True


class Project(BaseModel):
    name: str = "Untitled project"
    scenes: list[Scene] = Field(default_factory=list)
    settings: RenderSettings = Field(default_factory=RenderSettings)
    start_image: str | None = None


class EnhanceRequest(BaseModel):
    prompt: str
    style: str = "cinematic"


class GenerateSceneRequest(BaseModel):
    project: Project
    index: int
