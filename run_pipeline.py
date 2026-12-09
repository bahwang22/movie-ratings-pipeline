"""
run_pipeline.py — run the whole pipeline: acquire -> transform -> save.

    python3 run_pipeline.py                                  # all years in settings.py
    python3 run_pipeline.py --first-year 2019 --last-year 2019 --pages 2   # small test run

Every API response is cached in cache/, so re-running is fast and free. If OMDb's
daily limit runs out, the run still finishes with what it has; run it again
tomorrow and it fetches only what's missing.
"""

import argparse
import sys

from pipeline import acquire, save, transform
from pipeline.settings import FIRST_YEAR, LAST_YEAR, PAGES_PER_YEAR


def main():
    parser = argparse.ArgumentParser(description="Critics vs. audiences movie ratings pipeline")
    parser.add_argument("--first-year", type=int, default=FIRST_YEAR)
    parser.add_argument("--last-year", type=int, default=LAST_YEAR)
    parser.add_argument("--pages", type=int, default=PAGES_PER_YEAR,
                        help="TMDB pages per year (20 movies each)")
    args = parser.parse_args()
    years = range(args.first_year, args.last_year + 1)

    # 1. Acquire
    print(f"[1/3] Acquire: {args.first_year}-{args.last_year}, "
          f"up to {args.pages * 20} movies per year")
    try:
        raw = acquire.acquire(years, args.pages)
    except (acquire.ApiError, RuntimeError) as e:   # RuntimeError = missing API key
        print(f"ERROR: {e}")
        return 1
    print(f"  {len(raw['tmdb'])} TMDB movies, {len(raw['omdb'])} OMDb records | "
          f"skipped: {raw['skipped']}")
    print(f"  {acquire.stats['api_calls']} API calls, {acquire.stats['cache_hits']} cache hits")

    # 2. Transform
    print("[2/3] Transform")
    movies = transform.build_movies(raw["tmdb"], raw["omdb"])
    if movies.empty:
        print("ERROR: no movies with ratings — nothing to save.")
        return 1
    with_gap = movies["gap"].notna().sum()
    print(f"  {len(movies)} movies, {with_gap} with both IMDb and Rotten Tomatoes scores")

    # 3. Save
    path = save.save_movies(movies)
    print(f"[3/3] Saved {path}")

    # Quick look at the answer
    summary = transform.genre_summary(movies, min_movies=5)
    print("\nGenres where critics and audiences disagree most (at least 5 movies):")
    print(summary.to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
