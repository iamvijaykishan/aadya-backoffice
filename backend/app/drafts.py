"""Draft the fix for an AI-visibility finding, and apply approved drafts to Shopify (with undo).

Every draft uses only the store profile facts and the store's own product data. Pages are created
hidden; nothing goes live on the website until the owner publishes it in Shopify.

VISDRAFT/<fixId>: {kind, status: drafted|applied|partly|undone, content..., applied: {...}}
"""
import json
import re

from . import captions, config, db, shopify, visibility
from .http import ApiError, request
from .util import iso, now_ist

PAGE_KINDS = ("page",)
BATCH_PRODUCTS = 6
BATCH_ALTS = 15
LOCAL_LANG = {"Kerala": "Malayalam", "Tamil Nadu": "Tamil", "Karnataka": "Kannada"}


def _ai(prompt, max_tokens=2500, timeout=150):
    key = captions.ai_key()
    if not key:
        raise ApiError(400, "Add an Anthropic API key to draft fixes")
    cfg = config.get("visibility")
    # Pages go on the live website, so drafts use the stronger model (better Malayalam and Tamil); fall back if unavailable.
    models = [m for m in [cfg["models"].get("draft"), cfg["models"]["analysis"]] if m]
    r, model = None, models[-1]
    for model in models:
        try:
            r = request("POST", "https://api.anthropic.com/v1/messages",
                        json_body={"model": model, "max_tokens": max_tokens, "messages": [{"role": "user", "content": prompt}]},
                        headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=timeout)
            break
        except ApiError as e:
            if model == models[-1] or e.status not in (400, 404):
                raise
    u = r.get("usage") or {}
    visibility.add_spend(visibility.token_cost(model, u.get("input_tokens"), u.get("output_tokens")))
    raw = "".join(x.get("text", "") for x in r.get("content", []))
    m = re.search(r"[\[{].*[\]}]", raw, re.S)
    why = f"(model {model}, stop {r.get('stop_reason')}, {len(raw)} chars)"
    if not m:
        print("AI draft without JSON", why, raw[:500])
        raise ApiError(502, f"The AI's draft came back empty {why}. Try again.")
    try:
        return json.loads(m.group(0))
    except ValueError:
        print("AI draft bad JSON", why, raw[:300], raw[-300:])
        raise ApiError(502, f"The AI's draft came back in the wrong shape {why}. Try again.")


def _facts(cfg):
    p = cfg["profile"]
    stores = "; ".join(f"{s['name']}: {s['address']}" for s in p.get("stores") or [])
    return (f"Shop: {p['name']} ({p.get('website')}). {p.get('about', '')}\nStores: {stores}\n"
            f"Phone: {p.get('phone', '')}. WhatsApp: {p.get('whatsapp', '')}. Instagram: @{p.get('instagram', '')}\n"
            f"{p.get('facts', '')}")


RULES = ("Use ONLY the facts given. Never invent prices, fabrics, sizes, delivery times, awards, reviews or "
         "numbers. Plain, warm, specific language; no hype words like 'best', 'premium quality' or 'world-class'. ")


SCRIPTS = {"Malayalam": r"[\u0D00-\u0D7F]", "Tamil": r"[\u0B80-\u0BFF]", "Hindi": r"[\u0900-\u097F]", "Kannada": r"[\u0C80-\u0CFF]"}
OTHER_SCRIPTS = r"[\u0590-\u05FF\u0600-\u06FF\u0900-\u0DFF\u0E00-\u0E7F\u3040-\u30FF\u4E00-\u9FFF\uAC00-\uD7AF]"


def clean_local(html, lang):
    """The local-language section must be in that script only. Mixed scripts (seen with Tamil) mean a bad translation."""
    own = SCRIPTS.get(lang)
    if not html or not own:
        return None
    stray = [c for c in re.findall(OTHER_SCRIPTS, html) if not re.match(own, c)]
    if stray or len(re.findall(own, html)) < 50:
        return None
    if html.count("<p") != html.count("</p>"):
        return None
    return html


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60]


# ---------------- drafting ----------------

def find_fix(fid):
    for f in visibility.build_fixes():
        if f["id"] == fid:
            return f
    raise ApiError(404, "That fix isn't in the current list. Reload the page.")


