"""Instagram Reels and Facebook Page Reels through the Graph API (Facebook Login tokens)."""
import os, time
from types import SimpleNamespace
from ..config import credential
from . import http

GRAPH = "https://graph.facebook.com/v27.0"
UPLOAD_HOSTS = ("rupload.facebook.com",)
POLL_SECONDS = 20

def _send_file(url, token, path):
    size = os.path.getsize(path)
    with open(path, "rb") as video:
        _, result = http.call("POST", http.upload_url(url, UPLOAD_HOSTS), {
            "Authorization": f"OAuth {token}", "offset": "0", "file_size": str(size),
            "Content-Length": str(size), "Content-Type": "application/octet-stream"}, body=video)
    if not result.get("success"):
        raise RuntimeError(f"upload not accepted: {result}")

def _instagram(post, account, state):
    prefix = account["credential_env_prefix"]
    token, user = credential(prefix, "ACCESS_TOKEN"), credential(prefix, "USER_ID")
    auth = {"Authorization": f"Bearer {token}"}
    _, container = http.call("POST", f"{GRAPH}/{user}/media", auth, form={
        "media_type": "REELS", "upload_type": "resumable", "caption": post["caption"][:2200]})
    _send_file(container["uri"], token, post["media"])
    for _ in range(30):
        _, status = http.call("GET", f"{GRAPH}/{container['id']}?fields=status_code", auth)
        if status.get("status_code") == "FINISHED":
            break
        if status.get("status_code") in ("ERROR", "EXPIRED"):
            raise RuntimeError(f"Instagram processing failed: {status}")
        time.sleep(POLL_SECONDS)
    else:
        raise RuntimeError("Instagram did not finish processing in time")
    state["committed"] = True
    _, media = http.call("POST", f"{GRAPH}/{user}/media_publish", auth, form={"creation_id": container["id"]})
    return "published", f"media {media['id']}"

def _facebook(post, account, state):
    prefix = account["credential_env_prefix"]
    token, page = credential(prefix, "ACCESS_TOKEN"), credential(prefix, "PAGE_ID")
    auth = {"Authorization": f"Bearer {token}"}
    _, start = http.call("POST", f"{GRAPH}/{page}/video_reels", auth, json_body={"upload_phase": "start"})
    _send_file(start["upload_url"], token, post["media"])
    state["committed"] = True
    _, done = http.call("POST", f"{GRAPH}/{page}/video_reels", auth, form={
        "upload_phase": "finish", "video_id": start["video_id"], "video_state": "PUBLISHED",
        "title": post["title"], "description": post["caption"]})
    if not done.get("success"):
        raise RuntimeError(f"publish not accepted: {done}")
    return "published", f"video {start['video_id']} accepted; Facebook processes it afterwards"

instagram = SimpleNamespace(publish=_instagram)
facebook = SimpleNamespace(publish=_facebook)
