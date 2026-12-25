"""content/<niche>/<group>/<post>/ holds one video plus post.json. Folders become drafts."""
import datetime, hashlib, json, os
from zoneinfo import ZoneInfo
from . import queue
from .config import content_root, find_group, is_slug

VIDEO_TYPES = (".mp4", ".mov")
_hashes = {}

def sha256_file(path):
    stat = os.stat(path)
    key = (str(path), stat.st_size, stat.st_mtime_ns)
    if key not in _hashes:
        with open(path, "rb") as f:
            _hashes[key] = hashlib.file_digest(f, "sha256").hexdigest()
    return _hashes[key]

def post_dir(ref):
    parts = ref.split("/")
    if len(parts) != 3 or not all(map(is_slug, parts)):
        raise ValueError("post must be niche/group/slug (lowercase letters, digits, - and _)")
    path = content_root().joinpath(*parts)
    if not path.resolve().is_relative_to(content_root().resolve()):
        raise ValueError("post folder leaves the content directory")
    return path

def next_slot(config, taken, now=None):
    zone = ZoneInfo(config["timezone"])
    now = now or datetime.datetime.now(zone)
    for day in range(366):
        date = (now + datetime.timedelta(days=day)).date()
        for slot in sorted(config["slots"]):
            when = datetime.datetime.combine(date, datetime.time.fromisoformat(slot), zone)
            if when > now and when.isoformat() not in taken:
                return when.isoformat()
    raise ValueError("no free slot within a year")

def import_post(config, ref):
    """Read one folder into drafts. Returns the rows, or [] while the folder is incomplete."""
    folder = post_dir(ref)
    meta_file = folder / "post.json"
    videos = [p for p in folder.glob("*") if p.suffix.lower() in VIDEO_TYPES and not p.name.startswith(".")]
    if not meta_file.is_file() or not videos:
        return []
    if len(videos) > 1:
        raise ValueError(f"{ref}: more than one video in the folder")
    if videos[0].is_symlink() or meta_file.is_symlink():
        raise ValueError(f"{ref}: symlinks are not allowed")
    meta = json.loads(meta_file.read_text())
    if not isinstance(meta, dict) or not isinstance(meta.get("platforms") or [], list):
        raise ValueError(f"{ref}: post.json must be an object, platforms a list")
    niche, name, _ = ref.split("/")
    accounts = find_group(config, niche, name)["accounts"]
    wanted = meta.get("platforms") or [a["platform"] for a in accounts]
    unknown = set(wanted) - {a["platform"] for a in accounts}
    if unknown:
        raise ValueError(f"{ref}: group has no account for {sorted(unknown)}")

    existing = queue.load(ref)["posts"]
    publish_at = meta.get("publish_at") or (existing[0]["publish_at"] if existing else None)
    if not publish_at:
        prefix = f"{niche}/{name}/"
        taken = {r["publish_at"] for r in queue.load()["posts"] if r["ref"].startswith(prefix)}
        publish_at = next_slot(config, taken)
    rows = [queue.add_post(
        f"{niche}.{name}.{platform}", str(videos[0]), str(meta.get("caption", "")), publish_at,
        meta.get("timezone") or config["timezone"], title=str(meta.get("title", "")),
        media_sha256=sha256_file(videos[0]), ref=ref) for platform in wanted]
    dropped = {r["id"] for r in existing} - {r["id"] for r in rows}
    for pid in dropped:
        queue.set_status(pid, "cancelled", "platform removed from post.json", only_from=queue.EDITABLE)
    return rows

def scan(config):
    """Import every post folder. One broken folder is reported and does not stop the others."""
    errors = {}
    for meta in sorted(content_root().glob("*/*/*/post.json")):
        ref = meta.parent.relative_to(content_root()).as_posix()
        try:
            import_post(config, ref)
        except Exception as error:  # one bad folder must never stop publishing
            errors[ref] = str(error)
    return errors

def validate_reel(path):
    exists = os.path.exists(path)
    return {"path": path, "exists": exists, "size": os.path.getsize(path) if exists else 0}
