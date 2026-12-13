"""Minimal HTTP client on urllib (no extra packages to keep Lambda small)."""
import json
import urllib.error
import urllib.parse
import urllib.request


class ApiError(Exception):
    def __init__(self, status, message, payload=None):
        super().__init__(f"{status}: {message}")
        self.status = status
        self.message = message
        self.payload = payload or {}


def request(method, url, params=None, data=None, json_body=None, headers=None, timeout=30, raw=False):
    if params:
        url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
    body = None
    h = dict(headers or {})
    h.setdefault("User-Agent", "aadya-backoffice/1.0")
    if json_body is not None:
        body = json.dumps(json_body).encode()
        h.setdefault("Content-Type", "application/json")
    elif data is not None:
        if isinstance(data, (bytes, bytearray)):
            body = bytes(data)
        else:
            body = urllib.parse.urlencode(data).encode()
            h.setdefault("Content-Type", "application/x-www-form-urlencoded")
    req = urllib.request.Request(url, data=body, method=method, headers=h)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            content = r.read()
            if raw:
                return r.status, dict(r.headers), content
            return json.loads(content) if content else {}
    except urllib.error.HTTPError as e:
        content = e.read()
        try:
            payload = json.loads(content)
        except ValueError:
            payload = {"raw": content[:500].decode(errors="replace")}
        err = payload.get("error") if isinstance(payload, dict) else None
        msg = (err.get("message") if isinstance(err, dict) else err) or payload.get("message") or str(e)
        raise ApiError(e.code, str(msg), payload)
