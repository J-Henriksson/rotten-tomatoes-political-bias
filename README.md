# Rotten Tomatoes Political Movie Gap Analyzer

This program builds a large political-movie dataset from a hybrid candidate universe, looks up each movie on Rotten Tomatoes, scrapes the Rotten Tomatoes scores it can find, classifies each movie by inferred political leaning, and prints the average critic-vs-audience rating gap for left-leaning and right-leaning movies.

The gap is reported in percentage points on Rotten Tomatoes' native 0-100 scale:

```text
critic_audience_gap_pp = critic_score - audience_score
```

## Default dataset size

The default run no longer uses only the small curated seed list.

It now merges:

- the curated seed file in `data/seeds/political_movies.csv`
- Wikipedia political-film categories configured in `config/default.toml`

The merged candidate list is de-duplicated before Rotten Tomatoes lookup, so the default run should process far more than the original 30 titles when Wikipedia is reachable.

## What happens when you run it

The default run does this end to end:

1. load curated political candidates from the seed CSV,
2. fetch additional political-film candidates from configured Wikipedia categories,
3. merge and de-duplicate the combined candidate universe,
4. look up each title on Rotten Tomatoes using curated RT URLs, search, and slug guesses,
5. scrape each matched RT movie page for critic score, audience score, synopsis, genres, title, and year,
6. classify each movie as `left`, `right`, `mixed`, or `unclear`,
7. apply any manual overrides from `classification_review.csv`,
8. compute CSV outputs, plots, and a Markdown report,
9. print left/right average critic-audience gaps using only rows with both scores.

Rotten Tomatoes is the score source. The political movie universe is intentionally broader than RT alone so the final dataset is materially larger.

## Install

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

If you pull new code later, run `pip install -e .` again so the `rt-political-bias` console script picks up the latest package version.

## Run

```bash
rt-political-bias
```

or:

```bash
python -m rt_political_bias
```

Both commands run the full pipeline. No subcommand is required.

## What the program returns

The terminal output prints:

- how many political candidate movies were loaded
- how many Rotten Tomatoes titles were matched
- how many movies had both critic and audience scores
- the average critic-audience gap for left-leaning movies
- the average critic-audience gap for right-leaning movies
- the delta between those two averages
- the output file paths

## Output files

Each run writes:

- `data/interim/political_movie_candidates.csv`
- `data/interim/rt_movie_details.csv`
- `data/interim/classification_review.csv`
- `data/final/analysis_movies.csv`
- `data/final/leaning_summary.csv`
- `data/reports/summary.md`
- `data/plots/*.png`

`analysis_movies.csv` includes a `score_availability` column so you can see whether each title had `both`, `critic_only`, `audience_only`, or `none`.

## Configuration

The default settings are in `config/default.toml`.

The main size/coverage controls are:

- `run.max_candidates`
- `source.seed_csv.enabled`
- `source.wikipedia.enabled`
- `source.wikipedia.categories`

If you want even larger coverage, add more Wikipedia political-film categories or expand the seed file.

## Lower-level commands

For debugging, the package also supports:

```bash
rt-political-bias discover
rt-political-bias fetch
rt-political-bias classify
rt-political-bias analyze
```

`discover` now builds the merged hybrid candidate universe rather than only loading the seed list.

## Tests

```bash
PYTHONPATH=src python -m unittest discover -s tests
```

## Limitations

- Rotten Tomatoes scraping is still brittle and may break if their movie page structure changes.
- Some RT pages expose critic scores more cleanly than audience scores; titles missing audience scores remain in the dataset but are excluded from the final gap averages.
- Wikipedia category coverage is broad but imperfect, so the candidate universe is still a proxy for “political movies,” not a definitive canon.