def get_draft(fid):
    d = db.get("VISDRAFT", fid)
    if d:
        d.pop("pk", None)
    return d


def save(fid, d):
    d["fixId"] = fid
    d.setdefault("createdAt", iso(now_ist()))
    d["updatedAt"] = iso(now_ist())
    db.put("VISDRAFT", fid, d)
    d.pop("pk", None)
    return d


def request_draft(fid, more=False):
    """Mark a draft as being written; the background job writes it (AI drafts can take 30-60 seconds)."""
    find_fix(fid)
    d = get_draft(fid) or {}
    if d.get("status") not in ("drafting", "failed"):
        d["prevStatus"] = d.get("status")
    d.update({"status": "drafting", "requestedAt": iso(now_ist()), "more": bool(more), "error": ""})
    return save(fid, d)


def run_draft(fid, more=False):
    try:
        return draft(fid, more)
    except Exception as e:  # keep the error on the draft so the screen can show it
        d = get_draft(fid) or {}
        d.update({"status": "failed" if not d.get("kind") else (d.get("prevStatus") or "drafted"),
                  "error": str(getattr(e, "message", e))[:300]})
        return save(fid, d)


def draft(fid, more=False):
    f = find_fix(fid)
    cfg = config.get("visibility")
    old = get_draft(fid)
    if old and old.get("status") in ("drafting", "failed"):
        old["status"] = old.get("prevStatus") or "drafted"
    if f["type"] == "content" and f.get("delivery"):
        d = draft_delivery_page(f, cfg)
    elif f["type"] == "content":
        d = draft_content_page(f, cfg)
    elif f["type"] in ("listing", "outreach"):
        d = draft_listing(f, cfg)
    elif f["type"] == "reputation":
        d = draft_review_message(f, cfg)
    else:
        check = f.get("check")
        if check in ("faq", "shipping", "sizeguide"):
            d = draft_info_page(check, cfg)
        elif check == "thin":
            d = draft_descriptions(cfg, old, more)
        elif check == "alt":
            d = draft_alts(cfg)
        elif check == "orgschema":
            d = draft_store_markup(cfg)
        elif check == "robots":
            d = {"kind": "manual", "title": "Let AI crawlers read the store",
                 "steps": ["In Shopify admin, open Online Store > Themes > Edit code.",
                           "Open templates/robots.txt.liquid (add it if missing: Add a new template > robots).",
                           "Remove any Disallow: / rules for GPTBot, ClaudeBot, Google-Extended, PerplexityBot and OAI-SearchBot.",
                           "Save, then run the store audit again."]}
        elif check == "llms":
            d = draft_llms(cfg)
        else:
            d = draft_manual(f)
    d["status"] = "drafted"
    d["error"] = ""
    d["fixTitle"] = f["title"]
    if old and old.get("status") in ("applied", "partly") and d["kind"] == old.get("kind") and d["kind"] in ("products", "alts"):
        d["applied"] = old.get("applied") or {}
        d["status"] = "partly"
    return save(fid, d)


