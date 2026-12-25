# mcp-pro-content-engine

Local content engine for short-form reels: scheduling and automation.

Local-first MCP-style scheduler for short-form content operations. Built for low-resource servers, config-driven accounts, approval gates, idempotent queueing and audit logs.

## Features
- 1-2 posts/day scheduling slots
- Sleeps until next slot, near-zero CPU while waiting
- Config-driven accounts, no hardcoded credentials
- Approval before publish
- Idempotency keys prevent duplicate posts
- Audit log
- Platform adapter architecture
- systemd deployment for low-resource Linux servers

## Quick start
```bash
cp .env.example .env
cp config/accounts.example.json config/accounts.local.json
python3 -m mcp_pro.cli plan --days 7 --per-day 2
python3 -m mcp_pro.cli scheduler --once
```

## Security
Credentials belong in `.env` and `config/accounts.local.json`, both gitignored. Never commit real tokens, passwords, media exports or personal data.
