import datetime, http.client as http_client, json, os, tempfile, threading, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock

from mcp_pro import client, content, queue, scheduler, server
from mcp_pro.adapters import http, meta, tiktok, youtube
from mcp_pro.config import load_config

AGENT, OPERATOR = "a" * 40, "o" * 40
UTC = datetime.timezone.utc
GROUP = {"niche": "history", "name": "main", "accounts": [
    {"platform": p, "credential_env_prefix": "T_" + p.upper()} for p in ("youtube", "instagram", "tiktok")]}
CONFIG = {"timezone": "UTC", "slots": ["12:00"], "max_late_hours": 6, "max_upload_mb": 1, "groups": [GROUP]}
REF = "history/main/one"

def stamp(hours):
    return (datetime.datetime.now(UTC) + datetime.timedelta(hours=hours)).isoformat()

class Fake:
    def __init__(self, fail=()):
        self.sent, self.fail = [], fail

    def __call__(self, platform):
        outer = self
        class Adapter:
            def publish(self, post, account, state):
                if platform in outer.fail:
                    state["committed"] = outer.fail[platform]
                    raise RuntimeError("boom")
                outer.sent.append(platform)
                return "published", "ok"
        return Adapter()

class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        env = mock.patch.dict(os.environ, {"MCP_PRO_HOME": str(self.home)})
        env.start()
        self.addCleanup(env.stop)
        (self.home / "config").mkdir()
        (self.home / "config/accounts.local.json").write_text(json.dumps(CONFIG))
        self.config = load_config()

    def make(self, publish_at, root=None, **meta_fields):
        folder = (root or content.content_root()) / REF
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "video.mp4").write_bytes(b"video-1")
        (folder / "post.json").write_text(json.dumps({"caption": "c", "publish_at": publish_at, **meta_fields}))
        return folder

    def statuses(self):
        return {r["account"].split(".")[-1]: r["status"] for r in queue.load(REF)["posts"]}

    def approve(self):
        return queue.approve(REF, server.show(REF)["fingerprint"])

    def run_with(self, fake):
        with mock.patch.object(scheduler, "get_adapter", fake):
            scheduler.run_once(self.config)

class Publishing(Base):
    def test_unapproved_and_future_posts_are_not_sent(self):
        fake = Fake()
        self.make(stamp(-1))
        self.run_with(fake)
        self.make(stamp(24))
        content.scan(self.config)
        self.approve()
        self.run_with(fake)
        self.assertEqual(fake.sent, [])

    def test_due_post_is_sent_once(self):
        fake = Fake()
        self.make(stamp(-1))
        content.scan(self.config)
        self.approve()
        self.run_with(fake)
        self.run_with(fake)
        self.assertEqual(sorted(fake.sent), ["instagram", "tiktok", "youtube"])

    def test_edit_after_approval_needs_new_approval(self):
        fake = Fake()
        folder = self.make(stamp(-1))
        content.scan(self.config)
        self.approve()
        (folder / "video.mp4").write_bytes(b"another video")
        self.run_with(fake)
        self.assertEqual(fake.sent, [])
        self.assertEqual(set(self.statuses().values()), {"draft"})

    def test_stale_fingerprint_is_refused(self):
        self.make(stamp(1))
        content.scan(self.config)
        seen = server.show(REF)["fingerprint"]
        self.make(stamp(1), caption="changed")
        content.scan(self.config)
        with self.assertRaises(ValueError):
            queue.approve(REF, seen)

    def test_one_platform_failing_and_uncertain_failure(self):
        self.make(stamp(-1))
        content.scan(self.config)
        self.approve()
        fake = Fake(fail={"instagram": False, "tiktok": True})
        self.run_with(fake)
        self.assertEqual(self.statuses(), {"youtube": "published", "instagram": "failed", "tiktok": "needs_check"})
        queue.retry(REF)
        self.assertEqual(self.statuses()["youtube"], "published")

    def test_downtime_does_not_publish_old_posts(self):
        fake = Fake()
        self.make(stamp(-1))
        content.scan(self.config)
        self.approve()
        with mock.patch.object(scheduler, "get_adapter", fake):
            scheduler.run_once(self.config, datetime.datetime.now(UTC) + datetime.timedelta(days=2))
        self.assertEqual(fake.sent, [])
        self.assertEqual(set(self.statuses().values()), {"missed"})

    def test_crash_mid_publish_is_not_resent_and_claim_is_exclusive(self):
        self.make(stamp(-1))
        content.scan(self.config)
        self.approve()
        pid = queue.load(REF)["posts"][0]["id"]
        self.assertTrue(queue.set_status(pid, "publishing", only_from=("approved",)))
        self.assertFalse(queue.set_status(pid, "publishing", only_from=("approved",)))
        scheduler.recover()
        self.assertIn("needs_check", self.statuses().values())

    def test_broken_folder_does_not_stop_publishing(self):
        fake = Fake()
        self.make(stamp(-1))
        content.scan(self.config)
        self.approve()
        bad = content.content_root() / "history/main/bad"
        bad.mkdir(parents=True)
        (bad / "video.mp4").write_bytes(b"v")
        (bad / "post.json").write_text("[]")
        self.run_with(fake)
        self.assertEqual(len(fake.sent), 3)

    def test_path_traversal_and_unknown_platform(self):
        for ref in ("../x/y", "a/b/..", "a/b", "A/b/c"):
            with self.assertRaises(ValueError):
                content.post_dir(ref)
        self.make(stamp(1), platforms=["myspace"])
        self.assertIn(REF, content.scan(self.config))

