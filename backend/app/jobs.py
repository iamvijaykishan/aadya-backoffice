"""Scheduled jobs.

tick    (every 5 minutes): lock today's autopilot times at noon, start reels that
         are due, and move publishing reels forward.
nightly (02:00 IST): save Instagram's online-followers data (Instagram keeps only
         30 days), check the Meta token, refresh reel stats, re-plan autopilot,
         warn when the approved stack is running low.
"""
import datetime as dt
import traceback

from . import config, db, meta, social, visibility
from .http import ApiError
from .util import iso, now_ist


def _grid():
    s = config.get("social")
    ins = [db.strip(i) for i in db.query("INSIGHT")][-30:]
    followers = (db.get("CONFIG", "igstats") or {}).get("followers")
    return social.best_times(ins, followers, int(s.get("tzShiftMinutes", 810)))[0]


def check_inbox(app, s, notify_owner=False):
    """Turn new files in 1-inbox/ into reels in 2-review/."""
    added = social.ingest_inbox(s["defaults"])
    if added and notify_owner:
        names = ", ".join(r["title"] for r in added[:3]) + (f" and {len(added) - 3} more" if len(added) > 3 else "")
        social.notify(app, "alert", {"message": f"{len(added)} new reel(s) to review: {names}"})
    if added:
        social.replan(s, _grid())
    return added


def tick(event=None, context=None):
    if isinstance(event, dict) and event.get("testAlert"):
        # Manual check that WhatsApp alerts work: invoke with {"testAlert": "message"}.
        return {"sent": social.notify(config.get("app"), "alert", {"message": str(event["testAlert"])})}
    if isinstance(event, dict) and event.get("ytStatus"):
        from . import youtube
        return {v: youtube.video_status(config.get("app").get("googleClientId"), v) for v in event["ytStatus"]}
    if isinstance(event, dict) and event.get("intlRates"):
        # Load a courier rate sheet: {"intlRates": {"courier": "India Post", "file": base64, "filename": ...}}
        import base64
        from . import shipping
        j = event["intlRates"]
        return shipping.save_rates(j.get("courier", "India Post"), base64.b64decode(j["file"]), j.get("filename", "rates.xlsx"), "setup")
    if isinstance(event, dict) and event.get("shootShare"):
        # Share link for a raw shoot folder: {"shootShare": {"folder": "16Dec2026", "days": 7}}
        from .api import create_shoot_share
        j = event["shootShare"]
        return create_shoot_share(j["folder"], j.get("days", 7))
    if isinstance(event, dict) and event.get("gbpPhoto"):
        # Replace the photo on a reel's Google posts: {"gbpPhoto": {"reelId": ..., "key": S3 key of the new cover}}.
        from . import gbp
        job = event["gbpPhoto"]
        app, s = config.get("app"), config.get("social")
        r = social.get_reel(job["reelId"])
        url = social.download_url(job["key"], 6 * 3600)
        locs = {l["name"]: l for l in (s.get("google") or {}).get("locations") or []}
        out = {}
        for name, res in (r.get("google") or {}).items():
            if res.get("post") and name in locs:
                try:
                    out[res.get("store") or name] = gbp.set_post_photo(app.get("googleClientId"), locs[name], res["post"], url)
                except Exception as e:
                    out[res.get("store") or name] = {"error": str(e)[:300]}
        r["googleClip"] = dict(r.get("googleClip") or {}, coverKey=job["key"])
        social.save_reel(r)
        return out
    if isinstance(event, dict) and event.get("ytReplace"):
        # Replace a blocked YouTube Short (e.g. music copyright claim) with another file; the old one is made private.
        from . import captions, youtube
        job = event["ytReplace"]
        r = social.get_reel(job["reelId"])
        if job.get("title"):
            r["title"] = job["title"]
        app = config.get("app")
        cid = app.get("googleClientId")
        steps = r.setdefault("steps", {})
        yt = steps.setdefault("yt", {})
        old = yt.get("videoId")
        if old and job.get("hideOld", True):
            youtube.set_privacy(cid, old, "private")
        size = social.head(job["key"])["ContentLength"]
        new_id = youtube.upload(cid, social.s3(), social.BUCKET, job["key"], size, captions.youtube_title(r),
                                social.caption_text(r), config.get("social").get("youtubePrivacy", "public"))
        yt.update({"videoId": new_id, "state": "done", "replaced": (yt.get("replaced") or []) + ([old] if old else []),
                   "file": job["key"], "note": job.get("note", "")})
        social.save_reel(r)
        return {"old": old, "new": new_id}
    if isinstance(event, dict) and event.get("visDraft"):
        from . import drafts
        d = drafts.run_draft(event["visDraft"], bool(event.get("more")))
        return {"draft": d.get("status"), "error": d.get("error")}
    if isinstance(event, dict) and event.get("visMerge"):
        # Add new default questions and cities to saved settings, keeping the owner's own edits.
        from . import defaults
        saved = db.get("CONFIG", "visibility") or {}
        saved.pop("pk", None)
        saved.pop("sk", None)
        have = {q["id"] for q in saved.get("questions") or []}
        saved["questions"] = (saved.get("questions") or []) + [q for q in defaults.VISIBILITY["questions"] if q["id"] not in have]
        prof = saved.setdefault("profile", {})
        prof["cities"] = list(dict.fromkeys((prof.get("cities") or []) + defaults.VISIBILITY["profile"]["cities"]))
        prof.setdefault("focusCities", defaults.VISIBILITY["profile"]["focusCities"])
        saved["cityRegions"] = {**defaults.VISIBILITY["cityRegions"], **(saved.get("cityRegions") or {})}
        saved["competitors"] = [c for c in saved.get("competitors") or [] if (c.get("name") or "").strip()]
        db.put("CONFIG", "visibility", saved)
        return {"questions": len(saved["questions"]), "cities": len(prof["cities"]), "competitors": len(saved["competitors"])}
    if isinstance(event, dict) and event.get("visTest"):
        # Ask one engine one question to check its key works. Nothing is saved except the spend.
        cfg = config.get("visibility")
        eng = event["visTest"].get("engine", "openai")
        q = next(x for x in cfg["questions"] if x["id"] == event["visTest"].get("qid", "q02"))
        keys = visibility.engine_keys()
        try:
            answer, sources, cost, model = visibility.ASK[eng](q, cfg, keys[eng])
        except Exception as e:
            return {"ok": False, "error": str(getattr(e, "message", e))[:400]}
        data, c2 = visibility.analyse(answer, sources, q, cfg, keys["claude"]) if keys.get("claude") else ({}, 0)
        visibility.add_spend(cost + c2)
        summ = visibility.summarise_answer(answer, sources, data, cfg)
        return {"ok": True, "model": model, "costUsd": round(cost + c2, 4), "named": summ["named"],
                "stores": summ["stores"], "domains": summ["domains"], "answer": answer[:600]}
    if isinstance(event, dict) and event.get("visRescore"):
        summ = visibility.rescore(event["visRescore"])
        return {"rescored": event["visRescore"], "competitors": summ["competitors"][:8]}
    if isinstance(event, dict) and event.get("visibilityWork"):
        return vis_work(300)
    if not db.acquire_lock("tick", 590):
        return {"skipped": "another run is in progress"}
    try:
        return _tick()
    finally:
        db.release_lock("tick")


