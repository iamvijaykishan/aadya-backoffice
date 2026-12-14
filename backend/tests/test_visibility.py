import copy
import json
import datetime as dt
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("TABLE", "test")
os.environ.setdefault("MEDIA_BUCKET", "test-bucket")

from app import defaults, visibility  # noqa: E402
from app.util import IST  # noqa: E402


class FakeDB:
    def __init__(self):
        self.items = {}

    def get(self, pk, sk):
        v = self.items.get((pk, sk))
        return copy.deepcopy(v) if v else None

    def put(self, pk, sk, data):
        d = copy.deepcopy(data)
        d.update({"pk": pk, "sk": sk})
        self.items[(pk, sk)] = d
        return d

    def query(self, pk, begins=None, between=None):
        return [copy.deepcopy(v) for (p, s), v in sorted(self.items.items()) if p == pk and (not begins or s.startswith(begins))]

    def strip(self, item):
        return {k: v for k, v in item.items() if k != "pk"}


def cfg(**kw):
    c = copy.deepcopy(defaults.VISIBILITY)
    c.update(kw)
    return c


class VisibilityTests(unittest.TestCase):
    def setUp(self):
        self.db = FakeDB()
        p = mock.patch.object(visibility, "db", self.db)
        p.start()
        self.addCleanup(p.stop)

    def test_robots_blocks_only_full_disallow(self):
        txt = "User-agent: *\nDisallow: /cart\n\nUser-agent: GPTBot\nDisallow: /\n\nUser-agent: ClaudeBot\nDisallow: /admin\n"
        self.assertEqual(visibility.robots_blocks(txt), ["GPTBot"])

    def test_product_audit(self):
        prods = [
            {"title": "Maroon cotton blouse", "body_html": "<p>" + "word " * 50 + "</p>", "product_type": "Blouse",
             "images": [{"alt": "front"}], "options": [{"name": "Size"}], "tags": []},
            {"title": "Kalamkari blouse", "body_html": "Nice", "product_type": "", "images": [{"alt": ""}],
             "options": [{"name": "Title"}], "tags": []},
        ]
        a = visibility.audit_products(prods)
        self.assertEqual(a["thin"], ["Kalamkari blouse"])
        self.assertEqual(a["noAlt"], ["Kalamkari blouse"])
        self.assertEqual(a["noSize"], ["Kalamkari blouse"])
        self.assertEqual(a["noFabric"], ["Kalamkari blouse"])

    def test_brand_detected_from_domain_even_if_model_misses_it(self):
        c = cfg(competitors=[{"name": "Kalyan Silks"}])
        s = visibility.summarise_answer(
            "Try Kalyan Silks or the boutique at goaadya.com.", [{"url": "https://www.goaadya.com/collections/x"}],
            {"stores": [{"name": "Kalyan Silks", "position": 1}], "brand_named": False}, c)
        self.assertTrue(s["named"])
        self.assertTrue(s["brandCited"])
        self.assertEqual(s["competitors"], ["Kalyan Silks"])
        self.assertIn("goaadya.com", s["domains"])

    def test_plain_word_aadya_needs_model_confirmation(self):
        s = visibility.summarise_answer("Aadya Textiles in Delhi is popular.", [], {"stores": [{"name": "Aadya Textiles"}],
                                        "brand_named": False}, cfg())
        self.assertFalse(s["named"])

    def test_hindi_tamil_every_other_week_and_cities_monthly(self):
        c = cfg()
        weeks = [dt.datetime(2026, 12, 14, tzinfo=IST) + dt.timedelta(weeks=w) for w in range(8)]
        runs = [visibility.questions_for_run(c, d) for d in weeks]
        weekly_langs = [{q["lang"] for q in r if q.get("rotate") is None} for r in runs]
        self.assertIn({"English", "Malayalam"}, weekly_langs)
        self.assertIn({"English", "Malayalam", "Hindi", "Tamil"}, weekly_langs)
        # Every monthly city question is asked exactly once in any 4 weeks, across the new year too.
        monthly = [q["id"] for q in c["questions"] if q.get("rotate") is not None]
        for i in range(5):
            asked = [q["id"] for r in runs[i:i + 4] for q in r if q.get("rotate") is not None]
            self.assertEqual(sorted(asked), sorted(monthly))
        cities = {q["city"] for q in c["questions"]}
        self.assertTrue({"Thiruvananthapuram", "Kasaragod", "Coimbatore", "Madurai", "Kerala", "Tamil Nadu"} <= cities)
        self.assertEqual(len(visibility.questions_for_run(c, weeks[1], force_all=True)) - len(runs[1]) >= 0, True)

    def test_international_questions_search_from_that_country(self):
        c = cfg()
        self.assertEqual(visibility._location(c, "UAE"), {"country": "AE", "timezone": "Asia/Dubai"})
        self.assertEqual(visibility._location(c, "Kochi")["country"], "IN")
        intl = [q for q in c["questions"] if q["city"] in ("Australia", "United Kingdom", "UAE")]
        self.assertEqual(len(intl), 5)
        self.assertTrue(all(q.get("rotate") is None for q in intl))   # weekly

    def test_state_wide_questions_set_only_the_region(self):
        c = cfg()
        self.assertNotIn("city", visibility._location(c, "Kerala"))
        self.assertEqual(visibility._location(c, "Madurai")["region"], "Tamil Nadu")

    def run_with(self, answers_by_engine, cap=15):
        c = cfg(monthlyCapUsd=cap, competitors=[{"name": "Kalyan Silks"}],
                questions=[defaults.VISIBILITY["questions"][0], defaults.VISIBILITY["questions"][6]])
        c["profile"]["focusCities"] = ["Kochi", "Chennai"]
        keys = {"claude": "k", "openai": "", "gemini": ""}

        def ask(q, cf, key):
            text, srcs = answers_by_engine(q)
            return text, srcs, 0.02, "claude-haiku-4-5"

        def analyse(answer, sources, q, cf, key):
            named = "AADYA" in answer
            return {"stores": [{"name": "Kalyan Silks"}] + ([{"name": "AADYA"}] if named else []),
                    "brand_named": named, "brand_position": 2 if named else None}, 0.001

        with mock.patch.object(visibility.config, "get", return_value=c), \
                mock.patch.object(visibility, "engine_keys", return_value=keys), \
                mock.patch.dict(visibility.ASK, {"claude": ask}), \
                mock.patch.object(visibility, "analyse", analyse):
            run = visibility.start_run("manual", force_all=True)
            out = visibility.work(seconds=600)
            fixes = visibility.build_fixes(audit={"findings": []})
        return run, out, fixes, c

    def test_full_run_scores_and_fixes(self):
        def answers(q):
            if q["city"] == "Kochi":
                return "Kalyan Silks and AADYA Boutique are good.", [{"url": "https://justdial.com/a"}]
            return "Kalyan Silks delivers to Chennai.", [{"url": "https://www.justdial.com/b"}]
        run, out, fixes, c = self.run_with(answers)
        self.assertEqual(run["total"], 2)
        final = self.db.get("VISRUN", run["id"])
        self.assertEqual(final["status"], "done")
        summ = final["summary"]
        self.assertEqual(summ["overall"]["named"], 1)
        self.assertEqual(summ["overall"]["rate"], 0.5)
        self.assertEqual(summ["city"]["Chennai"]["named"], 0)
        self.assertEqual(summ["competitors"][0]["name"], "Kalyan Silks")
        self.assertAlmostEqual(final["costUsd"], 0.042, places=3)
        ids = [f["id"] for f in fixes]
        self.assertIn("content-delivery-page", ids)   # places outside Kochi share one delivery page
        self.assertNotIn("content-readymade-blouses-kochi", ids)
        # Justdial was cited with AADYA in the Kochi answer, so no listing fix.
        self.assertFalse(any(i.startswith("source-justdial") for i in ids))

    def test_budget_stops_run(self):
        self.db.put("CONFIG", "visspend", {"month": dt.datetime.now(IST).strftime("%Y-%m"), "usd": 14.99})

        def answers(q):
            return "Kalyan Silks.", []
        run, out, fixes, c = self.run_with(answers, cap=15)
        final = self.db.get("VISRUN", run["id"])
        self.assertEqual(final["status"], "done")
        self.assertEqual(final["done"], 1)  # second question stopped by the cap
        self.assertTrue(any("budget" in e for e in final["errors"]))

    def test_listing_fix_when_competitors_cited_and_not_aadya(self):
        def answers(q):
            return "Kalyan Silks is best.", [{"url": "https://www.justdial.com/x"}]
        run, out, fixes, c = self.run_with(answers)
        lst = [f for f in fixes if f["id"] == "source-justdial.com"]
        self.assertEqual(len(lst), 1)
        self.assertEqual(lst[0]["type"], "listing")
        self.assertEqual(fixes[0]["status"], "open")

    def test_weekly_due_once_per_day(self):
        c = cfg()
        sun = dt.datetime(2026, 12, 20, 2, 0, tzinfo=IST)
        self.assertTrue(visibility.weekly_due(c, sun))
        self.assertFalse(visibility.weekly_due(c, sun - dt.timedelta(days=1)))
        self.db.put("VISRUN", "2026-12-20T0200", {"status": "done"})
        self.assertFalse(visibility.weekly_due(c, sun))


