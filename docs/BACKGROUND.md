# Background Scheduler

The scheduler wakes every 30 seconds, reads the content folders and sends what is due.
Slots from config/accounts.local.json, default 12:30 and 19:00, timezone set in the config.
macOS: the launchd plist in deploy/ runs the scheduler only.
Manual test: python3 -m mcp_pro.cli scheduler --once
Daemon with MCP server: python3 -m mcp_pro.cli serve

## Linux server
Target runtime is a low-resource Linux server.
Runs as a rootless Podman container (deploy/mcp_pro.container) limited to 0.5 CPU and 256 MB.
It sleeps between checks, so server load is low.
