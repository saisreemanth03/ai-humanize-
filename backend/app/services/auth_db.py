import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

DEFAULT_DB_PATH = Path(__file__).resolve().parents[1] / "data" / "humanizeai.db"
TMP_DB_PATH = Path(tempfile.gettempdir()) / "humanizeai.db"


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


def _connect() -> sqlite3.Connection:
    db_path = get_db_path()
    try:
        db_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError:
        db_path = TMP_DB_PATH
        db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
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
        user_cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        if "has_password" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN has_password INTEGER NOT NULL DEFAULT 1")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sessions (
                token_hash TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                remember_me INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS user_activity (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                context TEXT NOT NULL,
                tone TEXT NOT NULL,
                minimal_rewrite INTEGER NOT NULL DEFAULT 0,
                input_word_count INTEGER NOT NULL DEFAULT 0,
                output_word_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS oauth_accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                provider TEXT NOT NULL,
                provider_user_id TEXT NOT NULL,
                email TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(provider, provider_user_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            )
            """
        )
        conn.execute(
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
        cols = {row["name"] for row in conn.execute("PRAGMA table_info(oauth_states)").fetchall()}
        if "frontend_origin" not in cols:
            conn.execute("ALTER TABLE oauth_states ADD COLUMN frontend_origin TEXT")
        conn.commit()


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


def _derive_unique_username(conn: sqlite3.Connection, email: str, requested_username: Optional[str]) -> str:
    if requested_username and requested_username.strip():
        candidate = re.sub(r"[^a-zA-Z0-9._-]", "", requested_username.strip().lower())
        if len(candidate) < 3:
            raise ValueError("Username must be at least 3 characters (letters, numbers, '.', '_', '-').")
        existing = conn.execute("SELECT id FROM users WHERE username = ?", (candidate,)).fetchone()
        if existing:
            raise ValueError("That username is already taken. Please choose another.")
        return candidate

    local_part = email.split("@", 1)[0].lower()
    base = re.sub(r"[^a-z0-9._-]", "", local_part) or "user"
    if len(base) < 3:
        base = f"{base}user"[:12]

    candidate = base
    suffix = 1
    while conn.execute("SELECT id FROM users WHERE username = ?", (candidate,)).fetchone():
        candidate = f"{base}{suffix}"
        suffix += 1
    return candidate


def _row_to_user_dict(conn: sqlite3.Connection, row: sqlite3.Row) -> dict:
    count_row = conn.execute(
        "SELECT COUNT(*) AS total FROM user_activity WHERE user_id = ?",
        (row["id"],),
    ).fetchone()
    oauth_rows = conn.execute(
        "SELECT provider FROM oauth_accounts WHERE user_id = ? ORDER BY id ASC",
        (row["id"],),
    ).fetchall()
    has_pw = bool(row["has_password"]) if "has_password" in row.keys() else True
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


def _create_session(conn: sqlite3.Connection, user_id: int, remember_me: bool) -> str:
    token = secrets.token_urlsafe(32)
    now = _utc_now()
    ttl_days = 30 if remember_me else 1
    expires = now + timedelta(days=ttl_days)
    conn.execute(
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
) -> dict:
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

    with _connect() as conn:
        existing_email = conn.execute("SELECT id FROM users WHERE email = ?", (clean_email,)).fetchone()
        if existing_email:
            raise ValueError("An account with this email already exists. Please sign in instead.")

        final_username = _derive_unique_username(conn, clean_email, username)

        cursor = conn.execute(
            """
            INSERT INTO users (full_name, email, username, password_hash, password_salt, has_password, avatar_letter, created_at, last_login_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (clean_name, clean_email, final_username, password_hash, password_salt, 1, avatar_letter, now_iso, now_iso),
        )
        user_id = cursor.lastrowid
        token = _create_session(conn, user_id, remember_me)
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        conn.commit()
        return {"token": token, "user": _row_to_user_dict(conn, user_row)}


def authenticate_user(identifier: str, password: str, remember_me: bool = False) -> Optional[dict]:
    init_db()
    clean_identifier = identifier.strip().lower()
    if not clean_identifier or not password:
        return None

    with _connect() as conn:
        user_row = conn.execute(
            "SELECT * FROM users WHERE email = ? OR username = ?",
            (clean_identifier, clean_identifier),
        ).fetchone()
        if not user_row:
            return None

        has_pw = bool(user_row["has_password"]) if "has_password" in user_row.keys() else True
        if not has_pw:
            oauth_row = conn.execute(
                "SELECT provider FROM oauth_accounts WHERE user_id = ? ORDER BY id ASC LIMIT 1",
                (user_row["id"],),
            ).fetchone()
            provider_label = oauth_row["provider"].title() if oauth_row else "Social"
            raise ValueError(
                f"This account uses {provider_label} sign-in and has no password yet. "
                f"Click 'Continue with {provider_label}' below, then set a password in Account Settings."
            )

        computed_hash, _ = _hash_password(password, user_row["password_salt"])
        if not hmac.compare_digest(computed_hash, user_row["password_hash"]):
            return None

        now_iso = _utc_now().isoformat()
        conn.execute("UPDATE users SET last_login_at = ? WHERE id = ?", (now_iso, user_row["id"]))
        token = _create_session(conn, user_row["id"], remember_me)
        updated_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_row["id"],)).fetchone()
        conn.commit()
        return {"token": token, "user": _row_to_user_dict(conn, updated_row)}


