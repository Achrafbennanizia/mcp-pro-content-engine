# Walkthrough for agents: add videos and get them published

Videos go from any device on the tailnet to the server over HTTP. No SSH.
You upload and describe. A person approves. Then the server publishes at the set time.
**You cannot approve. Do not ask for the operator token.**

## 1. Connect

The owner gives you the server address and the **agent** token. Keep the token out of files and chat.

```bash
export MCP_PRO_URL=http://SERVER_TAILSCALE_IP:8790
export MCP_PRO_TOKEN=...   # agent token
```

MCP client (Streamable HTTP): URL `$MCP_PRO_URL/mcp`, header `Authorization: Bearer <token>`.
Claude Code: `claude mcp add --transport http mcp_pro "$MCP_PRO_URL/mcp" --header "Authorization: Bearer $MCP_PRO_TOKEN"`

Call `list_groups` to see which niches, account groups and platforms exist.

## 2. Lay out the videos

One folder per post. Folder names: lowercase letters, digits, `-` and `_`.

```
content/
  <niche>/              e.g. history-stories
    <account group>/    one account per platform, e.g. main
      <post>/
        video.mp4       exactly one .mp4 or .mov
        post.json
```

`post.json`:

```json
{
  "title": "Used by YouTube and Facebook, max 100 characters",
  "caption": "Text and #hashtags",
  "publish_at": "2027-01-05T19:00:00+00:00",
  "platforms": ["youtube", "instagram"]
}
```

`publish_at` is optional (next free slot). `platforms` is optional (all accounts of the group).

## 3. Send them

From the folder that holds `content/`, with this repository's code available:

```bash
python3 -m mcp_pro.cli sync content
```

It uploads new files and is safe to run again. A file that differs on the server is reported, not
overwritten; `--force` overwrites it and drops the approval. To edit text or time of an uploaded
video, call the `set_post` tool.

`x`, `threads`, `linkedin`, `pinterest` and `snapchat` accounts can be listed too; they are marked for manual posting.

## 4. Check

`list_posts` shows one row per platform:

| status | meaning |
|---|---|
| draft | waiting for a person to approve |
| approved | will be sent at publish_at |
| published | sent (YouTube: check the privacy shown in `detail`) |
| sent_to_inbox | TikTok: a person must open the app, add the caption and post |
| manual | no automation for this platform |
| failed | not sent; `detail` says why |
| needs_check | may or may not be live; a person checks the platform first |
| missed | the server was down at the time; set a new time |

Changing video, text, time or platforms of an approved post sets it back to draft.
A post that was already sent is never sent again: use a new folder for a new video.

## Owner only

```bash
MCP_PRO_TOKEN=<operator token> python3 -m mcp_pro.cli show history-stories/main/my-post --remote
MCP_PRO_TOKEN=<operator token> python3 -m mcp_pro.cli approve history-stories/main/my-post --remote
```

`retry` (after failed, needs_check or missed) works the same way and returns the post to draft.
