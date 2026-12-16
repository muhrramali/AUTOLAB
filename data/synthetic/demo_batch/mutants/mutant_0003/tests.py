import unittest
from student import tau, charge_time

class TestRC(unittest.TestCase):
    def test_tau(self):
        self.assertAlmostEqual(tau(10000, 100e-6), 1.0)
    def test_charge(self):
        self.assertAlmostEqual(charge_time(1000, 1e-3), 5.0)
        self.assertAlmostEqual(charge_time(1000, 1e-3, 3), 3.0)
