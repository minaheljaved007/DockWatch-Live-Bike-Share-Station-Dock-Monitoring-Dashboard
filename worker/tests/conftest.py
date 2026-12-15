"""Pytest path setup so worker tests run from either repo root or worker/."""

from __future__ import annotations

import sys
from pathlib import Path

WORKER_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = WORKER_DIR.parent
SCRIPTS_DIR = REPO_ROOT / "ingestor" / "scripts"

for path in (str(WORKER_DIR), str(SCRIPTS_DIR)):
    if path not in sys.path:
        sys.path.insert(0, path)
