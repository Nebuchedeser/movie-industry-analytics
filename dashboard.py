import os

import pandas as pd
import plotly.express as px
import streamlit as st
from dotenv import load_dotenv
from sqlalchemy import URL, create_engine
from sqlalchemy.exc import SQLAlchemyError

from settings import data_source, postgres_settings


# Make local database settings from .env available through os.getenv().
load_dotenv()


# Cache query results for five minutes so Streamlit interactions do not query
# PostgreSQL again after every widget change.
@st.cache_data(ttl=300)
def load_data(source: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load movie-level and genre-decade datasets from PostgreSQL."""
    settings = postgres_settings()
    engine = create_engine(
        URL.create(
            "postgresql+psycopg2",
            username=os.getenv("DBT_USER", settings["USER"]),
            password=os.getenv("DBT_PASSWORD", settings["PASSWORD"]),
            host=os.getenv("DBT_HOST", settings["HOST"]),
            port=int(os.getenv("DBT_PORT", settings["PORT"])),
            database=os.getenv("DBT_DBNAME", settings["DB"]),
        )
    )
    schema = "demo_analytics" if source == "demo" else os.getenv("DBT_SCHEMA", "analytics")
    schema = engine.dialect.identifier_preparer.quote_schema(schema)
    movies_sql = f"""
        select
            m.movie_id, m.title, m.release_year,
            (m.release_year / 10 * 10)::integer as decade,
            m.budget, m.revenue, m.vote_average, m.vote_count, m.roi,
            g.genre_name
        from {schema}.stg_movies as m
        inner join {schema}.movie_genres as g using (movie_id)
    """
    mart_sql = f"select * from {schema}.genre_decade_summary"
    try:
        with engine.connect() as connection:
            return pd.read_sql(movies_sql, connection), pd.read_sql(mart_sql, connection)
    finally:
        engine.dispose()


# Configure the browser tab and use the full page width for charts and tables.
st.set_page_config(page_title="Movie Industry Analytics", layout="wide")
source = data_source()
st.title("Movie Industry Analytics")
st.caption("Explore reported budget, box office revenue and audience ratings by genre and release year.")
if source == "demo":
    st.info("Demo dataset · fictional movies and figures")
else:
    with st.sidebar.expander("About the data", expanded=True):
        st.image(
            "https://www.themoviedb.org/assets/v4/logos/v2/"
            "blue_short-8e7b30f73a4020692ccca9c88bafe5dcb6f8a62a4c6bc55cd9ba82bb2cd95f6c.svg",
            width=90,
        )
        st.caption("This product uses the TMDB API but is not endorsed or certified by TMDB.")

# Give the user a useful message if PostgreSQL is unavailable or the dbt models
# have not been created yet.
try:
    movie_rows, genre_decade = load_data(source)
except (SQLAlchemyError, ValueError):
    st.error("Could not load the analytics tables. Check the PostgreSQL settings and build the models.")
    st.code(
        "python pipeline.py\ndotenv run --no-override -- dbt build --project-dir analytics --profiles-dir analytics",
        language="bash",
    )
    st.stop()

# Stop before building widgets when the cleaned staging model has no records.
if movie_rows.empty:
    st.warning("No movie rows available after dbt filtering.")
    st.stop()

# Build sorted filter choices from the values that actually exist in the data.
genres = sorted(movie_rows["genre_name"].dropna().unique().tolist())
decades = sorted(movie_rows["decade"].astype(int).unique().tolist())

# Streamlit reruns this script whenever a sidebar widget changes.
with st.sidebar:
    st.header("Filters")
    selected_genres = st.multiselect("Genre", genres, default=genres)
    selected_decades = st.multiselect("Decade", decades, default=decades)
    min_vote_count = st.number_input(
        "Minimum vote count",
        min_value=0,
        max_value=int(movie_rows["vote_count"].max()),
        value=0,
        step=1,
    )

# Apply all three interactive filters to the movie-genre dataset.
filtered = movie_rows[
    movie_rows["genre_name"].isin(selected_genres)
    & movie_rows["decade"].isin(selected_decades)
    & (movie_rows["vote_count"] >= min_vote_count)
].copy()

if filtered.empty:
    st.warning("No movies match the selected filters.")
    st.stop()

# A movie appears once for each genre, so remove duplicate movie IDs before
# calculating movie-level KPIs and yearly ratings.
movie_level = filtered.drop_duplicates("movie_id")
highest_grossing = movie_level.sort_values(["revenue", "movie_id"], ascending=[False, True]).iloc[0]

kpi1, kpi2, kpi3 = st.columns(3)
kpi1.metric("Movies in selection", f"{len(movie_level):,}")
kpi2.metric("Average rating", f"{movie_level['vote_average'].mean():.2f}")
kpi3.metric("Highest reported revenue", f"${highest_grossing['revenue']:,.0f}")
kpi3.caption(highest_grossing["title"])

st.divider()

# Calculate average ROI by genre and retain the ten highest-ranked genres.
# The unique film count gives context for averages based on small groups.
bar_data = (
    filtered.groupby("genre_name", as_index=False)
    .agg(avg_roi=("roi", "mean"), films=("movie_id", "nunique"))
    .sort_values("avg_roi", ascending=False)
    .head(10)
)

# Calculate one average rating per release year using unique movie records.
trend_data = (
    movie_level.groupby("release_year", as_index=False)
    .agg(avg_rating=("vote_average", "mean"), films=("movie_id", "nunique"))
    .sort_values("release_year")
)

# Display the genre bar chart and rating trend side by side.
left, right = st.columns(2)

with left:
    st.subheader("Top genres by average ROI")
    st.plotly_chart(
        px.bar(
            bar_data,
            x="avg_roi",
            y="genre_name",
            orientation="h",
            color="films",
            labels={"avg_roi": "Average ROI", "genre_name": "Genre", "films": "Films"},
        ).update_layout(yaxis={"categoryorder": "total ascending"}).update_xaxes(tickformat=".0%"),
        width="stretch",
    )

with right:
    st.subheader("Average rating by release year")
    st.plotly_chart(
        px.line(
            trend_data,
            x="release_year",
            y="avg_rating",
            markers=True,
            labels={"release_year": "Release year", "avg_rating": "Average rating"},
        ),
        width="stretch",
    )

# Financial values span several orders of magnitude, so logarithmic axes make
# low-budget and high-budget films visible in the same scatter plot.
st.subheader("Budget vs. revenue")
st.plotly_chart(
    px.scatter(
        filtered,
        x="budget",
        y="revenue",
        color="genre_name",
        hover_name="title",
        hover_data=["release_year", "vote_average", "vote_count", "roi"],
        log_x=True,
        log_y=True,
        labels={
            "budget": "Budget (USD, log scale)",
            "revenue": "Revenue (USD, log scale)",
            "genre_name": "Genre",
        },
    ),
    width="stretch",
)

# The mart is pre-aggregated by dbt, so genre and decade filters can be applied
# directly. The minimum-vote filter is not applied here because vote_count is
# not included in the mart's genre-and-decade grain.
st.subheader("Genre and decade summary")
st.caption("The dbt summary reflects the selected genres and decades across all vote counts.")
visible_mart = genre_decade[
    genre_decade["genre_name"].isin(selected_genres)
    & genre_decade["decade"].isin(selected_decades)
].sort_values(["decade", "genre_name"])
st.dataframe(
    visible_mart,
    width="stretch",
    hide_index=True,
    column_config={
        "genre_name": "Genre",
        "decade": st.column_config.NumberColumn("Decade", format="%d"),
        "total_films": "Films",
        "avg_rating": st.column_config.NumberColumn("Average rating", format="%.2f"),
        "avg_roi": st.column_config.NumberColumn("Average ROI", format="percent"),
    },
)
