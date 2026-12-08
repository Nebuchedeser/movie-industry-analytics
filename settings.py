import os


POSTGRES_DEFAULTS = {
    "HOST": "localhost",
    "PORT": "5432",
    "DB": "movies",
    "USER": "itc6050",
    "PASSWORD": "itc6050",
}


def postgres_settings() -> dict[str, str]:
    return {
        key: os.getenv(f"POSTGRES_{key}", default)
        for key, default in POSTGRES_DEFAULTS.items()
    }


def data_source() -> str:
    source = os.getenv("MOVIE_DATA_SOURCE", "tmdb")
    if source not in {"tmdb", "demo"}:
        raise ValueError("MOVIE_DATA_SOURCE must be tmdb or demo.")
    return source
