from fastapi import APIRouter, Depends, HTTPException, status,Query
from app.db.session import get_db
from app.schemas.health_checks import HealthCheckSummary,HealthCheckResponse
from app.api.dependencies import get_current_user
from app.models.user import User
from sqlalchemy.ext.asyncio import AsyncSession
from app.repositories.check_healths import fetch_latest_health,fetch_health_history
router = APIRouter(prefix="/deployments",tags=["Health Checks"])

@router.get("/{deployment_id}/health")
async def get_latest_health(
    deployment_id : int,
    current_user : User = Depends(get_current_user),
    db : AsyncSession = Depends(get_db)
):
    health_record = await fetch_latest_health(deployment_id=deployment_id,
                                            current_user=current_user,
                                            db=db)
    if health_record is None:
        raise HTTPException(status_code=404,detail="Health record do not exists")
    return HealthCheckSummary.model_validate(health_record)


@router.get("/{deployment_id}/health/history",response_model=HealthCheckResponse)
async def get_health_history(
        deployment_id:int,
        current_user:User=Depends(get_current_user),
        db : AsyncSession = Depends(get_db),
        limit : int = Query(10,ge=1,le=100),
        offset : int = Query(0,ge=0)
):
    health_history = await fetch_health_history(deployment_id=deployment_id,
                                              current_user=current_user,
                                              db=db,
                                              limit=limit,
                                              offset=offset)
    if not health_history:
        raise HTTPException(status_code=404,detail="health history not found")
    return health_history