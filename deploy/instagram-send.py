#!/usr/bin/env python3
"""Publish one video as a Reel on a connected Instagram account. It is PUBLIC at once.

    python3 deploy/instagram-send.py VIDEO SSH_HOST [PREFIX]

Takes the caption from post.json next to the video. Bypasses the queue.
"""
import importlib.util, json, sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("shared", Path(__file__).with_name("tiktok-send.py"))
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)

def code_for(video):
    post = json.loads(Path(video).with_name("post.json").read_text())
    fields = {"media": "/data/inbox-test.mp4", "caption": post.get("caption", "")}
    # PREFIX is filled in by the shared script; it replaces only that placeholder, not the post text.
    # PREFIX is filled in by the shared script; it replaces only that placeholder, not the post text.
    return f"post = {fields!r}\n".replace("PREFIX", "PREFI\\x58") + SEND

# Runs in the server container, with the server's own uploader. On failure it also prints what
# Meta says about the upload; it never prints the token.
SEND = '''
import sys
from mcp_pro.adapters import http, meta
from mcp_pro.config import credential
seen, real = {}, http.call
def spy(method, url, *args, **kwargs):
    headers, result = real(method, url, *args, **kwargs)
    if url.endswith("/media"):
        seen["id"] = result.get("id")
    return headers, result
http.call = spy
try:
    print(*meta.instagram.publish(post, {"credential_env_prefix": PREFIX}, {}))
    sys.exit(0)
except (RuntimeError, OSError) as error:
    print("FAILED:", error)
if seen.get("id"):
    auth = {"Authorization": "Bearer " + credential(PREFIX, "ACCESS_TOKEN")}
    try:
        print("Upload status:", real("GET", meta.GRAPH + "/" + seen["id"] + "?fields=status_code,video_status", auth)[1])
    except RuntimeError as problem:
        print("Upload status:", problem)
sys.exit(1)
'''

if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    shared.main(code_for(sys.argv[1]), "HISTORY_INSTAGRAM", __doc__)
