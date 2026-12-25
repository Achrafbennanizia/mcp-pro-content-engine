import json,os
def load_config(path="config/accounts.local.json"):
    if not os.path.exists(path): path="config/accounts.example.json"
    with open(path) as f: return json.load(f)
def credential(prefix,name):
    return os.environ.get(f"{prefix}_{name}","")
