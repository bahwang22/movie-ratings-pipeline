"""
transform.py — turn raw TMDB + OMDb records into one clean table of movies.

Evolved from experiments/03_transform.py. What changed, and why:
- Each step is its own function, so it can be tested on small fake data and
  reused by the dashboard.
- release_date becomes a real date, and we add a `year` column for filtering.
- Duplicate movies are dropped before merging, and a missing rating source
  (e.g. no Rotten Tomatoes score) becomes NaN instead of breaking the pivot.
"""

import pandas as pd

RATING_COLUMNS = ["imdb", "rotten_tomatoes", "metacritic"]

# OMDb's source names -> our column names
SOURCE_NAMES = {
    "Internet Movie Database": "imdb",
    "Rotten Tomatoes": "rotten_tomatoes",
    "Metacritic": "metacritic",
}


def parse_rating(value):
    """Convert an OMDb rating string to a number on a 0-100 scale.

        "94%" -> 94.0     "8.4/10" -> 84.0     "78/100" -> 78.0     "N/A" / NaN -> None
    """
    # pd.isna catches both None and NaN (NaN is a float: .endswith would crash on it)
    if pd.isna(value) or value == "N/A":
        return None

    value = value.strip()

    if value.endswith("%"):                 # Rotten Tomatoes: already 0-100
        return float(value.rstrip("%"))

    if "/" in value:                        # IMDb "8.4/10", Metacritic "78/100"
        score, out_of = value.split("/")
        # score / out_of is 0-1 for any denominator; round() fixes 84.00000000000001
        return round(float(score) / float(out_of) * 100, 1)

    raise ValueError(f"Unknown rating format: {value}")   # fail loudly, don't guess


def ratings_wide(omdb_records):
    """OMDb's nested Ratings lists -> one row per movie, one 0-100 column per source.

    Columns: imdb_id, imdb, rotten_tomatoes, metacritic (NaN where a source is missing)
    """
    omdb = pd.DataFrame(omdb_records, columns=["imdbID", "Ratings"])

    # explode: one row per (movie, rating source). An empty list becomes NaN -> drop it.
    ratings = omdb.explode("Ratings").dropna(subset=["Ratings"])

    # each cell is now one dict {"Source": ..., "Value": ...} -> two columns
    ratings["Source"] = ratings["Ratings"].apply(lambda r: r["Source"])
    ratings["Value"] = ratings["Ratings"].apply(lambda r: r["Value"])
    ratings = ratings[ratings["Source"].isin(SOURCE_NAMES)]                 # ignore unknown sources
    ratings = ratings.drop_duplicates(subset=["imdbID", "Source"])          # pivot needs unique pairs

    # pivot: long -> wide
    wide = ratings.pivot(index="imdbID", columns="Source", values="Value")
    # rename with a dict (pivot sorts columns alphabetically, so a list could mislabel them),
    # then reindex so all three columns exist even if a source never appeared
    wide = wide.rename(columns=SOURCE_NAMES).reindex(columns=RATING_COLUMNS)

    for col in RATING_COLUMNS:
        wide[col] = wide[col].apply(parse_rating).astype(float)

    wide = wide.reset_index().rename(columns={"imdbID": "imdb_id"})
    wide.columns.name = None
    return wide


def build_movies(tmdb_records, omdb_records):
    """Merge TMDB and OMDb into one row per movie, with scores on 0-100 and the gap.

    gap = audience (IMDb) - critics (Rotten Tomatoes). Positive = audiences liked it more.
    """
    tmdb = pd.DataFrame(tmdb_records)[
        ["imdb_id", "title", "release_date", "vote_average", "vote_count", "genres"]
    ]
    tmdb = tmdb.drop_duplicates(subset="imdb_id")

    # Dates: string -> datetime (bad/missing dates become NaT instead of crashing)
    tmdb["release_date"] = pd.to_datetime(tmdb["release_date"], errors="coerce")
    tmdb["year"] = tmdb["release_date"].dt.year.astype("Int64")

    tmdb["tmdb"] = tmdb["vote_average"] * 10   # 0-10 -> 0-100

    # [{"id": 12, "name": "Adventure"}, ...] -> ["Adventure", ...]
    tmdb["genres"] = tmdb["genres"].apply(lambda genres: [g["name"] for g in genres])

    # inner: a movie needs BOTH sources to have a critic-vs-audience gap
    movies = pd.merge(tmdb, ratings_wide(omdb_records), on="imdb_id", how="inner")
    movies["gap"] = movies["imdb"] - movies["rotten_tomatoes"]
    movies = add_percentile_scores(movies)

    return movies[["imdb_id", "title", "year", "release_date", "genres", "vote_count",
                   "imdb", "tmdb", "rotten_tomatoes", "metacritic", "gap",
                   "audience_pct", "critic_pct", "pct_gap"]]


