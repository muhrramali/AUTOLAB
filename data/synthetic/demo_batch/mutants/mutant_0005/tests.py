import unittest
from student import series_total, parallel_total

class TestRes(unittest.TestCase):
    def test_series(self):
        self.assertAlmostEqual(series_total([100, 220, 470]), 790)
    def test_parallel_equal(self):
        self.assertAlmostEqual(parallel_total([100, 100]), 50)
    def test_parallel_one(self):
        self.assertAlmostEqual(parallel_total([330]), 330)
