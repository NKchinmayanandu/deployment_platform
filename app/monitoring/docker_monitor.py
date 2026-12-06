
import asyncio
import logging

from docker.errors import NotFound

from app.cache.monitor_registery import get_all_container_monitoring
from app.infrastructure.docker_client import client
from app.db.session import AsyncSessionLocal
from app.models.health_checks import HealthStatus
from app.repositories.check_healths import create_health_check


POLL_INTERVAL = 30
MAX_CONCURRENT_CHECKS = 10


def inspect_container(container_id: str) -> dict:
    container = client.containers.get(container_id)
    container.reload()

    state = container.attrs.get("State", {})
    health = state.get("Health")

    return {
        "container_id": container_id,
        "container_status": state.get("Status", "unknown"),
        "health_status": health.get("Status") if health else None,
    }


def map_health_status(docker_status: str | None) -> HealthStatus:
    status_mapping = {
        "healthy": HealthStatus.HEALTHY,
        "unhealthy": HealthStatus.UNHEALTHY,
        "starting": HealthStatus.STARTING,
    }

    if docker_status is None:
        return HealthStatus.NOT_CONFIGURED

    return status_mapping.get(
        docker_status,
        HealthStatus.UNKNOWN,
    )


async def check_container(
    deployment_id: int,
    container_id: str,
    semaphore: asyncio.Semaphore,
) -> None:
    async with semaphore:
        try:
            result = await asyncio.to_thread(
                inspect_container,
                container_id,
            )

        except NotFound:
            logging.warning(
                "Container missing: deployment_id=%s, container_id=%s",
                deployment_id,
                container_id,
            )
            return

        except Exception:
            logging.exception(
                "Container inspection failed: deployment_id=%s",
                deployment_id,
            )
            return

        health_status = map_health_status(result["health_status"])

        logging.info(
            "Container inspection: deployment_id=%s, "
            "container_status=%s, health_status=%s",
            deployment_id,
            result["container_status"],
            health_status.value,
        )

        try:
            async with AsyncSessionLocal() as db:
                await create_health_check(
                    deployment_id=deployment_id,
                    status=health_status,
                    db=db,
                )

        except Exception:
            logging.exception(
                "Failed to persist health check: deployment_id=%s",
                deployment_id,
            )


async def monitor_containers() -> None:
    semaphore = asyncio.Semaphore(MAX_CONCURRENT_CHECKS)

    logging.info("Docker monitoring loop started")

    while True:
        try:
            containers = await get_all_container_monitoring()

            if not containers:
                logging.debug("No containers registered for monitoring")

            tasks = [
                check_container(
                    deployment_id=deployment_id,
                    container_id=metadata["container_id"],
                    semaphore=semaphore,
                )
                for deployment_id, metadata in containers.items()
                if metadata.get("container_id")
            ]

            await asyncio.gather(*tasks)

        except Exception:
            logging.exception("Docker monitoring cycle failed")

        await asyncio.sleep(POLL_INTERVAL)