def draft_content_page(f, cfg):
    region = visibility.region_of(cfg, f.get("place")) or f.get("place")
    langs = [l for l in f.get("langs") or [] if l != "English"]
    local = langs[0] if langs else LOCAL_LANG.get(region, "")
    places = [f["place"]] + list(f.get("cities") or [])
    prompt = (
        "Write a web page for a boutique's Shopify store so AI assistants and Google can confidently recommend it to "
        f"shoppers asking about {f.get('product') or 'blouses'} in {', '.join(places[:8])}. "
        f"Shoppers asked questions like: {json.dumps(f.get('questions') or [], ensure_ascii=False)}.\n"
        "The page must say clearly what the shop sells, that it delivers to these places (and how long it takes), how "
        "to choose a size, how to order (website, WhatsApp, or visit the stores), and end with 4-6 short FAQ "
        "questions and answers written the way shoppers ask them. "
        + RULES +
        "\nReturn JSON only: {\"title\":\"page title under 60 characters\",\"meta\":\"meta description under 155 characters\","
        "\"html\":\"page body in English as simple HTML using h2, p, ul, li only\""
        + (f",\"html_local\":\"the same page written naturally in {local} script (not word-for-word), same HTML tags\"" if local else "")
        + "}\n\nFACTS:\n" + _facts(cfg)
    )
    out = _ai(prompt, 14000)
    if not out.get("html"):
        raise ApiError(502, "The AI's draft had no page text. Try again.")
    note_extra = ""
    if local and out.get("html_local") and not clean_local(out["html_local"], local):
        out["html_local"] = None
        note_extra = f" The {local} section was left out: the AI's translation mixed in other scripts. Redraft to try again."
    if local and out.get("html_local"):
        out["html"] = (out.get("html") or "") + f'\n<hr>\n<div lang="{ {"Malayalam": "ml", "Tamil": "ta", "Hindi": "hi", "Kannada": "kn"}.get(local, "") }">\n' + out["html_local"] + "\n</div>"
    title = (out.get("title") or f"{f.get('product')} with delivery to {f['place']}")[:70]
    return {"kind": "page", "title": title, "handle": slug(title), "meta": out.get("meta", "")[:160],
            "html": out.get("html") or "", "note": "Created as a hidden page. Check it in Shopify, add a few product links or photos, then publish and link it from the menu or the collection." + note_extra}


def draft_delivery_page(f, cfg):
    prompt = (
        "Write ONE delivery page for a Kerala boutique's Shopify store, so AI assistants and Google can recommend it to "
        "shoppers outside Kochi. Two clear sections: 'Across India' (free 2-4 day delivery to Kerala, Tamil Nadu and Karnataka, "
        "rest of India) and 'International' (Australia, the UK and the UAE named clearly; delivery time; how shipping is charged; "
        "how to order on WhatsApp or Instagram). Name the main cities once each in a short 'We deliver to' line "
        f"(for example {', '.join(f.get('cities') or [])} and Chennai, Bengaluru, Coimbatore, Madurai, Sydney, Melbourne, London, Dubai, Abu Dhabi) - "
        "do NOT write a paragraph per city. Explain how to choose a size from far away (WhatsApp bra size, video call). "
        "End with 6-8 short FAQs shoppers in those places ask. " + RULES +
        "\nReturn JSON only: {\"title\":\"page title under 60 characters\",\"meta\":\"under 155 characters\","
        "\"html\":\"English page as simple HTML using h2, h3, p, ul, li only\","
        "\"html_local\":\"a shorter version of the 'Across India' section and FAQs in natural Tamil script, same tags\"}"
        "\n\nFACTS:\n" + _facts(cfg))
    out = _ai(prompt, 14000)
    html = out.get("html") or ""
    if out.get("html_local") and not clean_local(out["html_local"], "Tamil"):
        out["html_local"] = None
    if out.get("html_local"):
        html += '\n<hr>\n<div lang="ta">\n' + out["html_local"] + "\n</div>"
    title = (out.get("title") or "We deliver across India and abroad")[:70]
    return {"kind": "page", "title": title, "handle": "delivery", "meta": out.get("meta", "")[:160], "html": html,
            "note": "Created as a hidden page. Publish it, add it to the main menu and footer, and link it from the Readymade "
                    "and Stretchable collections. If a 'delivery' page already exists, change the handle first."}


INFO_PAGES = {
    "faq": ("Frequently asked questions", "an FAQ page with 10-14 questions shoppers ask about sizes, delivery to Kerala, "
            "Tamil Nadu and Karnataka, exchanges, payment, store visits and timings, each with a direct 1-3 sentence answer"),
    "shipping": ("Delivery and shipping", "a delivery page: where the shop delivers (Kerala, Tamil Nadu, Karnataka, rest of "
                 "India, abroad), dispatch and delivery times, how to track, exchange window, plus 4 short FAQs"),
    "sizeguide": ("Blouse size guide", "a blouse size guide page: how to measure, how to choose between sizes, the bra-size "
                  "WhatsApp help, exchange window. Where the actual size chart goes, write exactly [PASTE AADYA SIZE CHART HERE] "
                  "on its own line - do NOT invent any measurements. End with 4 short FAQs"),
}


