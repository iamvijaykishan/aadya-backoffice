import datetime as dt
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ.setdefault("TABLE", "test")
os.environ.setdefault("MEDIA_BUCKET", "test-bucket")

from app import defaults, roster, social  # noqa: E402
from app.util import IST  # noqa: E402

MON = dt.date(2026, 12, 14)


class RosterTests(unittest.TestCase):
    def gen(self, **kw):
        return roster.generate(MON, defaults.STAFF, defaults.SITES, defaults.RULES, **kw)

    def test_normal_week_meets_minimums_without_moves(self):
        plan = self.gen()
        self.assertEqual(plan["warnings"], [])
        self.assertEqual(plan["travelCost"], 0)
        sat = plan["days"]["2026-12-19"]["sites"]
        self.assertEqual(len(sat["TS"]), 3)
        self.assertEqual(len(sat["PN"]), 2)
        self.assertEqual(sat["WH"], ["arsha"])
        self.assertEqual(plan["days"]["2026-12-20"]["sites"], {})  # Sunday closed

    def test_leave_at_ponnurunni_pulls_cover_from_temple_street(self):
        plan = self.gen(leaves=[{"staffId": "raji", "from": "2026-12-15", "to": "2026-12-15"}])
        tue = plan["days"]["2026-12-15"]
        self.assertEqual(len(tue["sites"]["PN"]), 2)
        self.assertNotIn("anjali", tue["sites"]["PN"])  # fixed site
        self.assertEqual(plan["travelCost"], 400)
        self.assertEqual(tue["off"]["raji"], "leave")

    def test_shortage_is_reported(self):
        lv = [{"staffId": p, "from": "2026-12-16", "to": "2026-12-16"} for p in ("raji", "sangamitra", "priya")]
        plan = self.gen(leaves=lv)
        self.assertTrue(any(w["date"] == "2026-12-16" for w in plan["warnings"]))

    def test_open_sunday_and_festive(self):
        marks = {"2026-12-20#ALL": "openSunday", "2026-12-19#ALL": "festive"}
        plan = self.gen(day_marks=marks)
        sun = plan["days"]["2026-12-20"]
        self.assertEqual(len(sun["sites"]["TS"]), 2)
        self.assertNotIn("WH", sun["sites"])
        self.assertTrue(plan["sundayWorkers"])
        sat = plan["days"]["2026-12-19"]
        self.assertTrue(any(w["date"] == "2026-12-19" for w in plan["warnings"]))  # 3+3 needed, 5 sales staff

    def test_pinned_choice_is_kept(self):
        plan = self.gen(pinned={"2026-12-17": {"priya": "PN"}})
        self.assertIn("priya", plan["days"]["2026-12-17"]["sites"]["PN"])

    def test_travel_cost_configurable(self):
        rules = json.loads(json.dumps(defaults.RULES))
        rules["travel"][0]["cost"] = 250
        plan = roster.generate(MON, defaults.STAFF, defaults.SITES, rules,
                               leaves=[{"staffId": "raji", "from": "2026-12-15", "to": "2026-12-15"}])
        self.assertEqual(plan["travelCost"], 250)

    def test_messages(self):
        plan = self.gen(leaves=[{"staffId": "raji", "from": "2026-12-15", "to": "2026-12-15"}])
        msgs = roster.staff_messages(plan, defaults.STAFF, defaults.SITES)
        self.assertIn("Tue 15 Dec: Leave", msgs["raji"])
        text = roster.summary_text(plan, defaults.STAFF, defaults.SITES)
        self.assertNotIn("\n", text)
        self.assertIn("Tue 15: Temple Street Anjali", text)
        self.assertIn("Off Raji (leave)", text)

    def test_wati_clean(self):
        from app import wati
        self.assertEqual(wati.clean("Fix the\n\nmusic    please"), "Fix the music please")
        self.assertEqual(wati.clean(""), "-")


