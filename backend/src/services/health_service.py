from typing import Dict, Any
import asyncio
from datetime import datetime, timezone
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import text
import logging

logger = logging.getLogger(__name__)


class HealthCheckService:
    """Comprehensive health check service for all system components"""

    def __init__(self):
        self.version = "1.0.0"
        self.check_timeout = 500

    async def check_database(self, db: AsyncSession) -> Dict[str, Any]:
        """Check database connectivity and table accessibility"""
        start = asyncio.get_event_loop().time()
        try:
            await asyncio.wait_for(
                db.execute(text("SELECT 1")), timeout=self.check_timeout / 1000
            )

            tables = ["general_conversations", "general_messages", "token_usage"]
            for table in tables:
                await asyncio.wait_for(
                    db.execute(text(f"SELECT COUNT(*) FROM {table} LIMIT 1")),
                    timeout=self.check_timeout / 1000,
                )

            pool_info = {}
            if hasattr(db.bind, "pool"):
                pool = db.bind.pool
                pool_info = {
                    "size": pool.size(),
                    "checked_in": pool.checkedin(),
                    "checked_out": pool.checkedout(),
                    "overflow": pool.overflow(),
                    "invalid": pool.invalid(),
                }

            latency_ms = int((asyncio.get_event_loop().time() - start) * 1000)

            return {
                "status": "healthy",
                "latency_ms": latency_ms,
                "details": {
                    "connected": True,
                    "tables_verified": tables,
                    "pool_info": pool_info,
                },
            }

        except asyncio.TimeoutError:
            return {
                "status": "unhealthy",
                "latency_ms": self.check_timeout,
                "details": {
                    "error": "Database check timed out",
                    "timeout_ms": self.check_timeout,
                },
            }
        except Exception as e:
            latency_ms = int((asyncio.get_event_loop().time() - start) * 1000)
            return {
                "status": "unhealthy",
                "latency_ms": latency_ms,
                "details": {"error": str(e), "error_type": type(e).__name__},
            }

    async def check_ai_service(self) -> Dict[str, Any]:
        """Check AI service (Gemini) connectivity and functionality"""
        start = asyncio.get_event_loop().time()
        try:
            from ..config.ai import ai_platform

            test_response = await asyncio.wait_for(
                asyncio.to_thread(ai_platform.chat, "test"),
                timeout=self.check_timeout / 1000,
            )

            latency_ms = int((asyncio.get_event_loop().time() - start) * 1000)

            return {
                "status": "healthy" if test_response else "degraded",
                "latency_ms": latency_ms,
                "details": {
                    "model": "gemini-2.5-flash-lite",
                    "api_key_configured": bool(ai_platform.api_key),
                    "test_response_received": bool(test_response),
                    "response_length": len(test_response) if test_response else 0,
                },
            }

        except asyncio.TimeoutError:
            return {
                "status": "unhealthy",
                "latency_ms": self.check_timeout,
                "details": {
                    "error": "AI service check timed out",
                    "timeout_ms": self.check_timeout,
                    "model": "gemini-2.5-flash-lite",
                },
            }
        except Exception as e:
            latency_ms = int((asyncio.get_event_loop().time() - start) * 1000)
            return {
                "status": "unhealthy",
                "latency_ms": latency_ms,
                "details": {
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "model": "gemini-2.5-flash-lite",
                },
            }

    async def check_token_service(self) -> Dict[str, Any]:
        """Check token counting service availability"""
        start = asyncio.get_event_loop().time()
        try:
            from ..services.token_service import TokenCountingService

            token_service = TokenCountingService()

            result = await asyncio.wait_for(
                token_service.count_tokens_official("test"),
                timeout=self.check_timeout / 1000,
            )

            latency_ms = int((asyncio.get_event_loop().time() - start) * 1000)

            return {
                "status": "healthy",
                "latency_ms": latency_ms,
                "details": {
                    "counting_available": True,
                    "method": result.get("method", "unknown"),
                    "is_estimated": result.get("is_estimate", True),
                    "test_token_count": result.get("total_tokens", 0),
                },
            }

        except asyncio.TimeoutError:
            return {
                "status": "unhealthy",
                "latency_ms": self.check_timeout,
                "details": {
                    "error": "Token service check timed out",
                    "timeout_ms": self.check_timeout,
                },
            }
        except Exception as e:
            latency_ms = int((asyncio.get_event_loop().time() - start) * 1000)
            return {
                "status": "degraded",
                "latency_ms": latency_ms,
                "details": {
                    "error": str(e),
                    "error_type": type(e).__name__,
                    "fallback_available": True,
                },
            }

    async def check_environment(self) -> Dict[str, Any]:
        """Check environment variables and configuration"""
        start = asyncio.get_event_loop().time()
        try:
            from ..config.settings import get_settings

            settings = get_settings()

            required_vars = {
                "database_url": bool(settings.database_url),
                "gemini_api_key": bool(settings.gemini_api_key),
            }

            all_vars_set = all(required_vars.values())

            latency_ms = int((asyncio.get_event_loop().time() - start) * 1000)

            return {
                "status": "healthy" if all_vars_set else "degraded",
                "latency_ms": latency_ms,
                "details": {
                    "required_vars_set": all_vars_set,
                    "variables": required_vars,
                    "debug_mode": settings.debug,
                    "environment": getattr(settings, "environment", "unknown"),
                    "app_title": settings.app_title,
                },
            }

        except Exception as e:
            latency_ms = int((asyncio.get_event_loop().time() - start) * 1000)
            return {
                "status": "unhealthy",
                "latency_ms": latency_ms,
                "details": {"error": str(e), "error_type": type(e).__name__},
            }

    async def run_all_checks(self, db: AsyncSession) -> Dict[str, Any]:
        """Run all health checks in parallel and aggregate results"""
        try:
            checks = await asyncio.gather(
                self.check_database(db),
                self.check_ai_service(),
                self.check_token_service(),
                self.check_environment(),
                return_exceptions=True,
            )

            check_names = ["database", "ai_service", "token_service", "environment"]
            check_results = {}

            healthy_count = 0
            degraded_count = 0
            unhealthy_count = 0
            total_latency = 0

            for i, check_name in enumerate(check_names):
                if isinstance(checks[i], Exception):
                    check_results[check_name] = {
                        "status": "unhealthy",
                        "latency_ms": 0,
                        "details": {
                            "error": str(checks[i]),
                            "error_type": type(checks[i]).__name__,
                        },
                    }
                    unhealthy_count += 1
                else:
                    check_results[check_name] = checks[i]
                    if checks[i]["status"] == "healthy":
                        healthy_count += 1
                    elif checks[i]["status"] == "degraded":
                        degraded_count += 1
                    else:
                        unhealthy_count += 1

                    total_latency += checks[i].get("latency_ms", 0)

            if unhealthy_count > 0:
                overall_status = "unhealthy"
            elif degraded_count > 0:
                overall_status = "degraded"
            else:
                overall_status = "healthy"

            return {
                "status": overall_status,
                "timestamp": datetime.now(timezone.utc).isoformat() + "Z",
                "version": self.version,
                "checks": check_results,
                "summary": {
                    "total_checks": len(check_names),
                    "healthy": healthy_count,
                    "degraded": degraded_count,
                    "unhealthy": unhealthy_count,
                    "total_latency_ms": total_latency,
                },
            }

        except Exception as e:
            logger.error(f"Health check aggregation failed: {e}")
            return {
                "status": "unhealthy",
                "timestamp": datetime.now(timezone.utc).isoformat() + "Z",
                "version": self.version,
                "checks": {},
                "summary": {
                    "total_checks": 0,
                    "healthy": 0,
                    "degraded": 0,
                    "unhealthy": 1,
                    "total_latency_ms": 0,
                },
                "error": {"message": "Health check system failure", "details": str(e)},
            }
