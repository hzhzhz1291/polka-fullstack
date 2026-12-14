from functools import lru_cache
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from .config import database_url


@lru_cache
def session_factory():
    engine = create_engine(database_url(), pool_pre_ping=True)
    return sessionmaker(engine, expire_on_commit=False)


def get_db(request: Request):
    with request.app.state.session_factory() as session:
        yield session


Db = Annotated[Session, Depends(get_db)]