class AutopilotTests(unittest.TestCase):
    def test_plan_spreads_one_per_day_at_best_hour(self):
        grid, _ = social.best_times([], None)
        reels = [{"id": f"r{i}", "status": "approved", "mode": "auto", "order": i} for i in range(3)]
        now = dt.datetime(2026, 12, 14, 10, 0, tzinfo=IST)
        out = social.plan_autopilot(reels, defaults.SOCIAL, grid, now)
        self.assertEqual(out["r0"]["slotAt"], "2026-12-14T19:00:00+05:30")
        self.assertEqual(out["r1"]["slotAt"], "2026-12-15T19:00:00+05:30")
        self.assertEqual(out["r2"]["slotAt"], "2026-12-16T19:00:00+05:30")

    def test_fixed_reel_takes_the_day(self):
        grid, _ = social.best_times([], None)
        reels = [{"id": "f", "status": "approved", "mode": "fixed", "fixedAt": "2026-12-14T20:00:00+05:30", "order": 1},
                 {"id": "a", "status": "approved", "mode": "auto", "order": 2}]
        now = dt.datetime(2026, 12, 14, 10, 0, tzinfo=IST)
        out = social.plan_autopilot(reels, defaults.SOCIAL, grid, now)
        self.assertEqual(out["a"]["slotAt"][:10], "2026-12-15")

    def test_late_in_day_moves_to_tomorrow(self):
        grid, _ = social.best_times([], None)
        now = dt.datetime(2026, 12, 14, 21, 45, tzinfo=IST)
        out = social.plan_autopilot([{"id": "a", "status": "approved", "mode": "auto"}], defaults.SOCIAL, grid, now)
        self.assertEqual(out["a"]["slotAt"][:10], "2026-12-15")

    def test_best_times_from_insights(self):
        data = [{"end_time": "2026-12-10T08:00:00+0000", "value": {"6": 900, "7": 100}}]
        grid, n = social.best_times(data, 1000)
        self.assertEqual(n, 1)
        # 06:00 PT on 9 Dec + 13h30 -> 19:30 IST 9 Dec (Wednesday)
        self.assertAlmostEqual(grid[(2, 19)], 0.9)

    def test_quick_refresh_rules(self):
        now = dt.datetime(2026, 12, 14, 10, tzinfo=IST)
        r = {"status": "published", "publishedAt": "2026-10-01T19:00:00+05:30", "reposts": 0}
        self.assertTrue(social.quick_refresh_ok(r, now)[0])
        r["reposts"] = 2
        self.assertFalse(social.quick_refresh_ok(r, now)[0])
        r = {"status": "published", "publishedAt": "2026-12-01T19:00:00+05:30"}
        self.assertFalse(social.quick_refresh_ok(r, now)[0])


class FakeTable:
    def __init__(self):
        self.items = {}

    def get_item(self, Key):
        it = self.items.get((Key["pk"], Key["sk"]))
        return {"Item": dict(it)} if it else {}

    def put_item(self, Item):
        self.items[(Item["pk"], Item["sk"])] = dict(Item)

    def delete_item(self, Key):
        self.items.pop((Key["pk"], Key["sk"]), None)

    def query(self, KeyConditionExpression, **_):
        exp = KeyConditionExpression
        vals = self._flatten(exp)
        pk = vals["pk"]
        out = [dict(v) for (p, s), v in sorted(self.items.items()) if p == pk and self._sk_ok(s, vals)]
        return {"Items": out}

    def _flatten(self, exp, acc=None):
        acc = acc if acc is not None else {}
        name = type(exp).__name__
        if name == "And":
            for e in exp._values:
                self._flatten(e, acc)
        else:
            key = exp._values[0].name
            if name == "Equals":
                acc[key] = exp._values[1]
            elif name == "BeginsWith":
                acc["begins"] = exp._values[1]
            elif name == "Between":
                acc["between"] = (exp._values[1], exp._values[2])
        return acc

    def _sk_ok(self, s, vals):
        if "begins" in vals and not s.startswith(vals["begins"]):
            return False
        if "between" in vals and not (vals["between"][0] <= s <= vals["between"][1]):
            return False
        return True


SECRETS = {"session": {"key": "x" * 32}, "meta": {}, "google": {}, "wati": {}, "ai": {}}


