class RedisStorageManager:

    def __init__(self, base_storage):
        self.base_storage = base_storage

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_value, traceback):
        await self.base_storage.close()
