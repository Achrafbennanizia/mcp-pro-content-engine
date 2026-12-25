"""Talk to a running server from another device: sync folders, look, approve."""
import json, os, urllib.parse
from pathlib import Path
from . import content
from .adapters import http
from .config import is_slug

def _request(method, path, **kwargs):
    base, token = os.environ.get("MCP_PRO_URL", ""), os.environ.get("MCP_PRO_TOKEN", "")
    if not base or not token:
        raise ValueError("set MCP_PRO_URL and MCP_PRO_TOKEN")
    headers = {"Authorization": f"Bearer {token}", **kwargs.pop("headers", {})}
    return http.call(method, base.rstrip("/") + path, headers, **kwargs)[1]

def get(path):
    return _request("GET", path)

def post(path, body):
    return _request("POST", path, json_body=body)

def sync(root, force=False):
    """Upload new files from <root>/<niche>/<group>/<slug>/, post.json last.
    A file that differs on the server is left alone unless force is set."""
    root, report = Path(root), {}
    for meta in sorted(root.glob("*/*/*/post.json")):
        folder = meta.parent
        parts = folder.relative_to(root).parts
        ref = "/".join(parts)
        try:
            if not all(map(is_slug, parts)):
                raise ValueError("folder names must be lowercase letters, digits, - and _")
            videos = [p for p in folder.iterdir() if p.suffix.lower() in content.VIDEO_TYPES
                      and not p.name.startswith(".")]
            if len(videos) != 1:
                raise ValueError("folder needs exactly one video")
            remote = get(f"/content/{ref}")
            sent = []
            differs = [p.name for p in (videos[0], meta)
                       if p.name in remote and remote[p.name] != content.sha256_file(p)]
            if differs and not force:
                raise ValueError(f"server has a different {', '.join(differs)}; "
                                 "use --force to overwrite it (drops approval)")
            for path in (videos[0], meta):
                digest = content.sha256_file(path)
                if remote.get(path.name) == digest:
                    continue
                with open(path, "rb") as f:
                    _request("PUT", f"/content/{ref}/{urllib.parse.quote(path.name)}", body=f, headers={
                        "Content-Length": str(path.stat().st_size), "X-Content-SHA256": digest,
                        "Content-Type": "application/octet-stream"})
                sent.append(path.name)
            report[ref] = sent or "unchanged"
        except (ValueError, RuntimeError, OSError) as error:
            report[ref] = f"ERROR: {error}"
    return report