class ApiTests(unittest.TestCase):
    def setUp(self):
        from app import api, auth, db, secretstore
        self.api, self.auth = api, auth
        db._table = FakeTable()
        self.p = mock.patch.object(secretstore, "get", side_effect=lambda n, f=None: SECRETS[n] if f is None else SECRETS[n].get(f, ""))
        self.p.start()
        os.environ.pop("ORIGIN_SECRET", None)
        from app import config
        config.ensure_seeded()
        self.cookie = auth.session_cookie({"email": "aadyatrends4u@gmail.com", "name": "AADYA"}).split(";")[0]

    def tearDown(self):
        self.p.stop()

    def call(self, method, path, body=None, auth=True, qs=None):
        ev = {"rawPath": path, "requestContext": {"http": {"method": method}}, "headers": {"host": "x.cloudfront.net"},
              "queryStringParameters": qs or {}, "body": json.dumps(body) if body is not None else None,
              "cookies": [self.cookie] if auth else []}
        r = self.api.handler(ev, None)
        return r["statusCode"], json.loads(r["body"])

    def test_requires_login(self):
        st, b = self.call("GET", "/api/staff", auth=False)
        self.assertEqual(st, 401)

    def test_public_config(self):
        st, b = self.call("GET", "/api/public-config", auth=False)
        self.assertEqual(st, 200)
        self.assertEqual(b["appName"], "AADYA")

    def test_roster_flow(self):
        st, staff = self.call("GET", "/api/staff")
        self.assertEqual(len(staff), 6)
        st, lv = self.call("POST", "/api/leaves", {"staffId": "raji", "from": "2026-12-15"})
        self.assertEqual(st, 200)
        st, plan = self.call("GET", "/api/roster/2026-12-16")
        self.assertEqual(plan["weekStart"], "2026-12-14")
        self.assertEqual(plan["travelCost"], 400)
        st, plan = self.call("PUT", "/api/roster/2026-12-14/pin", {"date": "2026-12-17", "staffId": "priya", "site": "PN"})
        self.assertIn("priya", plan["days"]["2026-12-17"]["sites"]["PN"])
        st, pub = self.call("POST", "/api/roster/2026-12-14/publish", {"sendWhatsApp": False})
        self.assertEqual(pub["status"], "published")
        st, rules = self.call("PUT", "/api/config/rules", {"travel": [{"a": "TS", "b": "PN", "cost": 300}]})
        self.assertEqual(rules["travel"][0]["cost"], 300)

    def test_day_marks_and_sites(self):
        st, d = self.call("PUT", "/api/days", {"date": "2026-12-19", "to": "2026-12-20", "type": "festive"})
        self.assertEqual(len(d), 2)
        st, ds = self.call("GET", "/api/days", qs={"from": "2026-12-14", "to": "2026-12-20"})
        self.assertEqual(len(ds), 2)

    def test_reel_pipeline(self):
        from app import social as soc
        fake = FakeS3()
        with mock.patch.object(soc, "upload_url", return_value="https://put"), \
             mock.patch.object(soc, "head", return_value={"ContentLength": 1000}), \
             mock.patch.object(soc, "s3", return_value=fake), \
             mock.patch.object(soc, "download_url", return_value="https://get"):
            st, up = self.call("POST", "/api/reels/upload-url", {"filename": "Kaajal.mp4", "size": 1000})
            rid = up["id"]
            self.assertTrue(up["key"].startswith("1-inbox/kaajal"))
            fake.objects[up["key"]] = 1000
            st, r = self.call("POST", f"/api/reels/{rid}/confirm")
            self.assertEqual(r["status"], "review")
            self.assertEqual(r["videoKey"], "2-review/kaajal-v1.mp4")
            st, r = self.call("PATCH", f"/api/reels/{rid}", {"code": "SFB-1", "price": "900", "link": "goaadya.com/kaajal"})
            st, r = self.call("POST", f"/api/reels/{rid}/reject", {})
            self.assertEqual(st, 400)
            st, r = self.call("POST", f"/api/reels/{rid}/reject", {"reasons": ["Audio"], "note": "Fix music"})
            self.assertEqual(r["status"], "rejected")
            self.assertEqual(r["videoKey"], "3-rejected/kaajal-v1.mp4")
            st, link = self.call("GET", "/api/editor-link")
            tok = link["url"].rsplit("/", 1)[1]
            st, ed = self.call("GET", f"/api/editor/{tok}", auth=False)
            self.assertEqual(len(ed["rework"]), 1)
            st, u = self.call("POST", f"/api/editor/{tok}/upload-url", {"reelId": rid}, auth=False)
            self.assertEqual((u["version"], u["key"]), (2, "2-review/kaajal-v2.mp4"))
            st, r = self.call("POST", f"/api/editor/{tok}/confirm", {"id": rid, "key": u["key"], "version": 2}, auth=False)
            self.assertEqual((r["status"], r["version"]), ("review", 2))
            st, r = self.call("POST", f"/api/reels/{rid}/approve")
            self.assertEqual(r["status"], "approved")
            self.assertEqual(r["videoKey"], "4-approved/kaajal-v2.mp4")
            self.assertIn("₹900", r["caption"])
            self.assertTrue(r.get("slotAt"))
            st, cal = self.call("GET", "/api/calendar", qs={"from": r["slotAt"][:10], "to": r["slotAt"][:10]})
            self.assertEqual(len(cal), 1)
            st, bad = self.call("GET", "/api/editor/nope", auth=False)
            self.assertEqual(st, 403)


    def test_inbox_pickup(self):
        from app import social as soc
        fake = FakeS3({"1-inbox/2026-11-21/reel-01.mp4": 5000, "1-inbox/2026-11-21/notes.txt": 10,
                       "1-inbox/big.mp4": 400 * 1024 * 1024})
        with mock.patch.object(soc, "s3", return_value=fake):
            added = soc.ingest_inbox({"facebook": True})
            self.assertEqual(len(added), 2)
            keys = sorted(r["videoKey"] for r in added)
            self.assertEqual(keys, ["2-review/2026-11-21-reel-01-v1.mp4", "2-review/big-v1.mp4"])
            self.assertTrue(next(r for r in added if r["slug"] == "big")["tooBig"])
            self.assertEqual(soc.ingest_inbox({}), [])  # nothing new the second time
            fake.objects["1-inbox/new-one.mp4"] = 10
            st, b = self.call("GET", "/api/reels/inbox-status")
            self.assertEqual(b["waiting"], 1)
            st, b = self.call("POST", "/api/reels/check-inbox")
            self.assertEqual((st, b["added"]), (200, 1))
            self.assertIn("1-inbox/2026-11-21/notes.txt", fake.objects)

    def test_igstats_and_grid(self):
        from app import meta, social as soc
        with mock.patch.object(meta, "account", return_value={"username": "gotoaadya", "followers": 29130, "posts": 900, "picture": None}) as acc, \
             mock.patch.object(meta, "recent_media", return_value=[{"id": "1", "thumb": "https://t", "permalink": "p", "at": "x", "type": "REELS"}]), \
             mock.patch.object(soc, "s3", return_value=FakeS3()):
            st, b = self.call("GET", "/api/igstats")
            self.assertEqual((st, b["followers"]), (200, 29130))
            st, b = self.call("GET", "/api/igstats")
            self.assertEqual(acc.call_count, 1)  # cached for an hour
            st, g = self.call("GET", "/api/grid-preview")
            self.assertEqual((len(g["posts"]), g["upcoming"]), (1, []))
        from app import captions
        with mock.patch.object(soc, "s3", return_value=FakeS3({"1-inbox/x.mp4": 10})):
            r = soc.ingest_inbox({})[0]
            st, c = self.call("POST", f"/api/reels/{r['id']}/caption", {"title": "Kaajal blouse", "price": "999"})
            self.assertIn("₹999", c["caption"])

    def test_mark_posted(self):
        from app import social as soc
        fake = FakeS3({"1-inbox/old-reel.mp4": 5000})
        with mock.patch.object(soc, "s3", return_value=fake):
            r = soc.ingest_inbox({})[0]
            st, b = self.call("POST", f"/api/reels/{r['id']}/mark-posted", {})
            self.assertEqual((st, b["status"], b["postedOutside"]), (200, "published", True))
            self.assertTrue(b["videoKey"].startswith("5-published/") and b["videoKey"].endswith("-old-reel.mp4"))
            self.assertIn(b["videoKey"], fake.objects)
            st, b = self.call("POST", f"/api/reels/{r['id']}/mark-posted", {})
            self.assertEqual(st, 400)


