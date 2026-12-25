# Background Scheduler

Yes. Scheduler sleeps until next slot, no busy loop, near-zero CPU while waiting.
Slots from config/accounts.local.json, default 12:30 and 19:00, timezone set in the config.
macOS: use launchd plist in deploy/com.mcp_pro.scheduler.plist, KeepAlive true, low priority.
Manual test: python3 -m mcp_pro.cli scheduler --once
Daemon: python3 -m mcp_pro.cli scheduler

## Linux server
Target runtime is a low-resource Linux server.
Use systemd unit deploy/mcp_pro.service with CPUQuota=10%, MemoryMax=256M, Nice=10, idle IO.
Scheduler sleeps until slot, so server load is near zero most of day.
