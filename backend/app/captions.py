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
    name = (reel.get("title") or "").strip()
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


def strip_expired_offer(caption, social, on_date=None):
    """At posting time: drop the offer paragraph if the offer has ended."""
    b = blocks(social)
    off = (b.get("offer") or "").strip()
    if off and off in (caption or "") and not offer_active(social, on_date):
        caption = caption.replace(off, "")
        caption = _re.sub(r"\n{3,}", "\n\n", caption).strip()
    return caption


def banned_words(caption, social):
    low = (caption or "").lower()
    return [w for w in social.get("captionNever", []) if w and w.lower() in low]


def ai_available():
    return bool(secretstore.get("ai", "api_key") or secretstore.get("ai", "value"))


def ai_parts(reel, social, product=None, language="English"):
    """Claude Haiku writes only the hook, description and feature bullets. Facts come from the fields."""
    key = secretstore.get("ai", "api_key") or secretstore.get("ai", "value")
    if not key:
        raise ApiError(400, "Add an Anthropic API key in AWS Secrets Manager (aadya/anthropic) to use Write with AI")
    never = ", ".join(social.get("captionNever", []))
    facts = {k: reel.get(k) for k in ("title", "price", "sizes", "shades", "notes") if reel.get(k)}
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
