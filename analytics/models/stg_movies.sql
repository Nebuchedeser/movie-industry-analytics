-- Materialize this staging model as a view because it is a lightweight
-- cleaning layer that should always reflect the current raw movie data.
{{ config(materialized='view') }}

-- Read the movie table declared as a dbt source in models/sources.yml.
with source_movies as (
    select * from {{ source('raw', 'movies') }}
),

-- Rename fields and convert raw values into types suitable for analysis.
cleaned as (
    select
        -- Use a clear analytical key name and store the TMDB ID as BIGINT.
        id::bigint as movie_id,
        -- Convert empty strings to NULL before validation or date conversion.
        nullif(btrim(title), '') as title,
        nullif(release_date, '')::date as release_date,
        -- Keep the JSON genre array for expansion in the genre mart.
        genre_ids,
        -- Cast numeric measures explicitly because raw API values may arrive
        -- with types that are unsuitable for calculations.
        budget::numeric as budget,
        revenue::numeric as revenue,
        vote_average::numeric as vote_average,
        coalesce(vote_count, 0)::bigint as vote_count,
        popularity::numeric as popularity
    from source_movies
)

-- The final staging view has one row per valid movie.
select
    movie_id,
    title,
    release_date,
    extract(year from release_date)::integer as release_year,
    genre_ids,
    budget,
    revenue,
    vote_average,
    vote_count,
    popularity,
    -- ROI measures reported revenue above or below production budget.
    -- NULLIF prevents division by zero even though zero budgets are filtered.
    round(((revenue - budget) / nullif(budget, 0))::numeric, 4) as roi
from cleaned
-- Retain only records that can support the dashboard's date, financial,
-- rating, and ROI analyses.
where title is not null
  and release_date is not null
  and budget > 0
  and revenue > 0
  and vote_average between 0 and 10
