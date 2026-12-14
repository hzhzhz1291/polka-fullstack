FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && useradd --no-create-home --uid 10001 polka

COPY alembic.ini start-web.sh ./
COPY migrations ./migrations
COPY app ./app

USER polka
EXPOSE 8000
CMD ["sh", "./start-web.sh"]

FROM runtime AS railway

USER root
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends redis-server \
    && rm -rf /var/lib/apt/lists/*
USER polka

CMD ["python", "-m", "app.railway_runtime"]
