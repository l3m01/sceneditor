from __future__ import annotations

from .base import GenerationRequest, VideoBackend

_REGISTRY: dict[str, VideoBackend] = {}


def register_backend(backend: VideoBackend) -> None:
    """Register a backend instance.

    Public so third parties (and the test suite) can plug in their own
    implementation without editing the package.
    """
    _REGISTRY[backend.name] = backend


def _load_all() -> None:
    if "ltx" not in _REGISTRY:
        from .ltx import LTXBackend

        register_backend(LTXBackend())


def get_backend(name: str) -> VideoBackend:
    _load_all()
    try:
        return _REGISTRY[name]
    except KeyError:
        available = ", ".join(sorted(_REGISTRY)) or "none"
        raise ValueError(
            f"Unknown backend '{name}'. Available: {available}"
        ) from None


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
    "register_backend",
]
