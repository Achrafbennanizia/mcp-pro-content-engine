"""Instagram Reels and Facebook Page Reels through the Graph API (Facebook Login tokens)."""
import json, os, time, urllib.parse
from http.client import HTTPSConnection
from types import SimpleNamespace
from ..config import credential
from . import http

GRAPH = "https://graph.facebook.com/v27.0"
UPLOAD_HOSTS = ("rupload.facebook.com",)
POLL_SECONDS = 20
UPLOAD_ATTEMPTS = 6

class UploadRefused(RuntimeError):
    """Meta did not take the file, so nothing can have been published."""

def _send_file(url, token, path):
    """The request as in Meta's curl example, without the Content-Type urllib would add. rupload
    still rejects it now and then (0 bytes received, 2026-12-25); the cause is unknown."""
    parts = urllib.parse.urlsplit(http.upload_url(url, UPLOAD_HOSTS))
    size = str(os.path.getsize(path))
    connection = HTTPSConnection(parts.hostname, timeout=600)
    try:
        with open(path, "rb") as video:
            connection.request("POST", parts.path + ("?" + parts.query if parts.query else ""), body=video,
                               headers={"Authorization": f"OAuth {token}", "offset": "0",
                                        "file_size": size, "Content-Length": size})
        response = connection.getresponse()
        text = response.read(400).decode(errors="replace")
    finally:
        connection.close()
    try:
        accepted = response.status == 200 and json.loads(text).get("success")
    except (ValueError, AttributeError):
        accepted = False
    if not accepted:
        raise UploadRefused(f"{parts.hostname} did not accept the upload ({response.status}): {text}")

def _instagram(post, account, state):
    prefix = account["credential_env_prefix"]
    token, user = credential(prefix, "ACCESS_TOKEN"), credential(prefix, "USER_ID")
    auth = {"Authorization": f"Bearer {token}"}
    # rupload refuses a good request now and then: start over with a new container.
    for attempt in range(1, UPLOAD_ATTEMPTS + 1):
        _, container = http.call("POST", f"{GRAPH}/{user}/media", auth, form={
            "media_type": "REELS", "upload_type": "resumable", "caption": post["caption"][:2200]})
        try:
            _send_file(container["uri"], token, post["media"])
            break
        except UploadRefused:
            if attempt == UPLOAD_ATTEMPTS:
                raise
            time.sleep(POLL_SECONDS)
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
