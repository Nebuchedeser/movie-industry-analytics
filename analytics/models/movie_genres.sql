-- De-duplicate relationships before downstream aggregates count films or average ROI.
with distinct_genres as (
    select distinct
        movies.movie_id,
        genre.name as genre_name
    from {{ ref('stg_movies') }} as movies
    cross join lateral jsonb_array_elements_text(movies.genre_ids::jsonb) as ids(genre_id)
    inner join {{ source('raw', 'genres') }} as genre
        on ids.genre_id::bigint = genre.id
)

select
    movies.movie_id,
    coalesce(distinct_genres.genre_name, 'Unclassified') as genre_name
from {{ ref('stg_movies') }} as movies
left join distinct_genres using (movie_id)
