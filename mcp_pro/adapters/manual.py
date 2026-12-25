class ManualAdapter:
    def __init__(self,platform):self.platform=platform
    def publish(self,post,account):
        return {"status":"ready_manual_export","platform":self.platform,"message":"Export pack ready; publish manually or enable official adapter."}
