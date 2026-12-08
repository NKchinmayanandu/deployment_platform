from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from app.models.deployment import Deployment
from app.models.user import User
from app.models.health_checks import HealthCheck
from app.repositories.get_deployment import get_user_deployment

async def fetch_latest_health(deployment_id:int,current_user:User,db:AsyncSession):
    
    deployment = await get_user_deployment(
        deployment_id,
        current_user.id,
        db,
    )

    if deployment is None:
        raise HTTPException(
            status_code=404,
            detail="Deployment not found",
        )
    health_records = await (db.execute(select(HealthCheck).
                            where(HealthCheck.deployment_id==deployment_id).
                            order_by(HealthCheck.checked_at.desc()).limit(1)))
    health_records = health_records.scalar_one_or_none()
    return health_records


async def fetch_health_history(deployment_id:int,current_user:User,db:AsyncSession,limit:int,offset:int):
    deployment = await get_user_deployment(deployment_id=deployment_id,user_id=current_user.id,
                                           db=db,
                                           )
    if deployment is None:
            raise HTTPException(
                status_code=404,
                detail="Deployment not found",
            )
    statement = (
    select(HealthCheck)
        .where(HealthCheck.deployment_id == deployment_id)
        .order_by(
            HealthCheck.checked_at.desc(),
            HealthCheck.id.desc(),
        )
        .limit(limit)
        .offset(offset)
    )

    result = await db.execute(statement)
    health_records = result.scalars().all()
    return health_records

async def create_health_check(
    deployment_id: int,
    status: str,
    db: AsyncSession,
):
    health_check = HealthCheck(
        deployment_id=deployment_id,
        status=status,
    )

    db.add(health_check)
    await db.commit()
    await db.refresh(health_check)

    return health_check