import os

from pydantic import EmailStr, TypeAdapter
from sqlalchemy.dialects.postgresql import insert

from .auth.service import password_hasher
from .db import session_factory
from .models import Book, User

BOOKS = [
    dict(title="Солярис", author="Станислав Лем", genre="Фантастика", year=1961, cover="orbit"),
    dict(title="Пикник на обочине", author="Аркадий и Борис Стругацкие", genre="Фантастика", year=1972, cover="forest"),
    dict(title="Мастер и Маргарита", author="Михаил Булгаков", genre="Классика", year=1966, cover="signal"),
    dict(title="Краткая история времени", author="Стивен Хокинг", genre="Научпоп", year=1988, cover="grid"),
    dict(title="Цветы для Элджернона", author="Дэниел Киз", genre="Фантастика", year=1966, cover="wave"),
    dict(title="Дюна", author="Фрэнк Герберт", genre="Фантастика", year=1965, cover="dune"),
]


def seed():
    email, password = os.getenv("ADMIN_EMAIL"), os.getenv("ADMIN_PASSWORD")
    if bool(email) != bool(password):
        raise ValueError("Укажи ADMIN_EMAIL и ADMIN_PASSWORD вместе")
    if password and not 12 <= len(password) <= 128:
        raise ValueError("Пароль администратора должен содержать от 12 до 128 символов")
    with session_factory().begin() as db:
        if os.getenv("SEED_CATALOG", "1") == "1":
            db.execute(insert(Book).values(BOOKS).on_conflict_do_nothing(constraint="uq_books_title_author"))
        if email:
            address = TypeAdapter(EmailStr).validate_python(email).casefold()
            db.execute(insert(User).values(email=address, name="Администратор", role="admin",
                                           password_hash=password_hasher.hash(password))
                       .on_conflict_do_nothing(index_elements=["email"]))


if __name__ == "__main__":
    seed()
