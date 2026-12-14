"""AI and local visibility checker (Phase 1, first slice).

Once a week it asks ChatGPT, Claude and Gemini the questions shoppers ask (with web search on and
the shopper's city set), works out which stores each answer names and which sites it cites, scores
AADYA against competitors, audits the public store, and turns it all into a ranked fix list.

Data (DynamoDB):
  CONFIG/visibility          settings, store profile, competitors, question bank
  CONFIG/visspend            {"month": "2026-12", "usd": 1.23}
  CONFIG/visaudit            latest store audit
  CONFIG/visfixes            {fixId: "done" | "dismissed"}
  VISRUN/<runId>             one weekly run: queue, progress, cost, summary
  VISANS/<runId>#<qid>#<eng> one answer with its analysis
"""
import datetime as dt
import json
import re
import traceback
import urllib.parse

from . import captions, config, db, secretstore
from .http import ApiError, request
from .util import iso, now_ist

ENGINES = {"claude": "Claude", "openai": "ChatGPT", "gemini": "Gemini"}
DAY_NAMES = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
LANG_CODES = {"English": "en", "Malayalam": "ml", "Hindi": "hi", "Tamil": "ta"}

# Approximate list prices in USD, used only for the spend cap and the cost shown in the app.
PRICES = {
    "claude-haiku-4-5": (1.0, 5.0), "claude-sonnet-4-5": (3.0, 15.0),
    "gpt-5-mini": (0.25, 2.0), "gpt-5.4-mini": (0.25, 2.0), "gpt-4.1-mini": (0.4, 1.6), "gpt-5": (1.25, 10.0),
    "gemini-2.5-flash": (0.3, 2.5), "gemini-2.5-pro": (1.25, 10.0),
}
SEARCH_FEE = {"claude": 0.010, "openai": 0.010, "gemini": 0.0}  # Gemini: first 5,000 grounded prompts a month are free

# Sites that list or review shops; when competitors are cited from these and AADYA isn't, it's a listing task.
LISTING_SITES = {
    "justdial.com": "Justdial", "google.com": "Google", "maps.google.com": "Google Maps", "sulekha.com": "Sulekha",
    "tripadvisor.in": "Tripadvisor", "tripadvisor.com": "Tripadvisor", "facebook.com": "Facebook",
    "instagram.com": "Instagram", "youtube.com": "YouTube", "reddit.com": "Reddit", "quora.com": "Quora",
    "indiamart.com": "IndiaMART", "magicpin.in": "magicpin", "wedmegood.com": "WedMeGood",
    "weddingwire.in": "WeddingWire", "shaadisaga.com": "ShaadiSaga", "zoutons.com": "Zoutons",
    "lbb.in": "LBB", "medium.com": "Medium",
}
# Sites a shop can't get itself onto; never suggested as fixes.
NO_OUTREACH = ("wikipedia.org", "wikimedia.org", "gov.in", "nic.in")


# ---------------- keys and costs ----------------

def _key(name):
    d = secretstore.get(name) or {}
    for k in ("api_key", "api-key", "apiKey", "key", "value"):
        if str(d.get(k) or "").strip():
            return str(d[k]).strip()
    return ""


def engine_keys():
    return {"claude": captions.ai_key(), "openai": _key("openai"), "gemini": _key("gemini")}


def available_engines(cfg=None):
    cfg = cfg or config.get("visibility")
    keys = engine_keys()
    return [e for e in ENGINES if keys.get(e) and (cfg.get("engines") or {}).get(e, True)]


def token_cost(model, tin, tout):
    pin, pout = PRICES.get(model, (1.0, 5.0))
    return (tin or 0) / 1e6 * pin + (tout or 0) / 1e6 * pout


def spend():
    s = db.get("CONFIG", "visspend") or {}
    month = now_ist().strftime("%Y-%m")
    return float(s.get("usd", 0)) if s.get("month") == month else 0.0


def add_spend(usd):
    month = now_ist().strftime("%Y-%m")
    db.put("CONFIG", "visspend", {"month": month, "usd": round(spend() + usd, 4)})


# ---------------- asking the engines ----------------

def domain_of(url):
    try:
        host = urllib.parse.urlparse(url).netloc.lower()
    except ValueError:
        return ""
    host = host.split("@")[-1].split(":")[0]
    return host[4:] if host.startswith("www.") else host


def region_of(cfg, city):
    return (cfg.get("cityRegions") or {}).get(city or "", "")


TIMEZONES = {"AU": "Australia/Sydney", "GB": "Europe/London", "AE": "Asia/Dubai", "IN": "Asia/Kolkata"}


def _location(cfg, city):
    country = (cfg.get("cityCountries") or {}).get(city or "", "IN")
    if country != "IN":   # abroad: set only the country
        return {"country": country, "timezone": TIMEZONES.get(country, "UTC")}
    region = region_of(cfg, city) or "Kerala"
    loc = {"region": region, "country": "IN", "timezone": "Asia/Kolkata"}
    if city and city != region:  # state-wide questions set only the state
        loc["city"] = city
    return loc