def _tick():
    now = now_ist()
    app, s = config.get("app"), config.get("social")
    started, advanced = [], []

    # Inbox check: once a day at the set hour (default 9 AM); the app also has a "Check inbox now" button.
    added = []
    today = now.date().isoformat()
    state = db.get("CONFIG", "inboxcheck") or {}
    if now.hour >= int(s.get("inboxCheckHour", 9)) and state.get("day") != today:
        db.put("CONFIG", "inboxcheck", {"day": today, "at": iso(now)})
        added = check_inbox(app, s, notify_owner=True)
    reels = social.list_reels()

    # Lock today's autopilot slots at the lock hour so the time stops moving.
    if now.hour >= int(s.get("lockHour", 12)):
        for r in reels:
            if (r["status"] == "approved" and r.get("mode", "auto") == "auto" and not r.get("lockedAt")
                    and (r.get("slotAt") or "")[:10] == now.date().isoformat()):
                r["lockedAt"] = iso(now)
                social.save_reel(r)

    for r in social.list_reels("approved"):
        due = social.due_at(r)
        if due and due <= now:
            social.begin_publish(r)
            started.append(r["id"])

    for r in social.list_reels("publishing"):
        before = r["status"]
        r = social.advance(r, app, s)
        advanced.append({"id": r["id"], "status": r["status"]})
        if before != r["status"]:
            if r["status"] == "published":
                social.notify(app, "alert", {"message": f"Posted: {r.get('title')} {r.get('permalink') or ''}"})
            elif r["status"] == "failed":
                social.notify(app, "alert", {"message": f"Posting failed for {r.get('title')}: {r.get('lastError')}"})

    if started:
        social.replan(s, _grid(), now)

    # Google: finish trimmed clips, then post one reel to the store profiles on the chosen days.
    google = {}
    everything = social.list_reels()
    google["clipsReady"] = social.poll_google_clips(everything)
    g = social.google_cfg(s)
    gday = db.get("CONFIG", "googleday") or {}
    if (g["enabled"] and g["locations"] and social.DAY_NAMES[now.weekday()] in g["days"]
            and now.hour >= g["hour"] and gday.get("day") != today):
        from . import gbp
        if gbp.connected():
            r = social.next_for_google(social.list_reels())
            db.put("CONFIG", "googleday", {"day": today, "at": iso(now), "reel": r["id"] if r else None})
            if r:
                try:
                    r = social.post_to_google(r, app, s)
                    google["posted"] = r["id"]
                    bad = [v.get("store") for v in (r.get("google") or {}).values() if v.get("error")]
                    if bad:
                        social.notify(app, "alert", {"message": f"Google post failed for {', '.join(bad)}: {r.get('title')}"})
                except ApiError as e:
                    social.notify(app, "alert", {"message": f"Google post failed: {e}"})
    ytc = check_youtube_shorts(app)
    vis = vis_work(200) if visibility.active_run() else None
    return {"ingested": len(added), "started": started, "advanced": advanced, "google": google, "youtubeChecks": ytc, "visibility": vis}


