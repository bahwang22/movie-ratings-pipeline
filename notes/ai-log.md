# AI Use Log

Write an entry when you use AI for something meaningful, *especially* when its
output was wrong or needed changing. This feeds the README's AI use statement
and part (d) of the reflection video.

Tool: **Claude Code** (Claude Opus 5.5) in VS Code, used for planning, writing
code, running it, and committing. Every commit it helped with has a
`Co-Authored-By: Claude` line.

## Who wrote what

| Part | Written by | My role |
|---|---|---|
| Topic and question (critics vs. audiences by genre) | Me, from options Claude suggested | Chose TMDB + OMDb and the question |
| Project skeleton (`settings.py`, `.gitignore`, README template) | Claude | Got the API keys, created the GitHub repo, made the first commit |
| Experiment 1 (`01_explore_apis.py`) | Claude filled in a template it wrote | Ran it and read the JSON output |
| Experiment 2 (`02_loop_and_cache.py`) | Claude | |
| Experiment 3 (`03_transform.py`) | Claude | |
| Refactor (`pipeline/acquire.py`, `transform.py`, `save.py`, `run_pipeline.py`, tests) | Claude | Decided to skip the one movie lost to the OMDb limit |
| Dashboard (`dashboard.py`) | Claude | |
| Percentile-rank fix | Claude, at my request | Asked for percentile ranks out of the options Claude gave |

## Log

| Date | What I asked for | What was wrong / what changed | How it was found |
|---|---|---|---|
| 2026-12-09 | Plan the project around Rotten Tomatoes audience vs. critic scores | My original plan didn't work: OMDb only has the critics' Tomatometer, not the RT audience score, and OMDb can't list movies. Switched audience score to IMDb (TMDB as a second audience source) and used TMDB to get the movie list. | Claude pointed it out from OMDb's response format; confirmed in experiment 1's output |
| 2026-12-09 | Scale: "top 500 movies per year, 2015–2024" | 5,000 OMDb calls is 5× the free daily limit. Cut to 100 movies per year. | Claude flagged it while planning |
| 2026-12-09 | Experiment 1: fill in the API calls | Nothing wrong. Output showed genre names differ between APIs ("Science Fiction" vs. "Sci-Fi"), OMDb values are strings, missing values are "N/A" | Reading the printed JSON |
| 2026-12-09 | Experiment 2: loop + disk cache | The first cache saved *every* response, so an OMDb "Request limit reached!" error would have been reused forever. Fixed in the refactor: only real results and permanent "not found" answers are cached. | Claude noted the bug when it wrote experiment 2 (note question 4); fixed and tested in the refactor |
| 2026-12-09 | Experiment 3: hints for the transform | **Two of Claude's own hints were wrong:** (1) renaming pivot columns with a plain list would have mislabeled them, because pivot sorts columns alphabetically, so Rotten Tomatoes scores would have been called Metacritic; (2) `8.4 / 10 * 100` is `84.00000000000001` in floating point, so the test `== 84.0` would fail. Fixed with a rename dict and `round()`. | Claude caught both by running a test solution before handing over the template |
| 2026-12-09 | Refactor into pipeline modules | Also added: retries with backoff, API keys kept out of error messages, keep going with cached data if the OMDb limit runs out. The full run did hit the limit with 1 movie left, and finished normally. | Full pipeline run output |
| 2026-12-09 | Dashboard | **The first version compared raw scores, which was misleading.** IMDb (an average rating) bunches up at ~40–85, while the Tomatometer (% of critics positive) spreads over 0–100, so most critic flops looked like "audiences liked it more." Fixed by comparing percentile ranks. The conclusion reversed for History, War and Drama (critics → audiences), and Horror became the biggest disagreement (−14.4). | The critic vs. audience scatter plot: almost every point at the low end was above the line |

## My own checks

*TODO — add things you checked, changed or questioned yourself (for example a
result you verified by hand, or code you rewrote after reading it).*