class FakeS3:
    def __init__(self, objects=None):
        self.objects = dict(objects or {})

    def copy_object(self, Bucket, Key, CopySource, **_):
        self.objects[Key] = self.objects.get(CopySource["Key"], 1)

    def delete_object(self, Bucket, Key):
        self.objects.pop(Key, None)

    def list_objects_v2(self, Bucket, Prefix, **_):
        return {"Contents": [{"Key": k, "Size": v} for k, v in sorted(self.objects.items()) if k.startswith(Prefix)],
                "IsTruncated": False}


if __name__ == "__main__":
    unittest.main()



class CaptionTests(unittest.TestCase):
    def social(self, until="2027-01-07"):
        s = json.loads(json.dumps(defaults.SOCIAL))
        s["captionBlocks"]["offerUntil"] = until
        return s

    def test_full_caption_and_offer_expiry(self):
        from app import captions
        reel = {"title": "Banarasi Silk Stripe Blouse", "price": "1299", "sizes": "32–38", "shades": "9",
                "aiParts": {"hook": "✨ 9 Gorgeous Shades ✨", "description": "Elevate your saree look ❤️",
                            "bullets": ["Ready to wear"], "hashtags": ["#BanarasiSilkBlouse"]}}
        c = captions.template_caption(reel, self.social(), on_date="2026-12-20")
        for bit in ("✨ 9 Gorgeous Shades ✨", "🌸 Available in 9 beautiful shades", "🌸 Sizes: 32–38", "🌸 Price: ₹1299",
                    "15% OFF", "Shop online: www.goaadya.com", "+91 8891697205", "Ponnurunni, Vyttila",
                    "Made to Fit", "#AADYA", "#BanarasiSilkBlouse"):
            self.assertIn(bit, c)
        late = captions.template_caption(reel, self.social(), on_date="2027-01-08")
        self.assertNotIn("15% OFF", late)
        self.assertNotIn("15% OFF", captions.strip_expired_offer(c, self.social("2026-12-01")))
        self.assertIn("15% OFF", captions.strip_expired_offer(c, self.social()))
        store = captions.template_caption({**reel, "storeOnly": True}, self.social(), on_date="2026-12-20")
        self.assertIn("in-store only", store)
        self.assertNotIn("Shop online", store)
        self.assertEqual(captions.banned_words("the cheapest blouse", self.social()), ["cheapest"])

    def test_fetch_product(self):
        from app import captions
        prod = {"product": {"title": "Kaajal Ajrak Blouse", "body_html": "<p>Soft cotton.</p><p>Fits well</p>", "product_type": "Blouse",
                            "options": [{"name": "Size", "values": ["32", "34", "36", "38"]}, {"name": "Color", "values": ["Red", "Blue"]}],
                            "variants": [{"price": "1299.00", "sku": "KAJ-1"}, {"price": "1399.00", "sku": "KAJ-2"}]}}
        with mock.patch.object(captions, "request", return_value=prod):
            p = captions.fetch_product("https://goaadya.com/products/kaajal-ajrak?variant=1")
        self.assertEqual((p["title"], p["price"], p["code"], p["sizes"], p["shades"]), ("Kaajal Ajrak Blouse", "1299", "KAJ-1", "32–38", "2"))
        with self.assertRaises(Exception):
            captions.fetch_product("https://evil.com/products/x")


    def test_ai_caption_checks_and_reworded_offer_expiry(self):
        from app import captions
        reel = {"title": "Multicolour blouse", "sizes": "32–38", "notes": "golden detailing"}
        ai_text = "✨ Look fabulous instantly ✨\n\n🔥 FLAT 15% OFF – YEAR-END SALE\n📅 Offer valid till 7th January 2027\n\n#AADYA #DesignerBlouse"
        with mock.patch.object(captions.secretstore, "get", return_value={"api_key": "sk-ant-k"}), \
             mock.patch.object(captions, "request", return_value={"content": [{"text": ai_text}]}) as req:
            text, added = captions.ai_caption(reel, self.social())
        prompt = req.call_args.kwargs["json_body"]["messages"][0]["content"]
        self.assertIn("Made to Move", prompt)          # learns from the examples
        self.assertIn("golden detailing", prompt)
        self.assertIn("8891697205", text)               # contact added back
        self.assertIn("goaadya.com", text)
        self.assertIn("#GoAadya", text)
        self.assertEqual(sorted(set(added)), ["WhatsApp and stores", "hashtags", "website"])
        gone = captions.strip_expired_offer(text, self.social(), on_date="2027-01-08")
        self.assertNotIn("15%", gone)
        self.assertNotIn("January 2027", gone)
        self.assertIn("Look fabulous", gone)
        store_text, _ = captions.ensure_required("Nice blouse 8891697205 Tripunithura Ponnurunni 15% #AADYA #GoAadya #ReadymadeBlouse", {"storeOnly": True}, self.social())
        self.assertNotIn("goaadya.com", store_text)

    def test_ai_key_any_name(self):
        from app import captions
        for d in ({"api-key": "sk-ant-1"}, {"api_key": "sk-ant-1"}, {"AADYA-Publisher": "sk-ant-1"}):
            with mock.patch.object(captions.secretstore, "get", return_value=d):
                self.assertEqual(captions.ai_key(), "sk-ant-1")
        with mock.patch.object(captions.secretstore, "get", return_value={"api_key": ""}):
            self.assertFalse(captions.ai_available())

    def test_file_titles_never_posted(self):
        from app import captions
        for t in ("2026 11 21 reel 01", "reel 3", "IMG_4432", "VID-20261121", "final v2", "x", "", "2026-11-28 01"):
            self.assertTrue(captions.is_file_title(t), t)
        for t in ("Banarasi Silk Stripe Blouse", "Kaajal Ajrak StretchFit blouse", "Multicolour readymade blouse"):
            self.assertFalse(captions.is_file_title(t), t)
        c = captions.template_caption({"title": "2026 11 21 reel 01", "sizes": "32–38"}, self.social(), on_date="2026-12-20")
        self.assertNotIn("reel 01", c)
        self.assertEqual(captions.youtube_title({"title": "2026 11 21 reel 01", "caption": "✨ Look fabulous instantly ✨\nmore"}), "Look fabulous instantly #Shorts")
        self.assertEqual(captions.youtube_title({"title": "Banarasi blouse"}), "Banarasi blouse #Shorts")


