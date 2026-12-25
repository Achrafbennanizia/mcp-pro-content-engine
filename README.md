# mcp-pro-content-engine

Self-hosted MCP server that takes short videos from any device on your tailnet and publishes
them at set times, after a person approves. Python standard library only.

## Platforms
| Platform | What happens | What you need |
|---|---|---|
| YouTube | uploads and publishes | Google Cloud OAuth client and refresh token with `youtube.upload` |
| Instagram Reels | uploads and publishes | professional account, Meta app in a business portfolio with Instagram API "Unified login" (no Page needed) |
| Facebook Page Reels | uploads and publishes | Page access token |
| TikTok | default: inbox draft, you post it in the app | TikTok app with `video.upload` |
| TikTok, `"mode": "direct"` | posts it; private only until TikTok audits your app | `video.publish` |
| x, threads, linkedin, pinterest, snapchat | marked for manual posting | nothing |

The tests use fake responses. YouTube (private), Instagram and TikTok inbox uploads have each worked
once for real; Facebook has not been tried. Test each with a private or unlisted post first. Platforms can restrict apps they have not reviewed.

## YouTube login
Create a Google OAuth client of type "Desktop app", set the consent screen to "In production"
(in "Testing" the login expires after 7 days), then from a terminal on your computer:
```bash
python3 deploy/youtube-login.py path/to/client_secret.json SSH_HOST
```
It opens Google in your browser, then writes the three `HISTORY_YOUTUBE_*` values into the server's
env file (it asks for your sudo password there), restarts the service and checks the login.

## TikTok login
In the developer portal add Login Kit (Desktop, redirect `http://127.0.0.1:*/callback/`) and the
Content Posting API, then per account:
```bash
python3 deploy/tiktok-login.py SSH_HOST PREFIX
```
Videos arrive in the TikTok inbox and you post them in the app. TikTok's review guidelines reject
apps for personal use and unaudited direct posts stay private, so plan with a sandbox, which takes
up to 10 accounts. Inbox upload from a sandbox has worked once; TikTok's docs do not promise it.

Step-by-step for every platform, the server and known problems: [GUIDE.md](GUIDE.md).

## Quick start (local)
```bash
cp config/accounts.example.json config/accounts.local.json
cp .env.example .env        # fill in, two different tokens of 32+ characters
set -a; . ./.env; set +a
python3 -m mcp_pro.cli serve
```

Add videos and connect agents: [mcp_pro/WALKTHROUGH.md](mcp_pro/WALKTHROUGH.md).

## Server
Runs in a rootless Podman container. On the server, from a copy of this repository:
```bash
sh deploy/setup-server.sh
sh deploy/add-project-users.sh ~/project-keys   # one user per .pub file
```
It installs no packages. Then add platform credentials to `/home/mcp_pro/mcp_pro.env`, edit
`/home/mcp_pro/accounts.local.json` and run the script again.

Rules for other agents that host work on the server: [deploy/HOSTING.md](deploy/HOSTING.md).
Traffic is meant to stay inside Tailscale: publish on the Tailscale address only, no public tunnel.

## Tests
```bash
PYTHONPATH=. python3 tests/test_engine.py
```

## Security
Credentials belong in `.env` or `/etc/mcp_pro.env`, never in git. Agents get the agent token;
only the operator token approves.
