#!/bin/sh
set -eu

if [ -z "${JWT_SECRET:-}" ] && [ "${LOCAL_DEMO:-0}" = "1" ]; then
    JWT_SECRET="$(python -c 'import secrets; print(secrets.token_urlsafe(48))')"
    export JWT_SECRET
fi

: "${JWT_SECRET:?Set JWT_SECRET before starting the application}"
alembic upgrade head
python -m app.seed
exec uvicorn app.main:create_app --factory --host 0.0.0.0 --port "${PORT:-8000}" --proxy-headers
