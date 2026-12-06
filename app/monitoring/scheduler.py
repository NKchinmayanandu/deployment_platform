import asyncio
import logging

from app.monitoring.docker_monitor import monitor_containers
from app.cache.redis_client import redis_client


async def main():
    try:
        await monitor_containers()
    finally:
        await redis_client.aclose()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
