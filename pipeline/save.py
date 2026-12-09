"""
save.py — write the pipeline's output to CSV, and read it back (for the dashboard).

CSV can't hold a Python list, so the genres list is stored as one string joined
with "|" (e.g. "Action|Adventure") and split back into a list when loading.
Without this, pandas would write the list as the text "['Action', 'Adventure']",
which reads back as a plain string, not a list.
"""

import os

import pandas as pd

from pipeline.settings import MOVIES_CSV

GENRE_SEPARATOR = "|"


def save_movies(movies, path=MOVIES_CSV):
    """Write the movies table to CSV (genres list -> "A|B" string)."""
    out = movies.copy()
    out["genres"] = out["genres"].apply(GENRE_SEPARATOR.join)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    out.to_csv(path, index=False)
    return path


def load_movies(path=MOVIES_CSV):
    """Read the movies CSV written by save_movies (genres "A|B" string -> list)."""
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} not found. Run the pipeline first: python3 run_pipeline.py")
    movies = pd.read_csv(path, parse_dates=["release_date"])
    movies["genres"] = (movies["genres"].fillna("")
                        .apply(lambda s: s.split(GENRE_SEPARATOR) if s else []))
    return movies


def test_save_and_load_round_trip(tmp_path):
    movies = pd.DataFrame({
        "imdb_id": ["tt1", "tt2"],
        "release_date": pd.to_datetime(["2019-01-01", "2020-06-15"]),
        "genres": [["Action", "Science Fiction"], []],
        "gap": [5.0, -10.0],
    })
    path = save_movies(movies, os.path.join(tmp_path, "movies.csv"))
    loaded = load_movies(path)
    assert loaded.loc[0, "genres"] == ["Action", "Science Fiction"]
    assert loaded.loc[1, "genres"] == []
    assert loaded.loc[1, "release_date"] == pd.Timestamp("2020-06-15")
