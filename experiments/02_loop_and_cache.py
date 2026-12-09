"""
Experiment 2: loop over pages, and cache every API response to disk.

Why cache? OMDb's free tier allows 1,000 requests a day. Without a cache, every
re-run of the script spends calls again on movies we already have. With a cache,
the first run fetches and saves each response as a JSON file in cache/, and every
later run reads the file instead of calling the API.

Test: run this script TWICE. The first run should make ~82 API calls.
The second run should make 0 (all cache hits).

Run from the project root:
    python3 experiments/02_loop_and_cache.py
"""
import json
import os
import sys
import time

import requests

sys.path.append(os.path.join(os.path.dirname(__file__), ".."))
from pipeline.settings import CACHE_DIR, OMDB_BASE_URL, TMDB_BASE_URL, get_api_key  # noqa: E402

tmdb_key = get_api_key("TMDB_API_KEY")
omdb_key = get_api_key("OMDB_API_KEY")

YEAR = 2019
PAGES = 2   # 20 movies per page -> 40 movies. Keep it small while experimenting!

# Counters so we can SEE whether the cache is working
api_calls = 0
cache_hits = 0


def get_json_cached(url: str, params: dict, cache_name: str) -> dict:
    """Return the JSON for url+params, using cache/<cache_name>.json if it exists.

    cache_name is a readable file name we choose, e.g. "tmdb_discover_2019_p1"
    or "omdb_tt4154796". (We do NOT use the params in the file name, because
    they contain the API key.)
    """
    global api_calls, cache_hits
    os.makedirs(CACHE_DIR, exist_ok=True)
    cache_file = os.path.join(CACHE_DIR, f"{cache_name}.json")

    # Cache hit: we already saved this response on an earlier run -> no API call
    if os.path.exists(cache_file):
        with open(cache_file) as f:
            data = json.load(f)
        cache_hits += 1
        return data

    # Cache miss: call the API for real
    response = requests.get(url, params=params, timeout=10)  # timeout: don't hang forever
    response.raise_for_status()
    data = response.json()
    api_calls += 1
    time.sleep(0.1)   # small pause between real calls, to be polite to the server

    # Save it so the next run is a cache hit
    with open(cache_file, "w") as f:
        json.dump(data, f, indent=2)
    return data


# ---------------------------------------------------------------
# Step 1: discover — collect movies from PAGES pages of one year
# ---------------------------------------------------------------
movies = []
for page in range(1, PAGES + 1):
    discover = get_json_cached(
        f"{TMDB_BASE_URL}/discover/movie",
        {"api_key": tmdb_key, "primary_release_year": YEAR,
         "sort_by": "vote_count.desc", "page": page},
        cache_name=f"tmdb_discover_{YEAR}_p{page}",
    )
    movies.extend(discover["results"])   # extend = add all 20 items, not the list itself

print(f"Discovered {len(movies)} movies")

# ---------------------------------------------------------------
# Step 2: details + OMDb for each movie
# ---------------------------------------------------------------
rows = []
for movie in movies:
    # TMDB details -> imdb_id (the ID goes in the URL path)
    details = get_json_cached(
        f"{TMDB_BASE_URL}/movie/{movie['id']}",
        {"api_key": tmdb_key},
        cache_name=f"tmdb_movie_{movie['id']}",
    )
    imdb_id = details.get("imdb_id")   # .get() returns None instead of crashing if missing

    # No IMDb ID = no way to look the movie up in OMDb, so skip it
    if not imdb_id:   # catches both None and ""
        print(f"  Skipping {movie['title']}: no imdb_id")
        continue

    # OMDb ratings for that IMDb ID
    omdb = get_json_cached(
        OMDB_BASE_URL,
        {"i": imdb_id, "apikey": omdb_key},
        cache_name=f"omdb_{imdb_id}",
    )
    # OMDb signals "not found" with status 200 + "Response": "False", so check it
    if omdb.get("Response") != "True":
        print(f"  Skipping {movie['title']}: OMDb error: {omdb.get('Error')}")
        continue

    rows.append({
        "title": movie["title"],
        "imdb_id": imdb_id,
        "ratings": omdb.get("Ratings", []),
    })

# ---------------------------------------------------------------
# Results
# ---------------------------------------------------------------
print(f"\nAPI calls: {api_calls} | cache hits: {cache_hits}")
for row in rows[:5]:
    print(row)


# ---------------------------------------------------------------
# Notes — answer after running it twice
# ---------------------------------------------------------------
# 1. Calls on run 1 vs. run 2? Was the cache doing its job?
#
# 2. How many of the 40 movies had all three ratings (IMDb, RT, Metacritic)?
#
# 3. Did any movie fail (no imdb_id, or OMDb "Response": "False")? What should the pipeline do with them?
#
# 4. Problem: if OMDb returns an error (e.g. "Request limit reached!"), my cache would save that
#    error and reuse it forever. How should I fix that?
#
