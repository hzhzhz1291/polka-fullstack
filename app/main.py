from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from redis import Redis
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from .auth.router import router as auth_router
from .catalog.router import router as catalog_router
from .config import settings
from .db import Db, session_factory
from .loans.router import router as loans_router

WEB = Path(__file__).parent / "web"


@asynccontextmanager
async def lifespan(app):
    app.state.config = settings()
    app.state.session_factory = session_factory()
    with Redis.from_url(app.state.config.redis_url, socket_timeout=2, socket_connect_timeout=2) as redis:
        app.state.redis = redis
        yield


def create_app():
    app = FastAPI(title="Полка", description="Каталог книг, выдача, возврат и уведомления.",
                  version="1.0.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings().cors_origins),
                       allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])
    app.include_router(auth_router)
    app.include_router(catalog_router)
    app.include_router(loans_router)
    app.mount("/static", StaticFiles(directory=WEB), name="static")

    @app.get("/", include_in_schema=False)
    def home():
        return FileResponse(WEB / "index.html", headers={
            "Content-Security-Policy": "default-src 'self'; base-uri 'none'; frame-ancestors 'none'",
            "X-Content-Type-Options": "nosniff",
        })

    @app.get("/health", tags=["Состояние"], summary="Проверить PostgreSQL и Redis")
    def health(request: Request, db: Db):
        try:
            db.execute(text("SELECT 1"))
            request.app.state.redis.ping()
        except (SQLAlchemyError, RedisError) as error:
            raise HTTPException(503, "PostgreSQL или Redis недоступны") from error
        return {"status": "ok"}

    return app
