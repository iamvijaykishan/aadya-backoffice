"""Read secrets from AWS Secrets Manager. Values are cached per Lambda container
for 5 minutes and are never returned by the API."""
import json
import os
import time

import boto3

_cache = {}
TTL = 300

NAMES = {
    "meta": os.environ.get("META_SECRET", "aadya/meta/publisher-token"),
    "session": os.environ.get("SESSION_SECRET", "aadya/app/session"),
    "google": os.environ.get("GOOGLE_SECRET", "aadya/google/oauth"),
    "wati": os.environ.get("WATI_SECRET", "aadya/wati"),
    "ai": os.environ.get("AI_SECRET", "aadya/anthropic"),
    "openai": os.environ.get("OPENAI_SECRET", "aadya/openai"),
    "gemini": os.environ.get("GEMINI_SECRET", "aadya/gemini"),
    "shopify": os.environ.get("SHOPIFY_SECRET", "aadya/shopify"),
}


def _client():
    return boto3.client("secretsmanager")


def get(name, field=None):
    sid = NAMES[name]
    hit = _cache.get(sid)
    if not hit or time.time() - hit[0] > TTL:
        try:
            raw = _client().get_secret_value(SecretId=sid)["SecretString"]
        except Exception:
            raw = ""
        try:
            val = json.loads(raw) if raw else {}
        except ValueError:
            val = {"value": raw.strip()}
        if not isinstance(val, dict):
            val = {"value": str(val)}
        hit = (time.time(), val)
        _cache[sid] = hit
    val = hit[1]
    if field is None:
        return val
    return (val.get(field) or "").strip()


def put_field(name, field, value):
    """Used only to store the YouTube refresh token after the owner connects it."""
    current = dict(get(name))
    current[field] = value
    _client().put_secret_value(SecretId=NAMES[name], SecretString=json.dumps(current))
    _cache.pop(NAMES[name], None)


def configured(name, *fields):
    v = get(name)
    return all((v.get(f) or "").strip() for f in fields)
