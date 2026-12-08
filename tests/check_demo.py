"""Verify the synthetic fixture through the real Streamlit and PostgreSQL entry point."""

import unittest

from streamlit.testing.v1 import AppTest


class DemoDashboardTest(unittest.TestCase):
    def test_demo_renders_and_vote_filter_updates_the_movie_count(self):
        dashboard = AppTest.from_file("dashboard.py").run(timeout=30)
        self.assertFalse(dashboard.exception)
        self.assertFalse(dashboard.error)
        self.assertEqual(dashboard.metric[0].value, "16")
        self.assertEqual(dashboard.metric[2].value, "$412,000,000")
        self.assertEqual(len(dashboard.get("plotly_chart")), 3)
        self.assertEqual(len(dashboard.dataframe), 1)

        dashboard.number_input[0].set_value(100).run(timeout=30)
        self.assertEqual(dashboard.metric[0].value, "14")
        self.assertEqual(len(dashboard.dataframe), 1)

        dashboard.multiselect[0].set_value(["Unclassified"]).run(timeout=30)
        self.assertEqual(dashboard.warning[0].value, "No movies match the selected filters.")


if __name__ == "__main__":
    unittest.main()
