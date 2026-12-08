from app.db.session import AsyncSessionLocal
from app.models.deployment import DeploymentStatus
from app.repositories.update_status import update_db_status
from app.services.deployment_service import (
    restart_container,
    run_deployment_logic,
    start_container,
    remove_container,
    stop_deployed_container,
)
import logging
import app.models
import app.models.health_checks
from sqlalchemy.orm import configure_mappers

import app.models.environment_var
from app.cache.monitor_registery import remove_container_monitoring
from app.repositories.get_deployment import deployment_get
from app.cache.monitor_registery import add_container_monitoring
configure_mappers()


async def _deploy(deployment_id: int, image_name: str,env:dict, container_port:int) -> None:
    logging.info("deploy has started ")
    async with AsyncSessionLocal() as db:
        await update_db_status(deployment_id=deployment_id, status=DeploymentStatus.DEPLOYING, db=db)
        await run_deployment_logic(deployment_id=deployment_id, image_name=image_name,env=env,container_port=container_port)
        logging.info("ran the run deployment")
        
        await update_db_status(deployment_id=deployment_id, status=DeploymentStatus.RUNNING, db=db)


async def _stop(deployment_id: int, container_name: str) -> None:
    async with AsyncSessionLocal() as db:
        stopped = await stop_deployed_container(container_name)
        if stopped:
            await update_db_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.STOPPED,
                db=db,
            )
        else:
            await update_db_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.FAILED,
                db=db,
            )
    if stopped:
        try:
            await remove_container_monitoring(deployment_id)
        except Exception:
            logging.exception(
                "Failed to remove deployment %s from monitoring registry",
                deployment_id,
            )

async def _restart(deployment_id: int, container_name: str) -> None:
    async with AsyncSessionLocal() as db:
        restarted = await restart_container(container_name=container_name)
        deployment = await deployment_get(deployment_id=deployment_get,db=db)
        container_id = deployment.container_id
        if restarted:
            await update_db_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.RUNNING,
                db=db,
            )
        else:
            await update_db_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.FAILED,
                db=db,
            )
    if container_id:
        try:
            await add_container_monitoring(
                deployment_id=deployment_id,
                container_id=container_id,
            )
        except Exception as e:
            logging.exception(
                "Redis registration failed for deployment %s: %s",
                deployment_id,
                e,
            )


async def _mark_failed(deployment_id: int) -> None:
    async with AsyncSessionLocal() as db:
        await update_db_status(deployment_id=deployment_id, status=DeploymentStatus.FAILED, db=db)


async def deploy_container_task(ctx: dict, deployment_id: int, image_name: str, env:dict, container_port:int) -> None:
    logging.info("deploy container started")
    try:
        await _deploy(deployment_id=deployment_id, image_name=image_name,env=env,container_port=container_port)
        logging.info("_deploy worked")
    except Exception:
        await _mark_failed(deployment_id=deployment_id)
        logging.exception(f"deploy container failed")
        raise  


async def stop_container_task(ctx: dict, deployment_id: int, container_name: str) -> None:
    logging.info("stop container started")
    try:
        await _stop(deployment_id=deployment_id, container_name=container_name)
    except Exception:
        await _mark_failed(deployment_id=deployment_id)
        logging.exception(f"stop container failed")
        raise


async def restart_container_task(ctx: dict, deployment_id: int, container_name: str) -> None:
    logging.info("restart container started")
    try:
        await _restart(deployment_id=deployment_id, container_name=container_name)
    except Exception:
        await _mark_failed(deployment_id=deployment_id)
        logging.exception(f"restart container failed")
        raise


async def _start(deployment_id: int, container_name: str) -> None:
    async with AsyncSessionLocal() as db:
        ok, reason = await start_container(container_name)
        deployment = await deployment_get(deployment_id=deployment_id,db=db)
        container_id = deployment.container_id
        if reason == "already_running":
            logging.info(f"Container {container_name} already running, skipping start.")
            await update_db_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.RUNNING,
                db=db,
            )
        elif ok:  
            await update_db_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.RUNNING,
                db=db,
            )
        else:  # not_found
            await update_db_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.FAILED,
                db=db,
            )
    if (reason == "already_running" or ok) and container_id:
        try:
            await add_container_monitoring(deployment_id=deployment_id,container_id=container_id)
        except Exception as e:
            logging.exception(
                "Redis monitoring registry registration failed for deployment %s: %s",
                deployment_id,
                e,
            )
        

async def _remove(deployment_id: int, container_name: str) -> None:
    async with AsyncSessionLocal() as db:
        _ok, reason = await remove_container(container_name)
        if reason in ("removed", "not_found"):
            await update_db_status(
                deployment_id=deployment_id,
                status=DeploymentStatus.REMOVED,
                db=db,
            )
         
    if reason in ("removed", "not_found"):
        try:
            await remove_container_monitoring(deployment_id=deployment_id)
        except Exception as e:
            logging.exception(
                "Failed to remove deployment %s from monitoring registry: %s",
                deployment_id,e
            )
        


async def start_container_task(ctx: dict, deployment_id: int, container_name: str) -> None:
    logging.info(f"start container task for deployment_id={deployment_id}")
    try:
        await _start(deployment_id=deployment_id, container_name=container_name)
    except Exception:
        await _mark_failed(deployment_id=deployment_id)
        logging.exception("start container task failed")
        raise


async def remove_container_task(ctx: dict, deployment_id: int, container_name: str) -> None:
    logging.info(f"remove container task for deployment_id={deployment_id}")
    try:
        await _remove(deployment_id=deployment_id, container_name=container_name)
    except Exception:
        await _mark_failed(deployment_id=deployment_id)
        logging.exception("remove container task failed")
        raise


async def remove_deleted_container_task(ctx: dict, container_name: str) -> None:
    logging.info(f"remove deleted container task for container_name={container_name}")
    try:
        await remove_container(container_name)
    except Exception:
        logging.exception(f"failed to remove deleted container {container_name}")
