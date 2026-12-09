"""
Experiment 1: what do TMDB and OMDb actually return?
Goal: make one call to each API and look at the raw JSON before designing anything.

Run from the project root:
    python3 experiments/01_explore_apis.py
"""
import json
import os
import sys

import requests

# Lets this script import from pipeline/ even though it lives in experiments/
sys.path.append(os.path.join(os.path.dirname(__file__), ".."))
from pipeline.settings import OMDB_BASE_URL, TMDB_BASE_URL, get_api_key  # noqa: E402

tmdb_key = get_api_key("TMDB_API_KEY")
omdb_key = get_api_key("OMDB_API_KEY")

# ---------------------------------------------------------------
# Call 1: TMDB discover — most-voted movies released in 2019
# ---------------------------------------------------------------
url = f"{TMDB_BASE_URL}/discover/movie"
params = {
    "api_key": tmdb_key,
    "primary_release_year": 2019,   # first theatrical release in 2019 (excludes re-releases)
    "sort_by": "vote_count.desc",   # most-voted first = well-known movies, stable over time
    "page": 1,                      # 20 movies per page
}
# requests builds the query string from the params dict for us
response = requests.get(url, params=params)
response.raise_for_status()   # stop with an error on 401/404/500 instead of continuing
discover = response.json()    # JSON text -> Python dict

print("=== CALL 1: TMDB discover ===")
print("Top-level keys:", list(discover.keys()))
print("Page:", discover["page"], "| total_pages:", discover["total_pages"],
      "| total_results:", discover["total_results"])
print("Movies on this page:", len(discover["results"]))
print(json.dumps(discover["results"][0], indent=2))

# ---------------------------------------------------------------
# Call 2: TMDB movie details — get the imdb_id for that first movie
# ---------------------------------------------------------------
first_movie = discover["results"][0]   # list of movies is under "results"; [0] = first one
movie_id = first_movie["id"]           # TMDB's own numeric ID

details_url = f"{TMDB_BASE_URL}/movie/{movie_id}"   # ID goes IN the URL path, not in params
details_response = requests.get(details_url, params={"api_key": tmdb_key})
details_response.raise_for_status()
details = details_response.json()

print("\n=== CALL 2: TMDB movie details ===")
print(json.dumps(details, indent=2))

imdb_id = details["imdb_id"]   # e.g. "tt6751668" — the link between TMDB and OMDb
print("IMDb ID:", imdb_id)

# ---------------------------------------------------------------
# Call 3: OMDb — ratings for that imdb_id
# ---------------------------------------------------------------
# "i" = look up by IMDb ID (more reliable than "t" = title, which is ambiguous)
omdb_response = requests.get(OMDB_BASE_URL, params={"i": imdb_id, "apikey": omdb_key})
omdb_response.raise_for_status()
omdb = omdb_response.json()

print("\n=== CALL 3: OMDb ===")
print(json.dumps(omdb, indent=2))


# ---------------------------------------------------------------
# Notes — answer these after it runs (your design notes + Video 2 material)
# ---------------------------------------------------------------
# 1. How many movies per page in discover? What does total_pages say?
#
# 2. genre_ids (numbers) in discover vs. genre names in details — which will I use, and why?
#
# 3. What does OMDb's Ratings list look like? Which sources are in it?
#
# 4. Which fields are strings that need converting to numbers? (imdbRating, imdbVotes, Metascore...)
#
# 5. What's missing for an old/obscure movie (try tt0004972)?
#