def draft_info_page(check, cfg):
    title, what = INFO_PAGES[check]
    out = _ai(f"Write {what}, for a boutique's Shopify store. " + RULES +
              "\nReturn JSON only: {\"title\":\"...\",\"meta\":\"under 155 characters\",\"html\":\"simple HTML using h2, h3, p, ul, li only\"}"
              "\n\nFACTS:\n" + _facts(cfg), 3500)
    t = out.get("title") or title
    note = "Created as a hidden page. Check it in Shopify, then publish and add it to the footer menu."
    if check == "sizeguide":
        note = "Replace [PASTE AADYA SIZE CHART HERE] with the real chart in Shopify before publishing. " + note
    return {"kind": "page", "title": t[:70], "handle": slug(t), "meta": out.get("meta", "")[:160],
            "html": out.get("html") or "", "note": note}


def draft_listing(f, cfg):
    p = cfg["profile"]
    site = f["title"].replace("Get AADYA on ", "")
    stores = [{"name": f"{p['name']} - {s['name']}", "address": s["address"], "phone": p.get("phone"),
               "whatsapp": p.get("whatsapp"), "hours": p.get("timings"), "website": p.get("website")}
              for s in p.get("stores") or []]
    out = _ai(f"Write listing text for a boutique on {site}. " + RULES +
              "\nReturn JSON only: {\"short\":\"one line under 120 characters\",\"long\":\"100-150 word description\","
              "\"categories\":[\"3-5 listing categories\"],\"keywords\":[\"8-12 search keywords shoppers use\"],"
              + ("\"message\":\"a short polite email asking the site to include the shop, under 120 words\"" if f["type"] == "outreach" else "\"message\":\"\"")
              + "}\n\nFACTS:\n" + _facts(cfg), 1500)
    return {"kind": "listing", "site": site, "domain": f.get("domain"), "stores": stores,
            "short": out.get("short", ""), "long": out.get("long", ""), "categories": out.get("categories") or [],
            "keywords": out.get("keywords") or [], "message": out.get("message", ""),
            "note": "Use exactly the same name, address, phone and hours on every site and on Google. Mark this fix done once the listing is live."}


def draft_review_message(f, cfg):
    out = _ai("Write a short WhatsApp message a boutique sends a customer 3 days after delivery, thanking them and asking "
              "for a Google review, in English and in Malayalam. Under 60 words each. Include a placeholder {{review_link}}. "
              + RULES + "\nReturn JSON only: {\"english\":\"...\",\"malayalam\":\"...\"}\n\nFACTS:\n" + _facts(cfg), 800)
    return {"kind": "message", "english": out.get("english", ""), "malayalam": out.get("malayalam", ""),
            "note": "Submit this as a Wati template, then send it after each delivery. Reply to every review, good or bad."}


def _public_products(cfg):
    site = cfg["profile"]["website"].rstrip("/")
    out = []
    for page in range(1, 5):
        st, body = visibility._get(f"{site}/products.json?limit=250&page={page}", timeout=15)
        try:
            batch = json.loads(body).get("products", []) if st == 200 else []
        except ValueError:
            batch = []
        out += batch
        if len(batch) < 250:
            break
    return out


