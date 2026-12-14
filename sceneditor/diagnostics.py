from __future__ import annotations

import importlib.util
import platform
import shutil
import sys
from pathlib import Path

from .config import DATA_DIR, LTX_MODEL
from .model_cache import cached_size_gb


def _has(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


_PACKAGES = {
    "torch": "torch",
    "diffusers": "diffusers",
    "transformers": "transformers",
    "accelerate": "accelerate",
    "safetensors": "safetensors",
    "sentencepiece": "sentencepiece",
    "protobuf": "google.protobuf",
}


def collect() -> dict[str, object]:
    info: dict[str, object] = {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "data_dir": str(DATA_DIR),
        "model": LTX_MODEL,
        "disk_free_gb": round(
            shutil.disk_usage(DATA_DIR if DATA_DIR.exists() else Path.cwd()).free / 1024**3,
            1,
        ),
    }
    info["packages"] = {name: _has(module) for name, module in _PACKAGES.items()}
    info["weights_gb"] = cached_size_gb()

    if _has("torch"):
        import torch

        info["torch"] = torch.__version__
        info["cuda_built"] = torch.version.cuda
        info["cuda"] = bool(torch.cuda.is_available())
        if torch.cuda.is_available():
            info["device"] = torch.cuda.get_device_name(0)
            info["vram_gb"] = round(
                torch.cuda.get_device_properties(0).total_memory / 1024**3, 1
            )
            info["compute"] = ".".join(
                str(part) for part in torch.cuda.get_device_capability(0)
            )
        mps = getattr(torch.backends, "mps", None)
        info["mps"] = bool(mps is not None and mps.is_available())

    if _has("diffusers"):
        import diffusers

        info["diffusers"] = diffusers.__version__

    return info


def report() -> int:
    info = collect()
    packages = info["packages"]
    print("Scene Editor - GPU readiness check\n")

    print(f"  python      {info['python']} ({sys.executable})")
    print(f"  platform    {info['platform']}")
    print(f"  model       {info['model']}")
    print(f"  data dir    {info['data_dir']}")
    print(f"  free disk   {info['disk_free_gb']} GB")
    weights = info["weights_gb"]
    print(
        f"  weights     {weights} GB downloaded"
        if weights
        else "  weights     none downloaded yet"
    )

    missing = [name for name, present in packages.items() if not present]
    if missing:
        print(f"\n  missing     {', '.join(missing)}")
        print('  install     pip install -e ".[gpu]"')
    tokenizer_missing = [
        name for name in ("sentencepiece", "protobuf") if not packages.get(name)
    ]
    if tokenizer_missing:
        print("  -> the T5 tokenizer needs sentencepiece and protobuf;")
        print("     without them the render fails on spiece.model.")
    if "torch" in info:
        print(f"\n  torch       {info['torch']}  (CUDA build: {info.get('cuda_built')})")
    if "diffusers" in info:
        print(f"  diffusers   {info['diffusers']}")

    if info.get("cuda"):
        print(f"  GPU         {info['device']}")
        print(f"  VRAM        {info['vram_gb']} GB  (compute {info['compute']})")
    elif info.get("mps"):
        print("  GPU         Apple Silicon (MPS)")
    else:
        print("  GPU         none detected")

    ok = bool(info.get("cuda") or info.get("mps")) and not missing
    print()
    if ok:
        print("Ready. Start the editor with:  sceneditor")
        return 0

    print("Not ready for generation.")
    if missing:
        print('  -> install the GPU extras: pip install -e ".[gpu]"')
    if not (info.get("cuda") or info.get("mps")):
        print("  -> this machine has no CUDA or Apple Silicon GPU.")
        print("     LTX-Video needs an NVIDIA GPU (or an Apple Silicon Mac).")
        print("     Use a GPU cloud pod and run `sceneditor --check` there.")
    return 1
