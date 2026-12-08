import json
import os
from pathlib import Path
from typing import Any, Iterator

import dlt
import requests
from dotenv import load_dotenv
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from settings import data_source, postgres_settings


TMDB_BASE_URL = "https://api.themoviedb.org/3"
DEMO_FILE = Path(__file__).with_name("data") / "demo_movies.json"


def tmdb_get(
    session: requests.Session, path: str, api_key: str, **params: Any
) -> dict[str, Any]:
    try:
        response = session.get(
            f"{TMDB_BASE_URL}{path}",
            params={"api_key": api_key, **params},
            timeout=(5, 30),
        )
        response.raise_for_status()
        return response.json()
    except requests.RequestException as exc:
        # Requests exceptions can include the full URL and its API key.
        status = exc.response.status_code if exc.response is not None else None
        reason = f"HTTP {status}" if status is not None else type(exc).__name__
        raise RuntimeError(f"TMDB request for {path} failed ({reason}).") from None


@dlt.resource(name="genres", write_disposition="replace", primary_key="id")
def genres(session: requests.Session, api_key: str) -> Iterator[dict[str, Any]]:
    genre_list = tmdb_get(session, "/genre/movie/list", api_key)["genres"]
    if not genre_list:
        raise ValueError("TMDB returned an empty genre lookup.")
    for genre in genre_list:
        yield {"id": genre["id"], "name": genre["name"]}


def movie_row(details: dict[str, Any]) -> dict[str, Any]:
    # Keep one raw row per film. dbt expands the genre array in the bridge.
    genre_ids = sorted({genre["id"] for genre in details.get("genres", [])})
    return {
        "id": details["id"],
        "title": details.get("title") or details.get("original_title"),
        "release_date": details.get("release_date"),
        "genre_ids": json.dumps(genre_ids),
        "budget": details.get("budget"),
        "revenue": details.get("revenue"),
        "vote_average": details.get("vote_average"),
        "vote_count": details.get("vote_count"),
        "popularity": details.get("popularity"),
    }


@dlt.resource(
    name="movies",
    write_disposition="replace",
    primary_key="id",
    columns={
        "title": {"data_type": "text"},
        "release_date": {"data_type": "text"},
        "budget": {"data_type": "bigint"},
        "revenue": {"data_type": "bigint"},
        "vote_average": {"data_type": "double"},
        "vote_count": {"data_type": "bigint"},
        "popularity": {"data_type": "double"},
    },
)
def movies(
    session: requests.Session,
    api_key: str,
    sample: list[dict[str, Any]] | None = None,
) -> Iterator[dict[str, Any]]:
    if sample is not None:
        yield from map(movie_row, sample)
        return

    max_pages = int(os.getenv("TMDB_MAX_PAGES") or "5")
    vote_count_gte = int(os.getenv("TMDB_VOTE_COUNT_GTE") or "50")
    if not 1 <= max_pages <= 500 or vote_count_gte < 0:
        raise ValueError("TMDB_MAX_PAGES must be 1–500 and TMDB_VOTE_COUNT_GTE must be nonnegative.")

    seen_ids: set[int] = set()
    for page in range(1, max_pages + 1):
        discovery = tmdb_get(
            session,
            "/discover/movie",
            api_key,
            page=page,
            sort_by=os.getenv("TMDB_DISCOVER_SORT_BY", "revenue.desc"),
            **{"vote_count.gte": vote_count_gte, "include_adult": "false", "include_video": "false"},
        )
        for item in discovery["results"]:
            movie_id = item["id"]
            if movie_id not in seen_ids:
                details = tmdb_get(session, f"/movie/{movie_id}", api_key)
                seen_ids.add(movie_id)
                yield movie_row(details)
        if page >= discovery["total_pages"]:
            break
    if not seen_ids:
        raise ValueError("TMDB discovery returned no movies. Check the discovery settings.")


def configure_dlt_postgres() -> None:
    aliases = {"DB": "DATABASE", "USER": "USERNAME"}
    for key, value in postgres_settings().items():
        os.environ.setdefault(
            f"DESTINATION__POSTGRES__CREDENTIALS__{aliases.get(key, key)}", value
        )


def main() -> None:
    load_dotenv()
    source = data_source()
    api_key = os.getenv("TMDB_API_KEY", "").strip()
    if source == "tmdb" and api_key in {"", "replace_with_your_tmdb_api_key"}:
        raise SystemExit("Set TMDB_API_KEY in .env or run with MOVIE_DATA_SOURCE=demo.")

    configure_dlt_postgres()
    pipeline = dlt.pipeline(
        pipeline_name="demo_movie_analytics" if source == "demo" else "tmdb_movie_analytics",
        destination="postgres",
        dataset_name="demo_raw" if source == "demo" else "raw",
        pipelines_dir=str(Path(__file__).with_name(".dlt") / "pipelines"),
    )

    retry = Retry(
        total=3,
        backoff_factor=1,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods={"GET"},
        raise_on_status=False,
    )
    with requests.Session() as session:
        session.mount("https://", HTTPAdapter(max_retries=retry))
        if source == "demo":
            sample = json.loads(DEMO_FILE.read_text(encoding="utf-8"))
            lookup = dlt.resource(
                sample["genres"], name="genres", write_disposition="replace", primary_key="id"
            )
            resources = [lookup, movies(session, "", sample["movies"])]
        else:
            resources = [genres(session, api_key), movies(session, api_key)]
        print(pipeline.run(resources))


if __name__ == "__main__":
    main()
