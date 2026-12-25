# Architecture

mcp_pro/config.py loads config + env.
mcp_pro/queue.py local JSON queue.
mcp_pro/scheduler.py lightweight loop, sleeps until next slot, low CPU.
mcp_pro/adapters/ platform adapters, official API first, manual export fallback.
mcp_pro/content.py reel metadata/caption validation.
mcp_pro/cli.py commands: plan, queue, scheduler, validate.
Data: content/inbox, content/ready, content/published, data/state.json, data/audit.jsonl.