def ask_claude(q, cfg, key):
    model = cfg["models"]["claude"]
    loc = _location(cfg, q.get("city"))
    r = request("POST", "https://api.anthropic.com/v1/messages",
                json_body={"model": model, "max_tokens": 1200,
                           "tools": [{"type": "web_search_20250305", "name": "web_search",
                                      "max_uses": int(cfg.get("maxSearches", 3)),
                                      "user_location": {"type": "approximate", **loc}}],
                           "messages": [{"role": "user", "content": q["text"]}]},
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=120)
    text, sources = [], []
    for b in r.get("content", []):
        if b.get("type") == "text":
            text.append(b.get("text", ""))
            for c in b.get("citations") or []:
                if c.get("url"):
                    sources.append({"url": c["url"], "title": c.get("title", ""), "cited": True})
        elif b.get("type") == "web_search_tool_result" and isinstance(b.get("content"), list):
            for res in b["content"]:
                if res.get("url"):
                    sources.append({"url": res["url"], "title": res.get("title", ""), "cited": False})
    u = r.get("usage") or {}
    searches = int((u.get("server_tool_use") or {}).get("web_search_requests") or 0)
    cost = token_cost(model, u.get("input_tokens"), u.get("output_tokens")) + searches * SEARCH_FEE["claude"]
    return "".join(text).strip(), sources, cost, model


def ask_openai(q, cfg, key):
    model = cfg["models"]["openai"]
    loc = _location(cfg, q.get("city"))
    r = request("POST", "https://api.openai.com/v1/responses",
                json_body={"model": model, "input": q["text"],
                           "tools": [{"type": "web_search",
                                      "user_location": {"type": "approximate", "country": loc["country"],
                                                        **({"region": loc["region"]} if loc.get("region") else {}),
                                                        **({"city": loc["city"]} if loc.get("city") else {})}}]},
                headers={"Authorization": "Bearer " + key}, timeout=120)
    text, sources, searches = [], [], 0
    for item in r.get("output", []):
        if item.get("type") == "web_search_call":
            searches += 1
        if item.get("type") != "message":
            continue
        for c in item.get("content", []):
            if c.get("type") == "output_text":
                text.append(c.get("text", ""))
                for a in c.get("annotations") or []:
                    if a.get("url"):
                        sources.append({"url": a["url"], "title": a.get("title", ""), "cited": True})
    u = r.get("usage") or {}
    cost = token_cost(model, u.get("input_tokens"), u.get("output_tokens")) + searches * SEARCH_FEE["openai"]
    return "".join(text).strip(), sources, cost, model


def ask_gemini(q, cfg, key):
    model = cfg["models"]["gemini"]
    r = request("POST", f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                params={"key": key},
                json_body={"contents": [{"role": "user", "parts": [{"text": q["text"]}]}],
                           "tools": [{"google_search": {}}]}, timeout=120)
    cand = (r.get("candidates") or [{}])[0]
    text = "".join(p.get("text", "") for p in (cand.get("content") or {}).get("parts", []))
    sources = []
    for ch in (cand.get("groundingMetadata") or {}).get("groundingChunks") or []:
        web = ch.get("web") or {}
        title = web.get("title", "")
        # Gemini returns redirect links; the title holds the real site name.
        url = web.get("uri", "")
        if title and "." in title and " " not in title:
            url = "https://" + title
        if url:
            sources.append({"url": url, "title": title, "cited": True})
    u = r.get("usageMetadata") or {}
    cost = token_cost(model, u.get("promptTokenCount"), u.get("candidatesTokenCount"))
    return text.strip(), sources, cost, model


ASK = {"claude": ask_claude, "openai": ask_openai, "gemini": ask_gemini}


# ---------------- reading an answer ----------------

def _contains(text, name):
    if not name:
        return -1
    m = re.search(r"(?<![\w])" + re.escape(name.lower()) + r"(?![\w])", text.lower())
    return m.start() if m else -1


def detect_brand(text, sources, profile):
    """Sure signs of AADYA: its domain, Instagram handle or a distinctive alias."""
    doms = [d.lower() for d in profile.get("domains") or []]
    if any(domain_of(s["url"]).endswith(tuple(doms)) for s in sources if doms):
        return True
    strong = [a for a in (profile.get("aliases") or []) if a.lower() != (profile.get("name") or "").lower()]
    strong += doms + ([profile["instagram"]] if profile.get("instagram") else [])
    return any(_contains(text, a) >= 0 for a in strong)


def analyse(answer, sources, q, cfg, key):
    """Haiku lists the shops an answer names, in order, and says what it says about AADYA."""
    profile = cfg["profile"]
    comps = [c.get("name") for c in cfg.get("competitors") or [] if c.get("name")]
    prompt = (
        "Read this AI assistant answer to a shopper's question and list every shop, boutique, brand or online store it "
        "recommends or names, in the order they first appear. Return JSON only, no other text:\n"
        '{"stores":[{"name":"...","position":1,"sentiment":"positive|neutral|negative"}],'
        '"brand_named":true,"brand_position":2,"brand_said":"one short sentence in English on what the answer says about the brand, or empty",'
        '"brand_sentiment":"positive|neutral|negative|none"}\n'
        f"The brand to look for is {profile['name']} ({', '.join(profile.get('aliases') or [])}), "
        f"{profile.get('about', '')} Stores: {'; '.join(s['address'] for s in profile.get('stores') or [])}. "
        "Only count it as the brand if it is clearly this shop, not another business with a similar name. "
        f"When a store is one of these known competitors, use exactly this spelling: {', '.join(comps) or 'none'}. "
        "Use the store's usual name without city or branch. Ignore marketplaces and generic advice.\n\n"
        f"QUESTION: {q['text']}\n\nANSWER:\n{answer[:6000]}"
    )
    r = request("POST", "https://api.anthropic.com/v1/messages",
                json_body={"model": cfg["models"]["analysis"], "max_tokens": 700,
                           "messages": [{"role": "user", "content": prompt}]},
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=60)
    raw = "".join(x.get("text", "") for x in r.get("content", []))
    u = r.get("usage") or {}
    cost = token_cost(cfg["models"]["analysis"], u.get("input_tokens"), u.get("output_tokens"))
    m = re.search(r"\{.*\}", raw, re.S)
    try:
        data = json.loads(m.group(0)) if m else {}
    except ValueError:
        data = {}
    return data, cost


