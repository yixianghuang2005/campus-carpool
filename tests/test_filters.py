from datetime import date
import unittest
from app import matches_route


class SearchTests(unittest.TestCase):
    trip = {"pickup": "靜宜校門", "destination": "沙鹿車站", "departure": "2099-01-08T09:00:00+08:00"}

    def test_home_search_combines_route_and_date(self):
        filters = {"pickup": " 靜宜 ", "dest": "車站", "day": date(2099, 1, 8)}
        self.assertTrue(matches_route(self.trip, filters))
        self.assertFalse(matches_route(self.trip, {**filters, "day": date(2099, 1, 9)}))

    def test_blank_filters_match_any_trip(self):
        self.assertTrue(matches_route(self.trip, {}))
