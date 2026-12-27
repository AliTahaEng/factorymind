"""FastAPI application factory with lifespan."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from api_service.config import Settings
from api_service.container import init_container
from api_service.api.middleware import RequestIDMiddleware
from api_service.middleware import AuditMiddleware, RateLimitMiddleware, SecurityHeadersMiddleware
from api_service.api.v1 import auth, inspections, analytics, models, websocket

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    logging.getLogger().setLevel(settings.log_level)
    container = init_container(settings)
    logger.info("FactoryMind API Service starting up")
    await container.startup()
    yield
    await container.shutdown()
    logger.info("FactoryMind API Service shut down")


def create_app() -> FastAPI:
    settings = Settings()
    app = FastAPI(
        title="FactoryMind API Service",
        version="0.1.0",
        lifespan=lifespan,
    )
    # The last one added runs first: CORS wraps everything, so a 429 keeps its headers too.
    app.add_middleware(AuditMiddleware)
    app.add_middleware(
        RateLimitMiddleware,
        redis_url=settings.redis_url,
        max_requests=settings.rate_limit_per_minute,
        counted_apart=frozenset({f"{settings.api_prefix}/auth/login"}),  # a busy dashboard must not lock its door
    )
    app.add_middleware(SecurityHeadersMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    prefix = settings.api_prefix
    app.include_router(auth.router, prefix=prefix)
    app.include_router(inspections.router, prefix=prefix)
    app.include_router(analytics.router, prefix=prefix)
    app.include_router(models.router, prefix=prefix)
    app.include_router(websocket.router)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get("/ready")
    async def ready():
        return {"status": "ready"}

    @app.get("/metrics")
    async def metrics():
        from prometheus_client import generate_latest, CONTENT_TYPE_LATEST
        from fastapi.responses import Response
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    return app


app = create_app()
