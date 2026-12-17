"""HTTP API (Lambda function URL behind CloudFront at /api/*)."""
import datetime as dt
import hmac
import os
import re
import traceback

from . import auth, captions, config, db, drafts, gbp, meta, roster, secretstore, social, visibility, wati, youtube
from .http import ApiError
from .util import HttpError, body_of, iso, monday_of, new_id, now_ist, parse_iso, response, today_ist

ROUTES = []


def route(method, pattern, public=False):
    rx = re.compile("^" + re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern) + "$")

    def deco(fn):
        ROUTES.append((method, rx, fn, public))
        return fn
    return deco


def _base_url(event):
    url = (config.get("app").get("publicUrl") or "").rstrip("/")
    if url:
        return url
    h = event.get("headers") or {}
    ref = h.get("origin") or h.get("referer") or ""
    m = re.match(r"(https://[^/]+)", ref)
    return m.group(1) if m else "https://" + (h.get("host") or "")


# ---------------- public ----------------

@route("GET", "/api/public-config", public=True)
def public_config(ev, **_):
    app = config.get("app")
    return {"appName": app["appName"], "logoUrl": app["logoUrl"], "googleClientId": app["googleClientId"]}


@route("POST", "/api/auth/google", public=True)
def login(ev, **_):
    app = config.get("app")
    user = auth.verify_google(body_of(ev).get("credential", ""), app["googleClientId"], app["allowedEmails"])
    config.ensure_seeded()
    return response(200, {"user": user}, cookies=[auth.session_cookie(user)])


@route("POST", "/api/auth/logout", public=True)
def logout(ev, **_):
    return response(200, {"ok": True}, cookies=[auth.clear_cookie()])


@route("GET", "/api/me", public=True)
def me(ev, **_):
    u = auth.user_from_event(ev)
    return {"user": u}


# ---------------- config & connections ----------------

@route("GET", "/api/config")
def get_config(ev, **_):
    return {"app": config.get("app"), "rules": config.get("rules"), "social": config.get("social")}


@route("PUT", "/api/config/{name}")
def put_config(ev, name, **_):
    if name not in ("app", "rules", "social", "visibility"):
        raise HttpError(404, "Unknown settings section")
    data = body_of(ev)
    if name == "app" and "allowedEmails" in data and not data["allowedEmails"]:
        raise HttpError(400, "Keep at least one allowed email")
    out = config.put(name, data)
    if name == "social":
        _replan()
    return out


@route("GET", "/api/connections")
def connections(ev, **_):
    app = config.get("app")
    out = {}
    try:
        out["meta"] = {"ok": True, **meta.health(app["meta"]["igUserId"])}
    except ApiError as e:
        out["meta"] = {"ok": False, "error": e.message}
    cid = app.get("googleClientId")
    out["google"] = {"signIn": bool(cid), "clientSecret": bool(secretstore.get("google", "client_secret"))}
    yt = {"configured": youtube.configured(cid), "connected": youtube.connected()}
    if yt["configured"] and yt["connected"]:
        try:
            yt["channel"] = youtube.channel(cid)
        except ApiError as e:
            yt["error"] = e.message
    out["youtube"] = yt
    out["wati"] = {"configured": wati.configured()}
    out["ai"] = {"configured": captions.ai_available()}
    out["google"]["business"] = gbp.connected() if isinstance(out.get("google"), dict) else False
    out["trim"] = {"configured": bool(os.environ.get("MC_ROLE"))}
    out["storage"] = {"bucket": social.BUCKET, "region": os.environ.get("AWS_REGION")}
    out["secrets"] = {k: v for k, v in secretstore.NAMES.items() if k != "session"}
    return out


@route("GET", "/api/youtube/connect")
def youtube_connect(ev, **_):
    app = config.get("app")
    if not youtube.configured(app.get("googleClientId")):
        raise HttpError(400, "Add the Google client secret in AWS Secrets Manager first")
    state = auth.sign({"p": "yt", "exp": int(now_ist().timestamp()) + 600})
    return {"url": youtube.consent_url(app["googleClientId"], _base_url(ev) + "/api/youtube/callback", state)}


@route("GET", "/api/gbp/connect")
def gbp_connect(ev, **_):
    app = config.get("app")
    if not youtube.configured(app.get("googleClientId")):
        raise HttpError(400, "Add the Google client secret in AWS Secrets Manager first")
    state = auth.sign({"p": "gbp", "exp": int(now_ist().timestamp()) + 600})
    # same Google redirect address as YouTube, so nothing changes in Google Cloud
    return {"url": gbp.consent_url(app["googleClientId"], _base_url(ev) + "/api/youtube/callback", state)}


@route("GET", "/api/youtube/callback", public=True)
def youtube_callback(ev, **_):
    q = ev.get("queryStringParameters") or {}
    st = auth.verify(q.get("state", "")) if q.get("state") else None
    if not auth.user_from_event(ev) or not st:
        return {"statusCode": 302, "headers": {"location": "/social/settings?yt=denied"}, "body": ""}
    if q.get("code") and st.get("p") == "gbp":
        app = config.get("app")
        gbp.exchange_code(app["googleClientId"], q["code"], _base_url(ev) + "/api/youtube/callback")
        return {"statusCode": 302, "headers": {"location": "/social/settings?gbp=connected"}, "body": ""}
    if q.get("code"):
        app = config.get("app")
        youtube.exchange_code(app["googleClientId"], q["code"], _base_url(ev) + "/api/youtube/callback")
        return {"statusCode": 302, "headers": {"location": "/social/settings?yt=connected"}, "body": ""}
    return {"statusCode": 302, "headers": {"location": "/social/settings?yt=cancelled"}, "body": ""}


# ---------------- roster: sites, staff, days, leave ----------------

