"""Instagram and Facebook publishing through the Meta Graph API.

Publishing a reel is two steps because Instagram processes video first:
  1. create a container (returns an id, status IN_PROGRESS)
  2. once status_code is FINISHED, publish it
The scheduler tick runs every 5 minutes and moves each reel along.
"""
from . import secretstore
from .http import ApiError, request

GRAPH = "https://graph.facebook.com/v23.0"


def token():
    t = secretstore.get("meta", "access_token") or secretstore.get("meta", "value")
    if not t:
        raise ApiError(400, "Meta token is not set in AWS Secrets Manager")
    return t


def get(path, **params):
    params["access_token"] = token()
    return request("GET", f"{GRAPH}/{path}", params=params)


def post(path, **data):
    data["access_token"] = token()
    return request("POST", f"{GRAPH}/{path}", data={k: v for k, v in data.items() if v is not None})


def health(ig_user_id):
    me = get("me", fields="id,name")
    perms = get("me/permissions").get("data", [])
    granted = sorted(p["permission"] for p in perms if p.get("status") == "granted")
    ig = get(ig_user_id, fields="id,username,followers_count,media_count")
    limit = get(f"{ig_user_id}/content_publishing_limit", fields="quota_usage,config").get("data", [{}])
    lim = limit[0] if limit else {}
    return {"owner": me.get("name"), "permissions": granted, "username": ig.get("username"),
            "followers": ig.get("followers_count"), "posts": ig.get("media_count"),
            "quotaUsed": lim.get("quota_usage"), "quotaTotal": (lim.get("config") or {}).get("quota_total")}


def account(ig_user_id):
    ig = get(ig_user_id, fields="username,followers_count,media_count,profile_picture_url")
    return {"username": ig.get("username"), "followers": ig.get("followers_count"), "posts": ig.get("media_count"),
            "picture": ig.get("profile_picture_url")}


def recent_media(ig_user_id, n=12):
    d = get(f"{ig_user_id}/media", fields="id,media_type,media_product_type,thumbnail_url,media_url,permalink,timestamp", limit=n)
    out = []
    for m in d.get("data", []):
        thumb = m.get("thumbnail_url") or (m.get("media_url") if m.get("media_type") != "VIDEO" else None)
        out.append({"id": m["id"], "thumb": thumb, "permalink": m.get("permalink"), "at": m.get("timestamp"),
                    "type": m.get("media_product_type") or m.get("media_type")})
    return out


def create_reel_container(ig_user_id, video_url, caption, share_to_feed=True, cover_url=None,
                          thumb_offset_ms=None, collaborators=None, location_id=None):
    data = {"media_type": "REELS", "video_url": video_url, "caption": caption,
            "share_to_feed": "true" if share_to_feed else "false"}
    if cover_url:
        data["cover_url"] = cover_url
    if thumb_offset_ms is not None:
        data["thumb_offset"] = str(int(thumb_offset_ms))
    if collaborators:
        data["collaborators"] = ",".join(collaborators[:3])
    if location_id:
        data["location_id"] = location_id
    return post(f"{ig_user_id}/media", **data)["id"]


def create_story_container(ig_user_id, video_url):
    return post(f"{ig_user_id}/media", media_type="STORIES", video_url=video_url)["id"]


def container_status(container_id):
    r = get(container_id, fields="status_code,status")
    return r.get("status_code"), r.get("status")


def publish_container(ig_user_id, container_id):
    media_id = post(f"{ig_user_id}/media_publish", creation_id=container_id)["id"]
    link = get(media_id, fields="permalink").get("permalink")
    return media_id, link


def comment(media_id, message):
    return post(f"{media_id}/comments", message=message).get("id")


def page_token(page_id):
    return get(page_id, fields="access_token")["access_token"]


def publish_facebook_reel(page_id, video_url, description):
    """Facebook Page reel: start -> hosted upload by URL -> finish (published)."""
    ptoken = page_token(page_id)
    start = request("POST", f"{GRAPH}/{page_id}/video_reels",
                    data={"upload_phase": "start", "access_token": ptoken})
    video_id, upload_url = start["video_id"], start["upload_url"]
    request("POST", upload_url, headers={"Authorization": f"OAuth {ptoken}", "file_url": video_url})
    request("POST", f"{GRAPH}/{page_id}/video_reels",
            data={"upload_phase": "finish", "video_id": video_id, "video_state": "PUBLISHED",
                  "description": description, "access_token": ptoken})
    return video_id


def online_followers(ig_user_id):
    """Instagram returns up to 30 days of {hour: count} values (account time zone)."""
    r = get(f"{ig_user_id}/insights", metric="online_followers", period="lifetime")
    data = (r.get("data") or [{}])[0].get("values", [])
    return [{"end_time": v.get("end_time"), "value": v.get("value") or {}} for v in data]


def media_insights(media_id):
    try:
        r = get(f"{media_id}/insights", metric="views,reach,likes,comments,shares,saved")
        return {m["name"]: (m.get("values") or [{}])[0].get("value") for m in r.get("data", [])}
    except ApiError:
        return {}
