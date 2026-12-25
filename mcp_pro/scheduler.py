import time,datetime
from .queue import load,save,audit
from .adapters import get_adapter

def run_once(config):
    s=load();changed=False
    accounts={a["id"]:a for a in config["accounts"]}
    for p in s["posts"]:
        if p["status"]!="queued" or not p.get("approved"):continue
        adapter=get_adapter(accounts[p["account"]]["platform"])
        result=adapter.publish(p,accounts[p["account"]])
        p["status"]=result["status"];p["result"]=result;changed=True;audit("publish",p)
    if changed:save(s)
    return s

def seconds_until_next_slot(config,now=None):
    # Lightweight: compute next configured local slot, then sleep. No busy loop.
    now=now or datetime.datetime.now()
    slots=[]
    for slot in config.get("slots",["19:00"]):
        h,m=map(int,slot.split(":"))
        candidate=now.replace(hour=h,minute=m,second=0,microsecond=0)
        if candidate<=now:candidate+=datetime.timedelta(days=1)
        slots.append(candidate)
    return max(1,int((min(slots)-now).total_seconds()))

def run_forever(config):
    while True:
        run_once(config)
        time.sleep(seconds_until_next_slot(config))
