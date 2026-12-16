import unittest
from student import c_to_f

class TestConv(unittest.TestCase):
    def test_freezing(self):
        self.assertAlmostEqual(c_to_f(0), 32)
    def test_boiling(self):
        self.assertAlmostEqual(c_to_f(100), 212)
    def test_negative(self):
        self.assertAlmostEqual(c_to_f(-40), -40)
