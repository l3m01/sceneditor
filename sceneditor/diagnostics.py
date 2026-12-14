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


def _sentencepiece_pb2_ok() -> bool:
    # sentencepiece ships protobuf generated code that rejects import when
    # the protobuf runtime major does not match. transformers hides that
    # failure and falls back to a text reader, so probe the real import.
    try:
        import sentencepiece.sentencepiece_model_pb2  # noqa: F401
    except Exception:  # noqa: BLE001 - import/version errors are the point
        return False
    return True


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
    info["spm_pb2_ok"] = bool(
        info["packages"].get("sentencepiece")
        and info["packages"].get("protobuf")
        and _sentencepiece_pb2_ok()
    )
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
    tokenizer_mismatched = bool(
        packages.get("sentencepiece") and packages.get("protobuf") and not info["spm_pb2_ok"]
    )
    if tokenizer_mismatched:
        print("  -> sentencepiece and protobuf are installed but mismatched:")
        print("     sentencepiece's generated code rejects this protobuf at")
        print("     import, so the T5 tokenizer cannot be read and renders")
        print("     fail on spiece.model. Reinstall the matched pair with:")
        print('     pip install -U "sentencepiece>=0.2.3" "protobuf>=7.36,<8"')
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

    ok = bool(info.get("cuda") or info.get("mps")) and not missing and not tokenizer_mismatched
    print()
    if ok:
        print("Ready. Start the editor with:  sceneditor")
        return 0

    print("Not ready for generation.")
    if missing:
        print('  -> install the GPU extras: pip install -e ".[gpu]"')
    if tokenizer_mismatched:
        print("  -> fix the sentencepiece/protobuf mismatch above, then restart.")
    if not (info.get("cuda") or info.get("mps")):
        print("  -> this machine has no CUDA or Apple Silicon GPU.")
        print("     LTX-Video needs an NVIDIA GPU (or an Apple Silicon Mac).")
        print("     Use a GPU cloud pod and run `sceneditor --check` there.")
    return 1
