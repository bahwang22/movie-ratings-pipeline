"""
acquire.py — get movie data from TMDB and OMDb, caching every response on disk.

Evolved from experiments/01_explore_apis.py and experiments/02_loop_and_cache.py.
What changed from the experiments, and why:

1. Errors are NOT cached. Experiment 2 saved every response, so an OMDb
   "Request limit reached!" would have been reused forever. Now each API says
   which responses are safe to keep (`is_cacheable`).
2. Retries. A timeout, a 429 (too many requests) or a 5xx (server error) is
   often temporary, so we wait and try again (2s, then 4s) before giving up.
   Other 4xx errors (bad key, bad request) won't fix themselves, so we stop at once.
3. Error messages never contain the request URL — the URL includes the API key,
   and error messages end up on screen (and in demo videos).
4. Hitting OMDb's daily limit doesn't crash the run: we keep going using only
   what's already cached, and the next run picks up the rest.
"""

import json
import os
import time

import requests

from pipeline.settings import CACHE_DIR, OMDB_BASE_URL, TMDB_BASE_URL, get_api_key

# Counters, so a run can report how much the cache saved
stats = {"api_calls": 0, "cache_hits": 0}

# OMDb answers that are permanent facts about a movie (safe to cache),
# as opposed to temporary problems like "Request limit reached!"
OMDB_PERMANENT_ERRORS = {"Movie not found!", "Incorrect IMDb ID."}


class ApiError(Exception):
    """An API call failed. The message never includes the URL (it contains the key)."""


class OmdbLimitReached(ApiError):
    """OMDb's daily request limit is used up. Cached data is still usable."""


# ---------------------------------------------------------------------------
# Generic: one cached GET request
# ---------------------------------------------------------------------------
def get_json_cached(url, params, cache_name, is_cacheable=lambda data: True,
                    cache_only=False, retries=3):
    """Return the JSON for url+params, from cache/<cache_name>.json if we have it.

    is_cacheable: function(data) -> bool. Only responses it approves are saved.
    cache_only:   if True, never call the API — return None when not cached.
    """
    cache_file = os.path.join(CACHE_DIR, f"{cache_name}.json")

    # Cache hit: no API call
    if os.path.exists(cache_file):
        with open(cache_file) as f:
            data = json.load(f)
        stats["cache_hits"] += 1
        return data

    if cache_only:
        return None

    # Cache miss: call the API, then save the result if it's a keeper
    data = _request_json(url, params, cache_name, retries)
    stats["api_calls"] += 1
    if is_cacheable(data):
        os.makedirs(CACHE_DIR, exist_ok=True)
        with open(cache_file, "w") as f:
            json.dump(data, f, indent=2)
    return data


def _request_json(url, params, label, retries):
    """GET url with retries for temporary failures. `label` names the request in errors."""
    problem = "unknown error"
    for attempt in range(1, retries + 1):
        try:
            response = requests.get(url, params=params, timeout=10)
        except requests.RequestException as e:
            # Network trouble (timeout, no connection). Report only the exception
            # TYPE: str(e) can contain the full URL, including the API key.
            problem = type(e).__name__
        else:
            if response.status_code == 429 or response.status_code >= 500:
                problem = f"HTTP {response.status_code}"          # temporary: retry
            elif response.status_code >= 400:
                # Permanent (bad key, bad request): retrying won't help
                raise ApiError(f"{label}: HTTP {response.status_code} {_error_detail(response)}")
            else:
                time.sleep(0.1)   # be polite between real calls
                return response.json()

        if attempt < retries:
            time.sleep(2 ** attempt)   # back off: 2s, then 4s

    raise ApiError(f"{label}: failed after {retries} attempts ({problem})")


def _error_detail(response):
    """The API's own error text, if the body is JSON (OMDb: "Error", TMDB: "status_message")."""
    try:
        body = response.json()
    except ValueError:
        return ""
    return body.get("Error") or body.get("status_message") or ""


# ---------------------------------------------------------------------------
# TMDB
# ---------------------------------------------------------------------------
def discover_page(year, page):
    """One page (20 movies) of a year's most-voted movies."""
    return get_json_cached(
        f"{TMDB_BASE_URL}/discover/movie",
        {"api_key": get_api_key("TMDB_API_KEY"), "primary_release_year": year,
         "sort_by": "vote_count.desc", "page": page},
        cache_name=f"tmdb_discover_{year}_p{page}",
    )


def get_tmdb_details(tmdb_id):
    """Full details for one movie — the only TMDB call that includes imdb_id."""
    return get_json_cached(
        f"{TMDB_BASE_URL}/movie/{tmdb_id}",   # the ID goes in the URL path
        {"api_key": get_api_key("TMDB_API_KEY")},
        cache_name=f"tmdb_movie_{tmdb_id}",
    )


# ---------------------------------------------------------------------------
# OMDb
# ---------------------------------------------------------------------------
def _omdb_is_cacheable(data):
    """Cache real results and permanent 'not found' answers — never temporary errors."""
    return data.get("Response") == "True" or data.get("Error") in OMDB_PERMANENT_ERRORS