def _all(pk):
    return sorted([db.strip(i) for i in db.query(pk)], key=lambda x: (x.get("order", 99), x.get("sk", "")))


@route("GET", "/api/sites")
def sites(ev, **_):
    return _all("SITE")


@route("PUT", "/api/sites/{sid}")
def put_site(ev, sid, **_):
    d = body_of(ev)
    d["id"] = sid
    return db.strip(db.put("SITE", sid, d))


@route("DELETE", "/api/sites/{sid}")
def del_site(ev, sid, **_):
    db.delete("SITE", sid)
    return {"ok": True}


@route("GET", "/api/staff")
def staff(ev, **_):
    return _all("STAFF")


@route("PUT", "/api/staff/{pid}")
def put_staff(ev, pid, **_):
    d = body_of(ev)
    if pid == "new":
        pid = re.sub(r"[^a-z0-9]", "", (d.get("name") or "staff").lower())[:20] or new_id()
        if db.get("STAFF", pid):
            pid = pid + new_id()[:4].lower()
    d["id"] = pid
    d.setdefault("active", True)
    return db.strip(db.put("STAFF", pid, d))


@route("GET", "/api/days")
def days(ev, **_):
    q = ev.get("queryStringParameters") or {}
    lo, hi = q.get("from", "0000"), q.get("to", "9999")
    return [db.strip(i) for i in db.query("DAY", between=(lo, hi + "~"))]


@route("PUT", "/api/days")
def put_day(ev, **_):
    d = body_of(ev)
    site = d.get("site") or "ALL"
    start = dt.date.fromisoformat(d["date"])
    end = dt.date.fromisoformat(d.get("to") or d["date"])
    out = []
    while start <= end:
        out.append(db.strip(db.put("DAY", f"{start.isoformat()}#{site}",
                                   {"date": start.isoformat(), "site": site, "type": d["type"], "note": d.get("note", "")})))
        start += dt.timedelta(days=1)
    return out


@route("DELETE", "/api/days/{date}/{site}")
def del_day(ev, date, site, **_):
    db.delete("DAY", f"{date}#{site}")
    return {"ok": True}


@route("GET", "/api/leaves")
def leaves(ev, **_):
    return sorted([db.strip(i) for i in db.query("LEAVE")], key=lambda x: x["from"], reverse=True)


@route("POST", "/api/leaves")
def add_leave(ev, **_):
    d = body_of(ev)
    if not d.get("staffId") or not d.get("from"):
        raise HttpError(400, "Pick a person and a date")
    d.setdefault("to", d["from"])
    if d["to"] < d["from"]:
        raise HttpError(400, "End date is before start date")
    d.update({"id": new_id("l_"), "status": "approved", "createdAt": iso(now_ist())})
    d.setdefault("type", "leave")
    return db.strip(db.put("LEAVE", d["id"], d))


@route("DELETE", "/api/leaves/{lid}")
def del_leave(ev, lid, **_):
    db.delete("LEAVE", lid)
    return {"ok": True}


@route("GET", "/api/compoffs")
def compoffs(ev, **_):
    return sorted([db.strip(i) for i in db.query("COMPOFF")], key=lambda x: x["earnedOn"], reverse=True)


@route("POST", "/api/compoffs")
def add_compoff(ev, **_):
    d = body_of(ev)
    rules = config.get("rules")
    earned = dt.date.fromisoformat(d["earnedOn"])
    c = {"id": new_id("c_"), "staffId": d["staffId"], "earnedOn": earned.isoformat(),
         "dueBy": (earned + dt.timedelta(days=int(rules["compOffWithinDays"]))).isoformat(), "takenOn": d.get("takenOn")}
    return db.strip(db.put("COMPOFF", c["id"], c))


@route("POST", "/api/compoffs/{cid}/take")
def take_compoff(ev, cid, **_):
    c = db.get("COMPOFF", cid)
    if not c:
        raise HttpError(404, "Comp-off not found")
    c["takenOn"] = body_of(ev).get("date")
    return db.strip(db.put("COMPOFF", cid, db.strip(c)))


@route("DELETE", "/api/compoffs/{cid}")
def del_compoff(ev, cid, **_):
    db.delete("COMPOFF", cid)
    return {"ok": True}


# ---------------- roster: weeks ----------------

def _inputs():
    return dict(staff=_all("STAFF"), sites=_all("SITE"), rules=config.get("rules"),
                leaves=[db.strip(i) for i in db.query("LEAVE")],
                compoffs=[db.strip(i) for i in db.query("COMPOFF")])


def _week(week):
    try:
        d = dt.date.fromisoformat(week)
    except ValueError:
        raise HttpError(400, "Week must be a date like 2026-12-14")
    return monday_of(d)


def _build(monday, pinned=None):
    inp = _inputs()
    end = monday + dt.timedelta(days=6)
    marks = {i["sk"]: i["type"] for i in db.query("DAY", between=(monday.isoformat(), end.isoformat() + "~"))}
    rules = dict(inp["rules"])
    counts = {}
    for c in inp["compoffs"]:
        counts[c["staffId"]] = counts.get(c["staffId"], 0) + 1
    rules["_sundayCounts"] = counts  # rotate open-Sunday duty fairly
    plan = roster.generate(monday, inp["staff"], inp["sites"], rules, inp["leaves"], marks,
                           inp["compoffs"], pinned)
    plan["messages"] = roster.staff_messages(plan, inp["staff"], inp["sites"])
    return plan


@route("GET", "/api/roster/{week}")
def get_roster(ev, week, **_):
    monday = _week(week)
    saved = db.get("ROSTER", monday.isoformat())
    fresh = _build(monday, (saved or {}).get("pinned"))
    if saved and saved.get("status") == "published":
        saved = db.strip(saved)
        saved["latest"] = fresh  # what it would look like now, to spot changes after leave
        return saved
    fresh.update({"status": "draft", "pinned": (saved or {}).get("pinned", {})})
    return fresh


