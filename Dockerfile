FROM python:3.12-slim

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
