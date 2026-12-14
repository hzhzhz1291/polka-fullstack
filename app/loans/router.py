import logging

from fastapi import APIRouter, BackgroundTasks
from kombu.exceptions import OperationalError
from redis.exceptions import RedisError

from app.auth.service import Reader
from app.db import Db
from app.worker import deliver_notice
from .schemas import LoanRequest, LoanView, NoticeView
from .service import checkout, notices, return_loan, user_loans

router = APIRouter(prefix="/api", tags=["Выдача"])
logger = logging.getLogger(__name__)


def queue_notice(notice_id):
    try:
        deliver_notice.apply_async(args=(notice_id,), retry=False)
    except (OperationalError, RedisError):
        logger.warning("Уведомление %s осталось в очереди PostgreSQL", notice_id)


@router.post("/loans", response_model=LoanView, status_code=201, summary="Взять книгу на 14 дней")
def borrow(data: LoanRequest, user: Reader, db: Db, background: BackgroundTasks):
    loan, notice_id = checkout(db, user, data.book_id)
    background.add_task(queue_notice, notice_id)
    return loan


@router.get("/loans", response_model=list[LoanView], summary="История выдач")
def history(user: Reader, db: Db):
    return user_loans(db, user)


@router.post("/loans/{loan_id}/return", response_model=LoanView, summary="Вернуть свою книгу")
def give_back(loan_id: int, user: Reader, db: Db):
    return return_loan(db, user, loan_id)


@router.get("/notices", response_model=list[NoticeView], summary="Уведомления о выдаче")
def notification_history(user: Reader, db: Db):
    return notices(db, user)