def draft_descriptions(cfg, old=None, more=False):
    done = set(((old or {}).get("applied") or {}).get("products", {}).keys())
    if more:
        done |= {i["id"] for i in (old or {}).get("items") or []}
    prods = [p for p in _public_products(cfg) if len(re.sub(r"<[^>]+>", " ", p.get("body_html") or "").split()) < 40]
    todo = [p for p in prods if str(p["id"]) not in done][:BATCH_PRODUCTS]
    if not todo:
        return {"kind": "products", "items": [], "remaining": 0, "doneIds": sorted(done),
                "note": "All short descriptions have been drafted."}
    facts = [{"id": str(p["id"]), "title": p.get("title"), "type": p.get("product_type"), "tags": p.get("tags"),
              "options": [{"name": o.get("name"), "values": o.get("values")} for o in p.get("options") or []],
              "price": (p.get("variants") or [{}])[0].get("price"),
              "current": re.sub(r"<[^>]+>", " ", p.get("body_html") or "").strip()[:400]} for p in todo]
    out = _ai("Rewrite these product descriptions for a boutique's online store, 60-110 words each. Cover what it is, "
              "fabric and style (only if stated in the title, tags or current text), fit and the sizes offered (from options), "
              "and occasions. Then one line: 'Need help with size? WhatsApp your bra size.' " + RULES +
              "If a fact like fabric isn't given, leave it out.\nReturn JSON only: [{\"id\":\"...\",\"html\":\"<p>...</p><ul><li>...</li></ul>\"}]"
              f"\n\nPRODUCTS: {json.dumps(facts, ensure_ascii=False)}\n\nSHOP FACTS:\n" + _facts(cfg), 3500)
    by_id = {str(x.get("id")): x.get("html", "") for x in out if isinstance(x, dict)} if isinstance(out, list) else {}
    items = [{"id": str(p["id"]), "title": p.get("title"), "handle": p.get("handle"),
              "before": re.sub(r"<[^>]+>", " ", p.get("body_html") or "").strip()[:400], "html": by_id.get(str(p["id"]), "")}
             for p in todo if by_id.get(str(p["id"]))]
    return {"kind": "products", "items": items, "remaining": max(0, len(prods) - len(done) - len(todo)),
            "doneIds": sorted(done | {i["id"] for i in items}),
            "note": f"{len(items)} products drafted. Edit if needed, apply, then draft the next batch."}


def alt_for(title, n):
    base = re.sub(r"\s*\|\s*", ", ", title or "").strip()
    return base if n == 0 else f"{base}, view {n + 1}"


def draft_alts(cfg):
    items = []
    for p in _public_products(cfg):
        missing = [i for i, img in enumerate(p.get("images") or []) if not (img.get("alt") or "").strip()]
        if missing:
            items.append({"id": str(p["id"]), "title": p.get("title"), "images": len(p.get("images") or []),
                          "missing": len(missing), "example": alt_for(p.get("title"), 0)})
    return {"kind": "alts", "items": items, "pattern": "Product name, then ', view 2', ', view 3'… for extra photos",
            "note": f"Fills in missing alt text on {sum(i['missing'] for i in items)} images across {len(items)} products, "
                    f"{BATCH_ALTS} products per click. Existing alt text is never changed."}


def draft_store_markup(cfg):
    p = cfg["profile"]
    url = p["website"].rstrip("/")
    blocks = []
    for s in p.get("stores") or []:
        parts = [x.strip() for x in s["address"].split(",")]
        blocks.append({
            "@type": "ClothingStore", "name": f"{p['name']} - {s['name']}", "url": url,
            "telephone": (p.get("phone") or "").replace(" ", ""),
            "address": {"@type": "PostalAddress", "streetAddress": ", ".join(parts[:-2]) or s["address"],
                        "addressLocality": parts[-2] if len(parts) >= 2 else "", "addressRegion": parts[-1] if parts else "",
                        "addressCountry": "IN"},
            "openingHoursSpecification": [{"@type": "OpeningHoursSpecification",
                                           "dayOfWeek": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"],
                                           "opens": "09:30", "closes": "19:30"}],
            "sameAs": [f"https://www.instagram.com/{p.get('instagram')}"] if p.get("instagram") else [],
        })
    data = {"@context": "https://schema.org", "@graph": [
        {"@type": "Organization", "name": p["name"], "url": url, "sameAs": blocks[0]["sameAs"] if blocks else []}] + blocks}
    code = '<script type="application/ld+json">\n' + json.dumps(data, indent=2, ensure_ascii=False) + "\n</script>"
    return {"kind": "snippet", "title": "Store markup for the home page", "code": code,
            "steps": ["Check the addresses and phone above are exactly as on Google.",
                      "In Shopify admin: Online Store > Themes > ... > Edit code > layout/theme.liquid.",
                      "Paste the code just before </head> and Save.",
                      "Test the home page at https://search.google.com/test/rich-results, then run the store audit again."]}


def draft_llms(cfg):
    p = cfg["profile"]
    text = (f"# {p['name']}\n\n> {p.get('about', '')}\n\n## Stores\n"
            + "\n".join(f"- {s['name']}: {s['address']}" for s in p.get("stores") or [])
            + f"\n\n## Contact\n- Phone: {p.get('phone')}\n- WhatsApp: {p.get('whatsapp')}\n- Website: {p.get('website')}\n\n"
            f"## Facts\n{p.get('facts', '')}\n")
    return {"kind": "snippet", "title": "llms.txt", "code": text,
            "steps": ["Shopify can't host a file at the site root directly. Optional: skip this fix, or use an app that serves /llms.txt.",
                      "This text also works well as the About page."]}


