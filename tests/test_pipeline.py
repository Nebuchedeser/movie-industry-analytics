import os
import unittest
from unittest.mock import patch

import requests

from pipeline import movies, tmdb_get


class IngestionTests(unittest.TestCase):
    def test_discovery_stops_at_last_page_and_fetches_each_movie_once(self):
        first_page = {"results": [{"id": 1}, {"id": 2}], "total_pages": 2}
        second_page = {"results": [{"id": 2}, {"id": 3}], "total_pages": 2}
        first_movie = {"id": 1, "genres": [{"id": 4}, {"id": 4}]}
        responses = [first_page, first_movie, {"id": 2}, second_page, {"id": 3}]

        with (
            patch.dict(os.environ, {"TMDB_MAX_PAGES": "5"}),
            patch("pipeline.tmdb_get", side_effect=responses) as get,
            requests.Session() as session,
        ):
            rows = list(movies(session, "test-key"))

        self.assertEqual([row["id"] for row in rows], [1, 2, 3])
        self.assertEqual(rows[0]["genre_ids"], "[4]")
        self.assertEqual(
            [call.args[1] for call in get.call_args_list],
            ["/discover/movie", "/movie/1", "/movie/2", "/discover/movie", "/movie/3"],
        )

    def test_tmdb_errors_omit_the_api_key(self):
        response = requests.Response()
        response.status_code = 401
        response.url = "https://api.themoviedb.org/3/movie/1?api_key=test-key"
        with requests.Session() as session, patch.object(session, "get", return_value=response):
            with self.assertRaisesRegex(RuntimeError, r"^TMDB request for /movie/1 failed \(HTTP 401\)\.$"):
                tmdb_get(session, "/movie/1", "test-key")