class GoogleTests(unittest.TestCase):
    def test_clip_job_and_window(self):
        from app import clips
        job = clips.job_settings("b", "4-approved/x-v1.mp4", "2026-12-14-banarasi", 4)
        clip = job["Inputs"][0]["InputClippings"][0]
        self.assertEqual((clip["StartTimecode"], clip["EndTimecode"]), ("00:00:04:00", "00:00:34:00"))
        self.assertEqual(job["OutputGroups"][0]["Outputs"][0]["ContainerSettings"]["Mp4Settings"]["MoovPlacement"], "PROGRESSIVE_DOWNLOAD")
        self.assertTrue(job["OutputGroups"][0]["OutputGroupSettings"]["FileGroupSettings"]["Destination"].startswith("s3://b/7-google/"))
        fake = mock.Mock()
        fake.create_job.return_value = {"Job": {"Id": "j1"}}
        with mock.patch.object(clips, "mc", return_value=fake), mock.patch.dict(os.environ, {"MC_ROLE": "arn:role"}):
            c = clips.start({"id": "r1", "title": "Banarasi Silk Blouse", "videoKey": "4-approved/a.mp4", "durationSec": 20}, "b", 10)
        self.assertEqual((c["start"], c["end"]), (0, 20))           # short reel: window stays inside the video
        self.assertTrue(c["videoKey"].startswith("7-google/") and c["videoKey"].endswith("-banarasi-silk-blouse-google.mp4"))
        fake.get_job.return_value = {"Job": {"Status": "COMPLETE", "OutputGroupDetails": []}}
        with mock.patch.object(clips, "mc", return_value=fake):
            self.assertEqual(clips.poll(c)["state"], "ready")
        fake.get_job.return_value = {"Job": {"Status": "ERROR", "ErrorMessage": "bad input"}}
        with mock.patch.object(clips, "mc", return_value=fake):
            self.assertEqual(clips.poll(c)["error"], "bad input")

    def test_google_post_text_and_button(self):
        from app import gbp
        cap = ("✨ Banarasi ✨\n\nLovely blouse 🌸\n\n🛍️ Shop online: www.goaadya.com\n📲 DM or WhatsApp: +91 8891697205\n\n"
               "📍 Visit our stores\n\n#AADYA #GoAadya")
        t = gbp.post_text(cap, "At AADYA Ponnurunni, Vyttila")
        self.assertNotIn("8891697205", t)
        self.assertNotIn("#AADYA", t)
        self.assertIn("goaadya.com", t)
        self.assertTrue(t.endswith("At AADYA Ponnurunni, Vyttila"))
        self.assertEqual(gbp.button_for({"link": "https://goaadya.com/products/x"}, {}), {"actionType": "SHOP", "url": "https://goaadya.com/products/x"})
        self.assertEqual(gbp.button_for({"storeOnly": True, "link": "x"}, {}), {"actionType": "CALL"})
        self.assertLessEqual(len(gbp.post_text("word " * 600)), 1500)

    def test_post_to_both_stores(self):
        from app import gbp, social as soc
        locs = [{"name": "locations/1", "account": "accounts/9", "label": "Temple Street", "storeLine": "At Temple Street"},
                {"name": "locations/2", "account": "accounts/9", "label": "Ponnurunni", "storeLine": "At Ponnurunni"}]
        s = {"google": {"locations": locs}}
        r = {"id": "r1", "status": "published", "caption": "Hi", "googleClip": {"state": "ready", "videoKey": "7-google/a-google.mp4", "coverKey": "7-google/a-cover.0000000.jpg"}}
        calls = []
        with mock.patch.object(soc, "download_url", side_effect=lambda k, *a, **kw: "https://s3/" + k), \
             mock.patch.object(soc, "save_reel", side_effect=lambda x: x), \
             mock.patch.object(gbp, "upload_video", side_effect=lambda cid, loc, url: calls.append(("v", loc["name"], url)) or "m-" + loc["name"]), \
             mock.patch.object(gbp, "create_post", side_effect=lambda cid, loc, text, photo, btn: calls.append(("p", loc["name"], text)) or {"name": "p-" + loc["name"]}):
            out = soc.post_to_google(r, {"googleClientId": "c"}, s)
        self.assertEqual(len(calls), 4)
        self.assertIn(("p", "locations/2", "Hi\n\nAt Ponnurunni"), calls)
        self.assertTrue(out["googlePostedAt"])
        # a failed store is retried next time without re-posting the store that worked
        r2 = {**r, "google": {"locations/1": {"media": "m", "post": "p", "store": "Temple Street"}, "locations/2": {"store": "Ponnurunni", "error": "x"}}}
        r2.pop("googlePostedAt", None)
        calls.clear()
        with mock.patch.object(soc, "download_url", return_value="u"), mock.patch.object(soc, "save_reel", side_effect=lambda x: x), \
             mock.patch.object(gbp, "upload_video", side_effect=lambda *a: calls.append("v") or "m2"), \
             mock.patch.object(gbp, "create_post", side_effect=lambda *a: calls.append("p") or {"name": "p2"}):
            soc.post_to_google(r2, {"googleClientId": "c"}, s)
        self.assertEqual(calls, ["v", "p"])

    def test_next_for_google_prefers_posted(self):
        from app import social as soc
        ready = {"state": "ready"}
        reels = [{"id": "a", "status": "approved", "approvedAt": "2026-12-01", "googleClip": ready},
                 {"id": "b", "status": "published", "publishedAt": "2026-12-05", "googleClip": ready},
                 {"id": "c", "status": "published", "publishedAt": "2026-12-02", "googleClip": ready, "googlePostedAt": "x"},
                 {"id": "d", "status": "published", "publishedAt": "2026-12-01", "googleClip": ready, "googleOn": False}]
        self.assertEqual(soc.next_for_google(reels)["id"], "b")

    def test_cover_frame_and_product_names(self):
        from app import clips, social as soc
        self.assertEqual(soc.cover_ms({}), 2000)
        self.assertEqual(soc.cover_ms({"coverOffsetMs": "3500"}), 3500)
        fake = mock.Mock(); fake.create_job.return_value = {"Job": {"Id": "j"}}
        with mock.patch.object(clips, "mc", return_value=fake), mock.patch.dict(os.environ, {"MC_ROLE": "r"}):
            c = clips.start({"id": "r1", "title": "Premium Plain Silk", "videoKey": "a.mp4", "coverOffsetMs": 7000}, "b", 4)
        self.assertTrue(c["coverKey"].endswith("-cover.0000003.jpg"))   # 7 s into the reel = 3 s into a clip starting at 4 s
        r = {"id": "r1", "title": "Premium Plain Silk - Sleeveless", "slug": "2026-11-21-reel-09"}
        with mock.patch.object(soc, "list_reels", return_value=[{"id": "x", "slug": "premium-plain-silk-sleeveless"}]):
            soc.rename_for_product(r)
        self.assertEqual(r["slug"], "premium-plain-silk-sleeveless-2")

    def test_add_youtube_to_posted_reel(self):
        from app import social as soc
        r = {"id": "r1", "status": "published", "publishedAt": "2026-12-13T18:45:00+05:30", "videoKey": "5-published/x.mp4",
             "steps": {"ig": {"state": "done", "permalink": "p"}, "yt": {"state": "skipped"}}}
        with mock.patch.object(soc, "save_reel", side_effect=lambda x: x):
            r = soc.add_youtube(r)
            self.assertEqual((r["status"], r["steps"]["yt"]["state"]), ("publishing", "todo"))
            with mock.patch.object(soc.youtube, "configured", return_value=True), mock.patch.object(soc.youtube, "connected", return_value=True), \
                 mock.patch.object(soc, "head", return_value={"ContentLength": 10}), mock.patch.object(soc.youtube, "upload", return_value="vid1"), \
                 mock.patch.object(soc, "move_to") as mv:
                r = soc.advance(r, {"meta": {"igUserId": "1", "pageId": "2"}, "googleClientId": "c"}, {"youtubeNoMusic": False})
        self.assertEqual((r["status"], r["steps"]["yt"]["videoId"], r["publishedAt"]), ("published", "vid1", "2026-12-13T18:45:00+05:30"))
        mv.assert_not_called()

    def test_autopilot_counts_reels_posted_today(self):
        from app import social as soc
        now = dt.datetime(2026, 12, 13, 19, 25, tzinfo=IST)
        s = {"windowStart": 18, "windowEnd": 22, "reelsPerDay": 1}
        q = [{"id": "a", "mode": "auto", "order": 1}, {"id": "b", "mode": "auto", "order": 2}]
        posted = [{"id": "p", "publishedAt": "2026-12-13T18:45:00+05:30"}]
        out = soc.plan_autopilot(q, s, {}, now, posted)
        self.assertEqual((out["a"]["slotAt"][:10], out["b"]["slotAt"][:10]), ("2026-12-14", "2026-12-15"))
        out2 = soc.plan_autopilot(q, s, {}, now, [])
        self.assertEqual(out2["a"]["slotAt"][:10], "2026-12-13")   # without the posted reel it would have taken tonight


