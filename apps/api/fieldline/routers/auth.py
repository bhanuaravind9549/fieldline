from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from fieldline.auth import COOKIE, issue_session
from fieldline.config import get_settings
from fieldline.db import get_db
from fieldline.deps import get_current_user
from fieldline.models import User
from fieldline.schemas import LoginRequest, UserOut

router = APIRouter(prefix="/v1", tags=["auth"])


@router.post("/login", response_model=UserOut)
def login(payload: LoginRequest, response: Response, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if not user or user.password != payload.password:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    response.set_cookie(
        COOKIE,
        issue_session(user.id),
        httponly=True,
        samesite="lax",
        secure=get_settings().cookie_secure,
        max_age=60 * 60 * 12,
    )
    return UserOut(id=user.id, email=user.email, name=user.name, title=user.title)


@router.post("/logout")
def logout(response: Response):
    response.delete_cookie(COOKIE)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return UserOut(id=user.id, email=user.email, name=user.name, title=user.title)

