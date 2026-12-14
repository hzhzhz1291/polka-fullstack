from datetime import datetime, timedelta, timezone
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash
from redis.exceptions import RedisError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import Db
from app.models import User

password_hasher = PasswordHash.recommended()
dummy_hash = password_hasher.hash("polka-login-placeholder")
oauth2 = OAuth2PasswordBearer(tokenUrl="/auth/login")
ISSUER = "polka"


def credentials_error():
    return HTTPException(401, "Неверные данные для входа или истёк срок сессии",
                         headers={"WWW-Authenticate": "Bearer"})


def register(db, data):
    user = User(name=data.name, email=data.email.casefold(),
                password_hash=password_hasher.hash(data.password), role="reader")
    db.add(user)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(getattr(error.orig, "diag", None), "constraint_name", None) == "users_email_key":
            raise HTTPException(409, "Этот email уже зарегистрирован") from error
        raise
    return user


def issue_token(db, username, password, secret):
    if len(username) > 254 or not 1 <= len(password) <= 128:
        raise credentials_error()
    user = db.scalar(select(User).where(User.email == username.strip().casefold()))
    if not password_hasher.verify(password, user.password_hash if user else dummy_hash) or not user:
        raise credentials_error()
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user.id), "iss": ISSUER, "iat": now,
                       "exp": now + timedelta(hours=1)}, secret, algorithm="HS256")


def limit_login(request):
    client = request.client.host if request.client else "unknown"
    key = f"polka:login:{client}"
    redis = request.app.state.redis
    try:
        count = redis.eval(
            "local n=redis.call('INCR', KEYS[1]); "
            "if n==1 then redis.call('EXPIRE', KEYS[1], 60) end; return n", 1, key
        )
        if count > 5:
            raise HTTPException(429, "Слишком много попыток. Попробуй чуть позже",
                                headers={"Retry-After": str(max(1, redis.ttl(key)))})
    except RedisError as error:
        raise HTTPException(503, "Вход временно недоступен") from error


def current_user(request: Request, db: Db, token: Annotated[str, Depends(oauth2)]):
    try:
        claims = jwt.decode(token, request.app.state.config.jwt_secret, algorithms=["HS256"],
                            issuer=ISSUER, options={"require": ["exp", "sub", "iss"]})
        user_id = int(claims["sub"])
        if not 1 <= user_id <= 2_147_483_647:
            raise ValueError("Invalid user ID")
    except (jwt.InvalidTokenError, ValueError) as error:
        raise credentials_error() from error
    user = db.get(User, user_id)
    if user is None:
        raise credentials_error()
    return user


Reader = Annotated[User, Depends(current_user)]


def admin_only(user: Reader):
    if user.role != "admin":
        raise HTTPException(403, "Требуется роль администратора")
    return user


Admin = Annotated[User, Depends(admin_only)]