def get_omdb(imdb_id, cache_only=False):
    """OMDb record for one IMDb ID, or None if OMDb doesn't have the movie.

    Raises OmdbLimitReached when the daily limit is used up.
    """
    try:
        data = get_json_cached(
            OMDB_BASE_URL,
            {"i": imdb_id, "apikey": get_api_key("OMDB_API_KEY")},
            cache_name=f"omdb_{imdb_id}",
            is_cacheable=_omdb_is_cacheable,
            cache_only=cache_only,
        )
    except ApiError as e:
        # OMDb reports the daily limit as HTTP 401 + "Request limit reached!"
        if "limit" in str(e).lower():
            raise OmdbLimitReached(str(e)) from None
        raise

    if data is None:   # cache_only and not cached
        return None
    # ...or sometimes as HTTP 200 + "Response": "False"
    if data.get("Response") != "True" and "limit" in data.get("Error", "").lower():
        raise OmdbLimitReached(data["Error"])
    if data.get("Response") != "True":   # e.g. "Movie not found!"
        return None
    return data


# ---------------------------------------------------------------------------
# The acquire stage
# ---------------------------------------------------------------------------
def acquire(years, pages_per_year):
    """Collect TMDB details + OMDb records for the most-voted movies of each year.

    Returns a dict:
        tmdb:    list of TMDB detail dicts (movies that have an imdb_id)
        omdb:    list of OMDb dicts (movies OMDb has)
        skipped: counts of movies dropped, and why
    """
    tmdb_records, omdb_records = [], []
    skipped = {"no_imdb_id": 0, "not_in_omdb": 0, "omdb_limit": 0}
    omdb_available = True

    for year in years:
        # 1. Which movies? (TMDB discover, page by page)
        tmdb_ids = []
        for page in range(1, pages_per_year + 1):
            tmdb_ids += [movie["id"] for movie in discover_page(year, page)["results"]]

        # 2. For each movie: TMDB details (for imdb_id), then OMDb (for ratings)
        for tmdb_id in tmdb_ids:
            details = get_tmdb_details(tmdb_id)
            imdb_id = details.get("imdb_id")
            if not imdb_id:   # None or "": no way to look it up in OMDb
                skipped["no_imdb_id"] += 1
                continue
            tmdb_records.append(details)

            try:
                omdb = get_omdb(imdb_id, cache_only=not omdb_available)
            except OmdbLimitReached:
                print("  ! OMDb daily limit reached — continuing with cached data only. "
                      "Run again tomorrow to fetch the rest.")
                omdb_available = False
                omdb = None

            if omdb is not None:
                omdb_records.append(omdb)
            elif omdb_available:
                skipped["not_in_omdb"] += 1
            else:
                skipped["omdb_limit"] += 1

        print(f"  {year}: {len(tmdb_ids)} movies | running totals: "
              f"{stats['api_calls']} API calls, {stats['cache_hits']} cache hits")

    return {"tmdb": tmdb_records, "omdb": omdb_records, "skipped": skipped}


# ---------------------------------------------------------------------------
# Tests — no real API calls: requests.get and the API keys are replaced with fakes
# ---------------------------------------------------------------------------
class _FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body

    def json(self):
        return self._body


def _use_fakes(monkeypatch, tmp_path, response):
    """Point the cache at a temp folder and make every request return `response`."""
    calls = []
    monkeypatch.setattr("pipeline.acquire.CACHE_DIR", str(tmp_path))
    monkeypatch.setattr("pipeline.acquire.get_api_key", lambda name: "fake-key")
    monkeypatch.setattr("pipeline.acquire.time.sleep", lambda seconds: None)
    monkeypatch.setattr(requests, "get", lambda *a, **k: calls.append(1) or response)
    return calls


def test_good_response_is_cached(monkeypatch, tmp_path):
    calls = _use_fakes(monkeypatch, tmp_path, _FakeResponse(200, {"Response": "True", "Title": "X"}))
    assert get_omdb("tt0000001")["Title"] == "X"
    assert get_omdb("tt0000001")["Title"] == "X"   # second time: from the cache
    assert len(calls) == 1


def test_limit_error_is_not_cached(monkeypatch, tmp_path):
    import pytest
    _use_fakes(monkeypatch, tmp_path,
               _FakeResponse(401, {"Response": "False", "Error": "Request limit reached!"}))
    with pytest.raises(OmdbLimitReached):
        get_omdb("tt0000001")
    assert list(tmp_path.iterdir()) == []   # nothing saved


def test_not_found_is_cached_as_none(monkeypatch, tmp_path):
    calls = _use_fakes(monkeypatch, tmp_path,
                       _FakeResponse(200, {"Response": "False", "Error": "Incorrect IMDb ID."}))
    assert get_omdb("tt0000001") is None
    assert get_omdb("tt0000001") is None
    assert len(calls) == 1   # a permanent answer: no need to ask again
