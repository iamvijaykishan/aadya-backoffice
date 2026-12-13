"""Editable app configuration kept in DynamoDB, seeded from defaults on first use."""
import copy

from . import db, defaults


def _merge(base, saved):
    out = copy.deepcopy(base)
    for k, v in (saved or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


DEFAULTS = {"app": defaults.APP, "rules": defaults.RULES, "social": defaults.SOCIAL, "visibility": defaults.VISIBILITY}


def get(name):
    saved = db.get("CONFIG", name) or {}
    saved.pop("pk", None)
    saved.pop("sk", None)
    return _merge(DEFAULTS[name], saved)


def put(name, data):
    data = {k: v for k, v in data.items() if k not in ("pk", "sk")}
    merged = _merge(get(name), data)
    db.put("CONFIG", name, merged)
    return merged


def ensure_seeded():
    if db.get("CONFIG", "seeded"):
        return False
    for s in defaults.SITES:
        db.put("SITE", s["id"], s)
    for p in defaults.STAFF:
        db.put("STAFF", p["id"], p)
    db.put("CONFIG", "seeded", {"at": "first-run"})
    return True
