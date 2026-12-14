from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError

from app.models import Book, Loan
from .schemas import BookView


def as_view(book, available):
    return BookView(id=book.id, title=book.title, author=book.author, genre=book.genre,
                    year=book.year, cover=book.cover, available=available)


def find_books(db, query=None, genre=None, available_only=False, book_id=None):
    taken = select(Loan.id).where(Loan.book_id == Book.id, Loan.returned_at.is_(None)).exists()
    statement = select(Book, (~taken).label("available"))
    if query and query.strip():
        search = query.strip()
        statement = statement.where(or_(Book.title.icontains(search, autoescape=True),
                                        Book.author.icontains(search, autoescape=True)))
    if genre:
        statement = statement.where(Book.genre == genre)
    if available_only:
        statement = statement.where(~taken)
    if book_id is not None:
        statement = statement.where(Book.id == book_id)
    return [as_view(book, available) for book, available in db.execute(statement.order_by(Book.id))]


def create_book(db, data):
    book = Book(**data.model_dump())
    db.add(book)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(getattr(error.orig, "diag", None), "constraint_name", None) == "uq_books_title_author":
            raise HTTPException(409, "Такая книга уже есть в каталоге") from error
        raise
    return as_view(book, True)
