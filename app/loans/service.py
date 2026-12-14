from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload

from app.models import Book, Loan, Notice
from .schemas import NoticeView


def checkout(db, user, book_id):
    book = db.scalar(select(Book).where(Book.id == book_id).with_for_update())
    if not book:
        raise HTTPException(404, "Книга не найдена")
    if db.scalar(select(Loan.id).where(Loan.book_id == book.id, Loan.returned_at.is_(None))):
        raise HTTPException(409, "Эту книгу уже выдали")

    loan = Loan(book=book, user_id=user.id, due_at=datetime.now(timezone.utc) + timedelta(days=14))
    try:
        db.add(loan)
        db.flush()
        notice = Notice(loan_id=loan.id)
        db.add(notice)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if getattr(getattr(error.orig, "diag", None), "constraint_name", None) == "uq_loans_book_active":
            raise HTTPException(409, "Эту книгу уже выдали") from error
        raise
    return loan, notice.id


def user_loans(db, user):
    statement = select(Loan).options(joinedload(Loan.book)).where(Loan.user_id == user.id)
    return db.scalars(statement.order_by(Loan.id.desc())).all()


def return_loan(db, user, loan_id):
    loan = db.scalar(select(Loan).where(Loan.id == loan_id, Loan.user_id == user.id).with_for_update())
    if not loan:
        raise HTTPException(404, "Выдача не найдена")
    if loan.returned_at is None:
        loan.returned_at = datetime.now(timezone.utc)
        db.commit()
    return loan


def notices(db, user):
    statement = (
        select(Notice.id, Book.title, Loan.due_at, Notice.delivered_at)
        .join(Loan, Loan.id == Notice.loan_id)
        .join(Book, Book.id == Loan.book_id)
        .where(Loan.user_id == user.id)
        .order_by(Notice.id.desc())
    )
    return [NoticeView(id=key, book_title=title, due_at=due, delivered_at=delivered)
            for key, title, due, delivered in db.execute(statement)]
