"""MCP (Streamable HTTP, JSON responses) plus file sync, for use over Tailscale.

Two tokens: agents upload and edit drafts; only the operator token approves."""
import hashlib, hmac, json, os, re, sys, tempfile, threading, urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from . import __version__, content, queue, scheduler
from .config import content_root, find_group

PROTOCOLS = ("2025-11-25", "2025-06-18", "2025-03-26")
UPLOAD_NAME = re.compile(r"post\.json|[A-Za-z0-9][A-Za-z0-9._ -]{0,100}\.(mp4|mov)", re.IGNORECASE)
WALKTHROUGH = Path(__file__).with_name("WALKTHROUGH.md")
_write_lock = threading.Lock()

class Refused(Exception):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status

def _schema(**props):
    required = [k for k, v in props.items() if v.pop("required", False)]
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}

def _post_arg():
    return {"type": "string", "required": True, "description": "niche/group/slug"}

TOOLS = [
    {"name": "walkthrough", "description": "How to add videos and get them published. Read this first.",
     "inputSchema": _schema()},
    {"name": "list_groups", "description": "Niches, account groups, platforms and time slots.", "inputSchema": _schema()},
    {"name": "list_posts", "description": "Queue with status per platform.", "inputSchema": _schema()},
    {"name": "set_post", "description": "Write post.json for an uploaded video. Changing anything drops approval.",
     "inputSchema": _schema(post=_post_arg(), title={"type": "string"}, caption={"type": "string"},
                            publish_at={"type": "string", "description": "ISO 8601; omit for the next free slot"},
                            platforms={"type": "array", "items": {"type": "string"}})},
    {"name": "cancel_post", "description": "Stop a post that has not been sent.", "inputSchema": _schema(post=_post_arg())},
]

def show(ref):
    rows = queue.load(ref)["posts"]
    waiting = [r for r in rows if r["status"] in ("draft", "missed")]
    return {"post": ref, "fingerprint": queue.fingerprint(waiting) if waiting else None, "targets": rows}

def set_post(config, ref, fields):
    folder = content.post_dir(ref)
    find_group(config, *ref.split("/")[:2])
    if not folder.is_dir():
        raise ValueError("no such post folder; upload the video first")
    meta = folder / "post.json"
    with _write_lock:
        current = json.loads(meta.read_text()) if meta.is_file() else {}
        current.update(fields)
        temp = folder / ".post.json.tmp"
        temp.write_text(json.dumps(current, indent=2))
        os.replace(temp, meta)
        content.import_post(config, ref)
    return show(ref)

def call_tool(config, name, args):
    allowed = {t["name"]: t["inputSchema"]["properties"] for t in TOOLS}
    if name not in allowed or not isinstance(args, dict) or set(args) - set(allowed[name]):
        raise ValueError("unknown tool or argument")
    if name == "walkthrough":
        return WALKTHROUGH.read_text()
    if name == "list_groups":
        return {"timezone": config["timezone"], "slots": config["slots"], "groups": [
            {"niche": g["niche"], "group": g["name"], "platforms": [a["platform"] for a in g["accounts"]]}
            for g in config.get("groups", [])]}
    if name == "list_posts":
        return queue.load()
    if name == "set_post":
        return set_post(config, args["post"], {k: v for k, v in args.items() if k != "post"})
    content.post_dir(args["post"])
    return {"cancelled": queue.cancel(args["post"])}

def rpc(config, message):
    """Returns the JSON-RPC reply, or None for notifications and responses."""
    if not isinstance(message, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "invalid request"}}
    if "id" not in message or "method" not in message:
        return None
    method, params = message["method"], message.get("params") or {}
    reply = {"jsonrpc": "2.0", "id": message["id"]}
    if method == "initialize":
        asked = params.get("protocolVersion")
        reply["result"] = {"protocolVersion": asked if asked in PROTOCOLS else PROTOCOLS[0],
                           "serverInfo": {"name": "mcp_pro", "version": __version__}, "capabilities": {"tools": {}},
                           "instructions": "Call the walkthrough tool before adding videos."}
    elif method == "ping":
        reply["result"] = {}
    elif method == "tools/list":
        reply["result"] = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            out = call_tool(config, params.get("name"), params.get("arguments") or {})
            text = out if isinstance(out, str) else json.dumps(out, indent=2)
            reply["result"] = {"content": [{"type": "text", "text": text}], "isError": False}
        except (ValueError, KeyError, TypeError, OSError) as error:
            reply["result"] = {"content": [{"type": "text", "text": str(error)}], "isError": True}
    else:
        reply["error"] = {"code": -32601, "message": "method not found"}
    return reply

