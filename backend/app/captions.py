"""Captions. The default caption is built from the team's details with no AI
(no cost). "Write with AI" calls Claude Haiku only when the owner clicks it and
an Anthropic API key is stored."""
from . import secretstore
from .http import ApiError, request


import html as _html
import json as _json
import re as _re
import urllib.parse as _up

from . import util


_FILE_TITLE = [
    r"\breel\s*\d+\b", r"^\d{4}[\s_\-.]\d{1,2}[\s_\-.]\d{1,2}\b", r"\bv\d+\s*$",
    r"^(img|vid|mov|dsc|pxl|video|clip|final|export|untitled|copy|whatsapp)(?=[\s_\-\d]|$)",
]


def is_file_title(t):
    """True when a 'title' is really a file name ('2026 11 21 reel 01', 'IMG_4432', 'final v2'),
    so it must never be posted as the product name."""
    t = (t or "").strip()
    if len(_re.sub(r"[^A-Za-z]", "", t)) < 3:
        return True
    return any(_re.search(p, t, _re.I) for p in _FILE_TITLE)


def product_name(reel):
    t = (reel.get("title") or "").strip()
    return "" if is_file_title(t) else t


def youtube_title(reel):
    """Product name, else the caption's first real line (no emojis or hashtags), else 'AADYA'."""
    if (reel.get("ytTitle") or "").strip():
        return reel["ytTitle"].strip()[:100]
    name = product_name(reel)
    if not name:
        for ln in (reel.get("caption") or "").split("\n"):
            ln = _re.sub(r"#\S+", "", ln)
            ln = _re.sub(r"[^\w\s₹%&,.'!?\-–]", "", ln).strip(" -–")
            if len(ln) > 8:
                name = ln
                break
    return ((name or "AADYA") + " #Shorts")[:100]


def blocks(social):
    return social.get("captionBlocks") or {}


def offer_active(social, on_date=None):
    b = blocks(social)
    until = (b.get("offerUntil") or "").strip()
    if not (b.get("offer") or "").strip():
        return False
    if not until:
        return True
    return (on_date or util.today_ist().isoformat()) <= until


def _strip_html(t):
    t = _re.sub(r"<(br|/p|/li|/div)[^>]*>", "\n", t or "", flags=_re.I)
    t = _re.sub(r"<[^>]+>", "", t)
    return _re.sub(r"\n\s*\n+", "\n", _html.unescape(t)).strip()


def fetch_product(link):
    """Read a product from the AADYA Shopify site. Store-only items have no link; this is optional."""
    u = _up.urlparse(link if "://" in link else "https://" + link)
    host = (u.hostname or "").lower()
    if not (host == "goaadya.com" or host.endswith(".goaadya.com") or host.endswith(".myshopify.com")):
        raise ApiError(400, "Use a goaadya.com product link")
    m = _re.search(r"/products/([^/?#]+)", u.path)
    if not m:
        raise ApiError(400, "That isn't a product link (it should contain /products/…)")
    handle = m.group(1)
    p = None
    for path in (f"/products/{handle}.json", f"/products/{handle}.js"):
        try:
            d = request("GET", f"https://{host}{path}", headers={"User-Agent": "AADYA-backoffice"}, timeout=15)
            p = d.get("product", d)
            if p.get("title"):
                break
        except Exception:
            p = None
    if not p or not p.get("title"):
        raise ApiError(400, "Couldn't read that product from the website. Fill in the details by hand.")
    opts = p.get("options") or []
    def opt(*names):
        for o in opts:
            nm = (o.get("name") if isinstance(o, dict) else str(o)).lower()
            if any(n in nm for n in names):
                return [str(v) for v in (o.get("values") or [])] if isinstance(o, dict) else []
        return []
    variants = p.get("variants") or []
    prices = []
    for v in variants:
        try:
            pr = float(v.get("price"))
            prices.append(pr / 100 if pr > 100000 else pr)  # .js gives paise
        except (TypeError, ValueError):
            pass
    sizes = opt("size")
    return {"title": p.get("title"), "description": _strip_html(p.get("body_html") or p.get("description"))[:700],
            "price": str(int(min(prices))) if prices else "", "code": next((v.get("sku") for v in variants if v.get("sku")), ""),
            "sizes": (f"{sizes[0]}–{sizes[-1]}" if len(sizes) > 1 else (sizes[0] if sizes else "")),
            "shades": str(len(opt("colour", "color", "shade"))) if opt("colour", "color", "shade") else "",
            "type": p.get("product_type") or "", "url": f"https://{host}/products/{handle}"}


