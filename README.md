# Movie Industry Analytics

[![Pipeline checks](https://github.com/Nebuchedeser/movie-industry-analytics/actions/workflows/checks.yml/badge.svg)](https://github.com/Nebuchedeser/movie-industry-analytics/actions/workflows/checks.yml)

A data engineering project that turns movie metadata from The Movie Database (TMDB) into a PostgreSQL warehouse and an interactive dashboard. It shows how reported revenue, production budgets, and audience ratings vary across the films in a configurable sample.

I built the project end to end, from API extraction and dlt ingestion through dbt modeling, data quality checks, and the Streamlit dashboard. The original implementation was submitted as the ITC 6050 Data Engineering final project for Group 2.

![Streamlit dashboard preview showing genre and decade filters, movie metrics, and charts for the fictional demo dataset](docs/dashboard-preview.png)

## Architecture

```mermaid
flowchart LR
    TMDB["TMDB API"] --> DLT["dlt ingestion"]
    Demo["Synthetic demo data"] --> DLT
    DLT --> Raw["PostgreSQL raw tables"]
    Raw --> Stage["dbt movie staging view"]
    Raw --> Genres["dbt movie–genre bridge"]
    Stage --> Genres
    Stage --> Mart["dbt genre–decade mart"]
    Genres --> Mart
    Stage --> UI["Streamlit dashboard"]
    Genres --> UI
    Mart --> UI
```

| Layer | Tables and grain |
| --- | --- |
| Raw | `movies` has one record per discovered movie. `genres` maps IDs to genre names. |
| Staging | `stg_movies` has one row per valid movie. It standardizes analytical fields and calculates ROI. |
| Bridge | `movie_genres` has one row per movie and genre. Movies without a recognized genre are grouped under Unclassified. |
| Mart | `genre_decade_summary` has one row per genre and release decade with film count, average rating, and average ROI. |

## Run the demo

You need Python 3.12 and Docker with the Compose plugin. The included dataset has fictional movies, genres, and financial figures. It uses the same dlt, dbt, and Streamlit entry points as live ingestion.

```bash
git clone https://github.com/Nebuchedeser/movie-industry-analytics.git
cd movie-industry-analytics
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
docker compose up -d --wait

export MOVIE_DATA_SOURCE=demo
python pipeline.py
dotenv run --no-override -- dbt build --project-dir analytics --profiles-dir analytics
streamlit run dashboard.py
```

Open [the local dashboard](http://localhost:8501). The demo loads 18 fixture movies, of which 16 pass staging. Use the sidebar to filter the KPIs and charts by genre, decade, and minimum votes. The summary table uses the dbt mart and reflects the selected genres and decades across all vote counts.

The demo writes to `demo_raw` and `demo_analytics`. In live mode the default schemas are `raw` and `analytics`. Set `POSTGRES_PORT` in `.env` before starting Compose if the default host port is occupied.

## Load live TMDB data

Add your TMDB v3 API key to `TMDB_API_KEY` in `.env`. Stop Streamlit before switching modes. [TMDB API settings](https://www.themoviedb.org/settings/api)

```bash
unset MOVIE_DATA_SOURCE
python pipeline.py
dotenv run --no-override -- dbt build --project-dir analytics --profiles-dir analytics
streamlit run dashboard.py
```

The default extraction reads up to five discovery pages sorted by reported revenue and requires at least 50 votes. It fetches movie details once per distinct movie ID and replaces the raw snapshot on each successful run. Adjust `TMDB_MAX_PAGES`, `TMDB_DISCOVER_SORT_BY`, and `TMDB_VOTE_COUNT_GTE` in `.env` to change the sample.

## Data quality and interpretation

- dbt checks movie ID uniqueness, required fields, rating ranges, valid financial values, and the uniqueness of movie–genre pairs.
- ROI is `(reported revenue − production budget) / production budget`. It excludes marketing, distribution, and other costs. Films with multiple genres contribute once to each matching genre and once to movie-level KPIs.
- The default revenue sort and exclusion of movies with missing or zero financials favor better-documented, higher-grossing films. Treat the results as descriptive of the selected sample.
- GitHub Actions loads the demo twice, builds and tests the dbt models on PostgreSQL, and checks the dashboard and filters using Streamlit’s test runner.

## Credits

Live movie metadata comes from [The Movie Database](https://www.themoviedb.org). This product uses the TMDB API but is not endorsed or certified by TMDB.
