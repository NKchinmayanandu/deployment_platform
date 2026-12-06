import json

from app.cache.redis_client import redis_client


CONTAINER_MONITORING_KEY = "monitoring:containers"


async def add_container_monitoring(
    deployment_id: int,
    container_id: str,
) -> None:
    monitoring_data = {
        "container_id": container_id,
    }

    await redis_client.hset(
        CONTAINER_MONITORING_KEY,
        str(deployment_id),
        json.dumps(monitoring_data),
    )

async def remove_container_monitoring(
        deployment_id : int,
        container_id: str
):
    await redis_client.hdel(
        CONTAINER_MONITORING_KEY,
        str(deployment_id)
    )