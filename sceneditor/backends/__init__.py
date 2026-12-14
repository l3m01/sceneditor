from __future__ import annotations

from .base import GenerationRequest, VideoBackend
from .mock import MockBackend

_REGISTRY: dict[str, VideoBackend] = {}


def _register(backend: VideoBackend) -> None:
    _REGISTRY[backend.name] = backend


def _load_all() -> None:
    if _REGISTRY:
        return
    _register(MockBackend())
    from .ltx import LTXBackend

    _register(LTXBackend())


def get_backend(name: str) -> VideoBackend:
    _load_all()
    try:
        return _REGISTRY[name]
    except KeyError:
        available = ", ".join(sorted(_REGISTRY))
        raise ValueError(f"Unknown backend '{name}'. Available: {available}") from None


def list_backends() -> list[dict[str, object]]:
    _load_all()
    return [
        {
            "name": backend.name,
            "label": backend.label,
            "description": backend.description,
            "available": backend.available,
        }
        for backend in _REGISTRY.values()
    ]


__all__ = [
    "GenerationRequest",
    "VideoBackend",
    "get_backend",
    "list_backends",
]