def add_percentile_scores(movies):
    """Add percentile-rank versions of the audience and critic scores, and their gap.

    Why: the raw scores are on different scales. IMDb is an AVERAGE rating, so it
    bunches up between ~40 and ~85. The Tomatometer is the PERCENT of critics who
    liked the movie, so it spreads across the full 0-100. Subtracting them makes
    almost every critic flop look like "audiences liked it more" just because of
    the scales.

    A percentile rank asks a fairer question: compared with the other movies,
    where does this one rank with audiences, and where with critics?
        audience_pct = 90  ->  audiences rated it higher than 90% of the movies
        pct_gap = audience_pct - critic_pct   (positive = audiences ranked it higher)

    Ranks are computed only among movies with BOTH scores, so both percentiles
    compare against the same set of movies.
    """
    movies = movies.copy()
    both = movies["imdb"].notna() & movies["rotten_tomatoes"].notna()

    # rank(pct=True) gives 0-1: the share of movies at or below this score (ties share a rank)
    movies.loc[both, "audience_pct"] = movies.loc[both, "imdb"].rank(pct=True) * 100
    movies.loc[both, "critic_pct"] = movies.loc[both, "rotten_tomatoes"].rank(pct=True) * 100
    movies["pct_gap"] = movies["audience_pct"] - movies["critic_pct"]

    for col in ["audience_pct", "critic_pct", "pct_gap"]:
        movies[col] = movies[col].astype(float).round(1)
    return movies


# Which columns to compare, for each way of comparing: (audience, critics, gap)
SCALES = {
    "percentile": ("audience_pct", "critic_pct", "pct_gap"),
    "raw": ("imdb", "rotten_tomatoes", "gap"),
}


def genre_summary(movies, min_movies=1, scale="percentile"):
    """Average audience score, critic score and gap per genre.

    scale: "percentile" (default: compares ranks, fair across the two scales)
           or "raw" (compares the 0-100 scores directly).
    A movie counts once in EACH of its genres (explode). Movies without both
    scores are left out, and `movies` says how many are behind each average.
    """
    audience, critic, gap = SCALES[scale]
    rated = movies.dropna(subset=[gap]).explode("genres")
    summary = (
        rated.groupby("genres")
        .agg(avg_audience=(audience, "mean"),
             avg_critic=(critic, "mean"),
             avg_gap=(gap, "mean"),
             movies=("imdb_id", "count"))
        .reset_index()
        .rename(columns={"genres": "genre"})
    )
    summary = summary[summary["movies"] >= min_movies]
    return summary.sort_values("avg_gap").round(1).reset_index(drop=True)


# ---------------------------------------------------------------------------
# Tests — small hand-made records, so we know exactly what the answer should be
# ---------------------------------------------------------------------------
def _fake_tmdb(imdb_id, title, genres, vote_average=7.0, date="2019-05-01"):
    return {"imdb_id": imdb_id, "title": title, "release_date": date,
            "vote_average": vote_average, "vote_count": 100,
            "genres": [{"id": i, "name": g} for i, g in enumerate(genres)]}


def _fake_omdb(imdb_id, imdb=None, rt=None, mc=None):
    ratings = []
    if imdb:
        ratings.append({"Source": "Internet Movie Database", "Value": imdb})
    if rt:
        ratings.append({"Source": "Rotten Tomatoes", "Value": rt})
    if mc:
        ratings.append({"Source": "Metacritic", "Value": mc})
    return {"imdbID": imdb_id, "Ratings": ratings, "Response": "True"}


