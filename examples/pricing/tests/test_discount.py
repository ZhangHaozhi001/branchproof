import unittest

from pricing.discount import final_price


class TestFinalPrice(unittest.TestCase):
    def test_small_order_no_discount(self):
        self.assertEqual(final_price(10), 10.0)


if __name__ == "__main__":
    unittest.main()