if __name__ == "__main__":
    unittest.main()


class DraftTests(unittest.TestCase):
    def setUp(self):
        from app import drafts
        self.drafts = drafts
        self.db = FakeDB()
        for mod in (visibility, drafts):
            p = mock.patch.object(mod, "db", self.db)
            p.start()
            self.addCleanup(p.stop)
        self.cfg = cfg()
        p = mock.patch.object(drafts.config, "get", return_value=self.cfg)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(visibility.config, "get", return_value=self.cfg)
        p.start()
        self.addCleanup(p.stop)

    def fixes(self, fx):
        return mock.patch.object(visibility, "build_fixes", return_value=fx)

    def test_content_page_draft_apply_and_undo(self):
        fx = [{"id": "content-readymade-blouses-tamil-nadu", "type": "content", "title": "Not named", "product": "Readymade blouses",
               "place": "Tamil Nadu", "cities": ["Madurai"], "langs": ["English", "Tamil"], "questions": ["q"]}]
        ai = {"title": "Readymade Blouses with Delivery to Tamil Nadu", "meta": "m", "html": "<h2>Hi</h2>"}
        with self.fixes(fx), mock.patch.object(self.drafts, "_ai", return_value=ai) as m:
            d = self.drafts.draft(fx[0]["id"])
        self.assertIn("Tamil", m.call_args[0][0])  # local-language section asked for
        self.assertEqual(d["kind"], "page")
        self.assertEqual(d["handle"], "readymade-blouses-with-delivery-to-tamil-nadu")
        with mock.patch.object(self.drafts.shopify, "create_page", return_value={"id": "gid://shopify/Page/1", "handle": "h"}) as cp:
            d = self.drafts.apply(fx[0]["id"])
        cp.assert_called_once()
        self.assertEqual(d["status"], "applied")
        with self.assertRaises(visibility.ApiError):
            self.drafts.apply(fx[0]["id"])  # no duplicate page
        with mock.patch.object(self.drafts.shopify, "delete_page") as dp:
            d = self.drafts.undo(fx[0]["id"])
        dp.assert_called_once_with("gid://shopify/Page/1")
        self.assertEqual(d["status"], "undone")

    def test_descriptions_keep_previous_text_for_undo(self):
        fx = [{"id": "audit-thin", "type": "store", "title": "t", "check": "thin"}]
        prods = [{"id": 11, "title": "Silk blouse", "body_html": "Nice", "options": [], "variants": [{"price": "999"}]},
                 {"id": 12, "title": "Long", "body_html": "word " * 60}]
        with self.fixes(fx), mock.patch.object(self.drafts, "_public_products", return_value=prods), \
                mock.patch.object(self.drafts, "_ai", return_value=[{"id": "11", "html": "<p>New</p>"}]):
            d = self.drafts.draft("audit-thin")
        self.assertEqual([i["id"] for i in d["items"]], ["11"])
        with mock.patch.object(self.drafts.shopify, "product_description", return_value="Nice"), \
                mock.patch.object(self.drafts.shopify, "set_product_description") as sp:
            d = self.drafts.apply("audit-thin")
        sp.assert_called_once_with("gid://shopify/Product/11", "<p>New</p>")
        self.assertEqual(d["applied"]["products"]["11"]["before"], "Nice")
        with mock.patch.object(self.drafts.shopify, "set_product_description") as sp:
            self.drafts.undo("audit-thin")
        sp.assert_called_once_with("gid://shopify/Product/11", "Nice")

    def test_alts_only_fill_missing(self):
        fx = [{"id": "audit-alt", "type": "store", "title": "t", "check": "alt"}]
        prods = [{"id": 5, "title": "Samudri | Navy Ajrakh Blouse", "images": [{"alt": ""}, {"alt": "kept"}, {"alt": None}]}]
        with self.fixes(fx), mock.patch.object(self.drafts, "_public_products", return_value=prods):
            d = self.drafts.draft("audit-alt")
        self.assertEqual(d["items"][0]["missing"], 2)
        media = [{"id": "m1", "alt": ""}, {"id": "m2", "alt": "kept"}, {"id": "m3", "alt": ""}]
        with mock.patch.object(self.drafts.shopify, "product_images", return_value=media), \
                mock.patch.object(self.drafts.shopify, "set_alts") as sa:
            d = self.drafts.apply("audit-alt")
        sa.assert_called_once_with([{"id": "m1", "alt": "Samudri, Navy Ajrakh Blouse"},
                                    {"id": "m3", "alt": "Samudri, Navy Ajrakh Blouse, view 3"}])
        self.assertEqual(d["status"], "applied")

    def test_store_markup_uses_profile_facts(self):
        fx = [{"id": "audit-orgschema", "type": "store", "title": "t", "check": "orgschema"}]
        with self.fixes(fx):
            d = self.drafts.draft("audit-orgschema")
        self.assertEqual(d["kind"], "snippet")
        self.assertIn("ClothingStore", d["code"])
        self.assertIn("Tripunithura", d["code"])
        self.assertIn("+918848653302", d["code"])
        with self.assertRaises(visibility.ApiError):
            self.drafts.apply("audit-orgschema")  # snippets are pasted by hand


