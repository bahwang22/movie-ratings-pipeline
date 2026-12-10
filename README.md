# Critics vs. Audiences: Movie Ratings Pipeline

> IST356 Final Project — Brendan Hwang

## Description

Do critics and audiences agree on movies, and for which genres do they disagree most?
This pipeline takes the 100 most-voted movies released each year from 2015 to 2024. It gets
the list from TMDB, then looks up each movie's ratings in OMDb. It cleans the ratings and puts
them on the same 0–100 scale, merges the two sources into one table, and saves it to
`data/processed/movies.csv`. A Streamlit dashboard compares critics (the Rotten Tomatoes
Tomatometer) with audiences (IMDb user ratings) by genre and by year. It compares percentile
ranks, so the two scores are on equal footing. The audience is movie fans, and anyone choosing
what to watch, who want to know when to trust the critics and when to trust the crowd.

## How to Run

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Get free API keys from [TMDB](https://www.themoviedb.org/settings/api) and
   [OMDb](https://www.omdbapi.com/apikey.aspx), then copy `.env.example` to `.env`
   and fill them in.
3. Run the pipeline (acquire → transform → save to `data/processed/movies.csv`):
   ```bash
   python3 run_pipeline.py                                              # 2015–2024, 100 movies/year
   python3 run_pipeline.py --first-year 2019 --last-year 2019 --pages 2 # quick test run
   ```
   Every API response is cached in `cache/`, so re-runs are fast and use no API calls.
   A full first run needs ~1,000 OMDb requests, which is the free tier's daily limit. If
   the limit is reached, the run still finishes with the data it has; run it again the
   next day to fetch the rest.
4. Run the tests:
   ```bash
   pytest
   ```
5. Launch the dashboard (reads `data/processed/movies.csv`, so no API keys are needed):
   ```bash
   streamlit run dashboard.py
   ```

## Data Sources

- **TMDB API** ([themoviedb.org](https://developer.themoviedb.org/docs)): `/discover/movie` gives the
  most-voted movies for each release year. `/movie/{id}` gives each movie's IMDb ID, release
  date, genres, and TMDB user rating (used as a second audience score).
- **OMDb API** ([omdbapi.com](https://www.omdbapi.com/)): looked up by IMDb ID. It gives the IMDb
  user rating (audience), the Rotten Tomatoes Tomatometer (critics), and the Metacritic score.

## Project Structure

```
experiments/      early attempts and exploration (kept to show development history)
run_pipeline.py   runs the whole pipeline
dashboard.py      Streamlit + Plotly dashboard built on the pipeline output
pipeline/         final pipeline code (tests are inside each module)
  settings.py     paths, years, API keys from .env
  acquire.py      TMDB + OMDb requests, disk cache, retries, error handling
  transform.py    parse ratings, reshape, merge, gap by genre
  save.py         write/read data/processed/movies.csv
data/raw/         data as acquired
data/processed/   cleaned output used by the dashboard
cache/            saved API responses (not committed)
notes/            development and AI-use notes
```

## AI Use Statement

I used **Claude Code** (Claude Opus 5.5) in VS Code. It helped me plan the project, wrote the
project skeleton, and refactored the experiments into the `pipeline/` modules with error handling
and tests. It also helped me with the disk cache (experiment 2), the transform (experiment 3), and
the dashboard chart code. Commits it helped with have a `Co-Authored-By: Claude` line.

AI output was wrong or needed changing several times. Some examples:
- Two of its transform hints were wrong. Renaming pivot columns with a plain list would have put
  the wrong labels on the rating columns, and a floating-point result broke an `== 84.0` test.
  Fixed with a rename dict and `round()`.
- The first dashboard compared raw scores. That was misleading, because IMDb ratings bunch up
  while the Tomatometer spreads over 0–100. Switching to percentile ranks reversed the
  conclusion for several genres.

The full record of who wrote what, and each correction, is in [`notes/ai-log.md`](notes/ai-log.md).