def _bullets(reel):
    out = []
    if reel.get("shades") and str(reel["shades"]).strip() not in ("0", "1"):
        out.append(f"Available in {reel['shades']} beautiful shades")
    if reel.get("sizes"):
        out.append(f"Sizes: {reel['sizes']}")
    if reel.get("price"):
        out.append(f"Price: ₹{reel['price']}")
    if reel.get("code"):
        out.append(f"Code: {reel['code']}")
    return out


def template_caption(reel, social, on_date=None):
    """Builds the full AADYA caption. AI-written parts (hook, description, bullets) are used when present."""
    b = blocks(social)
    ai = reel.get("aiParts") or {}
    name = product_name(reel)
    parts = []
    hook = ai.get("hook") or (f"✨ {name} ✨" if name else "")
    if hook:
        parts.append(hook)
    desc = ai.get("description") or (reel.get("notes") or "").strip()
    if desc:
        parts.append(desc)
    bullets = list(ai.get("bullets") or [])
    have = " ".join(bullets).lower()
    for x in _bullets(reel):  # facts always come from the fields, never invented
        key = x.split(":")[0].lower()
        if key not in have and x.lower() not in have:
            bullets.append(x)
    if bullets:
        parts.append("\n".join("🌸 " + x.lstrip("🌸•-* ").strip() for x in bullets))
    if offer_active(social, on_date):
        parts.append(b["offer"].strip())
    shop = b.get("storeOnly") if reel.get("storeOnly") else b.get("online")
    if reel.get("link") and not reel.get("storeOnly"):
        shop = f"🛍️ Shop this: {reel['link']}"
    contact = "\n".join(x for x in (shop, b.get("contact")) if x)
    if contact.strip():
        parts.append(contact.strip())
    if (social.get("captionAlways") or "").strip():
        parts.append(social["captionAlways"].strip())
    if b.get("tagline"):
        parts.append(b["tagline"].strip())
    groups = {g["name"]: g["tags"] for g in social.get("hashtagGroups", [])}
    tags = " ".join(x for x in (b.get("baseTags"), groups.get(reel.get("hashtagGroup") or "", ""), " ".join(ai.get("hashtags") or [])) if x)
    seen, uniq = set(), []
    for t in tags.split():
        if t.lower() not in seen:
            seen.add(t.lower()); uniq.append(t)
    if uniq:
        parts.append(" ".join(uniq[:20]))
    return "\n\n".join(p for p in parts if p).strip()


_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def _ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


def offer_tokens(social):
    """Words that mark a line as part of the offer (the % figure and the end date in common spellings)."""
    b = blocks(social)
    toks = set(_re.findall(r"\d+\s*%", b.get("offer") or ""))
    until = (b.get("offerUntil") or "").strip()
    if until:
        try:
            y, m, d = (int(x) for x in until.split("-"))
            mon = _MONTHS[m - 1]
            for dd in (_ordinal(d), str(d)):
                toks.update({f"{dd} {mon}", f"{dd} {mon[:3]}", f"{mon} {dd}", f"{mon[:3]} {dd}"})
        except ValueError:
            pass
    return [t for t in toks if t]


def strip_expired_offer(caption, social, on_date=None):
    """At posting time: drop every offer line if the offer has ended, however the caption words it."""
    if offer_active(social, on_date) or not caption:
        return caption
    b = blocks(social)
    off = (b.get("offer") or "").strip()
    if off:
        caption = caption.replace(off, "")
    toks = [t.lower() for t in offer_tokens(social)]
    keep = [ln for ln in caption.split("\n") if not any(t in ln.lower() for t in toks) and "offer valid" not in ln.lower()]
    return _re.sub(r"\n{3,}", "\n\n", "\n".join(keep)).strip()