@route("PUT", "/api/roster/{week}/pin")
def pin(ev, week, **_):
    """Manual change: {date, staffId, site|'off'|null}."""
    monday = _week(week)
    d = body_of(ev)
    saved = db.get("ROSTER", monday.isoformat()) or {"weekStart": monday.isoformat(), "status": "draft"}
    saved = db.strip(saved)
    pinned = saved.get("pinned") or {}
    day = pinned.setdefault(d["date"], {})
    if d.get("site"):
        day[d["staffId"]] = d["site"]
    else:
        day.pop(d["staffId"], None)
    saved["pinned"] = pinned
    if saved.get("status") == "published":
        saved["status"] = "changed"
    db.put("ROSTER", monday.isoformat(), {k: v for k, v in saved.items() if k != "sk"})
    plan = _build(monday, pinned)
    plan.update({"status": saved["status"], "pinned": pinned})
    return plan


@route("POST", "/api/roster/{week}/reset")
def reset(ev, week, **_):
    monday = _week(week)
    saved = db.strip(db.get("ROSTER", monday.isoformat()) or {})
    saved.update({"pinned": {}, "weekStart": monday.isoformat()})
    saved.setdefault("status", "draft")
    db.put("ROSTER", monday.isoformat(), {k: v for k, v in saved.items() if k != "sk"})
    return get_roster(ev, week)


@route("POST", "/api/roster/{week}/publish")
def publish_roster(ev, week, **_):
    monday = _week(week)
    saved = db.strip(db.get("ROSTER", monday.isoformat()) or {})
    plan = _build(monday, saved.get("pinned"))
    rules = config.get("rules")
    existing = {(c["staffId"], c["earnedOn"]) for c in (db.strip(i) for i in db.query("COMPOFF"))}
    for w in plan["sundayWorkers"]:
        if (w["staffId"], w["date"]) not in existing:
            earned = dt.date.fromisoformat(w["date"])
            cid = new_id("c_")
            db.put("COMPOFF", cid, {"id": cid, "staffId": w["staffId"], "earnedOn": w["date"],
                                    "dueBy": (earned + dt.timedelta(days=int(rules["compOffWithinDays"]))).isoformat()})
    app = config.get("app")
    sent = {}
    if body_of(ev).get("sendWhatsApp", True):
        text = roster.summary_text(plan, _all("STAFF"), _all("SITE"))
        week = dt.date.fromisoformat(plan["weekStart"]).strftime("%d %b %Y")
        for num in app.get("rosterNumbers") or []:
            sent[num] = wati.send_template(num, app["wati"].get("rosterTemplate"),
                                           {"week": week, "schedule": text, "travel": f"Rs {plan['travelCost']}"})
    plan["summary"] = roster.summary_text(plan, _all("STAFF"), _all("SITE"))
    record = {**plan, "status": "published", "publishedAt": iso(now_ist()), "pinned": saved.get("pinned", {}),
              "whatsapp": sent}
    db.put("ROSTER", monday.isoformat(), record)
    return record


# ---------------- social ----------------

def _grid():
    app, social_cfg = config.get("app"), config.get("social")
    ins = [db.strip(i) for i in db.query("INSIGHT")][-30:]
    followers = (db.get("CONFIG", "igstats") or {}).get("followers")
    return social.best_times(ins, followers, int(social_cfg.get("tzShiftMinutes", 810)))


def _replan():
    grid, _ = _grid()
    social.replan(config.get("social"), grid)


@route("GET", "/api/reels")
def reels(ev, **_):
    q = ev.get("queryStringParameters") or {}
    items = social.list_reels(q.get("status"))
    for r in items:
        if r.get("thumbKey"):
            r["thumbUrl"] = social.download_url(r["thumbKey"], 3600)
    return items


@route("POST", "/api/reels/upload-url")
def reel_upload(ev, **_):
    d = body_of(ev)
    rid = new_id("r_")
    return _new_upload(rid, d, source="owner")


def _new_upload(rid, d, source):
    if int(d.get("size") or 0) > 300 * 1024 * 1024:
        raise HttpError(400, "Instagram reels must be under 300 MB")
    title = d.get("title") or os.path.splitext(d.get("filename") or "Reel")[0]
    taken = {r.get("slug") for r in social.list_reels()}
    slug = social.unique_slug(social.slugify(title), taken)
    key = social.FOLDERS["inbox"] + f"{slug}-v1.mp4"
    social.save_reel({"id": rid, "status": "uploading", "version": 1, "slug": slug, "videoKey": key, "source": source,
                      "title": title, "createdAt": iso(now_ist()), "size": d.get("size"),
                      "platforms": config.get("social")["defaults"]})
    return {"id": rid, "key": key, "url": social.upload_url(key, d.get("contentType") or "video/mp4")}


@route("POST", "/api/reels/check-inbox")
def check_inbox_now(ev, **_):
    from . import jobs
    added = jobs.check_inbox(config.get("app"), config.get("social"))
    db.put("CONFIG", "inboxcheck", {"day": today_ist().isoformat(), "at": iso(now_ist()), "manual": True})
    return {"added": len(added), "titles": [r["title"] for r in added]}


@route("GET", "/api/reels/inbox-status")
def inbox_status(ev, **_):
    st = db.get("CONFIG", "inboxcheck") or {}
    waiting = [k for k, _ in social.list_keys(social.FOLDERS["inbox"]) if k.lower().endswith(social.VIDEO_EXT)]
    known = {r.get("videoKey") for r in social.list_reels()}
    return {"lastCheck": st.get("at"), "waiting": len([k for k in waiting if k not in known]),
            "hour": int(config.get("social").get("inboxCheckHour", 9))}


