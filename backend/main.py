"""
FastAPI application factory with lifespan management.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import settings
from backend.database import close_database, ping_database
from backend.routers import auth


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: ping DB, start scheduler. Shutdown: stop scheduler, close DB."""
    # DB health-check
    await ping_database()

    # Scheduler is wired in Task 10; import guard prevents circular issues now
    try:
        from backend.utils.scheduler import ReportScheduler
        app.state.scheduler = ReportScheduler()
        app.state.scheduler.start()
    except Exception:
        pass  # scheduler not yet implemented — safe to ignore in Tasks 2-9

    yield

    # Shutdown
    try:
        if hasattr(app.state, "scheduler"):
            app.state.scheduler.stop()
    except Exception:
        pass

    await close_database()


def create_app() -> FastAPI:
    app = FastAPI(
        title="Zycus Project Health Reporting Agent",
        version="1.0.0",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Routers
    app.include_router(auth.router)

    # Additional routers added in later tasks
    try:
        from backend.routers.report import router as report_router
        app.include_router(report_router)
    except Exception:
        pass

    try:
        from backend.routers.scheduler import router as scheduler_router
        app.include_router(scheduler_router)
    except Exception:
        pass

    try:
        from backend.routers.projects import router as projects_router
        app.include_router(projects_router)
    except Exception:
        pass

    @app.get("/health", tags=["health"])
    async def health():
        db_ok = await ping_database()
        return {"status": "ok" if db_ok else "degraded", "db": db_ok}

    return app


app = create_app()
