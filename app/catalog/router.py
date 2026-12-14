from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.auth.service import Admin
from app.db import Db
from .schemas import BookCreate, BookView, Genre
from .service import create_book, find_books

router = APIRouter(prefix="/api/books", tags=["Каталог"])


@router.get("", response_model=list[BookView], summary="Найти книги")
def search(db: Db, q: Annotated[str | None, Query(max_length=100)] = None,
           genre: Genre | None = None, available: bool = False):
    return find_books(db, query=q, genre=genre, available_only=available)


@router.get("/{book_id}", response_model=BookView, summary="Получить книгу")
def detail(book_id: int, db: Db):
    books = find_books(db, book_id=book_id)
    if not books:
        raise HTTPException(404, "Книга не найдена")
    return books[0]


@router.post("", response_model=BookView, status_code=201, summary="Добавить книгу (администратор)")
def add_book(data: BookCreate, db: Db, _admin: Admin):
    return create_book(db, data)