def _digits(t):
    return _re.sub(r"\D", "", t or "")


def ensure_required(caption, reel, social):
    """Make sure the facts that must be in every post are there. Returns (caption, list of things added back)."""
    b = blocks(social)
    added = []
    low = caption.lower()
    phone = _re.search(r"\+?\d[\d\s]{9,}", b.get("contact") or "")
    if phone and _digits(phone.group(0))[-10:] not in _digits(caption):
        added.append("WhatsApp and stores")
        caption += "\n\n" + b["contact"].strip()
        low = caption.lower()
    for place in ("Tripunithura", "Ponnurunni"):
        if place.lower() in (b.get("contact") or "").lower() and place.lower() not in low and "WhatsApp and stores" not in added:
            added.append("WhatsApp and stores")
            caption += "\n\n" + b["contact"].strip()
            low = caption.lower()
    if not reel.get("storeOnly") and b.get("online") and "goaadya.com" not in low:
        added.append("website")
        caption += "\n" + (f"🛍️ Shop this: {reel['link']}" if reel.get("link") else b["online"])
        low = caption.lower()
    if offer_active(social):
        toks = [t.lower() for t in offer_tokens(social)]
        if toks and not any(t in low for t in toks):
            added.append("offer")
            caption = caption.rstrip() + "\n\n" + b["offer"].strip()
            low = caption.lower()
    tags = [t for t in (b.get("baseTags") or "").split() if t.lower() not in low]
    if tags:
        added.append("hashtags")
        caption = caption.rstrip() + " " + " ".join(tags) if caption.rstrip().split("\n")[-1].startswith("#") else caption.rstrip() + "\n\n" + " ".join(tags)
    return caption.strip(), added


def banned_words(caption, social):
    low = (caption or "").lower()
    return [w for w in social.get("captionNever", []) if w and w.lower() in low]


def ai_key():
    """The Anthropic key, whatever name it was saved under in aadya/anthropic."""
    d = secretstore.get("ai") or {}
    for k in ("api_key", "api-key", "apiKey", "key", "value"):
        if str(d.get(k) or "").strip():
            return str(d[k]).strip()
    for v in d.values():
        if str(v).strip().startswith("sk-ant-"):
            return str(v).strip()
    return ""


def ai_available():
    return bool(ai_key())


