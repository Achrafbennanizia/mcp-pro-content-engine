import json,os,hashlib,datetime
STATE="data/state.json";AUDIT="data/audit.jsonl"
def load():
    os.makedirs("data",exist_ok=True)
    if os.path.exists(STATE):
        with open(STATE) as f:return json.load(f)
    return {"posts":[]}
def save(s):
    os.makedirs("data",exist_ok=True)
    with open(STATE,"w") as f:json.dump(s,f,indent=2)
def audit(event,data):
    os.makedirs("data",exist_ok=True)
    with open(AUDIT,"a") as f:f.write(json.dumps({"ts":datetime.datetime.now(datetime.timezone.utc).isoformat(),"event":event,"data":data})+"\n")
def add_post(account,media,caption,publish_at,timezone,approved=False):
    key=hashlib.sha256(f"{account}|{media}|{publish_at}".encode()).hexdigest()
    s=load()
    for p in s["posts"]:
        if p["idempotency_key"]==key:return p
    post={"id":"post_"+key[:12],"idempotency_key":key,"account":account,"media":media,"caption":caption,"publish_at":publish_at,"timezone":timezone,"approved":approved,"status":"queued" if approved else "draft"}
    s["posts"].append(post);save(s);audit("add_post",post);return post
