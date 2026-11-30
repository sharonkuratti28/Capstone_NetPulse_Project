import asyncio
import time

from app.services.probe import simulate_device_probe


async def main() -> None:
    device_ids = ["device-001", "device-002", "device-003"]

    started_at = time.perf_counter()
    sequential_results = []
    for device_id in device_ids:
        sequential_results.append(await simulate_device_probe(device_id))
    sequential_elapsed = time.perf_counter() - started_at

    started_at = time.perf_counter()
    concurrent_results = await asyncio.gather(
        *(simulate_device_probe(device_id) for device_id in device_ids)
    )
    concurrent_elapsed = time.perf_counter() - started_at

    print(f"Sequential results: {sequential_results}")
    print(f"Sequential elapsed: {sequential_elapsed:.3f} seconds")
    print(f"Concurrent results: {concurrent_results}")
    print(f"Concurrent elapsed: {concurrent_elapsed:.3f} seconds")


if __name__ == "__main__":
    asyncio.run(main())