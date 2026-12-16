"""Google Business Profile: one Google sign-in that manages both store profiles.

What Google's API allows (and so what this does), per store:
  1. upload the 30-second clip to the profile's Photos & Videos gallery   (media, mediaFormat VIDEO)
  2. publish an Update post with the clip's cover photo, short text and a button (localPosts)
Video inside an Update post is not accepted through the API, so the video goes to the gallery.
Google must approve the Cloud project for Business Profile API access before calls succeed.
"""
import re
import urllib.parse

from . import secretstore
from .http import ApiError, request

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/business.manage"
ACCOUNTS = "https://mybusinessaccountmanagement.googleapis.com/v1/accounts"
INFO = "https://mybusinessbusinessinformation.googleapis.com/v1"
V4 = "https://mybusiness.googleapis.com/v4"
FIELD = "gbp_refresh_token"
POST_LIMIT = 1500


def connected():
    return bool(secretstore.get("google", FIELD))


def consent_url(client_id, redirect_uri, state):
    q = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE,
         "access_type": "offline", "prompt": "consent", "state": state, "include_granted_scopes": "true"}
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


def exchange_code(client_id, code, redirect_uri):
    r = request("POST", TOKEN_URL, data={"code": code, "client_id": client_id,
                                         "client_secret": secretstore.get("google", "client_secret"),
                                         "redirect_uri": redirect_uri, "grant_type": "authorization_code"})
    if r.get("refresh_token"):
        secretstore.put_field("google", FIELD, r["refresh_token"])
    return r


def _token(client_id):
    rt = secretstore.get("google", FIELD)
    if not rt:
        raise ApiError(400, "Google Business Profile is not connected")
    r = request("POST", TOKEN_URL, data={"client_id": client_id, "client_secret": secretstore.get("google", "client_secret"),
                                         "refresh_token": rt, "grant_type": "refresh_token"})
    return {"Authorization": "Bearer " + r["access_token"]}


def list_locations(client_id):
    """All store profiles this Google account manages: [{name, account, title, address, phone, website}]."""
    h = _token(client_id)
    out = []
    for a in request("GET", ACCOUNTS, headers=h).get("accounts", []):
        page = ""
        while True:
            q = {"readMask": "name,title,storefrontAddress,phoneNumbers,websiteUri", "pageSize": 100}
            if page:
                q["pageToken"] = page
            d = request("GET", f"{INFO}/{a['name']}/locations?" + urllib.parse.urlencode(q), headers=h)
            for loc in d.get("locations", []):
                addr = loc.get("storefrontAddress") or {}
                out.append({"name": loc["name"], "account": a["name"], "title": loc.get("title", ""),
                            "address": ", ".join([*addr.get("addressLines", []), addr.get("locality", "")]).strip(", "),
                            "phone": (loc.get("phoneNumbers") or {}).get("primaryPhone", ""),
                            "website": loc.get("websiteUri", "")})
            page = d.get("nextPageToken")
            if not page:
                break
    return out


def _v4_path(loc):
    """accounts/1/... + locations/2 -> accounts/1/locations/2 (the v4 media and posts paths)."""
    return f"{loc['account']}/{loc['name']}"


def upload_video(client_id, loc, video_url):
    d = request("POST", f"{V4}/{_v4_path(loc)}/media", headers=_token(client_id),
                json_body={"mediaFormat": "VIDEO", "locationAssociation": {"category": "ADDITIONAL"}, "sourceUrl": video_url})
    return d.get("name")


def create_post(client_id, loc, text, photo_url, button):
    body = {"languageCode": "en", "topicType": "STANDARD", "summary": text[:POST_LIMIT],
            "media": [{"mediaFormat": "PHOTO", "sourceUrl": photo_url}]}
    if button:
        body["callToAction"] = button
    d = request("POST", f"{V4}/{_v4_path(loc)}/localPosts", headers=_token(client_id), json_body=body)
    return {"name": d.get("name"), "url": d.get("searchUrl")}


def set_post_photo(client_id, loc, post_name, photo_url):
    """Replace the photo on an existing Update post (e.g. a bad cover frame)."""
    d = request("PATCH", f"{V4}/{post_name}?updateMask=media", headers=_token(client_id),
                json_body={"media": [{"mediaFormat": "PHOTO", "sourceUrl": photo_url}]})
    return {"name": d.get("name"), "state": d.get("state")}


_PHONE = re.compile(r"\+?\d[\d\s-]{8,}\d")


def post_text(caption, store_line=""):
    """Turn the Instagram caption into a Google Update: no hashtags, no phone numbers or DM/WhatsApp lines
    (Google often rejects posts with phone numbers; the Call button does that job), plus a store line."""
    keep = []
    for ln in (caption or "").split("\n"):
        low = ln.lower()
        if _PHONE.search(ln) or "whatsapp" in low or re.search(r"\bdm\b", low):
            continue
        ln = re.sub(r"(?:^|\s)#\w+", "", ln).rstrip()
        if ln.strip() or (keep and keep[-1].strip()):
            keep.append(ln)
    text = re.sub(r"\n{3,}", "\n\n", "\n".join(keep)).strip()
    if store_line:
        text = (text + "\n\n" + store_line.strip()).strip()
    if len(text) > POST_LIMIT:
        text = text[:POST_LIMIT - 1].rsplit(" ", 1)[0] + "…"
    return text


def button_for(reel, loc_cfg):
    """SHOP with the product link when there is one, otherwise CALL (Google uses that store's own number)."""
    if reel.get("link") and not reel.get("storeOnly"):
        return {"actionType": "SHOP", "url": reel["link"]}
    if loc_cfg.get("button") == "LEARN_MORE" and loc_cfg.get("website"):
        return {"actionType": "LEARN_MORE", "url": loc_cfg["website"]}
    return {"actionType": "CALL"}