@route("POST", "/api/reels/{rid}/confirm")
def reel_confirm(ev, rid, **_):
    return _confirm(rid)


def _confirm(rid):
    r = social.get_reel(rid)
    h = social.head(r["videoKey"])
    if not h:
        raise HttpError(400, "The upload didn't finish. Try again.")
    r["size"] = h["ContentLength"]
    if social.folder_of(r["videoKey"]) == "inbox":
        social.move_to(r, "review", social.file_name(r))
    r["status"] = "review"
    r["submittedAt"] = iso(now_ist())
    saved = social.save_reel(r)
    social.notify(config.get("app"), "alert", {"message": f"New reel to review: {r.get('title')}"})
    return saved


@route("PATCH", "/api/reels/{rid}")
def reel_patch(ev, rid, **_):
    r = social.get_reel(rid)
    allowed = {"title", "code", "link", "price", "notes", "caption", "firstComment", "hashtagGroup", "platforms", "sizes", "shades", "storeOnly",
               "collaborators", "locationId", "coverOffsetMs", "ytTitle", "googleOn", "googleStart", "durationSec", "ytNoMusic"}
    for k, v in body_of(ev).items():
        if k in allowed:
            r[k] = v
    return social.save_reel(r)


CAPTION_FIELDS = ("title", "price", "link", "code", "hashtagGroup", "notes", "sizes", "shades", "storeOnly")


@route("POST", "/api/reels/{rid}/caption")
def reel_caption(ev, rid, **_):
    """Build the caption. Without ai: the free fixed format from the details. With ai: Claude Haiku writes the
    whole caption in the style of the example captions in Settings (about ₹0.20), then required facts are checked."""
    r = social.get_reel(rid)
    d = body_of(ev)
    s = config.get("social")
    for k in CAPTION_FIELDS:
        if k in d:
            r[k] = d[k]
    added = []
    if d.get("ai"):
        text, added = captions.ai_caption(r, s, r.get("product"), d.get("language", "English"))
    else:
        text = captions.template_caption(r, s)
    return {"caption": text, "ai": bool(d.get("ai")), "added": added, "aiReady": captions.ai_available(),
            "banned": captions.banned_words(text, s), "offerActive": captions.offer_active(s)}


@route("POST", "/api/reels/{rid}/product")
def reel_product(ev, rid, **_):
    """Fill the details from a goaadya.com product link (optional: store-only items have none)."""
    r = social.get_reel(rid)
    link = (body_of(ev).get("link") or "").strip()
    if not link:
        raise HttpError(400, "Paste a goaadya.com product link")
    p = captions.fetch_product(link)
    r["product"] = p
    r["link"] = p["url"]
    r["storeOnly"] = False
    auto_title = captions.is_file_title(r.get("title"))
    for k in ("title", "price", "code", "sizes", "shades"):
        if p.get(k) and (not str(r.get(k) or "").strip() or (k == "title" and auto_title)):
            r[k] = p[k]
    r.pop("aiParts", None)
    return social.save_reel(r)


@route("POST", "/api/reels/{rid}/approve")
def reel_approve(ev, rid, **_):
    r = social.get_reel(rid)
    if r["status"] not in ("review", "rejected"):
        raise HttpError(400, "Only reels in review can be approved")
    if captions.is_file_title(r.get("title")):
        raise HttpError(400, f"Give this reel its product name before approving. \"{r.get('title') or 'Untitled'}\" is the file name and would show on YouTube.")
    if not (r.get("caption") or "").strip():
        r["caption"] = captions.template_caption(r, config.get("social"))
    social.rename_for_product(r)
    social.move_to(r, "approved", social.file_name(r))
    if r.get("googleOn", True) and not (r.get("googleClip") or {}).get("state") in ("processing", "ready"):
        social.start_google_clip(r)
    r.update({"status": "approved", "approvedAt": iso(now_ist()), "approvedBy": ev["_user"]["email"],
              "mode": r.get("mode") or "auto",
              "order": max([x.get("order", 0) for x in social.stack()] + [0]) + 1})
    social.save_reel(r)
    _replan()
    return social.get_reel(rid)


@route("POST", "/api/reels/{rid}/reject")
def reel_reject(ev, rid, **_):
    r = social.get_reel(rid)
    d = body_of(ev)
    if not d.get("reasons") and not d.get("note"):
        raise HttpError(400, "Pick a reason or write a note for the editor")
    social.move_to(r, "rejected")
    r.update({"status": "rejected", "rejectReasons": d.get("reasons", []), "rejectNote": d.get("note", ""),
              "rejectedAt": iso(now_ist()), "rejectedBy": ev["_user"]["email"]})
    saved = social.save_reel(r)
    app = config.get("app")
    link = _editor_link(ev)
    social.notify(app, "editor", {"title": r.get("title"), "note": d.get("note", ""), "link": link["url"]},
                  numbers=[app.get("editorNumber")])
    return saved


@route("POST", "/api/reels/{rid}/back-to-review")
def reel_unapprove(ev, rid, **_):
    r = social.get_reel(rid)
    social.move_to(r, "review")
    r.update({"status": "review", "slotAt": None, "lockedAt": None})
    social.save_reel(r)
    _replan()
    return r


@route("POST", "/api/reels/reorder")
def reel_reorder(ev, **_):
    ids = body_of(ev).get("ids", [])
    for i, rid in enumerate(ids):
        r = social.get_reel(rid)
        if r.get("order") != i + 1:
            r["order"] = i + 1
            social.save_reel(r)
    _replan()
    return social.stack()


