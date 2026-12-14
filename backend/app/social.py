"""Reel pipeline, autopilot planning and the publishing state machine.

Reel statuses:
  uploading -> review -> (rejected -> review as next version) -> approved
  approved (in the stack, mode auto|fixed|now) -> publishing -> published | failed
"""
import datetime as dt
import os

import boto3
from botocore.config import Config

from . import db, meta, wati, youtube
from .defaults import WEEKDAYS
from .http import ApiError
from .util import IST, iso, new_id, now_ist, parse_iso

BUCKET = os.environ.get("MEDIA_BUCKET", "")
_s3 = None


def s3():
    global _s3
    if _s3 is None:
        _s3 = boto3.client("s3", region_name=os.environ.get("AWS_REGION", "ap-south-1"),
                           config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}))
    return _s3


def upload_url(key, content_type="video/mp4"):
    return s3().generate_presigned_url("put_object", Params={"Bucket": BUCKET, "Key": key, "ContentType": content_type},
                                       ExpiresIn=3600)


def download_url(key, seconds=3600, filename=None):
    p = {"Bucket": BUCKET, "Key": key}
    if filename:
        p["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
    return s3().generate_presigned_url("get_object", Params=p, ExpiresIn=seconds)


def head(key):
    try:
        return s3().head_object(Bucket=BUCKET, Key=key)
    except Exception:
        return None


# ---------- folders in aadya-reels-pipeline ----------

FOLDERS = {"inbox": "1-inbox/", "review": "2-review/", "rejected": "3-rejected/", "approved": "4-approved/",
           "published": "5-published/", "archive": "6-archive/"}
VIDEO_EXT = (".mp4", ".mov", ".m4v")


def slugify(text):
    out = "".join(ch if ch.isalnum() else "-" for ch in (text or "reel").lower())
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")[:60] or "reel"


def unique_slug(base, taken):
    slug, n = base, 2
    while slug in taken:
        slug, n = f"{base}-{n}", n + 1
    return slug


def file_name(r, version=None):
    return f"{r['slug']}-v{version or r.get('version', 1)}.mp4"


def folder_of(key):
    for name, prefix in FOLDERS.items():
        if (key or "").startswith(prefix):
            return name
    return "other"


def move_to(r, folder, name=None):
    """Server-side move of the reel's current file into a pipeline folder."""
    src = r["videoKey"]
    dest = FOLDERS[folder] + (name or src.rsplit("/", 1)[-1])
    if src == dest:
        return r
    s3().copy_object(Bucket=BUCKET, Key=dest, CopySource={"Bucket": BUCKET, "Key": src}, MetadataDirective="COPY")
    s3().delete_object(Bucket=BUCKET, Key=src)
    r["videoKey"] = dest
    return r


def list_keys(prefix):
    keys, token = [], None
    while True:
        p = {"Bucket": BUCKET, "Prefix": prefix}
        if token:
            p["ContinuationToken"] = token
        res = s3().list_objects_v2(**p)
        keys += [(o["Key"], o["Size"]) for o in res.get("Contents", []) if not o["Key"].endswith("/")]
        if not res.get("IsTruncated"):
            return keys
        token = res["NextContinuationToken"]


def ingest_inbox(defaults_platforms, limit=50):
    """Turn new files dropped in 1-inbox/ into reels in 2-review/. Returns the new reels."""
    reels = list_reels()
    known = {r.get("videoKey") for r in reels}
    taken = {r.get("slug") for r in reels}
    added = []
    for key, size in list_keys(FOLDERS["inbox"]):
        if key in known or not key.lower().endswith(VIDEO_EXT):
            continue
        rel = key[len(FOLDERS["inbox"]):]
        stem = rel.rsplit(".", 1)[0]
        parts = stem.split("/")
        title = " ".join(p.replace("-", " ").replace("_", " ") for p in parts).strip()
        slug = unique_slug(slugify("-".join(parts)), taken)
        taken.add(slug)
        r = {"id": new_id("r_"), "status": "review", "version": 1, "slug": slug, "videoKey": key, "title": title,
             "source": "inbox", "createdAt": iso(now_ist()), "submittedAt": iso(now_ist()), "size": size,
             "tooBig": size > 300 * 1024 * 1024, "platforms": dict(defaults_platforms), "originalName": rel}
        move_to(r, "review", file_name(r))
        added.append(save_reel(r))
        if len(added) >= limit:
            break
    return added


# ---------- best times ----------

DEFAULT_CURVE = {18: 0.58, 19: 0.70, 20: 0.69, 21: 0.61, 22: 0.48, 17: 0.50, 16: 0.42, 13: 0.40, 12: 0.38, 11: 0.33,
                 10: 0.28, 9: 0.22, 8: 0.15, 14: 0.38, 15: 0.40, 23: 0.30}


def best_times(insights, followers, tz_shift_minutes=810):
    """Average % of followers online by IST weekday and hour.

    Instagram reports online_followers hours in Pacific time; tz_shift_minutes
    moves them to IST (810 = +13h30, adjust in Settings if needed).
    Returns ({(weekday, hour): pct}, days_of_data).
    """
    sums, counts = {}, {}
    for day in insights:
        try:
            end = dt.datetime.fromisoformat(day["end_time"].replace("+0000", "+00:00"))
        except (KeyError, ValueError):
            continue
        base = (end - dt.timedelta(days=1)).date()
        for h, v in (day.get("value") or {}).items():
            when = dt.datetime.combine(base, dt.time(int(h))) + dt.timedelta(minutes=tz_shift_minutes)
            k = (when.weekday(), when.hour)
            sums[k] = sums.get(k, 0) + float(v)
            counts[k] = counts.get(k, 0) + 1
    if not sums or not followers:
        grid = {(wd, h): DEFAULT_CURVE.get(h, 0.1) for wd in range(7) for h in range(24)}
        return grid, 0
    grid = {k: min(1.0, (sums[k] / counts[k]) / followers) for k in sums}
    return grid, len(insights)


def plan_autopilot(reels, social, grid, now=None, posted=None):
    """Give every unlocked auto reel in the stack a slot. Fixed reels keep their time.

    Returns {reel_id: {"slotAt": iso, "pct": float}}.
    """
    now = now or now_ist()
    start_h, end_h = int(social.get("windowStart", 18)), int(social.get("windowEnd", 22))
    per_day = int(social.get("reelsPerDay", 1))
    gap = int(social.get("minGapHours", 3))
    days_ok = set(social.get("autopilotDays", WEEKDAYS))
    taken = {}  # date -> [hours]
    for r in posted or []:   # reels already posted (or posting) count toward their day's limit
        at = parse_iso(r.get("publishedAt") or r.get("startedAt") or "")
        if at:
            taken.setdefault(at.date(), []).append(at.hour + at.minute / 60)
    for r in reels:
        at = parse_iso(r.get("fixedAt")) if r.get("mode") == "fixed" else None
        if r.get("mode") == "auto" and r.get("lockedAt") and r.get("slotAt"):
            at = parse_iso(r["slotAt"])
        if at:
            taken.setdefault(at.date(), []).append(at.hour + at.minute / 60)
    out = {}
    queue = [r for r in sorted(reels, key=lambda x: x.get("order", 0))
             if r.get("mode", "auto") == "auto" and not r.get("lockedAt")]
    day = now.date()
    guard = 0
    while queue and guard < 120:
        guard += 1
        if WEEKDAYS[day.weekday()] in days_ok and len(taken.get(day, [])) < per_day:
            hours = sorted(range(start_h, end_h), key=lambda h: -grid.get((day.weekday(), h), 0))
            for h in hours:
                slot = dt.datetime.combine(day, dt.time(h), tzinfo=IST)
                if slot < now + dt.timedelta(minutes=30):
                    continue
                if any(abs(h - t) < gap for t in taken.get(day, [])):
                    continue
                r = queue.pop(0)
                out[r["id"]] = {"slotAt": iso(slot), "pct": round(grid.get((day.weekday(), h), 0) * 100)}
                taken.setdefault(day, []).append(h)
                break
            else:
                day += dt.timedelta(days=1)
            continue
        day += dt.timedelta(days=1)
    return out


# ---------- data access ----------

def list_reels(status=None):
    items = [db.strip(i) for i in db.query("REEL")]
    if status:
        wanted = set(status.split(","))
        items = [i for i in items if i.get("status") in wanted]
    return sorted(items, key=lambda r: (r.get("order", 0), r.get("createdAt", "")))


def get_reel(rid):
    r = db.get("REEL", rid)
    if not r:
        raise ApiError(404, "Reel not found")
    return db.strip(r)


def save_reel(r):
    r["updatedAt"] = iso(now_ist())
    return db.strip(db.put("REEL", r["id"], {k: v for k, v in r.items() if k not in ("pk", "sk")}))


def stack(reels=None):
    reels = reels if reels is not None else list_reels()
    return [r for r in reels if r.get("status") == "approved"]


def replan(social, grid, now=None):
    reels = list_reels()
    st = stack(reels)
    recent = (now or now_ist()) - dt.timedelta(days=2)
    posted = [r for r in reels if r["status"] in ("publishing", "published") and not r.get("postedOutside")
              and (parse_iso(r.get("publishedAt") or r.get("startedAt") or "") or recent) > recent]
    slots = plan_autopilot(st, social, grid, now, posted)
    for r in st:
        if r.get("mode", "auto") != "auto" or r.get("lockedAt"):
            continue
        s = slots.get(r["id"])
        if s and (r.get("slotAt") != s["slotAt"] or r.get("slotPct") != s["pct"]):
            r["slotAt"], r["slotPct"] = s["slotAt"], s["pct"]
            save_reel(r)
        elif not s and r.get("slotAt"):
            r["slotAt"] = None
            save_reel(r)
    return slots


def due_at(r):
    mode = r.get("mode", "auto")
    if mode == "now":
        return parse_iso(r.get("approvedAt")) or now_ist()
    if mode == "fixed":
        return parse_iso(r.get("fixedAt"))
    return parse_iso(r.get("slotAt")) if r.get("lockedAt") else None


# ---------- publishing ----------

DEFAULT_COVER_MS = 2000  # editors' reels fade in from black, so never use the very first frame


def cover_ms(r):
    """The frame Instagram shows as the thumbnail: the one chosen in review, else 2 seconds in."""
    v = r.get("coverOffsetMs")
    try:
        return max(0, int(float(v))) if v not in (None, "") else DEFAULT_COVER_MS
    except (TypeError, ValueError):
        return DEFAULT_COVER_MS


def caption_text(r):
    from . import captions, config
    return captions.strip_expired_offer((r.get("caption") or "").strip(), config.get("social"))


def begin_publish(r):
    r["status"] = "publishing"
    r["startedAt"] = iso(now_ist())
    r["steps"] = {"ig": {"state": "todo"}}
    p = r.get("platforms") or {}
    if p.get("story"):
        r["steps"]["story"] = {"state": "todo"}
    if p.get("facebook"):
        r["steps"]["fb"] = {"state": "todo"}
    if p.get("youtube"):
        r["steps"]["yt"] = {"state": "todo"}
    r["attempts"] = 0
    return save_reel(r)


def advance(r, app_cfg, social):
    """Move one publishing reel forward. Safe to call repeatedly."""
    ig_id = app_cfg["meta"]["igUserId"]
    page_id = app_cfg["meta"]["pageId"]
    key = r["videoKey"]
    steps = r["steps"]
    try:
        ig = steps["ig"]
        if ig["state"] == "todo":
            ig["container"] = meta.create_reel_container(
                ig_id, download_url(key, 7200), caption_text(r),
                share_to_feed=(r.get("platforms") or {}).get("shareToFeed", True),
                cover_url=download_url(r["coverKey"], 7200) if r.get("coverKey") else None,
                thumb_offset_ms=cover_ms(r), collaborators=r.get("collaborators"),
                location_id=r.get("locationId"))
            ig["state"] = "processing"
        if ig["state"] == "processing":
            code, detail = meta.container_status(ig["container"])
            if code == "FINISHED":
                ig["mediaId"], ig["permalink"] = meta.publish_container(ig_id, ig["container"])
                ig["state"] = "done"
                if r.get("firstComment"):
                    try:
                        meta.comment(ig["mediaId"], r["firstComment"])
                    except ApiError:
                        pass
            elif code in ("ERROR", "EXPIRED"):
                raise ApiError(500, f"Instagram couldn't process the video: {detail}")
        if "story" in steps and ig["state"] == "done":
            st = steps["story"]
            if st["state"] == "todo":
                skey = story_key(r)
                if skey:
                    st["container"] = meta.create_story_container(ig_id, download_url(skey, 7200))
                    st["state"] = "processing"
                    st["file"] = skey
                else:
                    st["state"] = "skipped"
                    st["error"] = "Reel is longer than 60 seconds and its 30-second clip isn't ready"
            if st["state"] == "processing":
                code, detail = meta.container_status(st["container"])
                if code == "FINISHED":
                    st["mediaId"], _ = meta.publish_container(ig_id, st["container"])
                    st["state"] = "done"
                elif code in ("ERROR", "EXPIRED"):
                    st["state"] = "failed"
                    st["error"] = detail
        if "fb" in steps and steps["fb"]["state"] == "todo" and ig["state"] == "done":
            try:
                steps["fb"]["videoId"] = meta.publish_facebook_reel(page_id, download_url(key, 7200), caption_text(r))
                steps["fb"]["state"] = "done"
            except ApiError as e:
                steps["fb"]["state"], steps["fb"]["error"] = "failed", e.message
        if "yt" in steps and steps["yt"]["state"] == "todo" and ig["state"] == "done":
            client_id = app_cfg.get("googleClientId")
            if not (youtube.configured(client_id) and youtube.connected()):
                steps["yt"]["state"], steps["yt"]["error"] = "skipped", "YouTube not connected"
            else:
                yt = steps["yt"]
                try:
                    if yt_no_music(r, social) and not yt.get("file"):
                        from . import clips
                        yt.update(clips.start_no_music(r))     # waits for the music-free copy, then uploads
                    else:
                        upload_youtube(r, yt, client_id, social)
                except ApiError as e:
                    yt["state"], yt["error"] = "failed", e.message
        if "yt" in steps and steps["yt"]["state"] == "processing" and steps["yt"].get("jobId"):
            from . import clips
            yt = steps["yt"]
            job = clips.poll({"state": "processing", "jobId": yt["jobId"]})
            if job.get("state") == "ready":
                yt.pop("jobId", None)
                try:
                    upload_youtube(r, yt, app_cfg.get("googleClientId"), social)
                except ApiError as e:
                    yt["state"], yt["error"] = "failed", e.message
            elif job.get("state") == "error":
                yt["state"], yt["error"] = "failed", "Couldn't make the music-free copy: " + job.get("error", "")
        pending = [k for k, v in steps.items() if v["state"] in ("todo", "processing")]
        if not pending and r.pop("addingOnly", None):
            r["status"] = "published"      # extra platform added to an already-posted reel: keep its date and file
            save_reel(r)
            return r
        if not pending:
            r["status"] = "published"
            r["publishedAt"] = iso(now_ist())
            try:
                move_to(r, "published", f"{now_ist().date().isoformat()}-{r.get('slug') or r['id']}.mp4")
            except Exception:
                pass  # posting succeeded; file stays in 4-approved
            r["permalink"] = ig.get("permalink")
            r["lastPostedAt"] = r["publishedAt"]
        save_reel(r)
        return r
    except ApiError as e:
        r["attempts"] = int(r.get("attempts", 0)) + 1
        r["lastError"] = e.message
        if r["attempts"] >= 3:
            r["status"] = "failed"
        save_reel(r)
        return r


def story_key(r):
    """Stories can be at most 60 seconds: longer reels use their 30-second Google clip."""
    dur = float(r.get("durationSec") or 0)
    if dur and dur > 60:
        gc = r.get("googleClip") or {}
        return gc.get("videoKey") if gc.get("state") == "ready" else None
    return r["videoKey"]


def yt_no_music(r, social):
    """Post to YouTube without the music? Per reel, else the Settings default (film songs get Shorts blocked)."""
    if (r.get("steps") or {}).get("yt", {}).get("forceNoMusic"):
        return True
    if r.get("ytNoMusic") is not None:
        return bool(r["ytNoMusic"])
    return bool(social.get("youtubeNoMusic", True))


def upload_youtube(r, yt, client_id, social):
    from . import captions
    fkey = yt.get("file") or r["videoKey"]
    size = head(fkey)["ContentLength"]
    yt["videoId"] = youtube.upload(client_id, s3(), BUCKET, fkey, size, captions.youtube_title(r),
                                   caption_text(r), social.get("youtubePrivacy", "public"))
    yt["state"] = "done"
    yt["uploadedAt"] = iso(now_ist())
    yt.pop("error", None)


def check_youtube(r, client_id, app_cfg):
    """About an hour after upload, check YouTube didn't block the Short. If it did, re-upload without music."""
    yt = (r.get("steps") or {}).get("yt") or {}
    st = youtube.video_status(client_id, yt["videoId"])
    yt["checkedAt"] = iso(now_ist())
    if not st["blocked"]:
        save_reel(r)
        return "ok"
    old = yt["videoId"]
    r["steps"]["yt"] = {"state": "todo", "forceNoMusic": True, "replaced": (yt.get("replaced") or []) + [old],
                        "blockedReason": st["reason"]}
    already_silent = bool(yt.get("file"))
    if already_silent:      # even the music-free copy was blocked: stop and tell the owner
        r["steps"]["yt"] = dict(yt, state="blocked", error=st["reason"])
        save_reel(r)
    else:
        r["status"], r["addingOnly"], r["attempts"] = "publishing", True, 0
        save_reel(r)
    try:
        notify(app_cfg, "alert", {"message": f"YouTube blocked \"{r.get('title')}\": {st['reason']}. "
                                            + ("Please check it in YouTube Studio." if already_silent else "Re-uploading it without the music.")})
    except Exception:
        pass
    return "blocked"


def add_youtube(r):
    """Queue a YouTube upload for a reel that is already on Instagram (e.g. YouTube was connected later)."""
    if r["status"] != "published":
        raise ApiError(400, "Only posted reels can be sent to YouTube this way")
    if (r.get("steps") or {}).get("yt", {}).get("state") == "done":
        raise ApiError(400, "This reel is already on YouTube")
    r.setdefault("steps", {})["yt"] = {"state": "todo"}
    r.setdefault("platforms", {})["youtube"] = True
    r["status"], r["addingOnly"], r["attempts"] = "publishing", True, 0
    return save_reel(r)


def notify(app_cfg, kind, params, numbers=None):
    tpl = (app_cfg.get("wati") or {}).get(f"{kind}Template")
    nums = numbers if numbers is not None else app_cfg.get("alertNumbers", [])
    return [wati.send_template(n, tpl, params) for n in nums if n]


def quick_refresh_ok(r, now=None):
    now = now or now_ist()
    last = parse_iso(r.get("lastPostedAt") or r.get("publishedAt"))
    if r.get("status") != "published" or not last:
        return False, "Not published yet"
    if int(r.get("reposts", 0)) >= 2:
        return False, "Already reposted twice"
    if now - last < dt.timedelta(weeks=6):
        return False, f"Last posted {(now - last).days} days ago; wait until 6 weeks"
    return True, ""


def make_refresh_copy(r):
    copy = {k: v for k, v in r.items() if k not in ("steps", "publishedAt", "permalink", "lockedAt", "slotAt",
                                                     "attempts", "lastError", "stats")}
    copy["id"] = new_id("r_")
    copy["status"] = "approved"
    copy["mode"] = "auto"
    copy["refreshOf"] = r["id"]
    copy["caption"] = "Back in stock ✨\n" + caption_text(r)
    copy["createdAt"] = iso(now_ist())
    copy["order"] = max([x.get("order", 0) for x in stack()] + [0]) + 1
    copy["slug"] = f"{r.get('slug') or r['id']}-refresh{int(r.get('reposts', 0)) + 1}"
    dest = FOLDERS["approved"] + file_name(copy)
    s3().copy_object(Bucket=BUCKET, Key=dest, CopySource={"Bucket": BUCKET, "Key": r["videoKey"]}, MetadataDirective="COPY")
    copy["videoKey"] = dest
    r["reposts"] = int(r.get("reposts", 0)) + 1
    save_reel(r)
    return save_reel(copy)


# ---------------- Google Business Profile ----------------

DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def google_cfg(social):
    g = social.get("google") or {}
    return {"enabled": g.get("enabled", True), "days": g.get("days") or ["Mon", "Wed", "Fri"], "hour": int(g.get("hour", 11)),
            "locations": [x for x in (g.get("locations") or []) if x.get("enabled", True)]}


def rename_for_product(r):
    """Name the files after the product once it has a real name (not the editor's file name)."""
    from . import captions
    name = captions.product_name(r)
    if not name:
        return r
    new = slugify(name)
    if new and not (r.get("slug") or "").startswith(new):
        taken = {x.get("slug") for x in list_reels() if x["id"] != r["id"]}
        r["slug"] = unique_slug(new, taken)
    return r


def start_google_clip(r, start_at=None):
    """Cut the 30-second Google clip. Never raises: a failure is shown on the reel instead."""
    from . import clips
    if not os.environ.get("MC_ROLE"):
        r["googleClip"] = {"state": "error", "error": "Video trimming isn't set up on the server yet"}
        return r
    try:
        r["googleClip"] = clips.start(r, BUCKET, start_at)
    except Exception as e:
        r["googleClip"] = {"state": "error", "error": str(e)[:300], "start": start_at}
    return r


def poll_google_clips(reels):
    """Mark finished clips ready; remove the previous clip's files after a re-trim."""
    from . import clips
    done = []
    for r in reels:
        c = r.get("googleClip") or {}
        if c.get("state") != "processing":
            continue
        try:
            n = clips.poll(c)
        except Exception as e:
            n = dict(c, state="error", error=str(e)[:300])
        if n.get("state") == "ready" and n.get("coverPrefix"):
            for k, _ in list_keys(n["coverPrefix"]):       # keep only the chosen cover frame
                if k != n["coverKey"]:
                    try:
                        s3().delete_object(Bucket=BUCKET, Key=k)
                    except Exception:
                        pass
            n.pop("coverPrefix", None)
        if n.get("state") == "ready" and n.get("old") and n["old"] != n["videoKey"]:
            for k in (n["old"], n["old"].replace("-google.mp4", "-cover.0000000.jpg")):
                try:
                    s3().delete_object(Bucket=BUCKET, Key=k)
                except Exception:
                    pass
            n.pop("old", None)
        if n != c:
            r["googleClip"] = n
            save_reel(r)
            done.append(r["id"])
    return done


def next_for_google(reels):
    """Oldest reel with a ready clip that hasn't gone to Google: already-posted reels first."""
    ok = [r for r in reels if r.get("googleOn", True) and (r.get("googleClip") or {}).get("state") == "ready"
          and not r.get("googlePostedAt") and r["status"] in ("approved", "publishing", "published")]
    ok.sort(key=lambda r: (r["status"] != "published", r.get("publishedAt") or r.get("approvedAt") or ""))
    return ok[0] if ok else None


def post_to_google(r, app_cfg, social):
    """Gallery video + Update post on every chosen store profile. Records each store's result on the reel."""
    from . import gbp
    g = google_cfg(social)
    cid = app_cfg.get("googleClientId")
    clip = r.get("googleClip") or {}
    if clip.get("state") != "ready":
        raise ApiError(400, "The Google clip isn't ready yet")
    if not g["locations"]:
        raise ApiError(400, "Choose the store profiles in Settings first")
    video, cover = download_url(clip["videoKey"], 6 * 3600), download_url(clip["coverKey"], 6 * 3600)
    results = dict(r.get("google") or {})
    for loc in g["locations"]:
        res = dict(results.get(loc["name"]) or {}, store=loc.get("label") or loc.get("title"))
        try:
            if not res.get("media"):
                res["media"] = gbp.upload_video(cid, loc, video)
            if not res.get("post"):
                text = gbp.post_text(caption_text(r), loc.get("storeLine", ""))
                p = gbp.create_post(cid, loc, text, cover, gbp.button_for(r, loc))
                res["post"], res["postUrl"] = p["name"], p.get("url")
            res.pop("error", None)
            res["at"] = iso(now_ist())
        except Exception as e:
            res["error"] = str(e)[:300]
        results[loc["name"]] = res
    r["google"] = results
    if all(results[l["name"]].get("post") and results[l["name"]].get("media") for l in g["locations"]):
        r["googlePostedAt"] = iso(now_ist())
    return save_reel(r)
