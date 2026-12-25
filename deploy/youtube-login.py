#!/usr/bin/env python3
"""Log in to YouTube once and put the three credentials into the server's env file.

    python3 deploy/youtube-login.py CLIENT_SECRET.json SSH_HOST [PREFIX]

CLIENT_SECRET.json is a Google OAuth client of type "Desktop app". SSH_HOST is an admin login
on the server; sudo there asks for its password. No secret is printed or passed as an argument.
"""
import base64, hashlib, http.server, json, re, secrets, shlex, subprocess, sys, urllib.parse, webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mcp_pro.adapters import http as api
from mcp_pro.adapters.youtube import TOKEN_URL

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
SCOPE = "https://www.googleapis.com/auth/youtube.upload"
NAMES = ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN")
ENV_FILE = "/home/mcp_pro/mcp_pro.env"

# Runs on the server as the service user, new lines on stdin. Keeps every other line.
MERGE = r'''set -eu
umask 077
f=$1 p=$2 names=$3
test -r "$f"
t=$(mktemp "$f.XXXXXX")
{ grep -vE "^${p}_($names)=" "$f" || true; cat; } > "$t"
mv "$t" "$f"
'''

# Only the refresh-token exchange, so nothing is uploaded.
CHECK = '''
from mcp_pro.adapters import http
from mcp_pro.adapters.youtube import TOKEN_URL
from mcp_pro.config import credential
form = {k.lower(): credential(PREFIX, k) for k in ("CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN")}
_, token = http.call("POST", TOKEN_URL, form={**form, "grant_type": "refresh_token"})
print("YouTube login works on the server." if token.get("access_token") else "No access token came back.")
'''

def browser_code(auth_url, path=""):
    """Opens auth_url(redirect, state) and waits for the loopback redirect. Returns (code, redirect)."""
    state, got = secrets.token_urlsafe(24), {}

    class Callback(http.server.BaseHTTPRequestHandler):
        timeout = 5  # browsers open spare connections that send nothing

        def do_GET(self):
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            ours = query.get("state") == state
            if ours:
                got.update(query)
            self.send_response(200 if ours else 404)
            self.end_headers()
            self.wfile.write(b"Done. You can close this tab and return to the terminal." if ours else b"")

        def log_message(self, *args):
            pass  # the request line holds the code

    with http.server.HTTPServer(("127.0.0.1", 0), Callback) as server:
        redirect = f"http://127.0.0.1:{server.server_port}{path}"
        url = auth_url(redirect, state)
        print("Opening the login page. Pick the account you want to post to. If no browser opens, visit:\n" + url)
        webbrowser.open(url)
        while not got:
            server.handle_request()
    if "code" not in got:
        sys.exit(f"Access was not granted: {got.get('error', 'no code')}")
    return got["code"], redirect

def login(client):
    """Google consent with PKCE. Returns the refresh token."""
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    code, redirect = browser_code(lambda redirect, state: AUTH_URL + "?" + urllib.parse.urlencode({
        "client_id": client["client_id"], "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256"}))
    _, token = api.call("POST", TOKEN_URL, form={
        "client_id": client["client_id"], "client_secret": client["client_secret"], "code": code,
        "code_verifier": verifier, "redirect_uri": redirect, "grant_type": "authorization_code"})
    if not token.get("refresh_token") or SCOPE not in token.get("scope", "").split():
        sys.exit("Google returned no refresh token with upload access. Run again and allow the upload permission.")
    return token["refresh_token"]

def install(host, prefix, lines, names=NAMES, check=CHECK):
    """Two ssh calls: secrets travel on stdin, then sudo gets the terminal for its password."""
    tmp = subprocess.run(["ssh", host, 'umask 077; f=$(mktemp "$HOME/.mcp_pro_login.XXXXXX") && cat > "$f" && printf %s "$f"'],
                         input=lines, capture_output=True, text=True, check=True).stdout
    check = check.replace("PREFIX", repr(prefix))
    root = f'''set -eu
cd /
sudo -u mcp_pro -H sh -c {shlex.quote(MERGE)} merge {ENV_FILE} {prefix} {shlex.quote('|'.join(names))} < {shlex.quote(tmp)}
run="sudo -u mcp_pro -H env XDG_RUNTIME_DIR=/run/user/$(id -u mcp_pro)"
$run systemctl --user restart mcp_pro
sleep 5
$run podman exec -w /app mcp_pro python3 -c {shlex.quote(check)}
'''
    try:
        print(f"Now your sudo password for {host}:")
        remote = f"sudo sh -c {shlex.quote(root)}; rc=$?; rm -f {shlex.quote(tmp)}; exit $rc"
        return subprocess.run(["ssh", "-t", host, remote]).returncode
    finally:
        subprocess.run(["ssh", host, f"rm -f {shlex.quote(tmp)}"])

def main():
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    path, host, prefix = (sys.argv[1:] + ["HISTORY_YOUTUBE"])[:3]
    if not re.fullmatch(r"[A-Z0-9_]+", prefix):
        sys.exit("PREFIX may only contain A-Z, 0-9 and _")
    if not sys.stdin.isatty():
        sys.exit("Run this in a real terminal: sudo on the server has to ask for your password.")
    client = json.loads(Path(path).read_text()).get("installed")
    if not client:
        sys.exit('This is not a "Desktop app" OAuth client file.')
    subprocess.run(["ssh", host, "test -d /home/mcp_pro"], check=True)  # fail before the Google login
    values = (client["client_id"], client["client_secret"], login(client))
    lines = "".join(f"{prefix}_{name}={value}\n" for name, value in zip(NAMES, values))
    sys.exit(install(host, prefix, lines))

if __name__ == "__main__":
    main()