class StoryAndYouTubeMusicTests(unittest.TestCase):
    def test_long_reel_story_uses_30s_clip(self):
        from app import social
        r = {"videoKey": "4-approved/a.mp4", "durationSec": 89.5,
             "googleClip": {"state": "ready", "videoKey": "7-google/a-google.mp4"}}
        self.assertEqual(social.story_key(r), "7-google/a-google.mp4")
        r["googleClip"]["state"] = "processing"
        self.assertIsNone(social.story_key(r))
        self.assertEqual(social.story_key({"videoKey": "k", "durationSec": 45}), "k")
        self.assertEqual(social.story_key({"videoKey": "k"}), "k")

    def test_youtube_music_choice(self):
        from app import social
        self.assertTrue(social.yt_no_music({}, {}))                      # default: remove music
        self.assertFalse(social.yt_no_music({}, {"youtubeNoMusic": False}))
        self.assertFalse(social.yt_no_music({"ytNoMusic": False}, {"youtubeNoMusic": True}))
        self.assertTrue(social.yt_no_music({"ytNoMusic": False, "steps": {"yt": {"forceNoMusic": True}}}, {}))

    def test_blocked_short_is_reuploaded_without_music(self):
        from app import social
        r = {"id": "r1", "title": "T", "status": "published", "steps": {"yt": {"state": "done", "videoId": "old1"}}}
        with mock.patch.object(social.youtube, "video_status", return_value={"blocked": True, "reason": "music"}), \
                mock.patch.object(social, "save_reel", side_effect=lambda x: x), \
                mock.patch.object(social, "notify") as n:
            self.assertEqual(social.check_youtube(r, "cid", {}), "blocked")
        self.assertEqual(r["status"], "publishing")
        self.assertTrue(r["addingOnly"])
        self.assertEqual(r["steps"]["yt"]["state"], "todo")
        self.assertTrue(r["steps"]["yt"]["forceNoMusic"])
        self.assertEqual(r["steps"]["yt"]["replaced"], ["old1"])
        n.assert_called_once()

    def test_blocked_music_free_copy_stops(self):
        from app import social
        r = {"id": "r1", "title": "T", "status": "published",
             "steps": {"yt": {"state": "done", "videoId": "v2", "file": "7-google/x-yt-nomusic.mp4"}}}
        with mock.patch.object(social.youtube, "video_status", return_value={"blocked": True, "reason": "x"}), \
                mock.patch.object(social, "save_reel", side_effect=lambda x: x), mock.patch.object(social, "notify"):
            social.check_youtube(r, "cid", {})
        self.assertEqual(r["status"], "published")
        self.assertEqual(r["steps"]["yt"]["state"], "blocked")
