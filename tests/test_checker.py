import asyncio
import httpx
from unittest.mock import patch
from app.services.checker import check_url


TOTAL_TASKS = 30

def test_concurrency_limit():

    async def scenario():
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=False, trust_env=False) as client:
            active = 0
            peak = 0

            async def fake_get(self, url):
                nonlocal active, peak

                active += 1
                peak = max(peak,active)

                await asyncio.sleep(0.05)

                active -= 1

                return httpx.Response(200)

            url = "https://github.com/"
            with patch.object(httpx.AsyncClient, "get", fake_get):
                await asyncio.gather(*(check_url(url, client) for _ in range(TOTAL_TASKS)))


            print(f"Peak concurrency: {peak}")
            print(f"Active tasks: {active}")
            assert peak == 10
            assert active == 0
    asyncio.run(scenario())


def test_reuses_passed_client():
    async def scenario():
        seen_clients = []

        async def fake_get(self, url):
            seen_clients.append(self)
            return httpx.Response(200)

        async with httpx.AsyncClient(timeout=5.0, follow_redirects=False, trust_env = False) as client:
            with patch.object(httpx.AsyncClient, "get", fake_get):
                await check_url("https://github.com/", client)

        assert len(seen_clients) == 1
        assert seen_clients[0] is client

    asyncio.run(scenario())