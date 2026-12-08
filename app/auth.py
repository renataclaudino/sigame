"""Autenticação simples: senha com scrypt (biblioteca padrão) e token de sessão."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import Header, HTTPException, Query

from app.database import get_connection

SESSION_DAYS = 30
_SCRYPT_N = 2**14
_SCRYPT_R = 8
_SCRYPT_P = 1


def get_invite_code() -> str:
    """Código da turma exigido no cadastro (defina SIGAME_INVITE_CODE no servidor)."""
    return os.environ.get("SIGAME_INVITE_CODE", "ADS-FATEC-FRANCA")


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=_SCRYPT_N, r=_SCRYPT_R, p=_SCRYPT_P, dklen=32
    )
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        algo, salt_hex, hash_hex = stored.split("$")
    except ValueError:
        return False
    if algo != "scrypt":
        return False
    derived = hashlib.scrypt(
        password.encode("utf-8"),
        salt=bytes.fromhex(salt_hex),
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=32,
    )
    return hmac.compare_digest(derived.hex(), hash_hex)


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    conn.execute(
        "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (
            _hash_token(token),
            user_id,
            now.isoformat(),
            (now + timedelta(days=SESSION_DAYS)).isoformat(),
        ),
    )
    return token


def delete_session(conn: sqlite3.Connection, token: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token),))


def extract_token(authorization: str | None, token_query: str | None) -> str | None:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return token_query


def get_current_user(
    authorization: str | None = Header(default=None),
    token: str | None = Query(default=None, include_in_schema=False),
) -> dict[str, Any]:
    """Dependência FastAPI: devolve o usuário logado ou 401."""
    raw = extract_token(authorization, token)
    if not raw:
        raise HTTPException(status_code=401, detail="Faça login para continuar.")

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT u.*, s.expires_at
            FROM sessions s
            JOIN users u ON u.id = s.user_id
            WHERE s.token_hash = ?
            """,
            (_hash_token(raw),),
        ).fetchone()

        if row is None:
            raise HTTPException(status_code=401, detail="Sessão inválida. Faça login novamente.")

        if datetime.fromisoformat(row["expires_at"]) < datetime.now(timezone.utc):
            delete_session(conn, raw)
            raise HTTPException(status_code=401, detail="Sessão expirada. Faça login novamente.")

        user = dict(row)
        user.pop("expires_at", None)
        user["_token"] = raw
        return user
