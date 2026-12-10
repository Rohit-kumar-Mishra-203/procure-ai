import hashlib
import secrets
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, HTTPException, Request, Response, status
from fastapi.security import OAuth2PasswordRequestForm
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from procure_ai import rate_limit
from procure_ai.config import settings
from procure_ai.deps import CurrentUser, DbDep
from procure_ai.models.db_models import RefreshToken, User
from procure_ai.security import create_access_token, hash_password, verify_password

router = APIRouter(prefix="/auth", tags=["auth"])

WINDOW = 15 * 60  # 15 minutes
LOGIN_PER_IP = 30  # all attempts from one IP per window
LOGIN_FAILS_PER_EMAIL = 5  # failed attempts per email per window
SIGNUP_PER_IP = 10  # per hour
REFRESH_PER_IP = 120  # per window

REFRESH_COOKIE = "refresh_token"
# the browser sees the API under /api (Next.js proxy in dev, Caddy in production)
COOKIE_PATH = "/api/auth"


class SignupRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


def client_ip(request: Request) -> str:
    # behind Caddy, uvicorn --proxy-headers makes this the real visitor address
    return request.client.host if request.client else "unknown"


def _email_key(email: str) -> str:
    # hashed so no email addresses sit in Redis keys
    return "login:email:" + hashlib.sha256(email.encode()).hexdigest()[:32]


def _too_many(seconds: int) -> HTTPException:
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        "Too many attempts. Try again later.",
        headers={"Retry-After": str(seconds)},
    )


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _cookie_args() -> dict:
    return {
        "httponly": True,  # JavaScript cannot read it, so an XSS bug cannot steal it
        "secure": settings.is_production,  # HTTPS only in production
        "samesite": "lax",
        "path": COOKIE_PATH,
    }


def _start_session(db: Session, user_id: str, response: Response) -> None:
    raw = secrets.token_urlsafe(48)
    db.add(
        RefreshToken(
            user_id=user_id,
            token_hash=_hash_token(raw),
            expires_at=datetime.now(UTC) + timedelta(days=settings.refresh_token_days),
        )
    )
    # old sessions of this user that already expired are not needed any more
    db.execute(
        delete(RefreshToken).where(
            RefreshToken.user_id == user_id, RefreshToken.expires_at < datetime.now(UTC)
        )
    )
    db.commit()
    response.set_cookie(
        REFRESH_COOKIE, raw, max_age=settings.refresh_token_days * 86400, **_cookie_args()
    )


@router.post("/signup", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def signup(req: SignupRequest, request: Request, db: DbDep):
    if not rate_limit.allow(f"signup:ip:{client_ip(request)}", SIGNUP_PER_IP, 3600):
        raise _too_many(3600)
    email = req.email.strip().lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered")
    user = User(email=email, password_hash=hash_password(req.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:  # two signups racing for the same email
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Email already registered") from None
    return UserOut(id=user.id, email=user.email)


@router.post("/login", response_model=TokenOut)
def login(
    request: Request,
    response: Response,
    form: Annotated[OAuth2PasswordRequestForm, Depends()],
    db: DbDep,
):
    ip_key = f"login:ip:{client_ip(request)}"
    if not rate_limit.allow(ip_key, LOGIN_PER_IP, WINDOW):
        raise _too_many(rate_limit.seconds_left(ip_key))

    # the form field is called "username"; we use it for the email
    email = form.username.strip().lower()
    email_key = _email_key(email)
    if rate_limit.current(email_key) >= LOGIN_FAILS_PER_EMAIL:
        raise _too_many(rate_limit.seconds_left(email_key))

    user = db.scalar(select(User).where(User.email == email))
    ok = verify_password(form.password, user.password_hash if user else None)
    if not user or not ok or not user.is_active:
        rate_limit.hit(email_key, WINDOW)  # count failures only
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )

    rate_limit.clear(email_key)
    _start_session(db, user.id, response)
    return TokenOut(access_token=create_access_token(user.id))


@router.post("/refresh", response_model=TokenOut)
def refresh(
    request: Request,
    response: Response,
    db: DbDep,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
):
    """Trade the refresh cookie for a new short access token and extend the session."""
    ip_key = f"refresh:ip:{client_ip(request)}"
    if not rate_limit.allow(ip_key, REFRESH_PER_IP, WINDOW):
        raise _too_many(rate_limit.seconds_left(ip_key))

    invalid = HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired")
    if not refresh_token:
        raise invalid
    row = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == _hash_token(refresh_token))
    )
    if row is None or row.expires_at < datetime.now(UTC):
        raise invalid
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise invalid

    # sliding session: active users stay logged in
    row.expires_at = datetime.now(UTC) + timedelta(days=settings.refresh_token_days)
    db.commit()
    response.set_cookie(
        REFRESH_COOKIE,
        refresh_token,
        max_age=settings.refresh_token_days * 86400,
        **_cookie_args(),
    )
    return TokenOut(access_token=create_access_token(user.id))


@router.post("/logout")
def logout(
    response: Response,
    db: DbDep,
    refresh_token: Annotated[str | None, Cookie(alias=REFRESH_COOKIE)] = None,
):
    if refresh_token:
        db.execute(
            delete(RefreshToken).where(RefreshToken.token_hash == _hash_token(refresh_token))
        )
        db.commit()
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return UserOut(id=user.id, email=user.email)