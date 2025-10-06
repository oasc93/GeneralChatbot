from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from ..models.schemas import HealthCheckResponse
from ..services.health_service import HealthCheckService
from ..database.connection import get_db

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/", response_model=HealthCheckResponse)
async def comprehensive_health_check(db: AsyncSession = Depends(get_db)):
    """Comprehensive health check for all system components"""
    try:
        health_service = HealthCheckService()
        health_result = await health_service.run_all_checks(db)

        if health_result["status"] == "unhealthy":
            raise HTTPException(status_code=503, detail=health_result)

        return health_result

    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=503,
            detail={
                "status": "unhealthy",
                "timestamp": "unknown",
                "version": "1.0.0",
                "checks": {},
                "summary": {
                    "total_checks": 0,
                    "healthy": 0,
                    "degraded": 0,
                    "unhealthy": 1,
                    "total_latency_ms": 0,
                },
                "error": {"message": "Health check system failure", "details": str(e)},
            },
        )
