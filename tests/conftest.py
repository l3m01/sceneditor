import os
import tempfile

# Point every test run at a throwaway data directory before the app is imported.
os.environ["SCENEDITOR_DATA_DIR"] = tempfile.mkdtemp(prefix="sceneditor-tests-")
