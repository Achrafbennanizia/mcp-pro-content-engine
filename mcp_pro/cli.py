import argparse, json, sys
from . import client, content, queue, scheduler, server
from .config import content_root, is_slug, load_config

def main():
    ap = argparse.ArgumentParser(prog="mcp_pro")
    sub = ap.add_subparsers(dest="cmd", required=True)
    init = sub.add_parser("init", help="create content/<niche>/<group>/")
    init.add_argument("niche")
    init.add_argument("group")
    sub.add_parser("scan", help="turn local folders into drafts")
    sub.add_parser("queue")
    for name in ("show", "approve", "cancel", "retry"):
        p = sub.add_parser(name)
        p.add_argument("post", help="niche/group/slug")
        if name == "approve":
            p.add_argument("--yes", action="store_true", help="do not ask")
    p = sub.add_parser("sync", help="upload a content tree to the server")
    p.add_argument("root", nargs="?", default="content")
    p.add_argument("--force", action="store_true", help="overwrite different files on the server")
    sub.add_parser("scheduler").add_argument("--once", action="store_true")
    sub.add_parser("serve", help="MCP server and scheduler")
    sub.add_parser("validate").add_argument("path")
    for name in ("queue", "show", "approve", "cancel", "retry"):
        sub.choices[name].add_argument("--remote", action="store_true", help="use MCP_PRO_URL")
    a = ap.parse_args()
    try:
        print(json.dumps(run(a), indent=2))
    except (ValueError, RuntimeError, OSError) as error:
        sys.exit(f"error: {error}")

def run(a):
    if a.cmd == "init":
        if not (is_slug(a.niche) and is_slug(a.group)):
            raise ValueError("use lowercase letters, digits, - and _")
        folder = content_root() / a.niche / a.group
        folder.mkdir(parents=True, exist_ok=True)
        return {"created": str(folder), "next": "add this group to config/accounts.local.json"}
    if a.cmd == "sync":
        return client.sync(a.root, a.force)
    if a.cmd == "validate":
        return content.validate_reel(a.path)
    remote = getattr(a, "remote", False)
    if a.cmd == "queue":
        return client.get("/api/posts") if remote else queue.load()
    if a.cmd in ("show", "approve", "cancel", "retry"):
        content.post_dir(a.post)
    config = None if remote else load_config()
    if a.cmd in ("show", "approve"):
        if not remote:
            content.scan(config)
        shown = client.get(f"/api/posts/{a.post}") if remote else server.show(a.post)
        if a.cmd == "show":
            return shown
        if not a.yes:
            print(json.dumps(shown, indent=2), file=sys.stderr)
            if not sys.stdin.isatty() or input("Approve exactly this? [y/N] ").lower() != "y":
                raise ValueError("not approved")
        if remote:
            return client.post("/api/approve", {"post": a.post, "fingerprint": shown["fingerprint"]})
        return {"changed": queue.approve(a.post, shown["fingerprint"], config["max_late_hours"])}
    if a.cmd in ("cancel", "retry"):
        if remote:
            return client.post(f"/api/{a.cmd}", {"post": a.post})
        return {"changed": getattr(queue, a.cmd)(a.post)}
    if a.cmd == "scan":
        return {"errors": content.scan(config), **queue.load()}
    if a.cmd == "scheduler":
        if not a.once:
            return scheduler.run_forever(config)
        with scheduler.single_scheduler():
            scheduler.recover()
            return scheduler.run_once(config)
    return server.serve(config)

if __name__ == "__main__":
    main()
