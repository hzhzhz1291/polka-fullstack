import os
from datetime import datetime, timezone

from celery import Celery
from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError

from .db import session_factory
from .models import Notice

celery = Celery("polka", broker=os.environ.get("REDIS_URL", "redis://127.0.0.1:6379/0"))
celery.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"socket_connect_timeout": 2, "socket_timeout": 2},
    timezone="UTC",
    beat_schedule={
        "retry-notices": {"task": "polka.deliver_pending", "schedule": 20.0},
    },
)


@celery.task(name="polka.deliver_notice", autoretry_for=(OperationalError,), retry_backoff=True)
def deliver_notice(notice_id):
    with session_factory().begin() as db:
        db.execute(update(Notice).where(Notice.id == notice_id, Notice.delivered_at.is_(None))
                   .values(delivered_at=datetime.now(timezone.utc)))


@celery.task(name="polka.deliver_pending", autoretry_for=(OperationalError,), retry_backoff=True)
def deliver_pending():
    with session_factory().begin() as db:
        pending = list(db.scalars(select(Notice.id).where(Notice.delivered_at.is_(None))
                                  .order_by(Notice.id).limit(100).with_for_update(skip_locked=True)))
        if pending:
            db.execute(update(Notice).where(Notice.id.in_(pending))
                       .values(delivered_at=datetime.now(timezone.utc)))
