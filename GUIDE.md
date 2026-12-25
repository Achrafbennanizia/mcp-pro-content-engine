# Operating guide

How to connect the platforms, publish, update the server and fix the problems seen so far.
State as of 2026-12-25. Replace `SSH_HOST` (an admin login on your server) and `SERVER_IP` (its
Tailscale address). Run commands from the repository root, in a real terminal.

**Secrets:** tokens, client secrets and your sudo password are typed only at terminal prompts.
Never put them in chat, in a voice call, in a file in this repository or on a command line.

## What has been tried for real

| Platform | Login | Upload |
|---|---|---|
| YouTube | works | private upload worked; public not confirmed |
| Instagram Reels | works | public upload worked |
| TikTok (sandbox) | works | inbox draft worked |
| Facebook Page | not set up | not tried |

Those uploads used the `deploy/*-send.py` test scripts. The Instagram one that worked used the
request now in the server's uploader, but sent from the test script: the server's own uploader has
since published one Reel for real. Publishing through the queue
(sync, approve, scheduler) has not been run against the real platforms yet.

## YouTube

1. Google Cloud console: create a project, enable "YouTube Data API v3", create an OAuth client of
   type **Desktop app**, download its `client_secret*.json`. The Google account needs a channel.
2. Under **Google Auth Platform > Audience**, add your account as a test user.
3. `python3 deploy/youtube-login.py path/to/client_secret.json SSH_HOST`

In "Testing" the login **expires after 7 days**: run step 3 again each week. Publishing the app
asks for a homepage and privacy policy on a domain you own (`github.io` was refused).

## TikTok

1. Developer portal: add **Login Kit** and **Content Posting API**, tick platform **Desktop**.
2. Under Login Kit > Desktop, redirect URI `http://127.0.0.1:*/callback/`.
3. The website, privacy and terms fields need real `https://` pages (GitHub Pages worked).
4. Use a **sandbox** and add every TikTok account as a **target user**.
5. `python3 deploy/tiktok-login.py SSH_HOST PREFIX` (check the account name it shows).

Videos arrive as drafts in the TikTok inbox. Add the caption and tap Post yourself.

## Instagram

No Facebook Page is needed with this route.

1. Instagram account is **Professional** (Business or Creator).
2. developers.facebook.com: create an app with the use case for managing content on Instagram. The
   app must belong to a **business portfolio**. Add your Instagram account to that portfolio.
3. In the use case, **Permissions and features**: add `instagram_basic` and
   `instagram_content_publish`.
4. **API setup with Unified login**: create a configuration and save an `https://` **Redirect URL**
   in it.
5. **Generate access tokens**: add the account as Instagram Tester, accept the invite on
   instagram.com (Settings > Website permissions > Apps and websites > Tester invites).
6. Click **Generate token** there (allow pop-ups). It is shown once.
7. `python3 deploy/instagram-login.py SSH_HOST` and paste it at the hidden prompt.

Do not use a system-user token from Business settings: it saw no Instagram account.
How long the token lasts depends on the configuration; if posting starts failing with a token
error, repeat steps 6 and 7.

## Prepare a video and its cover

```bash
swift deploy/fix-video.swift IN.mp4 OUT.mp4 COVER.png
```

macOS only, output 1080x1920. The cover image becomes the first 0.1 s, so it is what Instagram
shows on your profile. Without it, a video that starts on a black frame gets a dark cover.
TikTok and YouTube let you pick a cover in their apps.

## Test one video (skips the queue and approval)

Put `post.json` (`title`, `caption`) next to the video.

```bash
python3 deploy/tiktok-send.py VIDEO SSH_HOST
python3 deploy/youtube-send.py VIDEO SSH_HOST --private
python3 deploy/instagram-send.py VIDEO SSH_HOST
```

TikTok goes to drafts. **Instagram is public at once.** YouTube is public without `--private`.
Look for an account prefix other than the default? Add it as the last argument.

## Publish through the queue

Folder layout and `post.json`: [mcp_pro/WALKTHROUGH.md](mcp_pro/WALKTHROUGH.md). The server reads
`/home/mcp_pro/accounts.local.json`; name only connected platforms in `platforms`, since the
example config also lists Facebook.

```bash
export MCP_PRO_URL=http://SERVER_IP:8790
export MCP_PRO_TOKEN=...   # agent token for upload
python3 -m mcp_pro.cli sync content
```

Then, with the **operator** token (yours only, in `/home/mcp_pro/mcp_pro.env`):

```bash
python3 -m mcp_pro.cli show NICHE/GROUP/POST --remote
python3 -m mcp_pro.cli approve NICHE/GROUP/POST --remote
python3 -m mcp_pro.cli queue --remote
```

`publish_at` and the slots are in the server's `timezone` (UTC in the example config).

## YouTube privacy for queued posts

The server setting decides, `private` in the example config. To see and change it:

```bash
ssh -t SSH_HOST 'sudo grep privacy /home/mcp_pro/accounts.local.json'
ssh -t SSH_HOST 'sudo sed -i s/\"private\"/\"public\"/ /home/mcp_pro/accounts.local.json'
```

Then restart the service (below).

## Server

```bash
sh deploy/update-server.sh SSH_HOST
```

copies the code, rebuilds and restarts. Tokens and account config stay. Status, restart and logs
(these three have not been run as written):

```bash
ssh -t SSH_HOST 'cd /; sudo -u mcp_pro -H env XDG_RUNTIME_DIR=/run/user/$(id -u mcp_pro) systemctl --user status mcp_pro'
ssh -t SSH_HOST 'cd /; sudo -u mcp_pro -H env XDG_RUNTIME_DIR=/run/user/$(id -u mcp_pro) systemctl --user restart mcp_pro'
ssh -t SSH_HOST 'cd /; sudo -u mcp_pro -H env XDG_RUNTIME_DIR=/run/user/$(id -u mcp_pro) podman logs --tail 50 mcp_pro'
```

## Problems seen and their fixes

| Symptom | Cause and fix |
|---|---|
| Video looks frozen on TikTok and YouTube, fine on the Mac | Re-saving fixed it: `swift deploy/fix-video.swift IN OUT` (macOS; output is always 1080x1920). Exact cause not identified; the originals had uneven timestamps. |
| Instagram `ProcessingFailedError`, 0 bytes received | Happens now and then; cause unknown. The uploader retries up to 6 times with a new container; nothing is published by a refused upload. If all fail, the post shows `failed`: use `retry`, then approve again. |
| Google 403 `access_denied` | Add the account as test user. |
| YouTube 401 `youtubeSignupRequired` | The account has no channel yet. |
| TikTok "client_key" error | The account is not a sandbox target user, or key and secret are from another app. |
| TikTok "URL not verified" | The website field needs a real `https://` page. |
| Instagram "no account assigned" | Wrong kind of token; use Generate token in the app dashboard. |

## Tests

```bash
PYTHONPATH=. python3 tests/test_engine.py
```
