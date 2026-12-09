"""
settings.py — where things live and how to find the API keys.

Every other module imports paths and keys from here, so nothing else in the
project hard-codes a folder name or touches the .env file directly.

API keys
--------
Keys live in a file named `.env` at the project root (see `.env.example`):

    TMDB_API_KEY=...
    OMDB_API_KEY=...

`.env` is in `.gitignore`, so the keys never end up in a commit.
`load_dotenv()` (from python-dotenv) reads that file into the environment
variables, where `os.environ` can see them.
"""

import os

from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Paths — all relative to the project root, so the code runs from any folder
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
RAW_DIR = os.path.join(DATA_DIR, "raw")              # data as acquired, untouched
PROCESSED_DIR = os.path.join(DATA_DIR, "processed")  # cleaned output the dashboard reads
CACHE_DIR = os.path.join(PROJECT_ROOT, "cache")      # saved API responses (not committed)

MOVIES_CSV = os.path.join(PROCESSED_DIR, "movies.csv")  # the pipeline's final output

# ---------------------------------------------------------------------------
# What to collect
# ---------------------------------------------------------------------------
# 10 years x 5 pages x 20 movies/page = up to 1,000 movies.
# OMDb's free tier is 1,000 requests/day, so a full first run may need two days —
# the cache means the second day only fetches what's missing.
FIRST_YEAR = 2015
LAST_YEAR = 2024
PAGES_PER_YEAR = 5

# ---------------------------------------------------------------------------
# API base URLs
# ---------------------------------------------------------------------------
TMDB_BASE_URL = "https://api.themoviedb.org/3"
OMDB_BASE_URL = "https://www.omdbapi.com/"


def get_api_key(name: str) -> str:
    """Return the API key stored in the environment variable `name`.

    Raises a RuntimeError with a helpful message if the key is missing, so the
    pipeline fails immediately and clearly instead of halfway through a run.
    """
    load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
    key = os.environ.get(name, "").strip()
    if not key:
        raise RuntimeError(
            f"No {name} found. Copy .env.example to .env in the project root "
            f"and add your key on a line like {name}=your-key-here"
        )
    return key
