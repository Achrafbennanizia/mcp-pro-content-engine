#!/usr/bin/env python3
"""Log one TikTok account in and put its credentials into the server's env file.

    python3 deploy/tiktok-login.py SSH_HOST [PREFIX]

In the TikTok developer portal the app (or its sandbox) needs Login Kit with the Desktop redirect
URI http://127.0.0.1:*/callback/ and the Content Posting API (scope video.upload). The client key
and secret are typed at a hidden prompt. SSH_HOST is an admin login; sudo asks for its password.
"""
import getpass, hashlib, importlib.util, re, secrets, subprocess, sys, urllib.parse
from pathlib import Path

spec = importlib.util.spec_from_file_location("shared", Path(__file__).with_name("youtube-login.py"))
shared = importlib.util.module_from_spec(spec)
spec.loader.exec_module(shared)

AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
USER_URL = "https://open.tiktokapis.com/v2/user/info/?fields=display_name"
SCOPES = "user.info.basic,video.upload"  # upload to the TikTok inbox only, never post by itself
NAMES = ("CLIENT_KEY", "CLIENT_SECRET", "REFRESH_TOKEN")

# Refreshes through the publisher itself: TikTok replaces the token each time and it must be kept.
CHECK = '''
from mcp_pro.adapters import tiktok
tiktok._access_token(PREFIX)
print("TikTok login works on the server.")
'''

def check_pair(key, secret):
    """Asks TikTok whether key and secret belong together, before the browser login."""
    _, result = shared.api.call("POST", TOKEN_URL, form={
        "client_key": key, "client_secret": secret, "grant_type": "client_credentials"})
    print(f"Read {len(key)} characters for the key and {len(secret)} for the secret.")
    if result.get("access_token"):
        print("TikTok accepts this key and secret. If the browser still complains about client_key,\n"
              "the sandbox settings are the problem: Login Kit, Desktop redirect, then Apply changes.")
    elif result.get("error") == "invalid_client":
        sys.exit("TikTok does not accept this key and secret pair. Copy both again from the Sandbox credentials.")
    else:
        print(f"Could not check the pair ({result.get('error')}); continuing.")

def login(key, secret):
    """Desktop login with PKCE. Returns the refresh token."""
    verifier = secrets.token_urlsafe(64)
    challenge = hashlib.sha256(verifier.encode()).hexdigest()  # TikTok wants hex, not base64
    code, redirect = shared.browser_code(lambda redirect, state: AUTH_URL + "?" + urllib.parse.urlencode({
        "client_key": key, "redirect_uri": redirect, "response_type": "code", "scope": SCOPES,
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}), "/callback/")
    _, token = shared.api.call("POST", TOKEN_URL, form={
        "client_key": key, "client_secret": secret, "code": code, "code_verifier": verifier,
        "redirect_uri": redirect, "grant_type": "authorization_code"})
    if not token.get("refresh_token") or "video.upload" not in token.get("scope", "").split(","):
        sys.exit(f"TikTok gave no upload access: {token.get('error_description') or token.get('scope')}")
    # The browser may already be logged in to another of your accounts, so name it before saving.
    _, info = shared.api.call("GET", USER_URL, {"Authorization": f"Bearer {token['access_token']}"})
    name = info.get("data", {}).get("user", {}).get("display_name") or "(name not given)"
    if input(f"Logged in as TikTok account: {name}\nSave this account? [y/N] ").strip().lower() != "y":
        sys.exit("Nothing saved. Log out of TikTok in the browser and run this again.")
    return token["refresh_token"]

def main():
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    host, prefix = (sys.argv[1:] + ["HISTORY_TIKTOK"])[:2]
    if not re.fullmatch(r"[A-Z0-9_]+", prefix):
        sys.exit("PREFIX may only contain A-Z, 0-9 and _")
    if not sys.stdin.isatty():
        sys.exit("Run this in a real terminal: it asks for the key, the secret and your sudo password.")
    subprocess.run(["ssh", host, "test -d /home/mcp_pro"], check=True)
    key = getpass.getpass("TikTok client key (hidden): ").strip()
    secret = getpass.getpass("TikTok client secret (hidden): ").strip()
    if not key or not secret:
        sys.exit("Both are needed.")
    check_pair(key, secret)
    values = (key, secret, login(key, secret))
    lines = "".join(f"{prefix}_{name}={value}\n" for name, value in zip(NAMES, values))
    sys.exit(shared.install(host, prefix, lines, NAMES, CHECK))

if __name__ == "__main__":
    main()