def get_user_by_token(token: Optional[str]) -> Optional[dict]:
    if not token:
        return None
    init_db()
    token_hash = _hash_token(token.strip())
    with _connect() as conn:
        session_row = conn.execute(
            "SELECT user_id, expires_at FROM sessions WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
        if not session_row:
            return None

        try:
            expires_at = datetime.fromisoformat(session_row["expires_at"])
        except ValueError:
            expires_at = _utc_now() - timedelta(seconds=1)

        if expires_at <= _utc_now():
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            conn.commit()
            return None

        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (session_row["user_id"],)).fetchone()
        if not user_row:
            return None
        return _row_to_user_dict(conn, user_row)


def revoke_token(token: Optional[str]) -> None:
    if not token:
        return
    init_db()
    with _connect() as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(token.strip()),))
        conn.commit()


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
    with _connect() as conn:
        conn.execute(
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
        conn.commit()


def create_oauth_state(
    provider: str,
    remember_me: bool = True,
    frontend_origin: Optional[str] = None,
) -> str:
    init_db()
    state = secrets.token_urlsafe(24)
    now = _utc_now()
    expires = now + timedelta(minutes=10)
    with _connect() as conn:
        conn.execute(
            "DELETE FROM oauth_states WHERE expires_at <= ?",
            (now.isoformat(),),
        )
        conn.execute(
            """
            INSERT INTO oauth_states (state, provider, remember_me, frontend_origin, created_at, expires_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (state, provider, 1 if remember_me else 0, frontend_origin, now.isoformat(), expires.isoformat()),
        )
        conn.commit()
    return state


def consume_oauth_state(state: str, provider: str) -> Optional[tuple[bool, Optional[str]]]:
    if not state:
        return None
    init_db()
    now = _utc_now()
    with _connect() as conn:
        row = conn.execute(
            "SELECT provider, remember_me, frontend_origin, expires_at FROM oauth_states WHERE state = ?",
            (state,),
        ).fetchone()
        if not row:
            return None
        conn.execute("DELETE FROM oauth_states WHERE state = ?", (state,))
        conn.commit()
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
) -> dict:
    init_db()
    clean_email = (email or "").strip().lower()
    if not clean_email or "@" not in clean_email:
        raise ValueError(f"Could not retrieve a verified email address from {provider.title()}.")

    clean_name = (full_name or "").strip() or clean_email.split("@", 1)[0]
    avatar_letter = _compute_avatar_letter(clean_email, clean_name)
    now_iso = _utc_now().isoformat()

    with _connect() as conn:
        linked = conn.execute(
            "SELECT user_id FROM oauth_accounts WHERE provider = ? AND provider_user_id = ?",
            (provider, str(provider_user_id)),
        ).fetchone()

        if linked:
            user_id = linked["user_id"]
            conn.execute(
                "UPDATE users SET last_login_at = ?, avatar_letter = ? WHERE id = ?",
                (now_iso, avatar_letter, user_id),
            )
        else:
            existing_user = conn.execute(
                "SELECT id FROM users WHERE email = ?",
                (clean_email,),
            ).fetchone()
            if existing_user:
                user_id = existing_user["id"]
                conn.execute(
                    "UPDATE users SET last_login_at = ? WHERE id = ?",
                    (now_iso, user_id),
                )
            else:
                random_pw = secrets.token_urlsafe(32)
                pw_hash, pw_salt = _hash_password(random_pw)
                username = _derive_unique_username(conn, clean_email, None)
                cursor = conn.execute(
                    """
                    INSERT INTO users (full_name, email, username, password_hash, password_salt, has_password, avatar_letter, created_at, last_login_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (clean_name, clean_email, username, pw_hash, pw_salt, 0, avatar_letter, now_iso, now_iso),
                )
                user_id = cursor.lastrowid

            conn.execute(
                """
                INSERT OR IGNORE INTO oauth_accounts (user_id, provider, provider_user_id, email, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (user_id, provider, str(provider_user_id), clean_email, now_iso),
            )

        token = _create_session(conn, user_id, remember_me)
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        conn.commit()
        return {"token": token, "user": _row_to_user_dict(conn, user_row)}


def set_user_password(user_id: int, new_password: str, current_password: Optional[str] = None) -> dict:
    init_db()
    if len(new_password) < 6:
        raise ValueError("New password must be at least 6 characters long.")

    with _connect() as conn:
        user_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        if not user_row:
            raise ValueError("User account not found.")

        has_pw = bool(user_row["has_password"]) if "has_password" in user_row.keys() else True
        if has_pw:
            if not current_password:
                raise ValueError("Please enter your current password.")
            computed_hash, _ = _hash_password(current_password, user_row["password_salt"])
            if not hmac.compare_digest(computed_hash, user_row["password_hash"]):
                raise ValueError("Current password is incorrect.")

        pw_hash, pw_salt = _hash_password(new_password)
        conn.execute(
            "UPDATE users SET password_hash = ?, password_salt = ?, has_password = 1 WHERE id = ?",
            (pw_hash, pw_salt, user_id),
        )
        updated_row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
        conn.commit()
        return _row_to_user_dict(conn, updated_row)


def delete_user_account(user_id: int) -> None:
    init_db()
    with _connect() as conn:
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        conn.commit()
