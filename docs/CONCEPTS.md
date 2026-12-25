# Concepts

Audience engine: History Stories, funny/dark history, documentary, sleep history.
Content rules: real photo before voice mentions it, text matches voice, strong STOP SCROLLING/STORYTIME hook, female voice, like+follow CTA, no timeline line.
Publishing: 1-2/day, local scheduler, approval gate, idempotency, audit log, retry with backoff, no duplicate posts.
Security: credentials in .env/local config only, never hardcoded, never committed, least privilege.
Maintainability: stdlib-first, adapters per platform, config-driven, tests, docs, small modules.