@route("POST", "/api/reels/{rid}/schedule")
def reel_schedule(ev, rid, **_):
    r = social.get_reel(rid)
    d = body_of(ev)
    mode = d.get("mode")
    if mode not in ("now", "fixed", "auto"):
        raise HttpError(400, "Choose now, fixed time or autopilot")
    if r["status"] not in ("approved", "failed"):
        raise HttpError(400, "Approve the reel first")
    r["mode"] = mode
    r["lockedAt"] = None
    if mode == "fixed":
        at = parse_iso(d.get("at"))
        if not at or at < now_ist():
            raise HttpError(400, "Pick a time in the future")
        r["fixedAt"] = iso(at)
        r["slotAt"] = iso(at)
    if mode == "now":
        r["approvedAt"] = iso(now_ist())
    r["status"] = "approved"
    social.save_reel(r)
    _replan()
    return social.get_reel(rid)


@route("POST", "/api/reels/{rid}/lock")
def reel_lock(ev, rid, **_):
    r = social.get_reel(rid)
    if r.get("mode") != "auto" or not r.get("slotAt"):
        raise HttpError(400, "Only autopilot reels with a predicted time can be locked")
    r["lockedAt"] = iso(now_ist())
    return social.save_reel(r)


@route("POST", "/api/reels/{rid}/retry")
def reel_retry(ev, rid, **_):
    r = social.get_reel(rid)
    if r["status"] != "failed":
        raise HttpError(400, "Only failed reels can be retried")
    r["status"], r["attempts"] = "publishing", 0
    for st in (r.get("steps") or {}).values():
        if st.get("state") == "failed":
            st["state"] = "todo"
    return social.save_reel(r)


@route("POST", "/api/reels/{rid}/refresh")
def reel_refresh(ev, rid, **_):
    r = social.get_reel(rid)
    ok, why = social.quick_refresh_ok(r)
    if not ok:
        raise HttpError(400, why)
    copy = social.make_refresh_copy(r)
    _replan()
    return copy


@route("POST", "/api/reels/{rid}/mark-posted")
def reel_mark_posted(ev, rid, **_):
    """Reel was already posted outside the app: file it under Published without posting again."""
    r = social.get_reel(rid)
    if r["status"] in ("publishing", "published"):
        raise HttpError(400, "This reel is already published")
    d = body_of(ev)
    r["status"] = "published"
    r["postedOutside"] = True
    r["publishedAt"] = d.get("when") or iso(now_ist())
    for k in ("slotAt", "lockedAt", "mode", "fixedAt", "order"):
        r.pop(k, None)
    social.move_to(r, "published", f"{r['publishedAt'][:10]}-{r.get('slug') or r['id']}.mp4")
    saved = social.save_reel(r)
    _replan()
    return saved


@route("POST", "/api/reels/{rid}/youtube-now")
def reel_youtube_now(ev, rid, **_):
    """Send an already-posted reel to YouTube Shorts; the next background run (within 5 minutes) uploads it."""
    if not youtube.connected():
        raise HttpError(400, "Connect YouTube in Settings first")
    return social.add_youtube(social.get_reel(rid))


@route("GET", "/api/gbp/locations")
def gbp_locations(ev, **_):
    """Store profiles the connected Google account manages, to pick from in Settings."""
    return gbp.list_locations(config.get("app").get("googleClientId"))


@route("POST", "/api/reels/{rid}/google-clip")
def reel_google_clip(ev, rid, **_):
    """(Re)cut the 30-second Google clip from the chosen start second. The master is not touched."""
    r = social.get_reel(rid)
    d = body_of(ev)
    if "start" in d:
        r["googleStart"] = max(0, int(float(d["start"])))
    if d.get("durationSec"):
        r["durationSec"] = float(d["durationSec"])
    if (r.get("googleClip") or {}).get("state") == "processing":
        raise HttpError(400, "A clip is already being made for this reel. Try again in a minute.")
    social.start_google_clip(r, r.get("googleStart") or 0)
    r["googleOn"] = True
    return social.save_reel(r)


@route("GET", "/api/reels/{rid}/google-clip")
def reel_google_clip_urls(ev, rid, **_):
    r = social.get_reel(rid)
    c = r.get("googleClip") or {}
    out = {k: c.get(k) for k in ("state", "start", "end", "error", "progress", "durationMs")}
    if c.get("state") == "ready":
        out["video"] = social.download_url(c["videoKey"], 3600)
        out["cover"] = social.download_url(c["coverKey"], 3600)
    out["google"] = r.get("google") or {}
    out["googlePostedAt"] = r.get("googlePostedAt")
    return out


@route("POST", "/api/reels/{rid}/google-post")
def reel_google_post(ev, rid, **_):
    """Post this reel to the store profiles now instead of waiting for the next Google day."""
    r = social.get_reel(rid)
    from . import gbp as _g
    if not _g.connected():
        raise HttpError(400, "Connect Google Business Profile in Settings first")
    return social.post_to_google(r, config.get("app"), config.get("social"))


@route("GET", "/api/reels/{rid}/download")
def reel_download(ev, rid, **_):
    r = social.get_reel(rid)
    return {"url": social.download_url(r["videoKey"], 3600, f"{r.get('title','reel')}-v{r.get('version',1)}.mp4"),
            "stream": social.download_url(r["videoKey"], 3600)}


@route("DELETE", "/api/reels/{rid}")
def reel_delete(ev, rid, **_):
    r = social.get_reel(rid)
    if r["status"] in ("publishing", "published"):
        raise HttpError(400, "Published reels can't be deleted here")
    if social.folder_of(r.get("videoKey")) in ("inbox", "review"):
        try:
            social.move_to(r, "archive", f"deleted-{social.file_name(r)}")
        except Exception:
            pass
    db.delete("REEL", rid)
    _replan()
    return {"ok": True}


