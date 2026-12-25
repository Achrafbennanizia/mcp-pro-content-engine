"""Config and paths. All state lives under MCP_PRO_HOME (default: current directory)."""
import json, os, re
from pathlib import Path
from zoneinfo import ZoneInfo

SLUG = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")
PLATFORMS = ("youtube", "instagram", "facebook", "tiktok",
             "x", "threads", "linkedin", "pinterest", "snapchat", "manual")  # from "x" on: manual posting

def home():
    return Path(os.environ.get("MCP_PRO_HOME", ".")).resolve()

def content_root():
    return home() / "content"

def data_dir():
    path = home() / "data"
    path.mkdir(parents=True, exist_ok=True)
    return path

def is_slug(value):
    return isinstance(value, str) and SLUG.fullmatch(value) is not None

def load_config(path=None):
    path = Path(path) if path else home() / "config/accounts.local.json"
    if not path.exists():
        path = home() / "config/accounts.example.json"
    config = json.loads(path.read_text())
    config.setdefault("timezone", "UTC")
    config.setdefault("slots", ["19:00"])
    config.setdefault("max_late_hours", 6)
    config.setdefault("max_upload_mb", 1024)
    ZoneInfo(config["timezone"])
    seen = set()
    for group in config.get("groups", []):
        key = (group["niche"], group["name"])
        if not all(map(is_slug, key)) or key in seen:
            raise ValueError(f"bad or duplicate group {key}")
        seen.add(key)
        platforms = [a["platform"] for a in group["accounts"]]
        if len(set(platforms)) != len(platforms) or not set(platforms) <= set(PLATFORMS):
            raise ValueError(f"group {key}: one account per platform, out of {PLATFORMS}")
    return config

def find_group(config, niche, name):
    for group in config.get("groups", []):
        if (group["niche"], group["name"]) == (niche, name):
            return group
    raise ValueError(f"unknown group {niche}/{name}")

def credential(prefix, name):
    value = os.environ.get(f"{prefix}_{name}", "")
    if not value:
        raise ValueError(f"missing environment variable {prefix}_{name}")
    return value
