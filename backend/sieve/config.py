"""Settings, read once from environment variables (and the .env file).

Why env vars: secrets (API keys, DB passwords) must never be in code or git.
.env is git-ignored; .env.example shows which variables exist.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_DIR = BACKEND_DIR.parent

# Look for .env in the repo root first, then backend/.
load_dotenv(REPO_DIR / ".env")
load_dotenv(BACKEND_DIR / ".env")

# If DATABASE_URL is empty we run a local Postgres (pgserver) from this folder.
# Set it to your Supabase connection string to use the cloud database instead.
DATABASE_URL: str | None = os.getenv("DATABASE_URL") or None
LOCAL_PGDATA = BACKEND_DIR / ".pgdata"

USER_AGENT = "sieve-job-matcher/0.1 (student project)"
COMPANIES_FILE = BACKEND_DIR / "sieve" / "sources" / "companies.yaml"