def summarise_answer(answer, sources, data, cfg):
    profile = cfg["profile"]
    stores = [s for s in data.get("stores") or [] if s.get("name")]
    sure = detect_brand(answer, sources, profile)
    named = bool(data.get("brand_named")) or sure
    pos = data.get("brand_position") if named else None
    if named and not pos:
        names = [profile["name"].lower()] + [a.lower() for a in profile.get("aliases") or []]
        idx = next((i for i, s in enumerate(stores) if s["name"].lower() in names), None)
        pos = idx + 1 if idx is not None else None
    brand_names = {profile["name"].lower(), *[a.lower() for a in profile.get("aliases") or []]}
    others = [s["name"] for s in stores if s["name"].lower() not in brand_names]
    comp_map = {c["name"].lower(): c["name"] for c in cfg.get("competitors") or [] if c.get("name")}
    for c in cfg.get("competitors") or []:
        for alias in [c.get("name")] + list(c.get("aliases") or []):
            if alias:
                comp_map[alias.lower()] = c["name"]
    named_comps = []
    for n in others:
        hit = comp_map.get(n.lower())
        if hit and hit not in named_comps:
            named_comps.append(hit)
    for alias, name in comp_map.items():
        if name not in named_comps and _contains(answer, alias) >= 0:
            named_comps.append(name)
    doms = []
    for s in sources:
        d = domain_of(s["url"])
        if d and d not in doms:
            doms.append(d)
    return {
        "named": named, "position": int(pos) if pos else None, "said": (data.get("brand_said") or "")[:300],
        "sentiment": data.get("brand_sentiment") or ("none" if not named else "neutral"),
        "stores": others[:15], "competitors": named_comps, "domains": doms[:20],
        "brandCited": any(d.endswith(tuple(profile.get("domains") or ["-"])) for d in doms),
    }


# ---------------- runs ----------------

def week_number(d=None):
    """Weeks counted from a fixed Monday, so rotations don't jump at the new year."""
    d = (d or now_ist()).date() if hasattr(d or now_ist(), "date") else d
    return (d - dt.date(2024, 1, 1)).days // 7


def questions_for_run(cfg, d=None, force_all=False):
    """Weekly questions, plus this week's quarter of the monthly city questions.
    Monthly questions ignore the every-other-week language rule so each city is checked once a month."""
    wk = week_number(d)
    skip = set(cfg.get("everyOtherWeek") or []) if (wk % 2 and not force_all) else set()
    out = []
    for q in cfg.get("questions") or []:
        if not (q.get("on", True) and q.get("text")):
            continue
        rot = q.get("rotate")
        if rot is not None and rot != "":
            if int(rot) == wk % 4:
                out.append(q)
        elif q.get("lang") not in skip:
            out.append(q)
    return out


def list_runs(limit=12):
    runs = sorted(db.query("VISRUN"), key=lambda r: r["sk"], reverse=True)
    return [{k: v for k, v in r.items() if k not in ("pk", "queue")} for r in runs[:limit]]


def latest_run(done_only=False):
    for r in sorted(db.query("VISRUN"), key=lambda r: r["sk"], reverse=True):
        if not done_only or r.get("status") == "done":
            return r
    return None


def active_run():
    for r in db.query("VISRUN"):
        if r.get("status") in ("queued", "running"):
            return r
    return None


def start_run(trigger="manual", force_all=False):
    if active_run():
        raise ApiError(400, "A check is already running. Wait for it to finish.")
    cfg = config.get("visibility")
    engines = available_engines(cfg)
    if not engines:
        raise ApiError(400, "Add at least one AI key (Anthropic, OpenAI or Gemini) to run checks")
    cap = float(cfg.get("monthlyCapUsd") or 0)
    if cap and spend() >= cap:
        raise ApiError(400, f"This month's AI check budget (${cap:g}) is used up. Raise it in Setup to run more.")
    qs = questions_for_run(cfg, force_all=force_all)
    if not qs:
        raise ApiError(400, "Add some questions first")
    now = now_ist()
    rid = now.strftime("%Y-%m-%dT%H%M")
    queue = [[q["id"], e] for q in qs for e in engines]
    run = {"id": rid, "status": "queued", "trigger": trigger, "startedAt": iso(now), "engines": engines,
           "langs": sorted({q["lang"] for q in qs}), "total": len(queue), "done": 0, "failed": 0,
           "costUsd": 0.0, "queue": queue, "pos": 0, "errors": []}
    db.put("VISRUN", rid, run)
    return {k: v for k, v in run.items() if k != "queue"}


def cancel_run():
    r = active_run()
    if not r:
        raise ApiError(400, "No check is running")
    r["status"] = "done"
    r["cancelled"] = True
    finish(r)
    return {k: v for k, v in r.items() if k != "queue"}


