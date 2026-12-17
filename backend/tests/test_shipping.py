import os
import unittest

from app import shipping

DATA = os.path.join(os.path.dirname(__file__), "data", "india_post_rates.xlsx")


class ShippingTests(unittest.TestCase):
    def setUp(self):
        self.rates = {c["country"]: c for c in shipping.parse_rates(open(DATA, "rb").read())}

    def test_matches_sheet_totals_at_1kg(self):
        au = self.rates["Australia"]
        self.assertEqual(shipping.courier_cost(*au["normal"], 1000), 1515)
        self.assertEqual(shipping.courier_cost(*au["speed"], 1000), 1815)

    def test_steps_of_250g(self):
        au = self.rates["Australia"]
        self.assertEqual(shipping.courier_cost(*au["normal"], 250), 1005)
        self.assertEqual(shipping.courier_cost(*au["normal"], 251), 1175)
        self.assertEqual(shipping.courier_cost(*au["normal"], 350), 1175)

    def test_speed_not_running(self):
        self.assertIsNone(self.rates["Afghanistan"]["speed"])
        self.assertIsNotNone(self.rates["Great Britain"]["speed"])

    def test_bad_file(self):
        with self.assertRaises(Exception):
            shipping.parse_rates(b"not an excel file")
