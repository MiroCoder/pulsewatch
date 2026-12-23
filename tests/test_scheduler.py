import asyncio
from unittest.mock import patch

import pytest

from app.services.scheduler import periodic_check, running_tasks, shutdown_monitors


def test_shutdown_monitors():
    async def scenario():
        task = asyncio.create_task(asyncio.sleep(100))
        task2 = asyncio.create_task(asyncio.sleep(101))

        running_tasks[1] = task
        running_tasks[2] = task2

        await shutdown_monitors()

        assert task.cancelled() == True
        assert task2.cancelled() == True
        assert running_tasks == {}

    asyncio.run(scenario())


def test_periodic_check_reaches_first_probe():
    url = "https://example.com"
    with patch("app.services.scheduler.check_url", side_effect=asyncio.CancelledError) as probe:
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(periodic_check(1, url, 60))

    probe.assert_awaited_once()
    checked_url, client = probe.await_args.args
    assert checked_url == url
    assert client.is_closed
