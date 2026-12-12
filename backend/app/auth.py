"""Sign-in with Google for allowed emails, then a signed session cookie.

Google gives the browser an ID token; we check it with Google's tokeninfo
endpoint (audience = our client id, email verified, email allowed) and set an
HttpOnly cookie signed with a key kept in Secrets Manager.
"""
import base64
import hashlib
import hmac
import json
import time

from . import secretstore
from .http import ApiError, request
from .util import HttpError

COOKIE = "aadya_session"
MAX_AGE = 30 * 24 * 3600


def _key():
    k = secretstore.get("session", "key") or secretstore.get("session", "value")
    if not k:
        raise HttpError(500, "Session key missing")
    return k.encode()


def _b64(b):
    return base64.urlsafe_b64encode(b).decode().rstrip("=")


def _unb64(s):
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def sign(payload):
    body = _b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = _b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify(token):
    try:
        body, sig = token.split(".")
    except (ValueError, AttributeError):
        return None
    good = _b64(hmac.new(_key(), body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(good, sig):
        return None
    data = json.loads(_unb64(body))
    if data.get("exp", 0) < time.time():
        return None
    return data


def verify_google(credential, client_id, allowed):
    if not client_id:
        raise HttpError(400, "Google sign-in is not set up yet")
    try:
        info = request("GET", "https://oauth2.googleapis.com/tokeninfo", params={"id_token": credential})
    except ApiError:
        raise HttpError(401, "Google sign-in failed. Try again.")
    if info.get("aud") != client_id:
        raise HttpError(401, "This sign-in was for a different app")
    if str(info.get("email_verified")).lower() != "true":
        raise HttpError(401, "Google email is not verified")
    email = (info.get("email") or "").lower()
    if email not in [e.lower() for e in allowed]:
        raise HttpError(403, f"{email} isn't allowed to use this app")
    return {"email": email, "name": info.get("name") or email.split("@")[0], "picture": info.get("picture")}


def session_cookie(user):
    tok = sign({"email": user["email"], "name": user.get("name"), "exp": int(time.time()) + MAX_AGE})
    return f"{COOKIE}={tok}; Path=/; Max-Age={MAX_AGE}; HttpOnly; Secure; SameSite=Lax"


def clear_cookie():
    return f"{COOKIE}=; Path=/; Max-Age=0; HttpOnly; Secure; SameSite=Lax"


def user_from_event(event):
    cookies = event.get("cookies") or []
    hdr = (event.get("headers") or {}).get("cookie")
    if hdr:
        cookies = cookies + hdr.split(";")
    for c in cookies:
        name, _, val = c.strip().partition("=")
        if name == COOKIE:
            return verify(val)
    return None
