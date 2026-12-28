from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

Network = Literal["seven_eleven"]


class LoginRequest(BaseModel):
    email: str
    password: str


class UserOut(BaseModel):
    id: str
    email: str
    name: str
    title: str


class CaseCreate(BaseModel):
    network: Network = "seven_eleven"
    store_code: str = Field(min_length=1, max_length=16)
    for_date: date | None = None


class ApproveRequest(BaseModel):
    quantities: dict[str, int] = Field(default_factory=dict)
    note: str | None = Field(default=None, max_length=500)