class RematchTests(unittest.TestCase):
    def test_new_competitor_found_in_saved_answer(self):
        c = cfg(competitors=[{"name": "Binks", "aliases": []}, {"name": "The Blouse House", "aliases": []}])
        item = {"answer": "Try Binks online or The Blouse House in Kochi.", "sources": [], "stores": ["Binks", "The Blouse House"],
                "named": False, "competitors": []}
        self.assertEqual(visibility.rematch(item, c)["competitors"], ["Binks", "The Blouse House"])


class LocalScriptTests(unittest.TestCase):
    def test_mixed_scripts_rejected(self):
        from app import drafts
        good = "<p>" + "தமிழ்நாட்டில் இலவச டெலிவரி " * 5 + "</p>"
        self.assertEqual(drafts.clean_local(good, "Tamil"), good)
        self.assertIsNone(drafts.clean_local("<h1>배송</h1>" + good, "Tamil"))
        self.assertIsNone(drafts.clean_local(good.replace("இலவச", "ছাড"), "Tamil"))
        self.assertIsNone(drafts.clean_local("<p>" + "தமிழ் " * 30, "Tamil"))   # cut off


class AltTextFactsTests(unittest.TestCase):
    def test_alt_counts_from_shopify(self):
        from app import shopify
        page = {"products": {"nodes": [
            {"title": "A", "totalInventory": 3, "media": {"nodes": [{"alt": "front"}, {"alt": ""}]}},
            {"title": "B", "totalInventory": 0, "media": {"nodes": [{"alt": "x"}, {}]}},
        ], "pageInfo": {"hasNextPage": False, "endCursor": None}}}
        with mock.patch.object(shopify, "gql", return_value=page):
            r = shopify.missing_alt_text()
        self.assertEqual(r["checked"], 2)
        self.assertEqual(r["missing"], [{"title": "A", "stock": 3, "images": 2, "noAlt": 1}])

    def test_public_feed_never_reports_missing_alt(self):
        from app import visibility
        feed = json.dumps({"products": [{"title": "P", "handle": "p", "body_html": "x " * 60,
                                         "images": [{"src": "a.jpg"}], "options": [{"name": "Size"}],
                                         "product_type": "Blouse", "tags": ["cotton"]}]})
        def fake_get(url, timeout=10):
            return (200, feed) if "products.json" in url else (404, "")
        cfg = {"profile": {"website": "https://example.com"}}
        with mock.patch.object(visibility, "_get", fake_get), mock.patch.object(visibility, "_shopify_ok", return_value=False), \
                mock.patch.object(visibility.db, "put"):
            out = visibility.run_audit(cfg)
        self.assertNotIn("alt", [f["id"] for f in out["findings"]])
        self.assertTrue(any("alt text" in n for n in out["notChecked"]))


class SizeCheckTests(unittest.TestCase):
    def test_sarees_are_free_size(self):
        r = visibility.audit_products([
            {"title": "Peach Mul Cotton Saree", "product_type": "Sarees", "options": [{"name": "Title"}]},
            {"title": "Kurti material", "product_type": "Unstitched", "options": []},
            {"title": "Red Silk Blouse", "product_type": "Blouses", "options": [{"name": "Color"}]},
        ])
        self.assertEqual(r["noSize"], ["Red Silk Blouse"])
