from typing import Annotated

from pydantic import BaseModel, ConfigDict, EmailStr, StringConstraints


class Registration(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=80)]
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=8, max_length=128)]


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    role: str


class AccessToken(BaseModel):
    access_token: str
    token_type: str = "bearer"