def draft_manual(f):
    steps = {
        "fabric": ["Open each product in Shopify and add the fabric to the description or tags (e.g. 'Fabric: Cotton').",
                   "If the fabric isn't known, check with the supplier before adding it."],
        "size": ["For blouses, add a Size option with the sizes offered.", "Sarees without sizes can be ignored."],
        "type": ["Set Product type (e.g. Blouse, Saree, Kurti) on each product. Bulk edit in Shopify: Products > select > Bulk edit."],
        "productschema": ["Your theme's product template doesn't output product markup. Ask the theme developer, or switch to a recent Shopify theme that includes it."],
    }.get(f.get("check"), ["Follow the 'Do this' line on the fix."])
    return {"kind": "manual", "title": f["title"], "steps": steps, "examples": f.get("evidence") or []}


def update(fid, changes):
    d = get_draft(fid)
    if not d:
        raise ApiError(404, "No draft yet")
    for k in ("title", "handle", "meta", "html", "short", "long", "message", "english", "malayalam", "code"):
        if k in changes:
            d[k] = changes[k]
    if "items" in changes and d.get("kind") == "products":
        edits = {str(i.get("id")): i.get("html") for i in changes["items"]}
        for i in d.get("items") or []:
            if i["id"] in edits and edits[i["id"]] is not None:
                i["html"] = edits[i["id"]]
    return save(fid, d)


# ---------------- applying to Shopify ----------------

def apply(fid):
    d = get_draft(fid)
    if not d:
        raise ApiError(404, "Draft the fix first")
    kind = d.get("kind")
    applied = d.get("applied") or {}
    if kind == "page":
        if applied.get("pageId"):
            raise ApiError(400, "This page is already in Shopify")
        page = shopify.create_page(d["title"], d["handle"], d["html"])
        applied = {"pageId": page["id"], "handle": page.get("handle"), "at": iso(now_ist())}
        d["status"] = "applied"
    elif kind == "products":
        prods = applied.setdefault("products", {})
        for i in d.get("items") or []:
            if i["id"] in prods or not i.get("html"):
                continue
            pid = shopify.gid("Product", i["id"])
            prods[i["id"]] = {"before": shopify.product_description(pid), "at": iso(now_ist())}
            shopify.set_product_description(pid, i["html"])
        d["status"] = "partly" if d.get("remaining") else "applied"
    elif kind == "alts":
        done = applied.setdefault("alts", {})
        todo = [i for i in d.get("items") or [] if i["id"] not in done][:BATCH_ALTS]
        for i in todo:
            media = shopify.product_images(shopify.gid("Product", i["id"]))
            changes = [{"id": m["id"], "alt": alt_for(i["title"], n)} for n, m in enumerate(media) if not (m.get("alt") or "").strip()]
            if changes:
                shopify.set_alts(changes)
            done[i["id"]] = [c["id"] for c in changes]
        left = len([i for i in d.get("items") or [] if i["id"] not in done])
        d["status"] = "partly" if left else "applied"
        d["left"] = left
    else:
        raise ApiError(400, "This fix is done by hand. Follow the steps, then mark it done.")
    d["applied"] = applied
    return save(fid, d)


def undo(fid):
    d = get_draft(fid)
    if not d or not d.get("applied"):
        raise ApiError(400, "Nothing to undo")
    a = d["applied"]
    if d["kind"] == "page" and a.get("pageId"):
        shopify.delete_page(a["pageId"])
    elif d["kind"] == "products":
        for pid, info in (a.get("products") or {}).items():
            shopify.set_product_description(shopify.gid("Product", pid), info.get("before") or "")
    elif d["kind"] == "alts":
        ids = [mid for arr in (a.get("alts") or {}).values() for mid in arr]
        shopify.set_alts([{"id": mid, "alt": ""} for mid in ids])
    d["applied"] = {}
    d["status"] = "undone"
    return save(fid, d)
