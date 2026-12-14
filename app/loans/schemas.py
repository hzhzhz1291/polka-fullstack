from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field


class LoanRequest(BaseModel):
    book_id: Annotated[int, Field(gt=0)]


class LoanBook(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    author: str


class LoanView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    started_at: datetime
    due_at: datetime
    returned_at: datetime | None
    book: LoanBook


class NoticeView(BaseModel):
    id: int
    book_title: str
    due_at: datetime
    delivered_at: datetime | None