def ai_caption(reel, social, product=None, language="English"):
    """Claude Haiku writes the whole caption in the style of AADYA's own example captions.
    Facts come only from the reel's fields and Settings; required lines are checked afterwards."""
    key = ai_key()
    if not key:
        raise ApiError(400, "Add an Anthropic API key in AWS Secrets Manager (aadya/anthropic) to use Write with AI")
    b = blocks(social)
    facts = {k: reel.get(k) for k in ("price", "sizes", "shades", "code") if reel.get(k)}
    if product_name(reel):
        facts["product name"] = product_name(reel)
    if reel.get("notes"):
        facts["about"] = reel["notes"]
    if product and product.get("description"):
        facts["website description"] = product["description"][:600]
    fixed = {
        "offer (include it, keep the % and the end date exactly)" if offer_active(social) else "offer": (b.get("offer") if offer_active(social) else "NONE - do not mention any offer or discount"),
        "where to buy": b.get("storeOnly") if reel.get("storeOnly") else (f"Shop this: {reel['link']}" if reel.get("link") else b.get("online")),
        "contact and stores (keep the number and both store names exactly)": b.get("contact"),
        "sign-off (pick one)": [t for t in (social.get("taglines") or []) if t.strip()] or [b.get("tagline")],
        "hashtags (always include all of these, then add 1-3 that fit the product)": b.get("baseTags"),
    }
    groups = {g["name"]: g["tags"] for g in social.get("hashtagGroups", [])}
    if groups.get(reel.get("hashtagGroup") or ""):
        fixed["extra hashtags you may use"] = groups[reel["hashtagGroup"]]
    examples = "\n\n----- EXAMPLE -----\n".join(social.get("captionExamples") or [])
    never = ", ".join(social.get("captionNever", []))
    prompt = (
        "You write Instagram reel captions for AADYA, a women's ethnic wear boutique in Kochi, Kerala, known for readymade "
        f"and StretchFit blouses. Write ONE new caption in {language} for the product below, in the same voice, length, emoji "
        "style and structure as AADYA's example captions. Vary the opening and the order a little so it doesn't read like a "
        "template, but keep the same kind of sections: a hook or opening line, a short description, emoji feature lines, the "
        "offer if there is one, a short nudge to buy, where to buy, contact and stores, the sign-off, then hashtags on the last line.\n"
        "Rules: use ONLY the facts given. Never invent fabrics, colours, sizes, prices, counts or dates. If a fact isn't given, "
        f"leave it out. Never use these words: {never}. Under 1,500 characters. Return only the caption text.\n\n"
        f"PRODUCT FACTS: {_json.dumps(facts, ensure_ascii=False)}\n\n"
        f"FIXED INFORMATION: {_json.dumps(fixed, ensure_ascii=False)}\n\n"
        f"----- EXAMPLE -----\n{examples}"
    )
    r = request("POST", "https://api.anthropic.com/v1/messages",
                json_body={"model": "claude-haiku-4-5", "max_tokens": 900,
                           "messages": [{"role": "user", "content": prompt}]},
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=50)
    text = "".join(x.get("text", "") for x in r.get("content", [])).strip().strip("`").strip()
    if not text:
        raise ApiError(502, "The AI didn't return a caption. Try again.")
    return ensure_required(text[:2200], reel, social)


def ai_parts(reel, social, product=None, language="English"):
    """Claude Haiku writes only the hook, description and feature bullets. Facts come from the fields."""
    key = ai_key()
    if not key:
        raise ApiError(400, "Add an Anthropic API key in AWS Secrets Manager (aadya/anthropic) to use Write with AI")
    never = ", ".join(social.get("captionNever", []))
    facts = {k: reel.get(k) for k in ("price", "sizes", "shades", "notes") if reel.get(k)}
    if product_name(reel):
        facts["title"] = product_name(reel)
    if product:
        facts["website description"] = product.get("description", "")[:600]
        facts["type"] = product.get("type", "")
    prompt = (
        "You write Instagram reel captions for AADYA, a women's ethnic wear boutique in Kochi, Kerala, known for "
        f"readymade and StretchFit blouses. Language: {language}. Warm, festive, confident. "
        "Return ONLY JSON: {\"hook\": one line with ✨ at both ends, max 10 words; "
        "\"description\": 1-2 sentences, max 35 words, ending with one emoji; "
        "\"bullets\": 2-4 short feature lines (fit, fabric, ready to wear, occasions), no emojis, "
        "do NOT include price, sizes, shade count or codes; "
        "\"hashtags\": 1-2 product hashtags in CamelCase}. "
        f"Never use these words: {never}. Don't invent facts not in the details. "
        f"Example hook: ✨ 9 Gorgeous Shades. Endless Saree Styling Possibilities! ✨ "
        f"Product details: {_json.dumps(facts, ensure_ascii=False)}"
    )
    r = request("POST", "https://api.anthropic.com/v1/messages",
                json_body={"model": "claude-haiku-4-5", "max_tokens": 400,
                           "messages": [{"role": "user", "content": prompt}]},
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=40)
    text = "".join(b.get("text", "") for b in r.get("content", [])).strip()
    m = _re.search(r"\{.*\}", text, _re.S)
    try:
        d = _json.loads(m.group(0) if m else text)
    except ValueError:
        raise ApiError(502, "The AI reply couldn't be read. Try again.")
    return {"hook": str(d.get("hook", ""))[:120], "description": str(d.get("description", ""))[:300],
            "bullets": [str(x)[:80] for x in (d.get("bullets") or [])][:4],
            "hashtags": [("#" + str(x).lstrip("#"))[:30] for x in (d.get("hashtags") or [])][:2]}
