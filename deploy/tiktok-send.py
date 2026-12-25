#!/usr/bin/env python3
"""Send one video to a connected TikTok account's inbox, to test the login. Nothing gets posted.

    python3 deploy/tiktok-send.py VIDEO SSH_HOST [PREFIX]

Bypasses the queue. SSH_HOST is an admin login; sudo there asks for its password.
"""
import re, shlex, subprocess, sys
from pathlib import Path

# Runs inside the container, through the same publisher the scheduler uses.
SEND = '''
from mcp_pro.adapters import tiktok
print(*tiktok.publish({"media": "/data/inbox-test.mp4", "caption": ""}, {"credential_env_prefix": PREFIX}, {}))
'''

def root_script(code, prefix, tmp):
    send = shlex.quote(code.replace("PREFIX", repr(prefix)))
    return f'''set -eu
cd /
run="sudo -u mcp_pro -H env XDG_RUNTIME_DIR=/run/user/$(id -u mcp_pro)"
$run podman exec -i mcp_pro sh -c 'cat > /data/inbox-test.mp4' < {shlex.quote(tmp)}
rc=0
$run podman exec -w /app mcp_pro python3 -c {send} || rc=$?
$run podman exec mcp_pro rm -f /data/inbox-test.mp4
exit $rc
'''

def main(code=SEND, default="HISTORY_TIKTOK", doc=__doc__):
    if len(sys.argv) not in (3, 4):
        sys.exit(doc)
    video, host, prefix = (sys.argv[1:] + [default])[:3]
    if not re.fullmatch(r"[A-Z0-9_]+", prefix):
        sys.exit("PREFIX may only contain A-Z, 0-9 and _")
    if not sys.stdin.isatty():
        sys.exit("Run this in a real terminal: sudo on the server has to ask for your password.")
    with open(video, "rb") as source:
        print(f"Copying {Path(video).name} to {host}...")
        tmp = subprocess.run(["ssh", host, 'f=$(mktemp "$HOME/.mcp_pro_video.XXXXXX") && cat > "$f" && printf %s "$f"'],
                             stdin=source, stdout=subprocess.PIPE, check=True).stdout.decode()
    try:
        print(f"Now your sudo password for {host}:")
        remote = f"sudo sh -c {shlex.quote(root_script(code, prefix, tmp))}; rc=$?; rm -f {shlex.quote(tmp)}; exit $rc"
        sys.exit(subprocess.run(["ssh", "-t", host, remote]).returncode)
    finally:
        subprocess.run(["ssh", host, f"rm -f {shlex.quote(tmp)}"])

if __name__ == "__main__":
    main()
