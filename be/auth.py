"""
AmjChat - autentikasi.

bcrypt dipakai langsung, bukan lewat passlib: passlib 1.7.4 tidak kompatibel
dengan bcrypt 4.x ke atas dan melempar error soal atribut __about__.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from config import settings
from db import tx

ALGORITHM = "HS256"
bearer = HTTPBearer(auto_error=False)

# bcrypt menolak input lebih dari 72 byte. Password panjang dipotong di sini
# supaya tidak melempar error saat registrasi.
BCRYPT_MAX_BYTES = 72


def hash_password(plain: str) -> str:
    raw = plain.encode()[:BCRYPT_MAX_BYTES]
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode()


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode()[:BCRYPT_MAX_BYTES], hashed.encode())
    except ValueError:
        return False


def create_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(hours=settings.access_token_hours),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
) -> dict:
    """Dependency: mengembalikan baris user, atau 401."""
    deny = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Token tidak valid atau sudah kedaluwarsa.",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if creds is None:
        raise deny

    try:
        payload = jwt.decode(
            creds.credentials, settings.jwt_secret, algorithms=[ALGORITHM]
        )
        user_id = int(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        raise deny from None

    with tx() as cur:
        cur.execute(
            "SELECT id, email, full_name, created_at FROM users WHERE id = %s;",
            [user_id],
        )
        user = cur.fetchone()

    if user is None:          # user dihapus setelah token terbit
        raise deny
    return user