@route("GET", "/api/calendar")
def calendar(ev, **_):
    q = ev.get("queryStringParameters") or {}
    lo = q.get("from") or today_ist().isoformat()
    hi = q.get("to") or (dt.date.fromisoformat(lo) + dt.timedelta(days=6)).isoformat()
    out = []
    for r in social.list_reels():
        when = r.get("publishedAt") if r["status"] == "published" else (
            r.get("fixedAt") if r.get("mode") == "fixed" else r.get("slotAt"))
        if r["status"] in ("approved", "publishing", "published", "failed") and when and lo <= when[:10] <= hi:
            out.append({"id": r["id"], "title": r.get("title"), "status": r["status"], "mode": r.get("mode"),
                        "at": when, "locked": bool(r.get("lockedAt")), "pct": r.get("slotPct"),
                        "platforms": r.get("platforms"), "permalink": r.get("permalink"), "stats": r.get("stats")})
    return sorted(out, key=lambda x: x["at"])


def _fresh(name, minutes):
    c = db.get("CONFIG", name)
    if c and (c.get("checkedAt") or "") > iso(now_ist() - dt.timedelta(minutes=minutes)):
        return c
    return None


@route("GET", "/api/igstats")
def igstats(ev, **_):
    """Follower count for the header. Refreshed from Instagram at most once an hour (free Graph API call)."""
    c = _fresh("igstats", 60)
    if c:
        return db.strip(c)
    old = db.strip(db.get("CONFIG", "igstats") or {})
    try:
        a = meta.account(config.get("app")["meta"]["igUserId"])
        rec = {**old, **{k: v for k, v in a.items() if v is not None}, "checkedAt": iso(now_ist())}
        db.put("CONFIG", "igstats", rec)
        return db.strip(rec)
    except Exception as e:
        return {**old, "error": str(e)[:200]}


@route("GET", "/api/grid-preview")
def grid_preview(ev, **_):
    """Instagram profile grid: upcoming approved reels (newest first) on top of the latest real posts."""
    c = _fresh("igrecent", 60)
    posts, err = (c or {}).get("items"), None
    if posts is None:
        try:
            posts = meta.recent_media(config.get("app")["meta"]["igUserId"], 12)
            db.put("CONFIG", "igrecent", {"items": posts, "checkedAt": iso(now_ist())})
        except Exception as e:
            posts, err = ((db.get("CONFIG", "igrecent") or {}).get("items") or []), str(e)[:200]
    upcoming = []
    for r in social.stack():
        upcoming.append({"id": r["id"], "title": r.get("title"), "at": r.get("fixedAt") if r.get("mode") == "fixed" else r.get("slotAt"),
                         "video": social.download_url(r["videoKey"], 3600)})
    upcoming.sort(key=lambda x: x["at"] or "9999")
    return {"upcoming": list(reversed(upcoming)), "posts": posts, "error": err}


@route("GET", "/api/insights")
def insights(ev, **_):
    grid, days_n = _grid()
    top = sorted(grid.items(), key=lambda kv: -kv[1])[:5]
    stats = db.get("CONFIG", "igstats") or {}
    return {"days": days_n, "followers": stats.get("followers"),
            "grid": [[round(grid.get((wd, h), 0) * 100) for h in range(24)] for wd in range(7)],
            "top": [{"weekday": k[0], "hour": k[1], "pct": round(v * 100)} for k, v in top],
            "usingDefault": days_n == 0}


def _editor_link(ev):
    cur = None
    for i in db.query("EDITORLINK"):
        if i.get("expires", "") > iso(now_ist()):
            cur = db.strip(i)
    if not cur:
        days_n = int(config.get("social").get("editorLinkDays", 30))
        tok = new_id() + new_id()
        cur = {"token": tok, "expires": iso(now_ist() + dt.timedelta(days=days_n))}
        db.put("EDITORLINK", tok, cur)
    cur["url"] = _base_url(ev) + "/editor/" + cur.get("token", cur.get("sk"))
    return cur


@route("GET", "/api/editor-link")
def editor_link(ev, **_):
    return _editor_link(ev)


@route("POST", "/api/editor-link/renew")
def editor_link_renew(ev, **_):
    for i in db.query("EDITORLINK"):
        db.delete("EDITORLINK", i["sk"])
    return _editor_link(ev)


@route("GET", "/api/library")
def library(ev, **_):
    items = []
    for r in social.list_reels():
        items.append({"id": r["id"], "title": r.get("title"), "status": r["status"], "size": r.get("size"),
                      "version": r.get("version"), "createdAt": r.get("createdAt"), "key": r.get("videoKey"),
                      "folder": social.folder_of(r.get("videoKey")), "tooBig": r.get("tooBig")})
    return items


# ---------------- editor (no login, link token) ----------------

def _editor_ok(token):
    link = db.get("EDITORLINK", token)
    if not link or link.get("expires", "") < iso(now_ist()):
        raise HttpError(403, "This link has expired. Ask AADYA for a new one.")
    return link


@route("GET", "/api/editor/{token}", public=True)
def editor_home(ev, token, **_):
    link = _editor_ok(token)
    app = config.get("app")
    rework = []
    for r in social.list_reels("rejected"):
        rework.append({"id": r["id"], "title": r.get("title"), "version": r.get("version", 1),
                       "reasons": r.get("rejectReasons", []), "note": r.get("rejectNote", ""),
                       "rejectedAt": r.get("rejectedAt"),
                       "download": social.download_url(r["videoKey"], 3600, f"{r.get('title','reel')}-v{r.get('version',1)}.mp4")})
    recent = [{"id": r["id"], "title": r.get("title"), "status": r["status"], "version": r.get("version", 1)}
              for r in social.list_reels("review,approved,published")][-10:]
    return {"appName": app["appName"], "logoUrl": app["logoUrl"], "expires": link["expires"],
            "rework": rework, "recent": recent}


