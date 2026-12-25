"""YouTube Data API v3, resumable upload in one request."""
import os
from ..config import credential
from . import http

TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
UPLOAD_HOSTS = (".googleapis.com", "youtube.googleapis.com", "www.googleapis.com")

def publish(post, account, state):
    prefix = account["credential_env_prefix"]
    _, token = http.call("POST", TOKEN_URL, form={
        "client_id": credential(prefix, "CLIENT_ID"), "client_secret": credential(prefix, "CLIENT_SECRET"),
        "refresh_token": credential(prefix, "REFRESH_TOKEN"), "grant_type": "refresh_token"})
    auth = {"Authorization": f"Bearer {token['access_token']}"}
    size = os.path.getsize(post["media"])
    privacy = account.get("privacy", "private")
    title = (post["title"] or post["caption"] or "Untitled").replace("<", "").replace(">", "")[:100]
    headers, _ = http.call("POST", UPLOAD_URL, {**auth, "X-Upload-Content-Length": str(size),
                                                "X-Upload-Content-Type": "video/*"}, json_body={
        "snippet": {"title": title, "description": post["caption"].replace("<", "").replace(">", "")[:5000],
                    "categoryId": str(account.get("category_id", "27"))},
        "status": {"privacyStatus": privacy, "selfDeclaredMadeForKids": bool(account.get("made_for_kids", False))}})
    target = http.upload_url(headers["Location"], UPLOAD_HOSTS)
    state["committed"] = True
    with open(post["media"], "rb") as video:
        _, result = http.call("PUT", target, {**auth, "Content-Length": str(size), "Content-Type": "video/*"},
                              body=video)
    got = result.get("status", {}).get("privacyStatus")
    note = "" if got == privacy else f" WARNING: asked for {privacy}, YouTube set {got}."
    return "published", f"video {result['id']} ({got}).{note}"
