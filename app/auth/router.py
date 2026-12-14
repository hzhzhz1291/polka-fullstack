from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.security import OAuth2PasswordRequestForm

from app.db import Db
from .schemas import AccessToken, Registration, UserView
from .service import Reader, issue_token, limit_login, register

router = APIRouter(prefix="/auth", tags=["Аккаунт"])


@router.post("/register", response_model=UserView, status_code=201, summary="Зарегистрироваться")
def sign_up(data: Registration, db: Db):
    return register(db, data)


@router.post("/login", response_model=AccessToken, summary="Войти")
def sign_in(request: Request, form: Annotated[OAuth2PasswordRequestForm, Depends()], db: Db):
    limit_login(request)
    return AccessToken(access_token=issue_token(db, form.username, form.password,
                                                request.app.state.config.jwt_secret))


@router.get("/me", response_model=UserView, summary="Посмотреть свой профиль")
def profile(user: Reader):
    return user
