import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    database_url: str
    redis_url: str
    jwt_secret: str
    cors_origins: tuple[str, ...]


def database_url():
    url = os.environ["DATABASE_URL"]
    if url.startswith(("postgres://", "postgresql://")):
        return "postgresql+psycopg://" + url.split("://", 1)[1]
    return url


@lru_cache
def settings():
    secret = os.environ["JWT_SECRET"]
    if len(secret) < 32:
        raise ValueError("JWT_SECRET должен содержать минимум 32 символа")
    origins = tuple(
        origin.strip().rstrip("/")
        for origin in os.environ.get(
            "CORS_ORIGINS", "http://localhost:8000,http://127.0.0.1:8000"
        ).split(",")
        if origin.strip()
    )
    if not origins or any("*" in origin or not origin.startswith(("http://", "https://")) for origin in origins):
        raise ValueError("Укажи разрешённые адреса в CORS_ORIGINS")
    return Settings(database_url(), os.environ["REDIS_URL"], secret, origins)