def check_youtube_shorts(app, now=None):
    """Check each Short once, 45 minutes to 3 days after upload, for copyright blocks."""
    from . import youtube
    from .util import parse_iso
    now = now or now_ist()
    cid = app.get("googleClientId")
    out = []
    if not (youtube.configured(cid) and youtube.connected()):
        return out
    for r in social.list_reels("published"):
        yt = (r.get("steps") or {}).get("yt") or {}
        if yt.get("state") != "done" or not yt.get("videoId") or yt.get("checkedAt"):
            continue
        at = parse_iso(yt.get("uploadedAt") or r.get("publishedAt"))
        if not at or not (dt.timedelta(minutes=45) <= now - at <= dt.timedelta(days=3)):
            continue
        try:
            out.append(social.check_youtube(r, cid, app))
        except Exception:
            traceback.print_exc()
        if len(out) >= 3:
            break
    return out


def vis_work(seconds):
    if not db.acquire_lock("vis", seconds + 30):
        return {"skipped": "visibility check already running"}
    try:
        return visibility.work(seconds)
    except Exception:
        traceback.print_exc()
        return {"error": "visibility work failed"}
    finally:
        db.release_lock("vis")


def nightly(event=None, context=None):
    app, s = config.get("app"), config.get("social")
    try:
        if visibility.weekly_due():
            visibility.start_run("weekly")
    except Exception:
        traceback.print_exc()
    ig = app["meta"]["igUserId"]
    report = {}
    try:
        h = meta.health(ig)
        db.put("CONFIG", "igstats", {"followers": h["followers"], "posts": h["posts"], "checkedAt": iso(now_ist()),
                                     "quotaTotal": h.get("quotaTotal")})
        report["token"] = "ok"
    except ApiError as e:
        report["token"] = e.message
        social.notify(app, "alert", {"message": f"Instagram connection problem: {e.message}"})
    try:
        for day in meta.online_followers(ig):
            if day["value"]:
                db.put("INSIGHT", day["end_time"][:10], day)
        report["insights"] = "saved"
    except ApiError as e:
        report["insights"] = e.message
    cutoff = iso(now_ist() - dt.timedelta(days=30))
    for r in social.list_reels("published"):
        mid = ((r.get("steps") or {}).get("ig") or {}).get("mediaId")
        if mid and (r.get("publishedAt") or "") >= cutoff:
            r["stats"] = meta.media_insights(mid)
            social.save_reel(r)
    old = iso(now_ist() - dt.timedelta(days=90))
    for r in social.list_reels("published"):
        if (r.get("publishedAt") or "9999") < old and social.folder_of(r.get("videoKey")) == "published":
            try:
                social.move_to(r, "archive")
                social.save_reel(r)
            except Exception:
                traceback.print_exc()
    for link in db.query("EDITORLINK"):
        if link.get("expires", "") < iso(now_ist()):
            db.delete("EDITORLINK", link["sk"])
    social.replan(s, _grid())
    st = social.stack()
    per_day = max(1, int(s.get("reelsPerDay", 1)))
    if len(st) / per_day < int(s.get("lowStackDays", 5)):
        social.notify(app, "alert", {"message": f"Only {len(st)} approved reels left in the stack"})
    report["stack"] = len(st)
    return report


def safe(fn):
    def run(event=None, context=None):
        try:
            return fn(event, context)
        except Exception:
            traceback.print_exc()
            raise
    return run


tick_handler = safe(tick)
nightly_handler = safe(nightly)