def test_parse_rating():
    assert parse_rating("94%") == 94.0
    assert parse_rating("8.4/10") == 84.0
    assert parse_rating("78/100") == 78.0
    assert parse_rating("N/A") is None
    assert parse_rating(float("nan")) is None
    assert parse_rating(" 7.5/10 ") == 75.0


def test_ratings_wide_missing_source_is_nan():
    wide = ratings_wide([_fake_omdb("tt1", imdb="8.0/10"),          # no RT, no Metacritic
                         _fake_omdb("tt2", imdb="6.0/10", rt="90%")])
    row1 = wide.set_index("imdb_id").loc["tt1"]
    assert row1["imdb"] == 80.0
    assert pd.isna(row1["rotten_tomatoes"])
    assert list(wide.columns) == ["imdb_id"] + RATING_COLUMNS


def test_build_movies_gap_genres_and_year():
    movies = build_movies(
        [_fake_tmdb("tt1", "A", ["Drama", "Comedy"]), _fake_tmdb("tt2", "B", ["Drama"])],
        [_fake_omdb("tt1", imdb="8.0/10", rt="60%"), _fake_omdb("tt2", imdb="6.0/10", rt="90%")],
    ).set_index("imdb_id")
    assert movies.loc["tt1", "gap"] == 20.0      # 80 - 60: audiences liked it more
    assert movies.loc["tt2", "gap"] == -30.0     # 60 - 90: critics liked it more
    assert movies.loc["tt1", "genres"] == ["Drama", "Comedy"]
    assert movies.loc["tt1", "year"] == 2019
    assert movies.loc["tt1", "tmdb"] == 70.0


def test_build_movies_inner_merge_drops_movies_without_omdb():
    movies = build_movies([_fake_tmdb("tt1", "A", ["Drama"]), _fake_tmdb("tt9", "Z", ["Drama"])],
                          [_fake_omdb("tt1", imdb="8.0/10", rt="60%")])
    assert list(movies["imdb_id"]) == ["tt1"]


def test_genre_summary_counts_movie_in_each_genre():
    movies = build_movies(
        [_fake_tmdb("tt1", "A", ["Drama", "Comedy"]), _fake_tmdb("tt2", "B", ["Drama"])],
        [_fake_omdb("tt1", imdb="8.0/10", rt="60%"), _fake_omdb("tt2", imdb="6.0/10", rt="90%")],
    )
    summary = genre_summary(movies, scale="raw").set_index("genre")
    assert summary.loc["Drama", "movies"] == 2
    assert summary.loc["Drama", "avg_gap"] == -5.0     # (20 + -30) / 2
    assert summary.loc["Comedy", "avg_gap"] == 20.0


def test_percentiles_remove_the_scale_difference():
    # Same ORDER for audiences and critics, but very different spreads:
    # IMDb 60/70/80 vs. Tomatometer 10/50/90.
    movies = build_movies(
        [_fake_tmdb(f"tt{i}", t, ["Drama"]) for i, t in enumerate("ABC")],
        [_fake_omdb("tt0", imdb="6.0/10", rt="10%"),
         _fake_omdb("tt1", imdb="7.0/10", rt="50%"),
         _fake_omdb("tt2", imdb="8.0/10", rt="90%")],
    ).set_index("imdb_id")
    assert list(movies["gap"]) == [50.0, 20.0, -10.0]     # raw: looks like big disagreement
    assert list(movies["pct_gap"]) == [0.0, 0.0, 0.0]     # ranks: they agree completely
    assert movies.loc["tt2", "audience_pct"] == 100.0


def test_percentiles_skip_movies_without_both_scores():
    movies = build_movies(
        [_fake_tmdb("tt1", "A", ["Drama"]), _fake_tmdb("tt2", "B", ["Drama"])],
        [_fake_omdb("tt1", imdb="8.0/10", rt="60%"), _fake_omdb("tt2", imdb="6.0/10")],
    ).set_index("imdb_id")
    assert movies.loc["tt1", "audience_pct"] == 100.0     # ranked among 1 movie, not 2
    assert pd.isna(movies.loc["tt2", "pct_gap"])
