# Полка

Библиотека с каталогом и выдачей книг на 14 дней. Читатель может найти книгу, взять её и вернуть через личный кабинет. Администратор может добавить книгу. После выдачи Celery готовит подтверждение в разделе «Уведомления».

## Локальный запуск

```bash
docker compose up --build
```

- Интерфейс — [localhost:8000](http://127.0.0.1:8000)
- Swagger — [localhost:8000/docs](http://127.0.0.1:8000/docs)
- PostgreSQL и Redis подключены по внутренней сети Compose. Их данные сохраняются в именованных томах.

Для роли администратора скопируй `.env.example` в `.env` и задай `ADMIN_EMAIL` и `ADMIN_PASSWORD` до запуска. Администратор создаётся при старте приложения. Для постоянных JWT между перезапусками укажи свой `JWT_SECRET` длиной от 32 символов.

## API

| Метод | Путь | Назначение |
| --- | --- | --- |
| POST | `/auth/register` | Регистрация читателя |
| POST | `/auth/login` | OAuth2 Password Flow с выдачей JWT |
| GET | `/auth/me` | Профиль |
| GET | `/api/books` | Каталог, поиск и фильтры |
| GET | `/api/books/{id}` | Карточка книги |
| POST | `/api/books` | Добавление книги администратором |
| POST | `/api/loans` | Выдача книги |
| GET | `/api/loans` | История своих выдач |
| POST | `/api/loans/{id}/return` | Возврат своей книги |
| GET | `/api/notices` | Уведомления о выдаче |
| GET | `/health` | Доступность PostgreSQL и Redis |

Выдача и запись уведомления создаются в одной транзакции. При недоступной очереди периодическая задача Celery подбирает ожидающие уведомления из PostgreSQL. Частичный уникальный индекс запрещает две активные выдачи одного экземпляра.

## CI и Railway

GitHub Actions запускает Alembic и pytest на PostgreSQL и Redis при push и pull request.

Для Railway нужны PostgreSQL, Redis и два сервиса из одного репозитория. Сервис приложения использует команду Dockerfile, получает `DATABASE_URL`, `REDIS_URL`, `JWT_SECRET` и `CORS_ORIGINS`. В `CORS_ORIGINS` укажи публичный адрес приложения. Для сгенерированного домена проверяй `/health` и `/docs`.

Для сервиса воркера задай те же `DATABASE_URL` и `REDIS_URL` и команду запуска

```bash
celery -A app.worker:celery worker --beat --schedule=/tmp/polka-celerybeat --concurrency=2 --loglevel=INFO
```

Для воркера достаточно одной реплики, так как он запускает планировщик задач. Для веб-сервиса выбери `/health` в качестве пути проверки. [Документация Railway для FastAPI](https://railway.com/guides/fastapi)