@route("POST", "/api/editor/{token}/upload-url", public=True)
def editor_upload(ev, token, **_):
    _editor_ok(token)
    d = body_of(ev)
    if d.get("reelId"):
        r = social.get_reel(d["reelId"])
        if r["status"] != "rejected":
            raise HttpError(400, "This reel isn't waiting for rework")
        v = int(r.get("version", 1)) + 1
        if not r.get("slug"):
            r["slug"] = social.slugify(r.get("title") or r["id"])
            social.save_reel(r)
        key = social.FOLDERS["review"] + social.file_name(r, v)
        return {"id": r["id"], "key": key, "version": v,
                "url": social.upload_url(key, d.get("contentType") or "video/mp4")}
    return _new_upload(new_id("r_"), d, source="editor")


@route("POST", "/api/editor/{token}/confirm", public=True)
def editor_confirm(ev, token, **_):
    _editor_ok(token)
    d = body_of(ev)
    r = social.get_reel(d["id"])
    if d.get("key") and d["key"] != r["videoKey"]:
        if not d["key"].startswith(social.FOLDERS["review"] + (r.get("slug") or "") + "-v"):
            raise HttpError(400, "Wrong upload")
        r["previousKeys"] = (r.get("previousKeys") or []) + [r["videoKey"]]
        r["videoKey"] = d["key"]
        r["version"] = int(d.get("version") or int(r.get("version", 1)) + 1)
        social.save_reel(r)
    return _confirm(r["id"])


# ---------------- AI visibility ----------------

def _kick_visibility():
    """Start working on a new check straight away instead of waiting for the 5-minute job."""
    try:
        import boto3, json as _j
        boto3.client("lambda").invoke(FunctionName=os.environ.get("TICK_FN", "aadya-backoffice-tick"),
                                      InvocationType="Event", Payload=_j.dumps({"visibilityWork": True}).encode())
    except Exception:
        traceback.print_exc()


@route("GET", "/api/visibility")
def vis_overview(ev, **_):
    return visibility.overview()


@route("POST", "/api/visibility/run")
def vis_run(ev, **_):
    d = body_of(ev)
    out = visibility.start_run("manual", force_all=bool(d.get("allLanguages")))
    _kick_visibility()
    return out


@route("POST", "/api/visibility/rescore")
def vis_rescore(ev, **_):
    """Re-match the latest check against the current competitor list (no AI calls)."""
    run = visibility.latest_run(done_only=True)
    if not run:
        raise HttpError(400, "No finished check yet")
    return {"summary": visibility.rescore(run["sk"])}


@route("POST", "/api/visibility/cancel")
def vis_cancel(ev, **_):
    return visibility.cancel_run()


@route("GET", "/api/visibility/runs")
def vis_runs(ev, **_):
    return {"runs": visibility.list_runs(20)}


@route("GET", "/api/visibility/runs/{rid}")
def vis_run_detail(ev, rid, **_):
    r = db.get("VISRUN", rid)
    if not r:
        raise HttpError(404, "Check not found")
    r.pop("queue", None)
    r.pop("pk", None)
    return {"run": r, "answers": visibility.answers(rid)}


@route("POST", "/api/visibility/audit")
def vis_audit(ev, **_):
    return visibility.run_audit()


@route("GET", "/api/visibility/fixes")
def vis_fixes(ev, **_):
    from . import shopify
    return {"fixes": visibility.build_fixes(), "shopify": shopify.configured()}


@route("PUT", "/api/visibility/fixes/{fid}")
def vis_fix(ev, fid, **_):
    return visibility.set_fix(fid, body_of(ev).get("status"))


@route("GET", "/api/visibility/drafts/{fid}")
def vis_draft_get(ev, fid, **_):
    return {"draft": drafts.get_draft(fid)}


@route("POST", "/api/visibility/drafts/{fid}")
def vis_draft_make(ev, fid, **_):
    more = bool(body_of(ev).get("more"))
    d = drafts.request_draft(fid, more)
    try:
        import boto3, json as _j
        boto3.client("lambda").invoke(FunctionName=os.environ.get("TICK_FN", "aadya-backoffice-tick"),
                                      InvocationType="Event", Payload=_j.dumps({"visDraft": fid, "more": more}).encode())
    except Exception:
        traceback.print_exc()
        return {"draft": drafts.run_draft(fid, more)}
    return {"draft": d}


@route("PUT", "/api/visibility/drafts/{fid}")
def vis_draft_edit(ev, fid, **_):
    return {"draft": drafts.update(fid, body_of(ev))}


@route("POST", "/api/visibility/drafts/{fid}/apply")
def vis_draft_apply(ev, fid, **_):
    return {"draft": drafts.apply(fid)}


@route("POST", "/api/visibility/drafts/{fid}/undo")
def vis_draft_undo(ev, fid, **_):
    return {"draft": drafts.undo(fid)}


@route("POST", "/api/visibility/suggest-questions")
def vis_suggest(ev, **_):
    d = body_of(ev)
    return {"questions": visibility.suggest_questions(config.get("visibility"), int(d.get("count") or 8),
                                                      d.get("lang") or "English")}


# ---------------- dispatcher ----------------

def handler(event, context):
    secret = os.environ.get("ORIGIN_SECRET")
    hdrs = {k.lower(): v for k, v in (event.get("headers") or {}).items()}
    event["headers"] = hdrs
    if secret and not hmac.compare_digest(hdrs.get("x-origin-verify", ""), secret):
        return response(403, {"error": "Forbidden"})
    method = event.get("requestContext", {}).get("http", {}).get("method", "GET")
    path = event.get("rawPath", "/")
    try:
        for m, rx, fn, public in ROUTES:
            if m != method:
                continue
            match = rx.match(path)
            if not match:
                continue
            if not public:
                user = auth.user_from_event(event)
                if not user:
                    raise HttpError(401, "Sign in again")
                event["_user"] = user
            out = fn(event, **match.groupdict())
            if isinstance(out, dict) and "statusCode" in out:
                return out
            return response(200, out)
        raise HttpError(404, "Not found")
    except HttpError as e:
        return response(e.status, {"error": e.message})
    except ApiError as e:
        return response(502 if e.status >= 500 else 400, {"error": e.message})
    except Exception:
        traceback.print_exc()
        return response(500, {"error": "Something went wrong. Try again."})


