class ManualAdapter:
    def __init__(self, platform):
        self.platform = platform

    def publish(self, post, account, state):
        return "manual", "No automation for this platform: post the video yourself."
