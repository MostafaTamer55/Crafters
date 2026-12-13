"""Vercel entry point: exposes the FastAPI app (all /api, /health and /webhook routes)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.api.main import app  # noqa: E402,F401