class Http(Base):
    def setUp(self):
        super().setUp()
        self.server = server.make_server(self.config, "127.0.0.1", 0, AGENT, OPERATOR)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.server.RequestHandlerClass.log_message = lambda *a: None
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def req(self, method, path, token=AGENT, body=None, headers=None):
        request = urllib.request.Request(self.base + path, data=body, method=method,
                                         headers={"Authorization": f"Bearer {token}", **(headers or {})})
        try:
            with urllib.request.urlopen(request, timeout=10) as r:
                raw = r.read()
                return r.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_auth_origin_and_bind(self):
        self.assertEqual(self.req("GET", "/api/posts", token="wrong")[0], 401)
        self.assertEqual(self.req("GET", "/api/posts", headers={"Origin": "http://x"})[0], 403)
        with self.assertRaises(ValueError):
            server.make_server(self.config, "0.0.0.0", 0, AGENT, OPERATOR)
        with mock.patch.dict(os.environ, {"MCP_PRO_IN_CONTAINER": "1"}):
            server.make_server(self.config, "0.0.0.0", 0, AGENT, OPERATOR).server_close()
        with self.assertRaises(ValueError):
            server.make_server(self.config, "127.0.0.1", 0, AGENT, AGENT)

    def test_sync_then_only_operator_can_approve(self):
        source = self.home / "laptop"
        self.make(stamp(1), root=source)
        with mock.patch.dict(os.environ, {"MCP_PRO_URL": self.base, "MCP_PRO_TOKEN": AGENT}):
            self.assertEqual(client.sync(source), {REF: ["video.mp4", "post.json"]})
            self.assertEqual(client.sync(source), {REF: "unchanged"})
        body = json.dumps({"post": REF, "fingerprint": server.show(REF)["fingerprint"]}).encode()
        self.assertEqual(self.req("POST", "/api/approve", body=body)[0], 403)
        self.assertEqual(self.req("POST", "/api/approve", token=OPERATOR, body=body), (200, {"changed": 3}))

    def test_sync_does_not_overwrite_server_edits(self):
        source = self.home / "laptop"
        self.make(stamp(1), root=source)
        with mock.patch.dict(os.environ, {"MCP_PRO_URL": self.base, "MCP_PRO_TOKEN": AGENT}):
            client.sync(source)
            server.set_post(self.config, REF, {"caption": "edited on server"})
            self.assertIn("different post.json", client.sync(source)[REF])
            self.assertEqual(queue.load(REF)["posts"][0]["caption"], "edited on server")
            self.assertEqual(client.sync(source, force=True)[REF], ["post.json"])

    def test_bad_uploads_leave_nothing(self):
        bad = {"X-Content-SHA256": "0" * 64}
        self.assertEqual(self.req("PUT", f"/content/{REF}/video.mp4", body=b"abc", headers=bad)[0], 400)
        self.assertEqual(list((content.content_root() / REF).iterdir()), [])
        self.assertEqual(self.req("PUT", f"/content/{REF}/..%2F..%2Fx.mp4", body=b"a", headers=bad)[0], 400)
        self.assertEqual(self.req("PUT", f"/content/{REF}/run.sh", body=b"a", headers=bad)[0], 400)
        # The server refuses on the declared size, before any body is read.
        conn = http_client.HTTPConnection("127.0.0.1", self.server.server_address[1], timeout=10)
        self.addCleanup(conn.close)
        conn.putrequest("PUT", f"/content/{REF}/big.mp4")
        conn.putheader("Authorization", f"Bearer {AGENT}")
        conn.putheader("Content-Length", str(1024 * 1024 + 1))
        conn.endheaders()
        self.assertEqual(conn.getresponse().status, 413)
        self.assertEqual(self.req("PUT", "/content/history/other/one/video.mp4", body=b"a", headers=bad)[0], 400)

    def test_mcp_protocol(self):
        def rpc(message):
            return self.req("POST", "/mcp", body=json.dumps(message).encode())
        status, reply = rpc({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                             "params": {"protocolVersion": "2025-06-18"}})
        self.assertEqual(reply["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(rpc({"jsonrpc": "2.0", "method": "notifications/initialized"}), (202, None))
        self.assertEqual(rpc({"jsonrpc": "2.0", "id": 2, "method": "ping"})[1]["result"], {})
        names = [t["name"] for t in rpc({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})[1]["result"]["tools"]]
        self.assertNotIn("approve", " ".join(names))
        call = rpc({"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "walkthrough"}})
        self.assertIn("sync content", call[1]["result"]["content"][0]["text"])
        call = rpc({"jsonrpc": "2.0", "id": 5, "method": "tools/call",
                    "params": {"name": "set_post", "arguments": {"post": "../a/b"}}})
        self.assertTrue(call[1]["result"]["isError"])
        self.assertEqual(self.req("GET", "/mcp")[0], 405)

class Publishers(Base):
    """Request order and fields against fake responses. Not a test against the real platforms."""
    def setUp(self):
        super().setUp()
        self.video = self.home / "v.mp4"
        self.video.write_bytes(b"x" * 10)
        self.post = {"media": str(self.video), "title": "T<>", "caption": "C"}
        self.calls = []
        env = mock.patch.dict(os.environ, {f"P_{k}": "v" for k in (
            "CLIENT_ID", "CLIENT_SECRET", "REFRESH_TOKEN", "CLIENT_KEY", "ACCESS_TOKEN", "USER_ID", "PAGE_ID")})
        env.start()
        self.addCleanup(env.stop)

    def fake(self, *replies):
        queue_ = list(replies)
        def call(method, url, headers=None, body=None, form=None, json_body=None, timeout=0):
            self.calls.append((method, url, headers, form or json_body))
            if hasattr(body, "read"):
                body.read()
            return queue_.pop(0)
        return mock.patch.object(http, "call", call)

    def run_adapter(self, adapter):
        state = {"committed": False}
        return adapter.publish(self.post, {"credential_env_prefix": "P"}, state), state

    def test_youtube(self):
        with self.fake(({}, {"access_token": "t"}), ({"Location": "https://www.googleapis.com/u"}, {}),
                       ({}, {"id": "vid", "status": {"privacyStatus": "private"}})):
            (status, detail), state = self.run_adapter(youtube)
        self.assertEqual((status, state["committed"]), ("published", True))
        self.assertEqual(self.calls[1][3]["snippet"]["title"], "T")
        self.assertEqual(self.calls[1][3]["status"]["privacyStatus"], "private")

    def test_upload_to_foreign_host_is_refused(self):
        with self.fake(({}, {"access_token": "t"}), ({"Location": "https://evil.example/u"}, {})):
            with self.assertRaises(RuntimeError):
                self.run_adapter(youtube)

    def rupload(self, status=200, body=b'{"success": true}'):
        connection = mock.MagicMock()
        connection.getresponse.return_value.status = status
        connection.getresponse.return_value.read.return_value = body
        return connection, mock.patch.object(meta, "HTTPSConnection", return_value=connection)

    def test_instagram_and_facebook(self):
        url = "https://rupload.facebook.com/x"
        connection, patched = self.rupload()
        with patched, self.fake(({}, {"id": "c", "uri": url}), ({}, {"status_code": "FINISHED"}), ({}, {"id": "m"})):
            self.assertEqual(self.run_adapter(meta.instagram)[0], ("published", "media m"))
        headers = connection.request.call_args.kwargs["headers"]
        # Exactly the headers of Meta's curl example.
        self.assertEqual(sorted(headers), ["Authorization", "Content-Length", "file_size", "offset"])
        self.assertEqual(headers["file_size"], "10")
        connection, patched = self.rupload()
        with patched, self.fake(({}, {"video_id": "9", "upload_url": url}), ({}, {"success": True})):
            self.assertEqual(self.run_adapter(meta.facebook)[0][0], "published")

    def test_refused_instagram_upload_is_retried_with_a_new_container(self):
        connection, patched = self.rupload()
        refused = mock.MagicMock(status=400, **{"read.return_value": b'{"debug_info": {}}'})
        connection.getresponse.side_effect = [refused, connection.getresponse.return_value]
        new = ({}, {"id": "c", "uri": "https://rupload.facebook.com/x"})
        with patched, mock.patch("time.sleep"), self.fake(new, new, ({}, {"status_code": "FINISHED"}), ({}, {"id": "m"})):
            self.assertEqual(self.run_adapter(meta.instagram)[0], ("published", "media m"))
        self.assertEqual(connection.request.call_count, 2)

    def test_refused_meta_upload_is_not_published(self):
        connection, patched = self.rupload(400, b'{"debug_info": {}}')
        new = ({}, {"id": "c", "uri": "https://rupload.facebook.com/x"})
        with patched, mock.patch("time.sleep"), self.fake(*[new] * meta.UPLOAD_ATTEMPTS):
            with self.assertRaises(RuntimeError):
                self.run_adapter(meta.instagram)
        # Only containers were created: never a publish call.
        self.assertTrue(all(call[1].endswith("/media") for call in self.calls))
        self.assertEqual(connection.request.call_count, meta.UPLOAD_ATTEMPTS)

    def test_tiktok_inbox_saves_rotated_token(self):
        with self.fake(({}, {"access_token": "t", "refresh_token": "next"}),
                       ({}, {"error": {"code": "ok"}, "data": {"publish_id": "p",
                             "upload_url": "https://open-upload.tiktokapis.com/u"}}),
                       ({}, {}), ({}, {"data": {"status": "SEND_TO_USER_INBOX"}})):
            self.assertEqual(self.run_adapter(tiktok)[0][0], "sent_to_inbox")
        store = self.home / "data/tokens.json"
        self.assertEqual(json.loads(store.read_text())["P"]["refresh"], "next")
        self.assertEqual(store.stat().st_mode & 0o777, 0o600)

    def test_tiktok_direct_checks_privacy_and_sends_caption(self):
        account = {"credential_env_prefix": "P", "mode": "direct"}
        token = ({}, {"access_token": "t"})
        with self.fake(token, ({}, {"data": {"privacy_level_options": ["PUBLIC_TO_EVERYONE"]}})):
            with self.assertRaises(ValueError):
                tiktok.publish(self.post, account, {"committed": False})
        self.calls.clear()
        with self.fake(token, ({}, {"data": {"privacy_level_options": ["SELF_ONLY"]}}),
                       ({}, {"error": {"code": "ok"}, "data": {"publish_id": "p",
                             "upload_url": "https://open-upload.tiktokapis.com/u"}}),
                       ({}, {}), ({}, {"data": {"status": "PUBLISH_COMPLETE"}})):
            self.assertEqual(tiktok.publish(self.post, account, {"committed": False})[0], "published")
        self.assertEqual(self.calls[2][3]["post_info"]["title"], "C")

    def test_tiktok_chunks_cover_the_file(self):
        size = 100 * 1024 * 1024 + 7
        chunk, ranges = tiktok.chunks(size)
        self.assertEqual(len(ranges), size // chunk)
        self.assertEqual((ranges[0][0], ranges[-1][1]), (0, size - 1))
        self.assertTrue(all(a[1] + 1 == b[0] for a, b in zip(ranges, ranges[1:])))

if __name__ == "__main__":
    unittest.main()
