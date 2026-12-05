"""In-memory HTTP adapter for synchronous offline assertions, without worker threads.

Does not run the application lifespan or connect to any network address.
"""
import asyncio
import httpx
from unittest.mock import patch


class OfflineASGIClient:
    def __init__(self, app):
        self.app = app

    def post(self, path, **kwargs):
        async def request():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.app),
                base_url="http://offline.invalid",
            ) as client:
                # These suites inject synchronous fake repositories. Exercise
                # their actual routes inline instead of spawning ASGI workers.
                async def inline(func, *args, **kwargs):
                    return func(*args, **kwargs)
                with patch("fastapi.routing.run_in_threadpool", inline):
                    return await client.post(path, **kwargs)
        return asyncio.run(request())

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False
