"""Single-user login: one password, signed HttpOnly session cookie."""
import hashlib
import hmac
import time

from fastapi import HTTPException, Request

from . import config

COOKIE = "dashboard_session"
MAX_AGE = 60 * 60 * 24 * 30
_failures: list[float] = []  # in-memory brute-force brake


def _sign(expires: str) -> str:
    # The password is part of the key, so changing it logs out every device.
    key = f"{config.SECRET_KEY}:{config.APP_PASSWORD}".encode()
    return hmac.new(key, expires.encode(), hashlib.sha256).hexdigest()


def make_token() -> str:
    expires = str(int(time.time()) + MAX_AGE)
    return f"{expires}.{_sign(expires)}"


def valid_token(token: str) -> bool:
    expires, _, signature = token.partition(".")
    if not expires.isdigit() or not hmac.compare_digest(signature.encode(), _sign(expires).encode()):
        return False
    return int(expires) > time.time()


def check_password(password: str) -> None:
    now = time.time()
    _failures[:] = [t for t in _failures if now - t < 300]
    if len(_failures) >= 10:
        raise HTTPException(429, "Too many attempts. Try again in a few minutes.")
    if not hmac.compare_digest(password.encode(), config.APP_PASSWORD.encode()):
        _failures.append(now)
        raise HTTPException(401, "Wrong password")
    _failures.clear()


def require_user(request: Request) -> None:
    if not valid_token(request.cookies.get(COOKIE, "")):
        raise HTTPException(401, "Please log in")
