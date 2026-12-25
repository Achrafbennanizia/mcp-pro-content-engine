#!/usr/bin/env python3
"""Put one Instagram account's token and id into the server's env file.

    python3 deploy/instagram-login.py SSH_HOST [PREFIX]

Generate the token in the Meta app dashboard (Instagram API, "API setup with Unified login",
Generate access tokens) and paste it at the hidden prompt. SSH_HOST is an admin login; sudo asks
for its password.
"""
import getpass, importlib.util, re, subprocess, sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("shared", Path(__file__).with_name("youtube-login.py"))
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)

GRAPH = "https://graph.facebook.com/v27.0"
NAMES = ("ACCESS_TOKEN", "USER_ID")

CHECK = '''
from mcp_pro.adapters import http
from mcp_pro.config import credential
auth = {"Authorization": "Bearer " + credential(PREFIX, "ACCESS_TOKEN")}
_, me = http.call("GET", "https://graph.facebook.com/v27.0/" + credential(PREFIX, "USER_ID") + "?fields=username", auth)
print("Instagram login works on the server for @" + me["username"])
'''

def choose(token):
    """The Instagram account this token can post to, confirmed by the owner. Returns its id."""
    auth = {"Authorization": f"Bearer {token}"}
    try:
        _, result = shared.api.call("GET", f"{GRAPH}/me/assigned_instagram_accounts?fields=id,username", auth)
        accounts = result.get("data", [])
        if not accounts:
            _, me = shared.api.call("GET", f"{GRAPH}/me?fields=id,name", auth)
            _, granted = shared.api.call("GET", f"{GRAPH}/me/permissions", auth)
            names = [g["permission"] for g in granted.get("data", []) if g.get("status") == "granted"]
            sys.exit(f"Nothing saved. This token belongs to '{me.get('name')}', which has no Instagram "
                     f"account. Permissions: {', '.join(names) or 'none'}")
    except RuntimeError as error:
        sys.exit(f"Nothing saved. Meta refused the token: {error}")
    for number, account in enumerate(accounts, 1):
        print(f"  {number}. @{account.get('username')}")
    answer = input("Number of the account to save (Enter to cancel): ").strip()
    if not answer.isdigit() or not 1 <= int(answer) <= len(accounts):
        sys.exit("Nothing saved.")
    return accounts[int(answer) - 1]["id"]

def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    host, prefix = (sys.argv[1:] + ["HISTORY_INSTAGRAM"])[:2]
    if not re.fullmatch(r"[A-Z0-9_]+", prefix):
        sys.exit("PREFIX may only contain A-Z, 0-9 and _")
    if not sys.stdin.isatty():
        sys.exit("Run this in a real terminal: it asks for the token and your sudo password.")
    subprocess.run(["ssh", host, "test -d /home/mcp_pro"], check=True)
    token = getpass.getpass("Instagram access token (hidden): ").strip()
    if not token or any(c.isspace() for c in token):
        sys.exit("Paste the token as one piece.")
    values = (token, choose(token))
    lines = "".join(f"{prefix}_{name}={value}\n" for name, value in zip(NAMES, values))
    sys.exit(shared.install(host, prefix, lines, NAMES, CHECK))

if __name__ == "__main__":
    main()
