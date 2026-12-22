import asyncio 
import time

async def check_server(server_id: int):
    print(f"Checking server {server_id}")
    await asyncio.sleep(2)
    return f"Server {server_id} is UP"

async def main():
    start = time.perf_counter()
    tasks = [check_server(i) for i in range(10) ]
    res = await asyncio.gather(*tasks)
    total_time = time.perf_counter() - start

    return {
        "res": res,
        "total_time": total_time
    }

print(asyncio.run(main()))