def work(seconds=240, clock=None):
    """Process queued questions until the time budget runs out. Called by the 5-minute job."""
    import time
    clock = clock or time.time
    end = clock() + seconds
    run = active_run()
    if not run:
        return {"idle": True}
    cfg = config.get("visibility")
    keys = engine_keys()
    qmap = {q["id"]: q for q in cfg.get("questions") or []}
    cap = float(cfg.get("monthlyCapUsd") or 0)
    run["status"] = "running"
    processed = 0
    while run["pos"] < len(run["queue"]) and clock() < end - 60:
        if cap and spend() >= cap:
            run["errors"] = (run.get("errors") or []) + ["Stopped: monthly budget reached"]
            run["queue"] = run["queue"][:run["pos"]]
            break
        qid, eng = run["queue"][run["pos"]]
        q = qmap.get(qid)
        run["pos"] += 1
        if not q or not keys.get(eng):
            run["failed"] += 1
            continue
        item = {"runId": run["id"], "qid": qid, "engine": eng, "question": q["text"], "lang": q.get("lang"),
                "city": q.get("city"), "state": region_of(cfg, q.get("city")) or "-", "product": q.get("product"),
                "at": iso(now_ist())}
        cost = 0.0
        try:
            answer, sources, cost, model = ASK[eng](q, cfg, keys[eng])
            item.update({"answer": answer[:8000], "sources": sources[:25], "model": model})
            if keys.get("claude") and answer:
                data, c2 = analyse(answer, sources, q, cfg, keys["claude"])
                cost += c2
            else:
                data = {}
            item.update(summarise_answer(answer, sources, data, cfg))
            run["done"] += 1
        except ApiError as e:
            item.update({"error": e.message[:300]})
            run["failed"] += 1
            run["errors"] = (run.get("errors") or [])[-9:] + [f"{ENGINES[eng]}: {e.message[:150]}"]
        except Exception as e:  # network trouble shouldn't stop the run
            traceback.print_exc()
            item.update({"error": str(e)[:300]})
            run["failed"] += 1
        item["costUsd"] = round(cost, 5)
        db.put("VISANS", f"{run['id']}#{qid}#{eng}", item)
        add_spend(cost)
        run["costUsd"] = round(float(run.get("costUsd", 0)) + cost, 4)
        processed += 1
        db.put("VISRUN", run["id"], run)
    if run["pos"] >= len(run["queue"]):
        finish(run)
    else:
        db.put("VISRUN", run["id"], run)
    return {"processed": processed, "status": run["status"]}


def answers(run_id):
    return sorted([db.strip(a) for a in db.query("VISANS", begins=run_id + "#")], key=lambda a: (a["qid"], a["engine"]))


# ---------------- scores ----------------

def _rate(items):
    ok = [a for a in items if not a.get("error")]
    named = [a for a in ok if a.get("named")]
    pos = [a["position"] for a in named if a.get("position")]
    return {"answers": len(ok), "named": len(named), "rate": round(len(named) / len(ok), 3) if ok else 0,
            "avgPosition": round(sum(pos) / len(pos), 1) if pos else None}


def score(items, cfg):
    ok = [a for a in items if not a.get("error")]
    out = {"overall": _rate(ok)}
    for dim in ("engine", "state", "city", "lang", "product"):
        groups = {}
        for a in ok:
            groups.setdefault(a.get(dim) or "-", []).append(a)
        out[dim] = {k: _rate(v) for k, v in sorted(groups.items())}
    # Share of voice against the competitor list and other shops the answers name.
    counts = {}
    for a in ok:
        for c in a.get("competitors") or []:
            counts[c] = counts.get(c, 0) + 1
    brand = out["overall"]["named"]
    # Share of all shop mentions: AADYA against every other shop the answers name.
    total = brand + sum(len(a.get("stores") or []) for a in ok)
    out["share"] = round(brand / total, 3) if total else 0
    out["competitors"] = [{"name": n, "named": c, "rate": round(c / len(ok), 3) if ok else 0}
                          for n, c in sorted(counts.items(), key=lambda x: -x[1])]
    known = {c["name"].lower() for c in cfg.get("competitors") or []}
    others = {}
    for a in ok:
        for s in a.get("stores") or []:
            if s.lower() not in known:
                others[s] = others.get(s, 0) + 1
    out["suggested"] = [{"name": n, "named": c} for n, c in sorted(others.items(), key=lambda x: -x[1]) if c >= 2][:15]
    out["sources"] = source_map(ok, cfg)
    return out


def source_map(items, cfg):
    own = tuple(cfg["profile"].get("domains") or ["-"])
    doms = {}
    for a in items:
        for d in a.get("domains") or []:
            e = doms.setdefault(d, {"domain": d, "answers": 0, "withBrand": 0, "withCompetitors": set(),
                                    "site": LISTING_SITES.get(d) or LISTING_SITES.get(".".join(d.split(".")[-2:]), ""),
                                    "own": d.endswith(own)})
            e["answers"] += 1
            if a.get("named"):
                e["withBrand"] += 1
            for c in a.get("competitors") or []:
                e["withCompetitors"].add(c)
    out = []
    for e in doms.values():
        e["withCompetitors"] = sorted(e["withCompetitors"])
        out.append(e)
    return sorted(out, key=lambda e: -e["answers"])[:40]


def rematch(item, cfg):
    """Re-match a saved answer against the current competitor list (no AI call)."""
    if item.get("error"):
        return item
    data = {"stores": [{"name": n} for n in item.get("stores") or []], "brand_named": item.get("named"),
            "brand_position": item.get("position"), "brand_said": item.get("said"), "brand_sentiment": item.get("sentiment")}
    fresh = summarise_answer(item.get("answer") or "", item.get("sources") or [], data, cfg)
    item["competitors"] = fresh["competitors"]
    return item


def rescore(run_id):
    cfg = config.get("visibility")
    items = []
    for a in answers(run_id):
        a = rematch(a, cfg)
        db.put("VISANS", f"{run_id}#{a['qid']}#{a['engine']}", {k: v for k, v in a.items() if k not in ("pk", "sk")})
        items.append(a)
    run = db.get("VISRUN", run_id)
    run["summary"] = score(items, cfg)
    db.put("VISRUN", run_id, {k: v for k, v in run.items() if k not in ("pk", "sk")})
    return run["summary"]


