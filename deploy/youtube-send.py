#!/usr/bin/env python3
"""Upload one video to a connected YouTube channel PUBLIC unless you say --private.

    python3 deploy/youtube-send.py VIDEO SSH_HOST [PREFIX] [--private]

Takes title and caption from post.json next to the video. Bypasses the queue.
"""
import importlib.util, json, sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("shared", Path(__file__).with_name("tiktok-send.py"))
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)

def code_for(video, privacy="private"):
    post = json.loads(Path(video).with_name("post.json").read_text())
    fields = {"media": "/data/inbox-test.mp4", "title": post.get("title", ""), "caption": post.get("caption", "")}
    # PREFIX is filled in by the shared script; it replaces only that placeholder, not the post text.
    return ("from mcp_pro.adapters import youtube\n"
            f"post = {fields!r}\n".replace("PREFIX", "PREFI\\x58")
            + 'print(*youtube.publish(post, {"credential_env_prefix": PREFIX, "privacy": ' + repr(privacy) + '}, {}))\n')

if __name__ == "__main__":
    privacy = "public"
    if "--private" in sys.argv:
        sys.argv.remove("--private")
        privacy = "private"
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    shared.main(code_for(sys.argv[1], privacy), "HISTORY_YOUTUBE", __doc__)
