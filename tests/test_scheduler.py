import asyncio

from app.services.scheduler import running_tasks, shutdown_monitors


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