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


class WhereTests(unittest.TestCase):
    def _run(self, reply):
        from unittest import mock
        rates = shipping.parse_rates(open(DATA, "rb").read())
        store = {}
        with mock.patch.object(shipping, "get", return_value={"settings": {}, "couriers": {"India Post": {"countries": rates}}}), \
                mock.patch.object(shipping.db, "get", side_effect=lambda pk, sk: store.get((pk, sk))), \
                mock.patch.object(shipping.db, "put", side_effect=lambda pk, sk, item: store.__setitem__((pk, sk), item)), \
                mock.patch("app.captions.ai_key", return_value="k"), \
                mock.patch("app.http.request", return_value={"content": [{"text": reply}]}):
            return shipping.where("Perth"), store

    def test_maps_place_to_sheet_country_and_caches(self):
        out, store = self._run('{"country": "Australia", "region": "Western Australia", "sure": true}')
        self.assertEqual(out["country"], "Australia")
        self.assertIn(("PLACE", "perth"), store)

    def test_rejects_country_not_on_sheet(self):
        out, store = self._run('{"country": "United Kingdom", "region": "", "sure": true}')
        self.assertEqual(out["country"], "")
        self.assertEqual(store, {})
