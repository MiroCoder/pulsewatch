import asyncio
import httpx
from unittest.mock import patch
from app.services.checker import check_url


TOTAL_TASKS = 30

def test_concurrency_limit():

    async def scenario():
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
            await asyncio.gather(*(check_url(url) for _ in range(TOTAL_TASKS)))


        print(f"Peak concurrency: {peak}")
        print(f"Active tasks: {active}")
        assert peak == 10
        assert active == 0
    asyncio.run(scenario())