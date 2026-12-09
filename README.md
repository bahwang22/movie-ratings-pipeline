# Critics vs. Audiences: Movie Ratings Pipeline

> IST356 Final Project — *(your name)*

## Description

*TODO — one paragraph: the question (do critics and audiences agree, and for which
genres do they disagree most?), who it's for, and what the pipeline produces.*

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

- **TMDB API** — *TODO: what you pull from it*
- **OMDb API** — *TODO: what you pull from it*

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

*TODO — which AI tools you used and what for (per the course AI policy).*
