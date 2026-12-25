from mcp_pro.queue import add_post
def test_add_post_idempotent(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    a=add_post("history-instagram","reel.mp4","cap","2026-12-25T19:00:00","UTC",True)
    b=add_post("history-instagram","reel.mp4","cap","2026-12-25T19:00:00","UTC",True)
    assert a["id"]==b["id"]
