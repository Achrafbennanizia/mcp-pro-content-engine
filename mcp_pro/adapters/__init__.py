from .manual import ManualAdapter
def get_adapter(platform):
    # Official API adapters plug in here. Manual export is safe default.
    return ManualAdapter(platform)
