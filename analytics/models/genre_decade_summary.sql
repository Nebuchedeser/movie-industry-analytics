{{ config(materialized='table') }}

select
    movie_genres.genre_name,
    (movies.release_year / 10 * 10)::integer as decade,
    count(*)::integer as total_films,
    round(avg(movies.vote_average), 2) as avg_rating,
    round(avg(movies.roi), 4) as avg_roi
from {{ ref('stg_movies') }} as movies
inner join {{ ref('movie_genres') }} as movie_genres using (movie_id)
group by 1, 2
