"""SQLite queue: one row per (post, account). The server, scheduler and CLI share it."""
import datetime, hashlib, json, sqlite3
from contextlib import closing
from zoneinfo import ZoneInfo
from .config import data_dir

# Statuses that may still be edited from the content folder. Anything else is never re-sent.
EDITABLE = ("draft", "approved", "failed", "missed")
FIELDS = ("media", "media_sha256", "title", "caption", "publish_at", "timezone")

def _db():
    db = sqlite3.connect(data_dir() / "queue.db", timeout=30, isolation_level=None)
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS posts(
        id TEXT PRIMARY KEY, ref TEXT, account TEXT, media TEXT, media_sha256 TEXT, title TEXT,
        caption TEXT, publish_at TEXT, timezone TEXT, status TEXT, detail TEXT)""")
    return closing(db)

def audit(event, data):
    with open(data_dir() / "audit.jsonl", "a") as f:
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        f.write(json.dumps({"ts": now, "event": event, "data": data}) + "\n")

def parse_time(publish_at, timezone):
    when = datetime.datetime.fromisoformat(publish_at)
    return when if when.tzinfo else when.replace(tzinfo=ZoneInfo(timezone))

def fingerprint(rows):
    """Identifies exactly what an operator looked at: media, text, time and targets."""
    seen = sorted([r["account"]] + [r[k] for k in FIELDS] for r in rows)
    return hashlib.sha256(json.dumps(seen).encode()).hexdigest()[:16]

def load(ref=None):
    with _db() as db:
        sql = "SELECT * FROM posts" + (" WHERE ref=?" if ref else "") + " ORDER BY publish_at, ref"
        return {"posts": [dict(r) for r in db.execute(sql, (ref,) if ref else ())]}

def add_post(account, media, caption, publish_at, timezone, approved=False,
             title="", media_sha256=None, ref=None):
    """Create a post, or update it if its content changed. A change drops the approval."""
    parse_time(publish_at, timezone)
    ref = ref or f"{media}|{publish_at}"
    pid = "post_" + hashlib.sha256(f"{account}|{ref}".encode()).hexdigest()[:12]
    new = {"media": media, "media_sha256": media_sha256, "title": title, "caption": caption,
           "publish_at": publish_at, "timezone": timezone}
    with _db() as db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT * FROM posts WHERE id=?", (pid,)).fetchone()
        if old is None:
            row = {"id": pid, "ref": ref, "account": account, **new,
                   "status": "approved" if approved else "draft", "detail": ""}
            db.execute(f"INSERT INTO posts({','.join(row)}) VALUES({','.join('?' * len(row))})",
                       list(row.values()))
            audit("add_post", row)
        elif old["status"] in EDITABLE + ("cancelled",) and any(old[k] != new[k] for k in FIELDS):
            db.execute(f"UPDATE posts SET {','.join(k + '=?' for k in FIELDS)}, status='draft', detail='' WHERE id=?",
                       [new[k] for k in FIELDS] + [pid])
            audit("changed_needs_approval", {"id": pid})
        result = dict(db.execute("SELECT * FROM posts WHERE id=?", (pid,)).fetchone())
        db.execute("COMMIT")
    return result

def set_status(pid, status, detail="", only_from=None):
    """Returns True if the row changed. only_from makes it an atomic claim."""
    sql, args = "UPDATE posts SET status=?, detail=? WHERE id=?", [status, detail, pid]
    if only_from:
        sql += f" AND status IN ({','.join('?' * len(only_from))})"
        args += list(only_from)
    with _db() as db:
        changed = db.execute(sql, args).rowcount == 1
    if changed:
        audit("status", {"id": pid, "status": status, "detail": detail})
    return changed

def approve(ref, seen, max_late_hours=6):
    rows = [r for r in load(ref)["posts"] if r["status"] in ("draft", "missed")]
    if not rows:
        raise ValueError(f"nothing to approve for {ref}")
    if fingerprint(rows) != seen:
        raise ValueError("the post changed since you looked at it; show it again")
    limit = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=max_late_hours)
    if any(parse_time(r["publish_at"], r["timezone"]) < limit for r in rows):
        raise ValueError("publish_at is too far in the past; set a new time first")
    return sum(set_status(r["id"], "approved", only_from=("draft", "missed")) for r in rows)

def cancel(ref):
    return sum(set_status(r["id"], "cancelled", only_from=EDITABLE) for r in load(ref)["posts"])

def retry(ref):
    """Back to draft after a failure. needs_check: look on the platform first, it may be live."""
    return sum(set_status(r["id"], "draft", only_from=("failed", "needs_check", "missed", "cancelled"))
               for r in load(ref)["posts"])
