from __future__ import annotations

import os
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
ROOT = PACKAGE_DIR.parent

# Works both from a git checkout (repo/web) and from an installed wheel (sceneditor/web).
_installed_web = PACKAGE_DIR / "web"
WEB_DIR = _installed_web if _installed_web.is_dir() else ROOT / "web"

DATA_DIR = Path(os.environ.get("SCENEDITOR_DATA_DIR", Path.cwd() / "data")).resolve()
OUTPUT_DIR = DATA_DIR / "outputs"
PROJECT_FILE = DATA_DIR / "project.json"

OLLAMA_URL = os.environ.get("SCENEDITOR_OLLAMA_URL", "http://localhost:11434").rstrip("/")
OLLAMA_MODEL = os.environ.get("SCENEDITOR_OLLAMA_MODEL", "llama3.2")
LTX_MODEL = os.environ.get("SCENEDITOR_LTX_MODEL", "Lightricks/LTX-Video")


def ensure_dirs() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
