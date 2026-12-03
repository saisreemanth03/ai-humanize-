import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "humanizeai.db"
TMP_DB_PATH = Path(tempfile.gettempdir()) / "humanizeai.db"

_INITIALIZED_TARGET: Optional[str] = None


def _get_postgres_url() -> Optional[str]:
    if os.getenv("AUTH_DB_PATH"):
        return None
    raw = (os.getenv("DATABASE_URL") or "").strip()
    if not raw:
        return None
    if raw.startswith("postgres://"):
        raw = "postgresql://" + raw[len("postgres://") :]
    if raw.startswith("postgresql://"):
        return raw
    return None


def is_postgres_enabled() -> bool:
    return bool(_get_postgres_url())


def get_db_path() -> Path:
    custom = os.getenv("AUTH_DB_PATH")
    if custom:
        return Path(custom)
    if os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        return TMP_DB_PATH
    try:
        DEFAULT_DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        return DEFAULT_DB_PATH
    except OSError:
        return TMP_DB_PATH


def _active_target_key() -> str:
    pg_url = _get_postgres_url()
    if pg_url:
        return f"pg:{pg_url}"
    return f"sqlite:{get_db_path()}"


class _DBSession:
    """Thin database wrapper providing uniform SQL execution across PostgreSQL and SQLite."""

    def __init__(self) -> None:
        pg_url = _get_postgres_url()
        if pg_url:
            try:
                import psycopg
                from psycopg.rows import dict_row
            except ImportError as exc:
                raise RuntimeError(
                    "DATABASE_URL is configured for PostgreSQL, but 'psycopg[binary]' is not installed."
                ) from exc
            self.backend = "postgres"
            self.conn = psycopg.connect(pg_url, row_factory=dict_row, connect_timeout=10)
        else:
            self.backend = "sqlite"
            db_path = get_db_path()
            try:
                db_path.parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                db_path = TMP_DB_PATH
                db_path.parent.mkdir(parents=True, exist_ok=True)
            conn = sqlite3.connect(str(db_path), timeout=10.0, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            self.conn = conn

    def __enter__(self) -> "_DBSession":
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        try:
            if exc_type is not None:
                self.conn.rollback()
        finally:
            self.conn.close()

    def _adapt_sql(self, sql: str) -> str:
        if self.backend == "postgres":
            return sql.replace("?", "%s")
        return sql

    def execute(self, sql: str, params: tuple[Any, ...] = ()):
        return self.conn.execute(self._adapt_sql(sql), params)

    def fetchone(self, sql: str, params: tuple[Any, ...] = ()) -> Optional[dict[str, Any]]:
        row = self.execute(sql, params).fetchone()
        if row is None:
            return None
        return dict(row)

    def fetchall(self, sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        rows = self.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def insert_returning_id(self, sql: str, params: tuple[Any, ...] = ()) -> int:
        if self.backend == "postgres":
            row = self.execute(f"{sql} RETURNING id", params).fetchone()
            return int(row["id"])
        cursor = self.execute(sql, params)
        return int(cursor.lastrowid)

    def commit(self) -> None:
        self.conn.commit()


def _connect() -> _DBSession:
    return _DBSession()


def init_db(force: bool = False) -> None:
    global _INITIALIZED_TARGET
    target_key = _active_target_key()
    if not force and _INITIALIZED_TARGET == target_key:
        return

    with _connect() as db:
        id_col = "SERIAL PRIMARY KEY" if db.backend == "postgres" else "INTEGER PRIMARY KEY AUTOINCREMENT"
        db.execute(
            f"""
            CREATE TABLE IF NOT EXISTS users (
                id {id_col},
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                password_salt TEXT NOT NULL,
                has_password INTEGER NOT NULL DEFAULT 1,
                avatar_letter TEXT NOT NULL,
                created_at TEXT NOT NULL,
                last_login_at TEXT
            )
            """
        )
        if db.backend == "postgres":
            user_cols = {
                row["column_name"]
                for row in db.fetchall(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = ?",
                    ("users",),
                )
            }
        else:
            user_cols = {row["name"] for row in db.fetchall("PRAGMA table_info(users)")}
        if "has_password" not in user_cols:
            db.execute("ALTER TABLE users ADD COLUMN has_password INTEGER NOT NULL DEFAULT 1")

        db.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                remember_me INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
            """
        )
        db.execute(
            f"""
            CREATE TABLE IF NOT EXISTS user_activity (
                id {id_col},
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                context TEXT NOT NULL,
                tone TEXT NOT NULL,
                minimal_rewrite INTEGER NOT NULL DEFAULT 0,
                input_word_count INTEGER NOT NULL DEFAULT 0,
                output_word_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            )
            """
        )
        db.execute(
            f"""
            CREATE TABLE IF NOT EXISTS oauth_accounts (
                id {id_col},
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                provider TEXT NOT NULL,
                provider_user_id TEXT NOT NULL,
                email TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(provider, provider_user_id)
            )
            """
        )
        db.execute(
            """
            CREATE TABLE IF NOT EXISTS oauth_states (
                state TEXT PRIMARY KEY,
                provider TEXT NOT NULL,
                remember_me INTEGER NOT NULL DEFAULT 1,
                frontend_origin TEXT,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
            """
        )
        if db.backend == "postgres":
            state_cols = {
                row["column_name"]
                for row in db.fetchall(
                    "SELECT column_name FROM information_schema.columns WHERE table_name = ?",
                    ("oauth_states",),
                )
            }
        else:
            state_cols = {row["name"] for row in db.fetchall("PRAGMA table_info(oauth_states)")}
        if "frontend_origin" not in state_cols:
            db.execute("ALTER TABLE oauth_states ADD COLUMN frontend_origin TEXT")

        db.commit()
    _INITIALIZED_TARGET = target_key


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _hash_password(password: str, salt_hex: Optional[str] = None) -> tuple[str, str]:
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 120_000)
    return digest.hex(), salt.hex()


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _compute_avatar_letter(email: str, full_name: str = "") -> str:
    for ch in (email or "").strip():
        if ch.isalnum():
            return ch.upper()
    for ch in (full_name or "").strip():
        if ch.isalnum():
            return ch.upper()
    return "U"


def _derive_unique_username(db: _DBSession, email: str, requested_username: Optional[str]) -> str:
    if requested_username and requested_username.strip():
        candidate = re.sub(r"[^a-zA-Z0-9._-]", "", requested_username.strip().lower())
        if len(candidate) < 3:
            raise ValueError("Username must be at least 3 characters (letters, numbers, '.', '_', '-').")
        existing = db.fetchone("SELECT id FROM users WHERE username = ?", (candidate,))
        if existing:
            raise ValueError("That username is already taken. Please choose another.")
        return candidate

    local_part = email.split("@", 1)[0].lower()
    base = re.sub(r"[^a-z0-9._-]", "", local_part) or "user"
    if len(base) < 3:
        base = f"{base}user"[:12]

    candidate = base
    suffix = 1
    while db.fetchone("SELECT id FROM users WHERE username = ?", (candidate,)):
        candidate = f"{base}{suffix}"
        suffix += 1
    return candidate


def _row_to_user_dict(db: _DBSession, row: dict[str, Any]) -> dict[str, Any]:
    count_row = db.fetchone(
        "SELECT COUNT(*) AS total FROM user_activity WHERE user_id = ?",
        (row["id"],),
    )
    oauth_rows = db.fetchall(
        "SELECT provider FROM oauth_accounts WHERE user_id = ? ORDER BY id ASC",
        (row["id"],),
    )
    has_pw = bool(row.get("has_password", 1))
    return {
        "id": row["id"],
        "full_name": row["full_name"],
        "email": row["email"],
        "username": row["username"],
        "avatar_letter": row["avatar_letter"] or _compute_avatar_letter(row["email"], row["full_name"]),
        "has_password": has_pw,
        "linked_providers": [r["provider"] for r in oauth_rows],
        "created_at": row["created_at"],
        "last_login_at": row["last_login_at"],
        "humanize_count": int(count_row["total"]) if count_row else 0,
    }


def _create_session(db: _DBSession, user_id: int, remember_me: bool) -> str:
    token = secrets.token_urlsafe(32)
    now = _utc_now()
    ttl_days = 30 if remember_me else 1
    expires = now + timedelta(days=ttl_days)
    db.execute(
        """
        INSERT INTO sessions (token_hash, user_id, remember_me, created_at, expires_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (_hash_token(token), user_id, 1 if remember_me else 0, now.isoformat(), expires.isoformat()),
    )
    return token


def register_user(
    full_name: str,
    email: str,
    password: str,
    username: Optional[str] = None,
    remember_me: bool = True,
) -> dict[str, Any]:
    init_db()
    clean_name = full_name.strip()
    clean_email = email.strip().lower()

    if not clean_name:
        raise ValueError("Please enter your full name.")
    if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", clean_email):
        raise ValueError("Please enter a valid email address.")
    if len(password) < 6:
        raise ValueError("Password must be at least 6 characters long.")

    password_hash, password_salt = _hash_password(password)
    avatar_letter = _compute_avatar_letter(clean_email, clean_name)
    now_iso = _utc_now().isoformat()

    with _connect() as db:
        existing_email = db.fetchone("SELECT id FROM users WHERE email = ?", (clean_email,))
        if existing_email:
            raise ValueError("An account with this email already exists. Please sign in instead.")

        final_username = _derive_unique_username(db, clean_email, username)

        user_id = db.insert_returning_id(
            """
            INSERT INTO users (full_name, email, username, password_hash, password_salt, has_password, avatar_letter, created_at, last_login_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (clean_name, clean_email, final_username, password_hash, password_salt, 1, avatar_letter, now_iso, now_iso),
        )
        token = _create_session(db, user_id, remember_me)
        user_row = db.fetchone("SELECT * FROM users WHERE id = ?", (user_id,))
        db.commit()
        return {"token": token, "user": _row_to_user_dict(db, user_row)}


def authenticate_user(identifier: str, password: str, remember_me: bool = False) -> Optional[dict[str, Any]]:
    init_db()
    clean_identifier = identifier.strip().lower()
    if not clean_identifier or not password:
        return None

    with _connect() as db:
        user_row = db.fetchone(
            "SELECT * FROM users WHERE email = ? OR username = ?",
            (clean_identifier, clean_identifier),
        )
        if not user_row:
            return None

        has_pw = bool(user_row.get("has_password", 1))
        if not has_pw:
            oauth_row = db.fetchone(
                "SELECT provider FROM oauth_accounts WHERE user_id = ? ORDER BY id ASC LIMIT 1",
                (user_row["id"],),
            )
            provider_label = oauth_row["provider"].title() if oauth_row else "Social"
            raise ValueError(
                f"This account uses {provider_label} sign-in and has no password yet. "
                f"Click 'Continue with {provider_label}' below, then set a password in Account Settings."
            )

        computed_hash, _ = _hash_password(password, user_row["password_salt"])
        if not hmac.compare_digest(computed_hash, user_row["password_hash"]):
            return None

        now_iso = _utc_now().isoformat()
        db.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso, user_row["id"]))
        token = _create_session(db, user_row["id"], remember_me)
        updated_row = db.fetchone("SELECT * FROM users WHERE id = ?", (user_row["id"],))
        db.commit()
        return {"token": token, "user": _row_to_user_dict(db, updated_row)}


def get_user_by_token(token: Optional[str]) -> Optional[dict[str, Any]]:
    if not token:
        return None
    init_db()
    token_hash = _hash_token(token.strip())
    with _connect() as db:
        session_row = db.fetchone(
            "SELECT user_id, expires_at FROM sessions WHERE token_hash = ?",
            (token_hash,),
        )
        if not session_row:
            return None

        try:
            expires_at = datetime.fromisoformat(session_row["expires_at"])
        except ValueError:
            expires_at = _utc_now() - timedelta(seconds=1)

        if expires_at <= _utc_now():
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            db.commit()
            return None

        user_row = db.fetchone("SELECT * FROM users WHERE id = ?", (session_row["user_id"],))
        if not user_row:
            return None
        return _row_to_user_dict(db, user_row)


def revoke_token(token: Optional[str]) -> None:
    if not token:
        return
    init_db()
    with _connect() as db:
        db.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token.strip()),))
        db.commit()


def record_user_activity(
    user_id: int,
    context: str,
    tone: str,
    minimal_rewrite: bool,
    input_text: str,
    output_text: str,
) -> None:
    init_db()
    in_words = len(input_text.split()) if input_text else 0
    out_words = len(output_text.split()) if output_text else 0
    with _connect() as db:
        db.execute(
            """
            INSERT INTO user_activity (user_id, context, tone, minimal_rewrite, input_word_count, output_word_count, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                user_id,
                context,
                tone,
                1 if minimal_rewrite else 0,
                in_words,
                out_words,
                _utc_now().isoformat(),
            ),
        )
        db.commit()


def create_oauth_state(
    provider: str,
    remember_me: bool = True,
    frontend_origin: Optional[str] = None,
) -> str:
    init_db()
    state = secrets.token_urlsafe(24)
    now = _utc_now()
    expires = now + timedelta(minutes=10)
    with _connect() as db:
        db.execute(
            "DELETE FROM oauth_states WHERE expires_at <= ?",
            (now.isoformat(),),
        )
        db.execute(
            """
            INSERT INTO oauth_states (state, provider, remember_me, frontend_origin, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (state, provider, 1 if remember_me else 0, frontend_origin, now.isoformat(), expires.isoformat()),
        )
        db.commit()
    return state


def consume_oauth_state(state: str, provider: str) -> Optional[tuple[bool, Optional[str]]]:
    if not state:
        return None
    init_db()
    now = _utc_now()
    with _connect() as db:
        row = db.fetchone(
            "SELECT provider, remember_me, frontend_origin, expires_at FROM oauth_states WHERE state = ?",
            (state,),
        )
        if not row:
            return None
        db.execute("DELETE FROM oauth_states WHERE state = ?", (state,))
        db.commit()
        if row["provider"] != provider:
            return None
        try:
            if datetime.fromisoformat(row["expires_at"]) <= now:
                return None
        except ValueError:
            return None
        return bool(row["remember_me"]), row["frontend_origin"]


def upsert_oauth_user(
    provider: str,
    provider_user_id: str,
    email: str,
    full_name: str,
    remember_me: bool = True,
) -> dict[str, Any]:
    init_db()
    clean_email = (email or "").strip().lower()
    if not clean_email or "@" not in clean_email:
        raise ValueError(f"Could not retrieve a verified email address from {provider.title()}.")

    clean_name = (full_name or "").strip() or clean_email.split("@", 1)[0]
    avatar_letter = _compute_avatar_letter(clean_email, clean_name)
    now_iso = _utc_now().isoformat()

    with _connect() as db:
        linked = db.fetchone(
            "SELECT user_id FROM oauth_accounts WHERE provider = ? AND provider_user_id = ?",
            (provider, str(provider_user_id)),
        )

        if linked:
            user_id = linked["user_id"]
            db.execute(
                "UPDATE users SET last_login_at = ?, avatar_letter = ? WHERE id = ?",
                (now_iso, avatar_letter, user_id),
            )
        else:
            existing_user = db.fetchone(
                "SELECT id FROM users WHERE email = ?",
                (clean_email,),
            )
            if existing_user:
                user_id = existing_user["id"]
                db.execute(
                    "UPDATE users SET last_login_at = ? WHERE id = ?",
                    (now_iso, user_id),
                )
            else:
                random_pw = secrets.token_urlsafe(32)
                pw_hash, pw_salt = _hash_password(random_pw)
                username = _derive_unique_username(db, clean_email, None)
                user_id = db.insert_returning_id(
                    """
                    INSERT INTO users (full_name, email, username, password_hash, password_salt, has_password, avatar_letter, created_at, last_login_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (clean_name, clean_email, username, pw_hash, pw_salt, 0, avatar_letter, now_iso, now_iso),
                )

            db.execute(
                """
                INSERT INTO oauth_accounts (user_id, provider, provider_user_id, email, created_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT (provider, provider_user_id) DO NOTHING
                """,
                (user_id, provider, str(provider_user_id), clean_email, now_iso),
            )

        token = _create_session(db, user_id, remember_me)
        user_row = db.fetchone("SELECT * FROM users WHERE id = ?", (user_id,))
        db.commit()
        return {"token": token, "user": _row_to_user_dict(db, user_row)}


def set_user_password(user_id: int, new_password: str, current_password: Optional[str] = None) -> dict[str, Any]:
    init_db()
    if len(new_password) < 6:
        raise ValueError("New password must be at least 6 characters long.")

    with _connect() as db:
        user_row = db.fetchone("SELECT * FROM users WHERE id = ?", (user_id,))
        if not user_row:
            raise ValueError("User account not found.")

        has_pw = bool(user_row.get("has_password", 1))
        if has_pw:
            if not current_password:
                raise ValueError("Please enter your current password.")
            computed_hash, _ = _hash_password(current_password, user_row["password_salt"])
            if not hmac.compare_digest(computed_hash, user_row["password_hash"]):
                raise ValueError("Current password is incorrect.")

        pw_hash, pw_salt = _hash_password(new_password)
        db.execute(
            "UPDATE users SET password_hash = ?, password_salt = ?, has_password = 1 WHERE id = ?",
            (pw_hash, pw_salt, user_id),
        )
        updated_row = db.fetchone("SELECT * FROM users WHERE id = ?", (user_id,))
        db.commit()
        return _row_to_user_dict(db, updated_row)


def delete_user_account(user_id: int) -> None:
    init_db()
    with _connect() as db:
        db.execute("DELETE FROM users WHERE id = ?", (user_id,))
        db.commit()