class Handler(BaseHTTPRequestHandler):
    timeout = 120

    def _send(self, status, body=None):
        data = b"" if body is None else json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _role(self):
        given = self.headers.get("Authorization", "").removeprefix("Bearer ").encode()
        for role, token in self.server.tokens.items():
            if hmac.compare_digest(given, token.encode()):
                return role
        raise Refused(401, "missing or wrong token")

    def _length(self, limit):
        try:
            length = int(self.headers["Content-Length"])
        except (TypeError, ValueError):
            raise Refused(411, "Content-Length required") from None
        if not 0 <= length <= limit:
            raise Refused(413, "too large")
        return length

    def _json(self):
        return json.loads(self.rfile.read(self._length(1_000_000)) or b"{}")

    def _handle(self):
        try:
            if self.headers.get("Origin"):
                raise Refused(403, "browser requests are not allowed")
            role = self._role()
            self._route(role, self.command, self.path.split("?")[0].strip("/").split("/"))
        except Refused as error:
            self.close_connection = True
            self._send(error.status, {"error": str(error)})
        except (ValueError, KeyError, TypeError) as error:
            self.close_connection = True
            self._send(400, {"error": str(error)})

    do_GET = do_POST = do_PUT = _handle

    def _route(self, role, method, parts):
        config = self.server.config
        if parts == ["mcp"]:
            if method != "POST":
                raise Refused(405, "POST only")
            reply = rpc(config, self._json())
            return self._send(202) if reply is None else self._send(200, reply)
        if parts == ["api", "posts"] and method == "GET":
            return self._send(200, queue.load())
        if parts[:2] == ["api", "posts"] and len(parts) == 5 and method == "GET":
            content.post_dir("/".join(parts[2:]))
            return self._send(200, show("/".join(parts[2:])))
        if parts[:1] == ["api"] and len(parts) == 2 and method == "POST":
            body = self._json()
            ref = body["post"]
            content.post_dir(ref)
            if parts[1] == "cancel":
                return self._send(200, {"changed": queue.cancel(ref)})
            if role != "operator":
                raise Refused(403, "only the operator token may do this")
            if parts[1] == "approve":
                return self._send(200, {"changed": queue.approve(ref, body["fingerprint"], config["max_late_hours"])})
            if parts[1] == "retry":
                return self._send(200, {"changed": queue.retry(ref)})
        if parts[:1] == ["content"]:
            ref = "/".join(parts[1:4])
            folder = content.post_dir(ref)
            find_group(config, *parts[1:3])
            if len(parts) == 4 and method == "GET":
                return self._send(200, {p.name: content.sha256_file(p) for p in folder.glob("*")
                                        if p.is_file() and UPLOAD_NAME.fullmatch(p.name)})
            if len(parts) == 5 and method == "PUT":
                return self._upload(ref, folder, urllib.parse.unquote(parts[4]))
        raise Refused(404, "not found")

    def _upload(self, ref, folder, name):
        if not UPLOAD_NAME.fullmatch(name):
            raise Refused(400, "only post.json, .mp4 and .mov files")
        def refuse_if_sent():
            if any(r["status"] not in queue.EDITABLE + ("cancelled",) for r in queue.load(ref)["posts"]):
                raise Refused(409, "this post was already sent; use a new folder name")
        refuse_if_sent()
        config = self.server.config
        length = self._length(config["max_upload_mb"] * 1024 * 1024)
        wanted = self.headers.get("X-Content-SHA256", "")
        folder.mkdir(parents=True, exist_ok=True)
        digest, left = hashlib.sha256(), length
        fd, temp = tempfile.mkstemp(dir=folder, prefix=".upload-")
        try:
            with os.fdopen(fd, "wb") as out:
                while left:
                    block = self.rfile.read(min(left, 1024 * 1024))
                    if not block:
                        raise Refused(400, "upload was cut off")
                    out.write(block)
                    digest.update(block)
                    left -= len(block)
            if not hmac.compare_digest(digest.hexdigest(), wanted):
                raise Refused(400, "checksum mismatch")
            with _write_lock:
                refuse_if_sent()
                os.replace(temp, folder / name)
                if name.lower().endswith(content.VIDEO_TYPES):  # a new video replaces the old one
                    for other in folder.iterdir():
                        if other.suffix.lower() in content.VIDEO_TYPES and other.name != name:
                            other.unlink()
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        with _write_lock:
            content.import_post(config, ref)
        self._send(201, {"stored": f"{ref}/{name}"})

def make_server(config, host, port, agent_token, operator_token):
    # Inside a container every interface is the container's own; compose limits where the port is published.
    if host in ("", "0.0.0.0", "::") and os.environ.get("MCP_PRO_IN_CONTAINER") != "1":
        raise ValueError("bind to 127.0.0.1 or the Tailscale address, never to every interface")
    if min(len(agent_token), len(operator_token)) < 32 or agent_token == operator_token:
        raise ValueError("set two different tokens of at least 32 characters")
    server = ThreadingHTTPServer((host, port), Handler)
    server.config, server.tokens = config, {"agent": agent_token, "operator": operator_token}
    return server

def serve(config):
    server = make_server(config, os.environ.get("MCP_PRO_BIND", "127.0.0.1"),
                         int(os.environ.get("MCP_PRO_PORT", "8790")),
                         os.environ.get("MCP_PRO_AGENT_TOKEN", ""), os.environ.get("MCP_PRO_OPERATOR_TOKEN", ""))
    content_root().mkdir(parents=True, exist_ok=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"mcp_pro listening on {server.server_address[0]}:{server.server_address[1]}", file=sys.stderr, flush=True)
    scheduler.run_forever(config)