def finish(run):
    cfg = config.get("visibility")
    items = answers(run["id"])
    run["status"] = "done"
    run["finishedAt"] = iso(now_ist())
    run["summary"] = score(items, cfg)
    run.pop("queue", None)
    db.put("VISRUN", run["id"], run)
    prev = None
    for r in sorted(db.query("VISRUN"), key=lambda r: r["sk"], reverse=True):
        if r["sk"] < run["id"] and r.get("status") == "done" and r.get("summary"):
            prev = r
            break
    run["alerts"] = alerts(run, prev, items)
    db.put("VISRUN", run["id"], run)
    if cfg.get("summaryOnWhatsApp") and run.get("trigger") == "weekly":
        try:
            from . import social
            social.notify(config.get("app"), "alert", {"message": summary_text(run, prev)})
        except Exception:
            traceback.print_exc()
    return run


def alerts(run, prev, items):
    out = []
    if not prev:
        return out
    now_s, was = run["summary"], prev["summary"]
    if now_s["overall"]["rate"] < was["overall"]["rate"] - 0.1:
        out.append(f"AADYA named less often: {round(now_s['overall']['rate'] * 100)}% (was {round(was['overall']['rate'] * 100)}%)")
    before = {c["name"] for c in was.get("competitors") or []} | {s["name"] for s in was.get("suggested") or []}
    for c in (now_s.get("competitors") or []) + (now_s.get("suggested") or []):
        if c["name"] not in before and c["named"] >= 2:
            out.append(f"New shop showing up in answers: {c['name']} ({c['named']} answers)")
    prev_named = {(a["qid"], a["engine"]) for a in answers(prev["id"]) if a.get("named")}
    dropped = [a for a in items if (a["qid"], a["engine"]) in prev_named and not a.get("named") and not a.get("error")]
    for a in dropped[:3]:
        out.append(f"AADYA dropped out of {ENGINES[a['engine']]}'s answer to: {a['question'][:80]}")
    neg = [a for a in items if a.get("sentiment") == "negative"]
    if neg:
        out.append(f"{len(neg)} answer(s) say something negative about AADYA")
    return out[:8]


def summary_text(run, prev):
    o = run["summary"]["overall"]
    line = f"AI visibility this week: AADYA named in {o['named']} of {o['answers']} answers ({round(o['rate'] * 100)}%)"
    if prev:
        line += f", was {round(prev['summary']['overall']['rate'] * 100)}%"
    fixes = build_fixes(run)[:1]
    if fixes:
        line += f". Top fix: {fixes[0]['title']}"
    return line[:900]


# ---------------- store audit (public pages only) ----------------

AI_BOTS = ["GPTBot", "OAI-SearchBot", "ChatGPT-User", "ClaudeBot", "Claude-SearchBot", "Google-Extended", "PerplexityBot"]
FABRICS = ["cotton", "silk", "georgette", "chiffon", "lycra", "spandex", "polyester", "rayon", "linen", "velvet",
           "satin", "crepe", "net", "organza", "tissue", "brocade", "banarasi", "chanderi", "khadi", "viscose", "jute", "modal"]


def _get(url, timeout=10):
    try:
        status, headers, body = request("GET", url, timeout=timeout, raw=True)
        return status, body.decode("utf-8", errors="replace")
    except ApiError as e:
        return e.status, ""
    except Exception:
        return 0, ""


def robots_blocks(txt):
    """Which AI crawlers robots.txt shuts out of the whole site."""
    blocked, agents, rules = [], [], {}
    for line in txt.splitlines():
        line = line.split("#")[0].strip()
        if ":" not in line:
            continue
        k, v = [x.strip() for x in line.split(":", 1)]
        if k.lower() == "user-agent":
            if agents and any(rules.get(a) is not None for a in agents):
                agents = []
            agents.append(v)
            rules.setdefault(v, None)
        elif k.lower() == "disallow":
            for a in agents:
                rules[a] = (rules.get(a) or []) + [v]
    for bot in AI_BOTS:
        r = rules.get(bot)
        if r is None:
            continue
        if "/" in r:
            blocked.append(bot)
    return blocked


FREE_SIZE_WORDS = ("saree", "sari", "unstitched", "material", "dupatta", "fabric", "running")


def audit_products(products):
    thin, no_alt, no_type, no_size, no_fabric = [], [], [], [], []
    for p in products:
        name = p.get("title", "")
        body = re.sub(r"<[^>]+>", " ", p.get("body_html") or "")
        words = len(body.split())
        if words < 40:
            thin.append(name)
        if any(not (img.get("alt") or "").strip() for img in p.get("images") or []):
            no_alt.append(name)
        if not (p.get("product_type") or "").strip():
            no_type.append(name)
        opts = [o.get("name", "").lower() for o in p.get("options") or []]
        kind = (name + " " + (p.get("product_type") or "")).lower()
        free_size = any(w in kind for w in FREE_SIZE_WORDS)   # sarees, unstitched material, dupattas
        if not free_size and not any("size" in o for o in opts):
            no_size.append(name)
        text = (body + " " + " ".join(p.get("tags") or []) + " " + name).lower()
        if not any(f in text for f in FABRICS):
            no_fabric.append(name)
    return {"thin": thin, "noAlt": no_alt, "noType": no_type, "noSize": no_size, "noFabric": no_fabric}


