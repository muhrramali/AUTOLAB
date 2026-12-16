import unittest

from student import voltage_divider


class TestVDiv(unittest.TestCase):
    def test_equal_resistors(self):
        self.assertAlmostEqual(voltage_divider(12, 10000, 10000), 6.0)

    def test_asymmetric(self):
        self.assertAlmostEqual(voltage_divider(9, 8000, 1000), 1.0)

    def test_bottom_short(self):
        self.assertAlmostEqual(voltage_divider(5, 1000, 0), 0.0)

    def test_negative_supply(self):
        self.assertAlmostEqual(voltage_divider(-3, 100, 100), -1.5)


if __name__ == "__main__":
    unittest.main()
