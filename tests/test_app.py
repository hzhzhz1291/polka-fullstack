from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.engine import make_url

from app.auth.service import password_hasher
from app.catalog.schemas import BookCreate
from app.catalog.service import create_book
from app.config import database_url
from app.db import session_factory
from app.loans.router import deliver_notice
from app.main import create_app
from app.models import Book, Loan, Notice, User
from app.worker import deliver_pending

PASSWORD = "reading-season-2026"


@pytest.fixture
def client():
    assert make_url(database_url()).database.endswith("_test"), "Use a dedicated test database"
    with session_factory().begin() as db:
        for model in (Notice, Loan, Book, User):
            db.execute(delete(model))
    with TestClient(create_app()) as test_client:
        test_client.app.state.redis.delete("polka:login:testclient")
        yield test_client


@pytest.fixture
def book():
    with session_factory().begin() as db:
        return create_book(db, BookCreate(title="Солярис", author="Станислав Лем",
                                          genre="Фантастика", year=1961, cover="orbit"))


def register(client, email="reader@book-club.ru"):
    return client.post("/auth/register", json={"name": "Читатель", "email": email, "password": PASSWORD})


def login(client, email="reader@book-club.ru", password=PASSWORD):
    return client.post("/auth/login", data={"username": email, "password": password})


def auth(client, email="reader@book-club.ru"):
    assert register(client, email).status_code == 201
    result = login(client, email)
    assert result.status_code == 200, result.text
    return {"Authorization": "Bearer " + result.json()["access_token"]}


def test_health_and_swagger(client):
    assert client.get("/health").json() == {"status": "ok"}
    assert client.get("/").status_code == 200
    assert client.get("/docs").status_code == 200
    schema = client.get("/openapi.json").json()
    assert schema["components"]["securitySchemes"]["OAuth2PasswordBearer"]["flows"]["password"]["tokenUrl"] == "/auth/login"


def test_register_login_and_profile(client):
    result = register(client)
    assert result.status_code == 201
    assert result.json()["role"] == "reader"
    assert register(client, "Reader@book-club.ru").status_code == 409
    with session_factory()() as db:
        user = db.scalar(select(User))
        assert user.password_hash.startswith("$argon2")
        assert user.password_hash != PASSWORD
    token = login(client).json()["access_token"]
    assert client.get("/auth/me", headers={"Authorization": "Bearer " + token}).json()["email"] == "reader@book-club.ru"
    assert client.get("/auth/me", headers={"Authorization": "Bearer corrupted"}).status_code == 401


def test_login_rate_limit(client):
    for _ in range(5):
        assert login(client, password="wrong-password").status_code == 401
    result = login(client, password="wrong-password")
    assert result.status_code == 429
    assert int(result.headers["Retry-After"]) > 0


def test_rbac(client):
    entry = {"title": "Солярис", "author": "Станислав Лем", "genre": "Фантастика", "year": 1961}
    assert client.post("/api/books", json=entry).status_code == 401
    assert client.post("/api/books", json=entry, headers=auth(client)).status_code == 403
    with session_factory().begin() as db:
        db.add(User(name="Admin", email="owner@book-club.ru", role="admin",
                    password_hash=password_hasher.hash(PASSWORD)))
    token = login(client, "owner@book-club.ru").json()["access_token"]
    headers = {"Authorization": "Bearer " + token}
    assert client.post("/api/books", json=entry, headers=headers).status_code == 201
    assert client.post("/api/books", json=entry, headers=headers).status_code == 409


def test_explicit_cors(client):
    response = client.options("/auth/login", headers={
        "Origin": "http://localhost:8000", "Access-Control-Request-Method": "POST",
    })
    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:8000"
    response = client.options("/auth/login", headers={
        "Origin": "https://unrelated.example", "Access-Control-Request-Method": "POST",
    })
    assert response.status_code == 400
    assert "Access-Control-Allow-Origin" not in response.headers


def test_catalog_search_filters_and_404(client, book):
    result = client.get("/api/books", params={"q": "солярис", "genre": "Фантастика", "available": True})
    assert result.json()[0]["id"] == book.id
    assert client.get("/api/books", params={"genre": "Классика"}).json() == []
    assert client.get("/api/books", params={"q": "%"}).json() == []
    assert client.get("/api/books/2147483647").status_code == 404


def test_loan_return_and_notification(client, book, monkeypatch):
    queued = []
    monkeypatch.setattr(deliver_notice, "apply_async", lambda *, args, retry: queued.extend(args))
    reader = auth(client)
    outsider = auth(client, "second@book-club.ru")
    response = client.post("/api/loans", json={"book_id": book.id}, headers=reader)
    assert response.status_code == 201, response.text
    loan_id = response.json()["id"]
    assert client.get("/api/books", params={"available": True}).json() == []
    assert client.post("/api/loans", json={"book_id": book.id}, headers=outsider).status_code == 409
    assert client.post(f"/api/loans/{loan_id}/return", headers=outsider).status_code == 404
    assert client.get("/api/notices", headers=outsider).json() == []
    notices = client.get("/api/notices", headers=reader).json()
    assert len(queued) == 1 and notices[0]["delivered_at"] is None
    deliver_notice.run(queued[0])
    delivered = client.get("/api/notices", headers=reader).json()[0]["delivered_at"]
    assert delivered
    deliver_notice.run(queued[0])
    assert client.get("/api/notices", headers=reader).json()[0]["delivered_at"] == delivered
    assert client.post(f"/api/loans/{loan_id}/return", headers=reader).status_code == 200
    assert client.get("/api/books", params={"available": True}).json()[0]["id"] == book.id


def test_concurrent_checkout(client, book, monkeypatch):
    monkeypatch.setattr(deliver_notice, "apply_async", lambda **kwargs: None)
    readers = [auth(client, f"reader{index}@book-club.ru") for index in range(2)]
    def checkout(headers):
        return client.post("/api/loans", json={"book_id": book.id}, headers=headers).status_code
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(checkout, readers)) == [201, 409]


def test_retry_pending_notice(client, book, monkeypatch):
    monkeypatch.setattr(deliver_notice, "apply_async", lambda **kwargs: None)
    reader = auth(client)
    assert client.post("/api/loans", json={"book_id": book.id}, headers=reader).status_code == 201
    deliver_pending.run()
    assert client.get("/api/notices", headers=reader).json()[0]["delivered_at"]
