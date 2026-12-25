"""Publishes approved posts when they are due. Only one scheduler may run per home."""
import datetime, fcntl, sys, time
from contextlib import contextmanager
from . import content, queue
from .adapters import get_adapter
from .config import data_dir, find_group

@contextmanager
def single_scheduler():
    with open(data_dir() / "scheduler.lock", "w") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise RuntimeError("another scheduler is already running") from None
        yield

def recover():
    """A post left in 'publishing' by a crash may or may not be live. Never resend it unasked."""
    for p in queue.load()["posts"]:
        if p["status"] == "publishing":
            queue.set_status(p["id"], "needs_check", "interrupted while publishing", only_from=("publishing",))

def account_for(config, account_id):
    niche, name, platform = account_id.split(".")
    return next(a for a in find_group(config, niche, name)["accounts"] if a["platform"] == platform)

def publish_one(config, post):
    if not queue.set_status(post["id"], "publishing", only_from=("approved",)):
        return
    state = {"committed": False}
    try:
        post = next(p for p in queue.load(post["ref"])["posts"] if p["id"] == post["id"])
        if queue.parse_time(post["publish_at"], post["timezone"]) > datetime.datetime.now(datetime.timezone.utc):
            queue.set_status(post["id"], "approved", only_from=("publishing",))
            return
        account = account_for(config, post["account"])
        if content.sha256_file(post["media"]) != post["media_sha256"]:
            raise ValueError("video changed after approval")
        status, detail = get_adapter(account["platform"]).publish(post, account, state)
    except Exception as error:  # one target failing must not stop the others
        status = "needs_check" if state["committed"] else "failed"
        detail = f"{type(error).__name__}: {error}"[:500]
    queue.set_status(post["id"], status, detail, only_from=("publishing",))

def run_once(config, now=None):
    for ref, error in content.scan(config).items():
        print(f"skipped {ref}: {error}", file=sys.stderr)
    now = now or datetime.datetime.now(datetime.timezone.utc)
    late = datetime.timedelta(hours=config["max_late_hours"])
    for post in queue.load()["posts"]:
        if post["status"] != "approved":
            continue
        when = queue.parse_time(post["publish_at"], post["timezone"])
        if when > now:
            continue
        if now - when > late:
            queue.set_status(post["id"], "missed", "was not running at publish time", only_from=("approved",))
        else:
            publish_one(config, post)
    return queue.load()

def run_forever(config):
    with single_scheduler():
        recover()
        while True:
            try:
                run_once(config)
            except Exception as error:
                print(f"scheduler error: {error}", file=sys.stderr, flush=True)
            time.sleep(30)
