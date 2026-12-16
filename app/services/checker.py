import httpx

import time

from app.services.url_security import TRUSTED_URLS
import asyncio

MAX_CONCURRENT_CHECKS = 10
check_semaphore = asyncio.Semaphore(MAX_CONCURRENT_CHECKS)

async def check_url(url: str, client: httpx.AsyncClient):
    if url not in TRUSTED_URLS:
        return {
            "status_code": None,
            "latency_ms": None,
            "error": "URL not allowed"
        }
    async with check_semaphore:

        async with httpx.AsyncClient(timeout=5.0,
                follow_redirects=False,
                trust_env=False
            ) as client:
            start = time.perf_counter()

            try:

                response = await client.get(url)

                elapsed = time.perf_counter() - start

            except httpx.TimeoutException:
                return {"status_code": None,
                        "latency_ms": None,
                        "error": "Timeout"}

            except httpx.RequestError:
                return {"status_code": None,
                        "latency_ms": None,
                        "error": "Connection error"}


            return {"status_code": response.status_code,
                    "latency_ms": round(elapsed * 1000, 2),
                    "error": None
                    }