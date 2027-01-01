from contextlib import asynccontextmanager

from fastapi import APIRouter, FastAPI

from app.api import admin, auth, health, incidents, reports
from app.config import settings
from app.core.errors import install_error_handlers
from app.core.logs import RequestContextMiddleware, setup_logging
from app.core.realtime import hub

setup_logging(settings.log_level)


@asynccontextmanager
async def lifespan(_: FastAPI):
    await hub.start()
    yield
    await hub.stop()


app = FastAPI(
    title="CivicPulse",
    version="1.0.0",
    lifespan=lifespan,
    description="Turns photos of broken infrastructure into one prioritised work list.",
)
app.add_middleware(RequestContextMiddleware)
install_error_handlers(app)

v1 = APIRouter(prefix="/api/v1")
for module in (auth, reports, incidents, admin):
    v1.include_router(module.router)
app.include_router(v1)
app.include_router(health.router)
