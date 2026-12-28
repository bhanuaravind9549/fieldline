import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from fieldline import __version__
from fieldline.config import get_settings
from fieldline.db import SessionLocal, get_engine
from fieldline.routers import auth, cases, demo, health, ops, stores
from fieldline.seed import ensure_schema, seed_if_empty

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    ensure_schema(get_engine())
    db = SessionLocal()
    try:
        seed_if_empty(db)
    finally:
        db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Fieldline",
        version=__version__,
        summary="Fresh food ordering and waste copilot for 7-Eleven franchise stores.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(stores.router)
    app.include_router(cases.router)
    app.include_router(ops.router)
    app.include_router(demo.router)
    return app


app = create_app()
