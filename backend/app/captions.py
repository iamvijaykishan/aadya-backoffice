"""Captions. The default caption is built from the team's details with no AI
(no cost). "Write with AI" calls Claude Haiku only when the owner clicks it and
an Anthropic API key is stored."""
from . import secretstore
from .http import ApiError, request


def template_caption(reel, social):
    lines = []
    name = (reel.get("title") or "").strip()
    if name:
        lines.append(name)
    if reel.get("price"):
        lines.append(f"₹{reel['price']}")
    if reel.get("link"):
        lines.append(f"Shop: {reel['link']}")
    if reel.get("code"):
        lines.append(f"Code: {reel['code']}")
    always = social.get("captionAlways")
    if always:
        lines.append(always)
    groups = {g["name"]: g["tags"] for g in social.get("hashtagGroups", [])}
    tags = groups.get(reel.get("hashtagGroup") or "", "")
    if tags:
        lines.append("")
        lines.append(tags)
    return "\n".join(lines).strip()


def ai_available():
    return bool(secretstore.get("ai", "api_key") or secretstore.get("ai", "value"))


def ai_caption(reel, social, language="English", tone="warm"):
    key = secretstore.get("ai", "api_key") or secretstore.get("ai", "value")
    if not key:
        raise ApiError(400, "Add an Anthropic API key in AWS Secrets Manager (aadya/anthropic) to use Write with AI")
    never = ", ".join(social.get("captionNever", []))
    prompt = (
        f"Write an Instagram reel caption for AADYA, a women's ethnic wear boutique in Kochi, Kerala, "
        f"best known for readymade and StretchFit blouses. Language: {language}. Tone: {tone}. "
        f"Keep it under 60 words before hashtags, one or two emojis at most. "
        f"Product details: title={reel.get('title','')}, code={reel.get('code','')}, price={reel.get('price','')}, "
        f"link={reel.get('link','')}, notes={reel.get('notes','')}. "
        f"Always include: {social.get('captionAlways','')}. Never say: {never}. "
        f"Return only the caption text."
    )
    r = request("POST", "https://api.anthropic.com/v1/messages",
                json_body={"model": "claude-haiku-4-5", "max_tokens": 300,
                           "messages": [{"role": "user", "content": prompt}]},
                headers={"x-api-key": key, "anthropic-version": "2023-06-01"}, timeout=40)
    return "".join(b.get("text", "") for b in r.get("content", [])).strip()
