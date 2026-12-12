"""Small shared helpers: time in IST, ids, JSON responses."""
import base64
import datetime as dt
import json
import secrets
from decimal import Decimal

IST = dt.timezone(dt.timedelta(hours=5, minutes=30))


def now_ist():
    return dt.datetime.now(IST)


def iso(d):
    return d.isoformat(timespec="seconds")


def parse_iso(s):
    if not s:
        return None
    d = dt.datetime.fromisoformat(s)
    return d if d.tzinfo else d.replace(tzinfo=IST)


def today_ist():
    return now_ist().date()


def monday_of(day):
    return day - dt.timedelta(days=day.weekday())


def new_id(prefix=""):
    return prefix + secrets.token_urlsafe(9).replace("-", "x").replace("_", "y")


def to_plain(obj):
    """Convert DynamoDB Decimals to int/float for JSON."""
    if isinstance(obj, list):
        return [to_plain(v) for v in obj]
    if isinstance(obj, dict):
        return {k: to_plain(v) for k, v in obj.items()}
    if isinstance(obj, Decimal):
        return int(obj) if obj == obj.to_integral_value() else float(obj)
    return obj


def to_dynamo(obj):
    """Convert floats to Decimal for DynamoDB."""
    if isinstance(obj, list):
        return [to_dynamo(v) for v in obj]
    if isinstance(obj, dict):
        return {k: to_dynamo(v) for k, v in obj.items()}
    if isinstance(obj, float):
        return Decimal(str(obj))
    return obj


class HttpError(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def response(status, body=None, headers=None, cookies=None):
    h = {"content-type": "application/json", "cache-control": "no-store"}
    h.update(headers or {})
    r = {"statusCode": status, "headers": h, "body": json.dumps(to_plain(body if body is not None else {}))}
    if cookies:
        r["cookies"] = cookies
    return r


def body_of(event):
    raw = event.get("body") or ""
    if event.get("isBase64Encoded"):
        raw = base64.b64decode(raw).decode()
    if not raw:
        return {}
    try:
        return json.loads(raw)
    except ValueError:
        raise HttpError(400, "Body must be JSON")
