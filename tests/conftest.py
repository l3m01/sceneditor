import os
import sys
import tempfile
from pathlib import Path

# Point every test run at a throwaway data directory before the app is imported.
os.environ["SCENEDITOR_DATA_DIR"] = tempfile.mkdtemp(prefix="sceneditor-tests-")

# The app ships only the real LTX backend; the test suite registers its own
# synthetic backend so pipeline/API tests run on any machine, GPU or not.
sys.path.insert(0, str(Path(__file__).parent))

from fake_backend import FakeBackend  # noqa: E402
from sceneditor.backends import register_backend  # noqa: E402

register_backend(FakeBackend())
