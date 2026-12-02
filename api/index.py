# Copyright (c) 2026 10001111. All rights reserved. Proprietary: see LICENSE. Do not copy.
"""Vercel's entry point. Vercel runs Python files in api/ as serverless functions and looks for a WSGI app named
"app". vercel.json sends every address here, and the same Flask app as on your own computer answers it (the
pages from frontend/ and the /api/... routes)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app import app  # noqa: E402,F401  (Vercel serves this)
