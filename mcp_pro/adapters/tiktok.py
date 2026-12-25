"""TikTok. Default "mode": "inbox": a draft you post in the app. "mode": "direct" posts it, which
TikTok limits to private accounts and SELF_ONLY until it has audited your app."""
import json, os, time
from ..config import credential, data_dir
from . import http

API = "https://open.tiktokapis.com/v2"
UPLOAD_HOSTS = (".tiktokapis.com",)
ONE_CHUNK_MAX = 64 * 1024 * 1024
CHUNK = 10 * 1024 * 1024
POLL_SECONDS = 10

def _access_token(prefix):
    """TikTok replaces the refresh token on every refresh, so the newest one is kept on disk (0600)."""
    store = data_dir() / "tokens.json"
    tokens = json.loads(store.read_text()) if store.exists() else {}
    seed = credential(prefix, "REFRESH_TOKEN")
    saved = tokens.get(prefix, {})
    refresh = saved["refresh"] if saved.get("seed") == seed else seed
    _, result = http.call("POST", f"{API}/oauth/token/", form={
        "client_key": credential(prefix, "CLIENT_KEY"), "client_secret": credential(prefix, "CLIENT_SECRET"),
        "grant_type": "refresh_token", "refresh_token": refresh})
    if "access_token" not in result:
        raise RuntimeError(f"TikTok login failed: {result.get('error_description') or result.get('error')}")
    tokens[prefix] = {"seed": seed, "refresh": result.get("refresh_token", refresh)}
    temp = store.with_suffix(".tmp")
    with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(tokens, f)
    os.replace(temp, store)
    return result["access_token"]

def chunks(size):
    """(chunk_size, ranges). The last chunk takes the remainder, as TikTok requires."""
    if size <= ONE_CHUNK_MAX:
        return size, [(0, size - 1)]
    count = size // CHUNK
    return CHUNK, [(i * CHUNK, size - 1 if i == count - 1 else (i + 1) * CHUNK - 1) for i in range(count)]

def publish(post, account, state):
    auth = {"Authorization": f"Bearer {_access_token(account['credential_env_prefix'])}"}
    size = os.path.getsize(post["media"])
    chunk_size, ranges = chunks(size)
    body = {"source_info": {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk_size,
                            "total_chunk_count": len(ranges)}}
    direct = account.get("mode") == "direct"
    if direct:
        privacy = account.get("privacy", "SELF_ONLY")
        _, creator = http.call("POST", f"{API}/post/publish/creator_info/query/", auth, body=b"")
        options = creator.get("data", {}).get("privacy_level_options", [])
        if privacy not in options:
            raise ValueError(f"TikTok does not allow privacy {privacy} for this account: {options}")
        body["post_info"] = {"title": post["caption"][:2200], "privacy_level": privacy,
                             "brand_content_toggle": False, "brand_organic_toggle": False}
    endpoint = "video" if direct else "inbox/video"
    _, init = http.call("POST", f"{API}/post/publish/{endpoint}/init/", auth, json_body=body)
    if init.get("error", {}).get("code") != "ok":
        raise RuntimeError(f"TikTok refused the upload: {init.get('error')}")
    target = http.upload_url(init["data"]["upload_url"], UPLOAD_HOSTS)
    kind = "video/quicktime" if post["media"].lower().endswith(".mov") else "video/mp4"
    state["committed"] = True
    with open(post["media"], "rb") as video:
        for first, last in ranges:
            data = video.read(last - first + 1)
            http.call("PUT", target, {"Content-Type": kind, "Content-Length": str(len(data)),
                                      "Content-Range": f"bytes {first}-{last}/{size}"}, body=data)
    publish_id = init["data"]["publish_id"]
    for _ in range(30):
        _, status = http.call("POST", f"{API}/post/publish/status/fetch/", auth, json_body={"publish_id": publish_id})
        value = status.get("data", {}).get("status")
        if value == "PUBLISH_COMPLETE" or (value == "SEND_TO_USER_INBOX" and not direct):
            if direct:
                return "published", f"publish {publish_id} ({privacy})"
            return "sent_to_inbox", "Open TikTok, add the caption and post the draft."
        if value == "FAILED":
            state["committed"] = False
            raise RuntimeError(f"TikTok rejected the video: {status['data'].get('fail_reason')}")
        time.sleep(POLL_SECONDS)
    raise RuntimeError("TikTok did not confirm the upload; check the inbox")