def jsonld_types(html):
    types = set()
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', html, re.S | re.I):
        for t in re.findall(r'"@type"\s*:\s*\[?\s*"([A-Za-z]+)"', block):
            types.add(t)
    return types


def run_audit(cfg=None):
    cfg = cfg or config.get("visibility")
    site = (cfg["profile"].get("website") or "").rstrip("/")
    if not site:
        raise ApiError(400, "Add the website in Setup first")
    findings, passed, not_checked = [], [], []
    feed_src = f"public product feed on {site.replace('https://', '')}"

    def add(fid, area, severity, title, detail, examples=None, count=None, fix=None, source=None):
        findings.append({"id": fid, "area": area, "severity": severity, "title": title, "detail": detail,
                         "examples": (examples or [])[:8], "count": count, "fix": fix or "",
                         "source": source or ("" if area != "Products" else feed_src)})

    st, robots = _get(site + "/robots.txt")
    blocked = robots_blocks(robots) if st == 200 else []
    if blocked:
        add("robots", "AI-readability", "high", f"robots.txt blocks {', '.join(blocked)}",
            "These AI crawlers can't read the store, so their answers can't use it.",
            fix="In Shopify, edit robots.txt.liquid so these user-agents are allowed.")
    products = []
    for page in range(1, 5):
        st, body = _get(f"{site}/products.json?limit=250&page={page}", timeout=15)
        try:
            batch = json.loads(body).get("products", []) if st == 200 else []
        except ValueError:
            batch = []
        products += batch
        if len(batch) < 250:
            break
    pa = audit_products(products)
    n = len(products) or 1
    if pa["thin"]:
        add("thin", "Products", "high" if len(pa["thin"]) / n > 0.3 else "medium",
            f"{len(pa['thin'])} of {len(products)} products have short descriptions (under 40 words)",
            "AI tools describe shops from product text. Short text gives them little to quote.",
            pa["thin"], len(pa["thin"]), "Rewrite with fabric, fit, sizes, occasion and care.")
    if pa["noFabric"]:
        add("fabric", "Products", "medium", f"{len(pa['noFabric'])} products don't say the fabric",
            "Shoppers ask by fabric (\"cotton readymade blouse\"); these products can't match.",
            pa["noFabric"], len(pa["noFabric"]), "Add the fabric to the description or tags.")
    # Alt text is not in the public product feed, so it is only checked from Shopify's own data.
    if _shopify_ok():
        from . import shopify
        try:
            alt = shopify.missing_alt_text()
            if alt["missing"]:
                inst = [m for m in alt["missing"] if m["stock"] > 0]
                add("alt", "Products", "medium",
                    f"{len(alt['missing'])} of {alt['checked']} active products have at least one image without alt text "
                    f"({len(inst)} of them in stock)",
                    "Alt text tells search and AI tools what the photo shows.",
                    [f"{m['title']} ({m['noAlt']} of {m['images']} images)" for m in inst or alt["missing"]],
                    len(alt["missing"]), "Add a short alt text to each image, e.g. 'Maroon cotton StretchFit blouse, front'.",
                    source=f"Shopify admin, {alt['checked']} active products")
            else:
                passed.append(f"Image alt text: all {alt['checked']} active products have it (Shopify admin)")
        except Exception as e:  # noqa: BLE001
            not_checked.append(f"Image alt text: Shopify didn't answer ({str(e)[:80]})")
    else:
        not_checked.append("Image alt text: the public site doesn't show alt text. Connect Shopify (aadya/shopify) to check it.")
    if pa["noSize"]:
        add("size", "Products", "low", f"{len(pa['noSize'])} sized products (blouses, kurtis, co-ords) have no Size option",
            "Size is a key fact for blouses; without it AI tools can't answer fit questions. Sarees and unstitched material are skipped as free size.",
            pa["noSize"], len(pa["noSize"]))
    else:
        passed.append("Size option: every blouse, kurti and co-ord has one (sarees and unstitched material skipped as free size)")
    if pa["noType"]:
        add("type", "Products", "low", f"{len(pa['noType'])} products have no product type",
            "Product type helps Google and AI tools group the catalogue.", pa["noType"], len(pa["noType"]))
    st, home = _get(site + "/")
    types = jsonld_types(home)
    if not types & {"Organization", "LocalBusiness", "ClothingStore", "Store", "OnlineStore"}:
        add("orgschema", "AI-readability", "high", "Home page has no store or organisation markup",
            "Markup tells AI tools the shop's name, address, phone and hours in a form they can trust.",
            fix="Add ClothingStore markup with both store addresses, phone and opening hours.")
    if products:
        st, ph = _get(f"{site}/products/{products[0].get('handle')}")
        if "Product" not in jsonld_types(ph):
            add("productschema", "AI-readability", "medium", "Product pages have no product markup",
                "Product markup gives price, stock and reviews to Google and AI tools.")
    st, smap = _get(site + "/sitemap.xml")
    page_urls = []
    for sm in re.findall(r"<loc>([^<]*sitemap_pages[^<]*)</loc>", smap):
        _, pages_xml = _get(sm.replace("&amp;", "&"))
        page_urls += re.findall(r"<loc>([^<]+)</loc>", pages_xml)
    handles = " ".join(u.lower() for u in page_urls)
    if "faq" not in handles:
        add("faq", "Pages", "high", "No FAQ page",
            "AI tools answer shopper questions straight from FAQ pages. Without one they quote others.",
            fix="Add an FAQ page (sizes, delivery to Tamil Nadu and Karnataka, exchange, store timings) with FAQ markup.")
    if "size" not in handles and "fit" not in handles:
        add("sizeguide", "Pages", "medium", "No size guide page",
            "Shoppers ask \"what size blouse for 36 bra\"; a size guide lets AI tools answer with AADYA.")
    st_ship, _ = _get(site + "/policies/shipping-policy")
    if st_ship != 200 and "shipping" not in handles and "delivery" not in handles:
        add("shipping", "Pages", "medium", "No shipping or delivery page",
            "Answers about delivery to Chennai or Bengaluru need a page that says AADYA delivers there.")
    st_llms, _ = _get(site + "/llms.txt")
    if st_llms != 200:
        add("llms", "AI-readability", "low", "No llms.txt file",
            "A short llms.txt summarising the store helps some AI tools. Optional.")
    out = {"at": iso(now_ist()), "site": site, "products": len(products), "pages": len(page_urls),
           "findings": findings, "passed": passed, "notChecked": not_checked, "blockedBots": blocked,
           "productsNote": "Products shown = active and on the Online Store (the public feed hides drafts and archived items; it includes out-of-stock items).", "schema": sorted(types)}
    db.put("CONFIG", "visaudit", out)
    return out


