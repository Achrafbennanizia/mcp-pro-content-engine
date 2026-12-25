import argparse,json,os,datetime
from .config import load_config
from .queue import add_post,load
from .scheduler import run_once,run_forever
from .content import validate_reel
def main():
    ap=argparse.ArgumentParser(prog="mcp_pro");sub=ap.add_subparsers(dest="cmd",required=True)
    p=sub.add_parser("plan");p.add_argument("--days",type=int,default=7);p.add_argument("--per-day",type=int,default=2)
    sub.add_parser("queue")
    s=sub.add_parser("scheduler");s.add_argument("--once",action="store_true")
    v=sub.add_parser("validate");v.add_argument("path")
    a=ap.parse_args();cfg=load_config()
    if a.cmd=="plan":print(json.dumps({"days":a.days,"per_day":a.per_day,"slots":cfg.get("slots",[]),"accounts":[x["id"] for x in cfg["accounts"]]},indent=2))
    elif a.cmd=="queue":print(json.dumps(load(),indent=2))
    elif a.cmd=="scheduler":
        print(json.dumps(run_once(cfg),indent=2)) if a.once else run_forever(cfg)
    elif a.cmd=="validate":print(json.dumps(validate_reel(a.path),indent=2))
if __name__=="__main__":main()
