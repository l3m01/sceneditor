"""Locate and repair the Hugging Face cache that holds the video weights.

An interrupted download (Colab timing out, a pod running out of disk, a killed
container) leaves truncated files in the cache. `diffusers` then fails deep in
the tokenizer or the safetensors loader with errors like
``Error parsing line b'\\x0e' ... spiece.model``. Deleting the model directory
and fetching it again is the only reliable fix, so it gets a command of its own.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from .config import LTX_MODEL


def hub_dir() -> Path:
    """The directory huggingface_hub downloads into."""
    explicit = os.environ.get("HF_HUB_CACHE") or os.environ.get("HUGGINGFACE_HUB_CACHE")
    if explicit:
        return Path(explicit).expanduser()
    try:
        from huggingface_hub.constants import HF_HUB_CACHE
    except Exception:  # huggingface_hub is not installed
        home = os.environ.get("HF_HOME")
        base = Path(home).expanduser() if home else Path.home() / ".cache" / "huggingface"
        return base / "hub"
    return Path(HF_HUB_CACHE)


def model_dir(model: str = LTX_MODEL) -> Path:
    """Cache folder for one repo, named the way huggingface_hub names it."""
    return hub_dir() / ("models--" + model.replace("/", "--"))


def snapshot_dir(model: str = LTX_MODEL) -> Path | None:
    """The newest downloaded snapshot, or None before the first download."""
    snapshots = model_dir(model) / "snapshots"
    if not snapshots.is_dir():
        return None
    found = [path for path in snapshots.iterdir() if path.is_dir()]
    if not found:
        return None
    return max(found, key=lambda path: path.stat().st_mtime)


def cached_size_gb(model: str = LTX_MODEL) -> float:
    """Rough size on disk, in GB. Counts real files once, not symlinks."""
    root = model_dir(model)
    blobs = root / "blobs"
    base = blobs if blobs.is_dir() else root
    total = 0
    for path in base.rglob("*"):
        try:
            if path.is_file() and not path.is_symlink():
                total += path.stat().st_size
        except OSError:
            continue
    return round(total / 1024**3, 1)


def reset(model: str = LTX_MODEL) -> tuple[Path, bool]:
    """Delete every downloaded weight for the model. Returns (path, removed)."""
    root = model_dir(model)
    if not root.exists():
        return root, False
    shutil.rmtree(root)
    return root, True
