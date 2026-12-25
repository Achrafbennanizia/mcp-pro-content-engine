# Architecture

content/<niche>/<group>/<post>/ holds one video and post.json.

- mcp_pro/config.py    niches, account groups, paths
- mcp_pro/content.py   folders into drafts
- mcp_pro/queue.py     SQLite queue, one row per post and account, approval
- mcp_pro/scheduler.py sends approved posts when due
- mcp_pro/adapters/    YouTube, Instagram, Facebook, TikTok, manual
- mcp_pro/server.py    MCP endpoint, file upload, approval API
- mcp_pro/client.py    sync and owner commands from other devices
- mcp_pro/cli.py       commands

Data: data/queue.db, data/audit.jsonl, data/tokens.json (TikTok refresh tokens).
Server: rootless Podman container, state in the mcp_pro-data volume.
