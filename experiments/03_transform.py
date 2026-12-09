"""
Experiment 3: turn the cached JSON into one clean DataFrame and compute the gap.

No API calls — this reads the files experiment 2 saved in cache/.

Steps:
  A. Load TMDB details and OMDb responses into two DataFrames
  B. Reshape OMDb's nested Ratings list into one column per source (explode + pivot)
  C. Convert rating strings ("94%", "8.4/10", "78/100") to numbers on a 0-100 scale
  D. Merge TMDB + OMDb on the IMDb ID
  E. Compute the gap, explode genres, and average the gap by genre

Run from the project root:
    python3 experiments/03_transform.py
Run the tests:
    pytest experiments/03_transform.py
"""
import glob
import json
import os
import sys

import pandas as pd

sys.path.append(os.path.join(os.path.dirname(__file__), ".."))
from pipeline.settings import CACHE_DIR, PROCESSED_DIR  # noqa: E402


def load_cached(pattern: str) -> list[dict]:
    """Load every cache file matching pattern (e.g. "omdb_*.json") into a list of dicts."""
    records = []
    for path in glob.glob(os.path.join(CACHE_DIR, pattern)):
        with open(path) as f:
            records.append(json.load(f))
    return records


def parse_rating(value: str) -> float | None:
    """Convert an OMDb rating string to a number on a 0-100 scale.

        "94%"    -> 94.0
        "8.4/10" -> 84.0
        "78/100" -> 78.0
        "N/A"    -> None
    """
    # Missing: OMDb's "N/A" string, or NaN/None (a source missing after the pivot).
    # pd.isna() is True for both None and NaN; NaN is a float, so value.endswith would crash on it.
    if pd.isna(value) or value == "N/A":
        return None

    value = value.strip()

    # Percent, e.g. Rotten Tomatoes "94%" -> already on a 0-100 scale
    if value.endswith("%"):
        return float(value.rstrip("%"))

    # Fraction, e.g. IMDb "8.4/10" or Metacritic "78/100".
    # score / out_of gives 0-1 for ANY denominator, so * 100 puts both on 0-100.
    # round(): floating point makes 8.4 / 10 * 100 = 84.00000000000001
    if "/" in value:
        score, out_of = value.split("/")
        return round(float(score) / float(out_of) * 100, 1)

    # Fail loudly on a format we've never seen, instead of guessing
    raise ValueError(f"Unknown rating format: {value}")


def test_parse_rating():
    """pytest runs this. Each assert is one case we expect parse_rating to handle."""
    assert parse_rating("94%") == 94.0
    assert parse_rating("8.4/10") == 84.0
    assert parse_rating("78/100") == 78.0
    assert parse_rating("N/A") is None
    assert parse_rating(float("nan")) is None   # a source missing after the pivot
    assert parse_rating(" 7.5/10 ") == 75.0       # stray whitespace


if __name__ == "__main__":
    # ---------------------------------------------------------------
    # A. Load both sources
    # ---------------------------------------------------------------
    tmdb = pd.DataFrame(load_cached("tmdb_movie_*.json"))
    omdb = pd.DataFrame(load_cached("omdb_*.json"))
    print("TMDB:", tmdb.shape, "| OMDb:", omdb.shape)

    # Keep only the columns we need (TMDB has ~25, OMDb ~25)
    tmdb = tmdb[["imdb_id", "title", "release_date", "vote_average", "vote_count", "genres"]]
    omdb = omdb[["imdbID", "Ratings"]]

    # ---------------------------------------------------------------
    # B. Reshape Ratings: one row per movie with a LIST  ->  one column per source
    #    [{"Source": "Rotten Tomatoes", "Value": "94%"}, ...]
    # ---------------------------------------------------------------
    # explode: one row per (movie, rating source); each Ratings cell is now ONE dict
    ratings = omdb.explode("Ratings")
    ratings = ratings.dropna(subset=["Ratings"])   # a movie with an empty Ratings list explodes to NaN

    # Pull the two keys out of each dict into their own columns
    ratings["Source"] = ratings["Ratings"].apply(lambda r: r["Source"])
    ratings["Value"] = ratings["Ratings"].apply(lambda r: r["Value"])

    # pivot: long -> wide. One row per movie, one column per rating source.
    wide = ratings.pivot(index="imdbID", columns="Source", values="Value").reset_index()

    # Rename with a dict: pivot sorts columns alphabetically, so a plain list could mislabel them
    wide = wide.rename(columns={
        "imdbID": "imdb_id",
        "Internet Movie Database": "imdb",
        "Rotten Tomatoes": "rotten_tomatoes",
        "Metacritic": "metacritic",
    })
    wide.columns.name = None   # drop the leftover "Source" label pivot puts on the columns

    # ---------------------------------------------------------------
    # C. Convert rating strings to numbers (0-100)
    # ---------------------------------------------------------------
    for col in ["imdb", "rotten_tomatoes", "metacritic"]:
        if col in wide.columns:   # a source might be absent from every movie in a small sample
            wide[col] = wide[col].apply(parse_rating)

    tmdb["tmdb"] = tmdb["vote_average"] * 10   # TMDB is 0-10 -> 0-100

    # ---------------------------------------------------------------
    # D. Merge on IMDb ID
    # ---------------------------------------------------------------
    # inner: keep only movies found in BOTH sources. A movie with no OMDb ratings
    # can't have a critic-vs-audience gap, so there's nothing to analyze for it.
    # (left would keep TMDB-only movies with NaN ratings; outer would also keep OMDb-only ones.)
    movies = pd.merge(tmdb, wide, on="imdb_id", how="inner")
    print("Merged:", movies.shape, f"(lost {len(tmdb) - len(movies)} TMDB movies in the merge)")

    # ---------------------------------------------------------------
    # E. Gap and genres
    # ---------------------------------------------------------------
    # positive gap = audiences (IMDb) liked it MORE than critics (Rotten Tomatoes)
    movies["gap"] = movies["imdb"] - movies["rotten_tomatoes"]

    # [{"id": 12, "name": "Adventure"}, ...] -> ["Adventure", ...]
    movies["genres"] = movies["genres"].apply(lambda genres: [g["name"] for g in genres])

    # explode: one row per (movie, genre) — a movie counts once in EACH of its genres
    by_genre = movies.explode("genres")
    genre_table = (
        by_genre.groupby("genres")
        .agg(avg_gap=("gap", "mean"), movies=("title", "count"))
        .sort_values("avg_gap")
        .round(1)
    )

    # ---------------------------------------------------------------
    # Save + show
    # ---------------------------------------------------------------
    pd.set_option("display.width", 120)
    print("\nMovies (first 10):")
    print(movies[["title", "imdb", "tmdb", "rotten_tomatoes", "metacritic", "gap"]].head(10))

    print("\nAverage gap by genre (negative = critics liked it more):")
    print(genre_table)

    os.makedirs(PROCESSED_DIR, exist_ok=True)
    out_file = os.path.join(PROCESSED_DIR, "experiment3_movies.csv")
    movies.to_csv(out_file, index=False)
    print(f"\nSaved {len(movies)} movies to {out_file}")


# ---------------------------------------------------------------
# Notes — answer after it runs
# ---------------------------------------------------------------
# 1. Which merge `how` did I pick, and why? What would the others have done?
#
# 2. Which genre do critics like more than audiences? Which is the reverse?
#    How many movies are behind each number? Is 40 movies enough to trust it?
#
# 3. One movie counts in several genres after explode. Is that a problem for the averages?
#
# 4. Audience score: IMDb only, or the average of IMDb and TMDB? Critic score: RT, Metacritic, or both?
#