def latest_audit():
    a = db.get("CONFIG", "visaudit")
    if a:
        a.pop("pk", None)
        a.pop("sk", None)
    return a


# ---------------- improvement engine ----------------

AUDIT_IMPACT = {"high": 5, "medium": 3, "low": 1}
AUDIT_EFFORT = {"robots": 1, "thin": 4, "fabric": 2, "alt": 2, "size": 2, "type": 1, "orgschema": 2,
                "productschema": 2, "faq": 2, "sizeguide": 2, "shipping": 1, "llms": 1}


def build_fixes(run=None, audit=None, cfg=None):
    cfg = cfg or config.get("visibility")
    run = run if run is not None else latest_run(done_only=True)
    audit = audit if audit is not None else latest_audit()
    fixes = []
    if run and run.get("status") == "done":
        items = [a for a in answers(run["id"]) if not a.get("error")]
        # 1. Questions where no engine named AADYA, grouped by product and city.
        # Store cities keep a page per product; every other place is one delivery page.
        groups = {}
        stores = set(cfg["profile"].get("storeCities") or ["Kochi"])
        for a in items:
            city = a.get("city") or ""
            key = (a.get("product") or "", city) if city in stores else ("", "@delivery")
            groups.setdefault(key, []).append(a)
        for (product, city), arr in groups.items():
            if city == "@delivery":
                missed = [a for a in arr if not a.get("named")]
                if not missed:
                    continue
                places = sorted({a.get("city") for a in missed if a.get("city")})
                qs = sorted({a["question"] for a in missed})
                rivals = sorted({c for a in missed for c in (a.get("competitors") or [])})
                fixes.append({
                    "id": "content-delivery-page", "type": "content", "delivery": True,
                    "title": f"Not named for delivery outside Kochi ({', '.join(places[:5])}{'…' if len(places) > 5 else ''})",
                    "reason": f"AADYA wasn't named in {len(missed)} answer(s) about other places: " + " | ".join(q[:60] for q in qs[:3]),
                    "action": "Keep the Shipping Policy page (goaadya.com/pages/shipping-policy) naming these places and link it from "
                              "the Readymade and Stretchable collections. Post reels and Business Profile updates that mention delivery to them.",
                    "evidence": rivals[:5], "impact": min(10, 3 + len(places)), "effort": 3,
                    "product": "Readymade and StretchFit blouses", "place": "delivery", "cities": places,
                    "langs": ["English", "Tamil"], "questions": qs[:8]})
                continue
            if any(a.get("named") for a in arr):
                continue
            qs = sorted({a["question"] for a in arr})
            langs = sorted({a.get("lang") or "" for a in arr})
            rivals = sorted({c for a in arr for c in (a.get("competitors") or [])})
            cities = sorted({a.get("city") for a in arr if a.get("city") and a.get("city") != city})
            fixes.append({
                "id": f"content-{product}-{city}".lower().replace(" ", "-"), "type": "content",
                "title": f"Not named for {product.lower() or 'these questions'} in {city}"
                         + (f" ({', '.join(cities[:4])}{'…' if len(cities) > 4 else ''})" if cities else ""),
                "reason": f"No AI engine named AADYA in {len(arr)} answer(s): " + " | ".join(q[:70] for q in qs[:3]),
                "action": f"Add or improve a {product or 'collection'} page that says AADYA delivers to {city}"
                          + (f", in {', '.join(langs)}" if langs else "") + ". Post about it on Instagram and the Business Profile.",
                "evidence": rivals[:5], "impact": min(10, 2 + 2 * len(qs)), "effort": 3,
                "product": product, "place": city, "cities": cities, "langs": langs, "questions": qs[:6]})
        # 2. Listing and review sites the engines trust for competitors but never for AADYA.
        own = tuple(cfg["profile"].get("domains") or ["-"])
        for s in source_map(items, cfg):
            if s["own"] or s["withBrand"] or s["answers"] < 2 or s["domain"].endswith(NO_OUTREACH):
                continue
            site = s["site"] or s["domain"]
            listing = bool(s["site"])
            fixes.append({
                "id": f"source-{s['domain']}", "type": "listing" if listing else "outreach",
                "title": f"Get AADYA on {site}",
                "reason": (f"Cited in {s['answers']} answers for {', '.join(s['withCompetitors'][:3])}, never for AADYA."
                           if s["withCompetitors"] else f"Cited in {s['answers']} answers that didn't name AADYA."),
                "action": (f"Create or claim AADYA's {site} listing with the same name, address, phone and timings as Google."
                           if listing else f"Ask {s['domain']} to include AADYA (send product photos, store details)."),
                "evidence": [s["domain"]], "impact": min(10, 2 + s["answers"]), "effort": 2 if listing else 3,
                "domain": s["domain"], "own": s["domain"].endswith(own)})
        # 3. Negative mentions.
        neg = [a for a in items if a.get("sentiment") == "negative"]
        if neg:
            fixes.append({"id": "negative", "type": "reputation", "title": "AI answers say something negative about AADYA",
                          "reason": "; ".join((a.get("said") or a["question"])[:90] for a in neg[:3]),
                          "action": "Check the cited sources, reply to the reviews behind it, and ask happy customers for reviews.",
                          "evidence": [], "impact": 8, "effort": 2})
    for f in (audit or {}).get("findings") or []:
        fixes.append({"id": "audit-" + f["id"], "type": "store", "title": f["title"], "reason": f["detail"],
                      "action": f.get("fix") or "", "evidence": f.get("examples") or [], "check": f["id"],
                      "impact": AUDIT_IMPACT.get(f["severity"], 2) + (1 if f["area"] == "AI-readability" else 0),
                      "effort": AUDIT_EFFORT.get(f["id"], 2)})
    status = db.get("CONFIG", "visfixes") or {}
    drafts = {d["sk"]: d.get("status") for d in db.query("VISDRAFT")}
    for f in fixes:
        f["status"] = status.get(f["id"], "open")
        f["draft"] = drafts.get(f["id"])
        f["score"] = round(f["impact"] / f["effort"], 2)
    open_first = sorted(fixes, key=lambda f: (f["status"] != "open", -f["score"], -f["impact"]))
    return open_first


