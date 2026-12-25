"""Each adapter has publish(post, account, state) -> (status, detail).
It sets state["committed"] just before the request that can make a post visible."""
from . import meta, tiktok, youtube
from .manual import ManualAdapter

ADAPTERS = {"youtube": youtube, "instagram": meta.instagram, "facebook": meta.facebook, "tiktok": tiktok}

def get_adapter(platform):
    return ADAPTERS.get(platform) or ManualAdapter(platform)