# ---------------- raw shoot share links (no login, for the video editor) ----------------

SHOOTS_BUCKET = os.environ.get("SHOOTS_BUCKET", "aadya-reels-shoots")


def create_shoot_share(folder, days=7, base="https://post.goaadya.com"):
    folder = folder.strip("/") + "/"
    token = new_id("s_") + new_id("")
    expires = iso(now_ist() + dt.timedelta(days=int(days)))
    db.put("SHOOTSHARE", token, {"folder": folder, "expires": expires, "created": iso(now_ist())})
    return {"url": f"{base.rstrip('/')}/api/s/{token}", "expires": expires, "folder": folder}


def _share_ok(token):
    s = db.get("SHOOTSHARE", token)
    if not s or s.get("expires", "") < iso(now_ist()):
        raise HttpError(403, "This link has expired. Ask AADYA for a new one.")
    return s


def _shoot_files(folder):
    out, tok = [], None
    while True:
        p = {"Bucket": SHOOTS_BUCKET, "Prefix": folder}
        if tok:
            p["ContinuationToken"] = tok
        r = social.s3().list_objects_v2(**p)
        out += [(o["Key"], o["Size"]) for o in r.get("Contents", []) if not o["Key"].endswith("/")]
        tok = r.get("NextContinuationToken")
        if not tok:
            return out


@route("POST", "/api/shoot-shares")
def shoot_share_new(ev, **_):
    d = body_of(ev)
    return create_shoot_share(d["folder"], d.get("days", 7), _base_url(ev))


@route("GET", "/api/s/{token}", public=True)
def shoot_share_page(ev, token, **_):
    import html
    try:
        s = _share_ok(token)
    except HttpError as e:
        return {"statusCode": 403, "headers": {"content-type": "text/html; charset=utf-8"},
                "body": f"<p style='font-family:sans-serif;padding:24px'>{html.escape(str(e))}</p>"}
    files = _shoot_files(s["folder"])
    total = sum(sz for _, sz in files)
    rows = "".join(
        f"<tr><td>{html.escape(k.split('/')[-1])}</td><td>{sz / 1e6:,.0f} MB</td>"
        f"<td><a class='b' href='/api/s/{token}/{html.escape(k.split('/')[-1])}'>Download</a></td></tr>"
        for k, sz in files)
    app = config.get("app")
    page = f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="robots" content="noindex"><title>{html.escape(app.get('appName', 'AADYA'))} – raw clips</title>
<style>body{{font-family:system-ui,sans-serif;max-width:720px;margin:0 auto;padding:24px 16px;color:#1b2b2b}}
img{{height:44px}}table{{width:100%;border-collapse:collapse;margin-top:12px}}td{{padding:8px 6px;border-bottom:1px solid #e5ecec}}
.b{{background:#0f5c5c;color:#fff;padding:6px 12px;border-radius:6px;text-decoration:none;font-size:14px}}.m{{color:#667;font-size:14px}}</style></head>
<body><img src="{html.escape(app.get('logoUrl') or '/brand/logo.png')}" alt="AADYA"><h1>Raw clips · {html.escape(s['folder'].rstrip('/'))}</h1>
<p class="m">{len(files)} clips, {total / 1e9:.1f} GB. Link valid until {html.escape(s['expires'][:10])}.
After editing, put the finished reels in the AADYA inbox as usual.</p>
<table>{rows}</table></body></html>"""
    return {"statusCode": 200, "headers": {"content-type": "text/html; charset=utf-8", "cache-control": "no-store"}, "body": page}


@route("GET", "/api/s/{token}/{name}", public=True)
def shoot_share_file(ev, token, name, **_):
    s = _share_ok(token)
    key = s["folder"] + name
    if name not in {k.split("/")[-1] for k, _ in _shoot_files(s["folder"])}:
        raise HttpError(404, "File not found")
    url = social.s3().generate_presigned_url(
        "get_object", ExpiresIn=6 * 3600,
        Params={"Bucket": SHOOTS_BUCKET, "Key": key, "ResponseContentDisposition": f'attachment; filename="{name}"'})
    return {"statusCode": 302, "headers": {"location": url, "cache-control": "no-store"}, "body": ""}


# ---------------- international shipping quotes (retail customers) ----------------

@route("GET", "/api/intl-shipping")
def intl_shipping_get(ev, **_):
    from . import shipping
    return shipping.get()


@route("PUT", "/api/intl-shipping/settings")
def intl_shipping_settings(ev, **_):
    from . import shipping
    return shipping.save_settings(body_of(ev))


@route("POST", "/api/intl-shipping/rates")
def intl_shipping_rates(ev, **_):
    import base64
    from . import shipping
    d = body_of(ev)
    courier = (d.get("courier") or "India Post").strip()
    try:
        data = base64.b64decode(d["file"].split(",")[-1])
    except Exception:
        raise HttpError(400, "Couldn't read the uploaded file.")
    by = ((ev.get("_user") or {}).get("email")) or ""
    return shipping.save_rates(courier, data, d.get("filename") or "rates.xlsx", by)


@route("GET", "/api/intl-shipping/where")
def intl_shipping_where(ev, **_):
    from . import shipping
    q = ev.get("queryStringParameters") or {}
    return shipping.where(q.get("place"), q.get("courier") or "India Post")
