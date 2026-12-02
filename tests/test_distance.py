import unittest
from app import distance_km


class DistanceTests(unittest.TestCase):
    def test_same_location(self):
        self.assertEqual(distance_km((24, 120), 24, 120), 0)

    def test_one_degree(self):
        self.assertAlmostEqual(distance_km((0, 0), 0, 1), 111.195, places=3)
