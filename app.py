"""Root Streamlit entrypoint delegating to mini_project/app.py."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

MINI_APP_PATH = Path(__file__).resolve().parent / "mini_project" / "app.py"
spec = importlib.util.spec_from_file_location("mini_project_app", MINI_APP_PATH)
if spec is None or spec.loader is None:
    raise RuntimeError(f"Unable to load {MINI_APP_PATH}")
mini_app = importlib.util.module_from_spec(spec)
sys.modules["mini_project_app"] = mini_app
spec.loader.exec_module(mini_app)

if __name__ == "__main__":
    mini_app.main()
