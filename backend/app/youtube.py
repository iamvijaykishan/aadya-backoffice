"""YouTube Shorts upload (videos.insert, resumable) with an OAuth refresh token.

The owner connects YouTube once from Settings; the refresh token is stored in
Secrets Manager. Until the Google Cloud project passes YouTube's audit, uploads
from new projects are forced to private by YouTube.
"""
import json
import urllib.parse

from . import secretstore
from .http import ApiError, request

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
CHUNK = 8 * 1024 * 1024


def configured(client_id):
    return bool(client_id and secretstore.get("google", "client_secret"))


def connected():
    return bool(secretstore.get("google", "refresh_token"))


def consent_url(client_id, redirect_uri, state):
    q = {"client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE,
         "access_type": "offline", "prompt": "consent", "state": state, "include_granted_scopes": "true"}
    return AUTH_URL + "?" + urllib.parse.urlencode(q)


def exchange_code(client_id, code, redirect_uri):
    r = request("POST", TOKEN_URL, data={"code": code, "client_id": client_id,
                                         "client_secret": secretstore.get("google", "client_secret"),
                                         "redirect_uri": redirect_uri, "grant_type": "authorization_code"})
    if r.get("refresh_token"):
        secretstore.put_field("google", "refresh_token", r["refresh_token"])
    return r


def access_token(client_id):
    rt = secretstore.get("google", "refresh_token")
    if not rt:
        raise ApiError(400, "YouTube is not connected")
    r = request("POST", TOKEN_URL, data={"client_id": client_id, "client_secret": secretstore.get("google", "client_secret"),
                                         "refresh_token": rt, "grant_type": "refresh_token"})
    return r["access_token"]


def channel(client_id):
    tok = access_token(client_id)
    r = request("GET", "https://www.googleapis.com/youtube/v3/channels", params={"part": "snippet", "mine": "true"},
                headers={"Authorization": f"Bearer {tok}"})
    items = r.get("items") or []
    return items[0]["snippet"]["title"] if items else None


def upload(client_id, s3, bucket, key, size, title, description, privacy="public", publish_at=None):
    """Stream the S3 object to YouTube in 8 MB chunks. Returns the video id."""
    tok = access_token(client_id)
    status = {"privacyStatus": "private" if publish_at else privacy, "selfDeclaredMadeForKids": False}
    if publish_at:
        status["publishAt"] = publish_at
    meta = {"snippet": {"title": title[:100], "description": description[:5000], "categoryId": "26"}, "status": status}
    st, headers, _ = request("POST", "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status",
                             data=json.dumps(meta).encode(), raw=True,
                             headers={"Authorization": f"Bearer {tok}", "Content-Type": "application/json; charset=UTF-8",
                                      "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
    session = headers.get("Location") or headers.get("location")
    if not session:
        raise ApiError(500, "YouTube did not return an upload session")
    start = 0
    while start < size:
        end = min(start + CHUNK, size) - 1
        part = s3.get_object(Bucket=bucket, Key=key, Range=f"bytes={start}-{end}")["Body"].read()
        try:
            st, headers, content = request("PUT", session, data=part, raw=True, timeout=120,
                                           headers={"Authorization": f"Bearer {tok}", "Content-Length": str(len(part)),
                                                    "Content-Range": f"bytes {start}-{end}/{size}"})
            return json.loads(content)["id"]
        except ApiError as e:
            if e.status != 308:
                raise
        start = end + 1
    raise ApiError(500, "YouTube upload did not finish")


def set_privacy(client_id, video_id, privacy):
    """Change a video's visibility (public / unlisted / private)."""
    tok = access_token(client_id)
    request("PUT", "https://www.googleapis.com/youtube/v3/videos", params={"part": "status"},
            json_body={"id": video_id, "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": False}},
            headers={"Authorization": f"Bearer {tok}"})


def video_status(client_id, video_id):
    """Is the video playable? Returns {"blocked": bool, "reason": str}. Needs the youtube.readonly scope."""
    tok = access_token(client_id)
    r = request("GET", "https://www.googleapis.com/youtube/v3/videos",
                params={"part": "status,contentDetails", "id": video_id}, headers={"Authorization": f"Bearer {tok}"})
    items = r.get("items") or []
    if not items:
        return {"blocked": True, "reason": "Video not found on YouTube (removed)"}
    v = items[0]
    st = v.get("status") or {}
    if st.get("uploadStatus") in ("rejected", "failed", "deleted"):
        why = st.get("rejectionReason") or st.get("failureReason") or st.get("uploadStatus")
        return {"blocked": True, "reason": f"YouTube {st.get('uploadStatus')} it ({why})"}
    rr = (v.get("contentDetails") or {}).get("regionRestriction") or {}
    blocked = rr.get("blocked") or []
    if "allowed" in rr and "IN" not in (rr.get("allowed") or []):
        return {"blocked": True, "reason": "Blocked in India (copyright claim)"}
    if "IN" in blocked or len(blocked) > 50:
        return {"blocked": True, "reason": "Blocked by a copyright claim (usually the music)"}
    return {"blocked": False, "reason": ""}
