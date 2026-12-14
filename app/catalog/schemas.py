from typing import Annotated, Literal

from pydantic import BaseModel, Field, StringConstraints

Genre = Literal["Классика", "Фантастика", "Научпоп"]
Cover = Literal["wave", "orbit", "forest", "grid", "signal", "dune"]


class BookCreate(BaseModel):
    title: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
    author: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    genre: Genre
    year: Annotated[int, Field(ge=1, le=2100)]
    cover: Cover = "wave"


class BookView(BookCreate):
    id: int
    available: bool
