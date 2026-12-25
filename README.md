# mcp-pro-content-engine

Self-hosted MCP server that takes short videos from any device on your tailnet and publishes
them at set times, after a person approves. Python standard library only.

## Platforms
| Platform | What happens | What you need |
|---|---|---|
| YouTube | uploads and publishes | Google Cloud OAuth client and refresh token with `youtube.upload` |
| Instagram Reels | uploads and publishes | professional account linked to a Page, Meta app with Facebook Login for Business |
| Facebook Page Reels | uploads and publishes | Page access token |
| TikTok | default: inbox draft, you post it in the app | TikTok app with `video.upload` |
| TikTok, `"mode": "direct"` | posts it; private only until TikTok audits your app | `video.publish` |
| x, threads, linkedin, pinterest, snapchat | marked for manual posting | nothing |

The publishers follow the platforms' documentation and are tested against fake responses only.
Test each with a private or unlisted post first. Platforms can restrict apps they have not reviewed.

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
python3 -m unittest discover -s tests
```

## Security
Credentials belong in `.env` or `/etc/mcp_pro.env`, never in git. Agents get the agent token;
only the operator token approves.
