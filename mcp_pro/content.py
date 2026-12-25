import os
def validate_reel(path):
    return {"path":path,"exists":os.path.exists(path),"size":os.path.getsize(path) if os.path.exists(path) else 0}
