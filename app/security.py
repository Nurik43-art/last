import os
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, Optional, Tuple

import bcrypt
import jwt
from dotenv import load_dotenv

load_dotenv()

DEFAULT_JWT_SECRET_KEY = "campus-share-dev-secret-key-change-in-production-min-32-bytes"
DEFAULT_JWT_ALGORITHM = "HS256"
DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES = 60


def is_production() -> bool:
    return (os.environ.get("APP_ENV") or "").strip().lower() in ("prod", "production")


def get_jwt_secret_key() -> str:
    secret = os.environ.get("JWT_SECRET_KEY") or DEFAULT_JWT_SECRET_KEY
    if is_production() and (secret == DEFAULT_JWT_SECRET_KEY or len(secret.encode("utf-8")) < 32):
        # Never sign production tokens with the public development key:
        # anyone who read the repository could forge an admin token.
        raise RuntimeError("Set a random JWT_SECRET_KEY (>= 32 bytes) when APP_ENV=production")
    return secret


def get_jwt_algorithm() -> str:
    return os.environ.get("JWT_ALGORITHM") or DEFAULT_JWT_ALGORITHM


def get_access_token_expire_minutes() -> int:
    raw = os.environ.get("ACCESS_TOKEN_EXPIRE_MINUTES")
    if not raw:
        return DEFAULT_ACCESS_TOKEN_EXPIRE_MINUTES
    return int(raw)


def hash_password(password: str) -> str:
    password_bytes = password.encode("utf-8")
    if len(password_bytes) > 72:
        raise ValueError("Password cannot exceed 72 UTF-8 bytes")
    return bcrypt.hashpw(password_bytes, bcrypt.gensalt()).decode("utf-8")


def verify_password(plain_password: str, password_hash: str) -> bool:
    if not plain_password or not password_hash:
        return False
    password_bytes = plain_password.encode("utf-8")
    if len(password_bytes) > 72:
        return False
    try:
        return bcrypt.checkpw(password_bytes, password_hash.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(
    subject: str,
    role: str,
    email: str,
    expires_delta: Optional[timedelta] = None,
) -> Tuple[str, int]:
    now = datetime.now(timezone.utc)
    delta = (
        expires_delta
        if expires_delta is not None
        else timedelta(minutes=get_access_token_expire_minutes())
    )
    expire = now + delta
    payload: Dict[str, Any] = {
        "sub": str(subject),
        "email": email,
        "role": role,
        "iat": now,
        "exp": expire,
    }
    token = jwt.encode(payload, get_jwt_secret_key(), algorithm=get_jwt_algorithm())
    return token, max(int(delta.total_seconds()), 0)


def decode_access_token(token: str) -> Dict[str, Any]:
    return jwt.decode(
        token,
        get_jwt_secret_key(),
        algorithms=[get_jwt_algorithm()],
        options={"require": ["sub", "exp"]},
    )