def set_fix(fid, status):
    if status not in ("open", "done", "dismissed"):
        raise ApiError(400, "Unknown status")
    s = db.get("CONFIG", "visfixes") or {}
    s.pop("pk", None)
    s.pop("sk", None)
    s[fid] = status
    db.put("CONFIG", "visfixes", s)
    return {"id": fid, "status": status}


# ---------------- question bank ----------------

def suggest_questions(cfg, count=10, lang="English"):
    key = captions.ai_key()
    if not key:
        raise ApiError(400, "Add an Anthropic API key to suggest questions")
    p = cfg["profile"]
    have = [q["text"] for q in cfg.get("questions") or []]
    prompt = (
        f"Write {count} questions a shopper in India might ask ChatGPT, Claude or Gemini when looking for a shop like this. "
        f"Write them in {lang}, the way people really type them (short, natural). Mix cities and products. "
        "Don't name the shop. Don't repeat these existing questions.\n"
        f"Shop type: {p.get('about')}\nProducts: {', '.join(p.get('products') or [])}\n"
        f"Cities: {', '.join(p.get('cities') or [])}\nExisting: {json.dumps(have, ensure_ascii=False)}\n"
        'Return JSON only: [{"text":"...","city":"one of the cities","product":"one of the products"}]'
    )
    r = request("POST", "https://api.anthropic.com/v1/messages",
                json_body={"model": cfg["models"]["analysis"], "max_tokens": 1500,
                           "messages": [{"role": "user", "content": prompt}]},
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=25)
    raw = "".join(x.get("text", "") for x in r.get("content", []))
    m = re.search(r"\[.*\]", raw, re.S)
    try:
        items = json.loads(m.group(0)) if m else []
    except ValueError:
        items = []
    out = []
    for it in items[:count]:
        if isinstance(it, dict) and str(it.get("text") or "").strip():
            out.append({"text": it["text"].strip()[:300], "lang": lang,
                        "city": it.get("city") if it.get("city") in (p.get("cities") or []) else (p.get("cities") or [""])[0],
                        "product": it.get("product") if it.get("product") in (p.get("products") or []) else (p.get("products") or [""])[0],
                        "on": True})
    return out


# ---------------- weekly schedule ----------------

def weekly_due(cfg=None, now=None):
    cfg = cfg or config.get("visibility")
    now = now or now_ist()
    sch = cfg.get("schedule") or {}
    if not sch.get("enabled") or DAY_NAMES[now.weekday()] != sch.get("day", "Sun"):
        return False
    last = latest_run()
    return not (last and last["sk"][:10] == now.strftime("%Y-%m-%d"))


def _shopify_ok():
    from . import shopify
    return shopify.configured()


def overview():
    cfg = config.get("visibility")
    run = latest_run()
    done = latest_run(done_only=True)
    keys = engine_keys()
    history = [{"id": r["id"], "rate": (r.get("summary") or {}).get("overall", {}).get("rate"),
                "named": (r.get("summary") or {}).get("overall", {}).get("named"),
                "answers": (r.get("summary") or {}).get("overall", {}).get("answers"),
                "share": (r.get("summary") or {}).get("share"), "costUsd": r.get("costUsd")}
               for r in list_runs(12) if r.get("status") == "done" and r.get("summary")]
    return {
        "config": cfg, "run": {k: v for k, v in (run or {}).items() if k not in ("pk", "queue")} or None,
        "latest": {k: v for k, v in (done or {}).items() if k not in ("pk", "queue")} or None,
        "history": list(reversed(history)),
        "keys": {e: bool(keys.get(e)) for e in ENGINES},
        "shopify": _shopify_ok(),
        "spendUsd": round(spend(), 2), "audit": latest_audit(),
        "thisWeek": {"questions": len(questions_for_run(cfg)), "engines": available_engines(cfg),
                     "skipped": [] if week_number() % 2 == 0 else list(cfg.get("everyOtherWeek") or [])},
    }
