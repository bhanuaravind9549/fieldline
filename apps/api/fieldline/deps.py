from fastapi import Cookie, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from fieldline.auth import COOKIE, read_session
from fieldline.db import get_db
from fieldline.models import User


def get_current_user(
    db: Session = Depends(get_db),
    fieldline_session: str | None = Cookie(default=None, alias=COOKIE),
) -> User:
    user_id = read_session(fieldline_session)
    if not user_id:
        raise HTTPException(status_code=401, detail="Sign in required")
    user = db.scalar(select(User).where(User.id == user_id))
    if not user:
        raise HTTPException(status_code=401, detail="Session is no longer valid")
    return user
