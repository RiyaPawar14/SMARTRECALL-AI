"""
SQLite database connection, schema migrations, password hashing, session tokens,
and CRUD operations for the student-only SmartRecall AI platform.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config

logger = config.get_logger(__name__)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")


def hash_password(password: str, salt: Optional[str] = None) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 and a cryptographic salt."""
    if salt is None:
        salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time password verification against stored salt$hash."""
    try:
        salt, _ = stored_hash.split("$", 1)
    except ValueError:
        return False
    computed = hash_password(password, salt)
    return hmac.compare_digest(computed, stored_hash)


def _hash_session_token(raw_token: str) -> str:
    secret = config.get_secret_key().encode("utf-8")
    return hmac.new(secret, raw_token.encode("utf-8"), hashlib.sha256).hexdigest()


@contextmanager
def get_connection(db_path: Optional[Path] = None) -> Generator[sqlite3.Connection, None, None]:
    target = db_path or config.DB_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception as exc:
        conn.rollback()
        logger.debug("Database transaction rolled back: %s", exc)
        raise
    finally:
        conn.close()


def _table_columns(conn: sqlite3.Connection, table_name: str) -> set[str]:
    rows = conn.execute(f"PRAGMA table_info({table_name})").fetchall()
    return {r["name"] for r in rows}


def _migrate_schema(conn: sqlite3.Connection) -> None:
    """Idempotent schema migrations for existing SQLite databases."""
    # 1. Remove obsolete teacher-only tables & enforce student-only role constraint (preserving ALL student data)
    conn.execute("PRAGMA foreign_keys = OFF;")
    conn.execute("DROP TABLE IF EXISTS class_enrollments")
    conn.execute("DROP TABLE IF EXISTS classes")
    conn.execute("DROP INDEX IF EXISTS idx_class_enrollments_student")

    student_cols = _table_columns(conn, "students")
    if "is_active" not in student_cols:
        conn.execute("ALTER TABLE students ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
    if "last_login_at" not in student_cols:
        conn.execute("ALTER TABLE students ADD COLUMN last_login_at TEXT")
    if "updated_at" not in student_cols:
        conn.execute("ALTER TABLE students ADD COLUMN updated_at TEXT")

    student_meta = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='students'"
    ).fetchone()
    if student_meta and "role = 'student'" not in (student_meta["sql"] or ""):
        conn.execute("DELETE FROM students WHERE role != 'student'")
        conn.executescript(
            """
            CREATE TABLE students_new (
                student_id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'student' CHECK (role = 'student'),
                is_active INTEGER NOT NULL DEFAULT 1 CHECK (is_active IN (0, 1)),
                last_login_at TEXT,
                updated_at TEXT,
                created_at TEXT NOT NULL DEFAULT (datetime('now'))
            );
            INSERT INTO students_new (
                student_id, username, full_name, email, password_hash, role,
                is_active, last_login_at, updated_at, created_at
            )
            SELECT
                student_id, username, full_name, email, password_hash, 'student',
                COALESCE(is_active, 1), last_login_at, updated_at, created_at
            FROM students
            WHERE role = 'student';
            DROP TABLE students;
            ALTER TABLE students_new RENAME TO students;
            """
        )
    conn.execute("PRAGMA foreign_keys = ON;")

    # 2. concepts table new columns
    concept_cols = _table_columns(conn, "concepts")
    if "aliases" not in concept_cols:
        conn.execute("ALTER TABLE concepts ADD COLUMN aliases TEXT NOT NULL DEFAULT ''")
    if "is_custom" not in concept_cols:
        conn.execute("ALTER TABLE concepts ADD COLUMN is_custom INTEGER NOT NULL DEFAULT 0")
    if "created_by" not in concept_cols:
        conn.execute("ALTER TABLE concepts ADD COLUMN created_by INTEGER")

    # 3. quiz_attempts new columns
    qa_cols = _table_columns(conn, "quiz_attempts")
    if "quiz_session_id" not in qa_cols:
        conn.execute("ALTER TABLE quiz_attempts ADD COLUMN quiz_session_id TEXT")

    # 4. recommendations table migration (rescheduled_count + 'in_progress' status)
    rec_meta = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='recommendations'"
    ).fetchone()
    if rec_meta and "'in_progress'" not in (rec_meta["sql"] or ""):
        conn.execute("PRAGMA foreign_keys = OFF;")
        conn.executescript(
            """
            CREATE TABLE recommendations_new (
                recommendation_id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_id INTEGER NOT NULL,
                concept_id INTEGER NOT NULL,
                recommendation_type TEXT NOT NULL,
                priority TEXT NOT NULL CHECK (priority IN ('HIGH', 'MEDIUM', 'LOW')),
                reason TEXT NOT NULL,
                recommended_action TEXT NOT NULL,
                prerequisite_concept_id INTEGER,
                due_date TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'in_progress', 'completed', 'dismissed')),
                rescheduled_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT (datetime('now')),
                updated_at TEXT NOT NULL DEFAULT (datetime('now')),
                FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
                FOREIGN KEY (concept_id) REFERENCES concepts(concept_id) ON DELETE CASCADE,
                FOREIGN KEY (prerequisite_concept_id) REFERENCES concepts(concept_id) ON DELETE SET NULL
            );
            INSERT INTO recommendations_new (
                recommendation_id, student_id, concept_id, recommendation_type, priority,
                reason, recommended_action, prerequisite_concept_id, due_date, status,
                rescheduled_count, created_at, updated_at
            )
            SELECT
                recommendation_id, student_id, concept_id, recommendation_type, priority,
                reason, recommended_action, prerequisite_concept_id, due_date, status,
                0, created_at, updated_at
            FROM recommendations;
            DROP TABLE recommendations;
            ALTER TABLE recommendations_new RENAME TO recommendations;
            CREATE INDEX IF NOT EXISTS idx_recommendations_student ON recommendations(student_id, status, priority);
            """
        )
        conn.execute("PRAGMA foreign_keys = ON;")
    else:
        rec_cols = _table_columns(conn, "recommendations")
        if "rescheduled_count" not in rec_cols:
            conn.execute("ALTER TABLE recommendations ADD COLUMN rescheduled_count INTEGER NOT NULL DEFAULT 0")

    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_quiz_attempts_session ON quiz_attempts(quiz_session_id)"
    )


def init_db(db_path: Optional[Path] = None) -> None:
    """Create all tables defined in schema.sql and run safe migrations."""
    schema_sql = config.SCHEMA_PATH.read_text(encoding="utf-8")
    with get_connection(db_path) as conn:
        # Execute table creation statements cleanly even on pre-existing DBs before migration adds new indexed cols
        for stmt in schema_sql.split(";"):
            s = stmt.strip()
            if not s:
                continue
            if "idx_quiz_attempts_session" in s:
                continue
            conn.execute(s)
        _migrate_schema(conn)


# ------------------------------------------------------------------
# Authentication, Profile & Preferences Queries
# ------------------------------------------------------------------
def username_exists(username: str, db_path: Optional[Path] = None) -> bool:
    ident = username.strip().lower()
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT 1 FROM students WHERE username = ?", (ident,)).fetchone()
    return row is not None


def email_exists(email: str, db_path: Optional[Path] = None) -> bool:
    ident = email.strip().lower()
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT 1 FROM students WHERE email = ?", (ident,)).fetchone()
    return row is not None


def create_user(
    username: str,
    full_name: str,
    email: str,
    password: str,
    is_active: int = 1,
    db_path: Optional[Path] = None,
) -> int:
    """Create a new student account securely in SQLite."""
    pw_hash = hash_password(password)
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO students (username, full_name, email, password_hash, role, is_active, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'student', ?, ?, ?)
            """,
            (username.strip().lower(), full_name.strip(), email.strip().lower(), pw_hash, int(is_active), now, now),
        )
        uid = int(cur.lastrowid)
        conn.execute(
            "INSERT OR IGNORE INTO user_preferences (student_id, updated_at) VALUES (?, ?)",
            (uid, now),
        )
        logger.info("Created student account id=%s", uid)
        return uid


def authenticate_user(
    username_or_email: str,
    password: str,
    db_path: Optional[Path] = None,
) -> Optional[Dict[str, Any]]:
    """Authenticate an active student account by email or username."""
    ident = username_or_email.strip().lower()
    if not ident or not password:
        return None
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT student_id, username, full_name, email, password_hash, role, is_active, last_login_at, created_at
            FROM students
            WHERE (username = ? OR email = ?) AND role = 'student'
            """,
            (ident, ident),
        ).fetchone()
        if row is None or int(row["is_active"]) != 1:
            return None
        if not verify_password(password, row["password_hash"]):
            return None
        now = utc_now_iso()
        conn.execute("UPDATE students SET last_login_at = ? WHERE student_id = ?", (now, row["student_id"]))
    user = dict(row)
    user.pop("password_hash", None)
    user["last_login_at"] = now
    return user


def get_student_by_id(student_id: int, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT student_id, username, full_name, email, role, is_active, last_login_at, updated_at, created_at
            FROM students WHERE student_id = ?
            """,
            (student_id,),
        ).fetchone()
    return dict(row) if row else None


def set_user_active(student_id: int, is_active: bool, db_path: Optional[Path] = None) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            "UPDATE students SET is_active = ?, updated_at = ? WHERE student_id = ?",
            (1 if is_active else 0, utc_now_iso(), student_id),
        )


def update_user_profile(
    student_id: int,
    full_name: str,
    email: str,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    clean_name = full_name.strip()
    clean_email = email.strip().lower()
    if not clean_name or not clean_email:
        raise ValueError("Full name and email cannot be empty.")
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT student_id FROM students WHERE email = ? AND student_id != ?",
            (clean_email, student_id),
        ).fetchone()
        if existing:
            raise sqlite3.IntegrityError("Email already in use.")
        conn.execute(
            "UPDATE students SET full_name = ?, email = ?, updated_at = ? WHERE student_id = ?",
            (clean_name, clean_email, utc_now_iso(), student_id),
        )
    updated = get_student_by_id(student_id, db_path=db_path)
    if updated is None:
        raise ValueError("User not found.")
    return updated


def change_user_password(
    student_id: int,
    current_password: str,
    new_password: str,
    db_path: Optional[Path] = None,
) -> bool:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT password_hash FROM students WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        if row is None or not verify_password(current_password, row["password_hash"]):
            return False
        new_hash = hash_password(new_password)
        conn.execute(
            "UPDATE students SET password_hash = ?, updated_at = ? WHERE student_id = ?",
            (new_hash, utc_now_iso(), student_id),
        )
    return True


def get_user_preferences(student_id: int, db_path: Optional[Path] = None) -> Dict[str, Any]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM user_preferences WHERE student_id = ?",
            (student_id,),
        ).fetchone()
        if row is None:
            now = utc_now_iso()
            conn.execute(
                "INSERT OR IGNORE INTO user_preferences (student_id, updated_at) VALUES (?, ?)",
                (student_id, now),
            )
            row = conn.execute(
                "SELECT * FROM user_preferences WHERE student_id = ?",
                (student_id,),
            ).fetchone()
    return dict(row) if row else {
        "student_id": student_id,
        "theme": "light",
        "email_notifications": 1,
        "high_risk_alerts": 1,
        "revision_reminders": 1,
        "daily_goal_questions": 10,
    }


def update_user_preferences(
    student_id: int,
    theme: str,
    email_notifications: bool,
    high_risk_alerts: bool,
    revision_reminders: bool,
    daily_goal_questions: int,
    db_path: Optional[Path] = None,
) -> Dict[str, Any]:
    if theme not in ("light", "slate", "compact"):
        theme = "light"
    goal = max(1, min(100, int(daily_goal_questions)))
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO user_preferences (
                student_id, theme, email_notifications, high_risk_alerts,
                revision_reminders, daily_goal_questions, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(student_id) DO UPDATE SET
                theme = excluded.theme,
                email_notifications = excluded.email_notifications,
                high_risk_alerts = excluded.high_risk_alerts,
                revision_reminders = excluded.revision_reminders,
                daily_goal_questions = excluded.daily_goal_questions,
                updated_at = excluded.updated_at
            """,
            (
                student_id,
                theme,
                int(email_notifications),
                int(high_risk_alerts),
                int(revision_reminders),
                goal,
                now,
            ),
        )
    return get_user_preferences(student_id, db_path=db_path)


# ------------------------------------------------------------------
# Persistent Remember-Me Session Tokens
# ------------------------------------------------------------------
def create_session_token(
    student_id: int,
    days_valid: int = 7,
    db_path: Optional[Path] = None,
) -> str:
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_session_token(raw_token)
    expires = (datetime.now(timezone.utc) + timedelta(days=days_valid)).strftime("%Y-%m-%d %H:%M:%S")
    with get_connection(db_path) as conn:
        conn.execute(
            "INSERT INTO user_sessions (student_id, token_hash, expires_at, revoked, created_at) VALUES (?, ?, ?, 0, ?)",
            (student_id, token_hash, expires, utc_now_iso()),
        )
    return raw_token


def validate_session_token(raw_token: str, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    if not raw_token:
        return None
    token_hash = _hash_session_token(raw_token)
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT s.student_id, s.username, s.full_name, s.email, s.role, s.is_active,
                   s.last_login_at, s.created_at, us.expires_at, us.revoked
            FROM user_sessions us
            JOIN students s ON us.student_id = s.student_id
            WHERE us.token_hash = ?
            """,
            (token_hash,),
        ).fetchone()
    if row is None or int(row["revoked"]) == 1 or int(row["is_active"]) != 1 or row["role"] != "student":
        return None
    if row["expires_at"] < now:
        return None
    user = dict(row)
    user.pop("expires_at", None)
    user.pop("revoked", None)
    return user


def revoke_session_token(raw_token: str, db_path: Optional[Path] = None) -> None:
    if not raw_token:
        return
    token_hash = _hash_session_token(raw_token)
    with get_connection(db_path) as conn:
        conn.execute("UPDATE user_sessions SET revoked = 1 WHERE token_hash = ?", (token_hash,))


def count_active_sessions(student_id: int, db_path: Optional[Path] = None) -> int:
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM user_sessions WHERE student_id = ? AND revoked = 0 AND expires_at >= ?",
            (student_id, now),
        ).fetchone()
    return int(row["cnt"]) if row else 0


def get_all_students(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """Return all registered student profiles (no passwords)."""
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT student_id, username, full_name, email, role, is_active, last_login_at, created_at
            FROM students
            WHERE role = 'student'
            ORDER BY student_id ASC
            """
        ).fetchall()
    return [dict(r) for r in rows]


# ------------------------------------------------------------------
# Subjects, Concepts, Questions & Dependencies
# ------------------------------------------------------------------
def get_subjects(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT * FROM subjects ORDER BY subject_id").fetchall()
    return [dict(r) for r in rows]


def add_subject(subject_name: str, description: str, icon: str = "📘", db_path: Optional[Path] = None) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            "INSERT INTO subjects (subject_name, description, icon, created_at) VALUES (?, ?, ?, ?)",
            (subject_name.strip(), description.strip(), icon.strip() or "📘", utc_now_iso()),
        )
        return int(cur.lastrowid)


def get_concepts(subject_id: Optional[int] = None, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        if subject_id is not None:
            rows = conn.execute(
                """
                SELECT c.*, s.subject_name, s.icon AS subject_icon
                FROM concepts c
                JOIN subjects s ON c.subject_id = s.subject_id
                WHERE c.subject_id = ?
                ORDER BY c.display_order, c.concept_id
                """,
                (subject_id,),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT c.*, s.subject_name, s.icon AS subject_icon
                FROM concepts c
                JOIN subjects s ON c.subject_id = s.subject_id
                ORDER BY c.subject_id, c.display_order, c.concept_id
                """
            ).fetchall()
    return [dict(r) for r in rows]


def get_concept_by_id(concept_id: int, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT c.*, s.subject_name, s.icon AS subject_icon
            FROM concepts c
            JOIN subjects s ON c.subject_id = s.subject_id
            WHERE c.concept_id = ?
            """,
            (concept_id,),
        ).fetchone()
    return dict(row) if row else None


def add_concept(
    subject_id: int,
    concept_name: str,
    description: str,
    learning_explanation: str,
    difficulty_level: float = 0.70,
    estimated_minutes: int = 20,
    aliases: str = "",
    is_custom: int = 0,
    created_by: Optional[int] = None,
    db_path: Optional[Path] = None,
) -> int:
    with get_connection(db_path) as conn:
        max_ord = conn.execute(
            "SELECT COALESCE(MAX(display_order), 0) FROM concepts WHERE subject_id = ?",
            (subject_id,),
        ).fetchone()[0]
        cur = conn.execute(
            """
            INSERT INTO concepts (
                subject_id, concept_name, aliases, description, learning_explanation,
                difficulty_level, estimated_minutes, display_order, is_custom, created_by, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                subject_id,
                concept_name.strip(),
                aliases.strip(),
                description.strip(),
                learning_explanation.strip(),
                float(difficulty_level),
                int(estimated_minutes),
                int(max_ord) + 1,
                int(is_custom),
                created_by,
                utc_now_iso(),
            ),
        )
        return int(cur.lastrowid)


def update_concept(
    concept_id: int,
    actor_user: Dict[str, Any],
    concept_name: str,
    description: str,
    learning_explanation: str,
    difficulty_level: float,
    estimated_minutes: int,
    aliases: str = "",
    db_path: Optional[Path] = None,
) -> bool:
    """Update a concept record owned by the acting student (custom concepts only)."""
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE concepts
            SET concept_name = ?, aliases = ?, description = ?, learning_explanation = ?,
                difficulty_level = ?, estimated_minutes = ?
            WHERE concept_id = ? AND is_custom = 1 AND created_by = ?
            """,
            (
                concept_name.strip(),
                aliases.strip(),
                description.strip(),
                learning_explanation.strip(),
                float(difficulty_level),
                int(estimated_minutes),
                concept_id,
                actor_user.get("student_id"),
            ),
        )
        return cur.rowcount > 0


def delete_concept(
    concept_id: int,
    actor_user: Dict[str, Any],
    db_path: Optional[Path] = None,
) -> bool:
    """Delete a custom concept owned by the acting student (core curriculum protected)."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT is_custom, created_by FROM concepts WHERE concept_id = ?",
            (concept_id,),
        ).fetchone()
        if row is None:
            return False
        if int(row["is_custom"]) != 1:
            raise ValueError("Core curriculum concepts cannot be deleted.")
        if row["created_by"] != actor_user.get("student_id"):
            raise PermissionError("You can only delete custom concepts you created.")
        cur = conn.execute("DELETE FROM concepts WHERE concept_id = ?", (concept_id,))
        return cur.rowcount > 0


def add_dependency(
    concept_id: int,
    prerequisite_concept_id: int,
    weight: float = 1.0,
    db_path: Optional[Path] = None,
) -> None:
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO concept_dependencies (concept_id, prerequisite_concept_id, weight)
            VALUES (?, ?, ?)
            """,
            (concept_id, prerequisite_concept_id, float(weight)),
        )


def get_dependencies(db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT d.dependency_id, d.concept_id, c1.concept_name AS concept_name,
                   d.prerequisite_concept_id, c2.concept_name AS prerequisite_name,
                   c1.subject_id, s.subject_name, d.weight
            FROM concept_dependencies d
            JOIN concepts c1 ON d.concept_id = c1.concept_id
            JOIN concepts c2 ON d.prerequisite_concept_id = c2.concept_id
            JOIN subjects s ON c1.subject_id = s.subject_id
            """
        ).fetchall()
    return [dict(r) for r in rows]


def get_questions_for_concept(
    concept_id: int,
    include_recovery: bool = True,
    only_recovery: bool = False,
    difficulty: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        query = "SELECT * FROM questions WHERE concept_id = ?"
        params: List[Any] = [concept_id]
        if only_recovery:
            query += " AND is_recovery = 1"
        elif not include_recovery:
            query += " AND is_recovery = 0"
        if difficulty and difficulty in ("Easy", "Medium", "Hard"):
            query += " AND difficulty = ?"
            params.append(difficulty)
        query += " ORDER BY is_recovery, question_id"
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def get_questions_for_subject(
    subject_id: int,
    difficulty: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        query = """
            SELECT q.*, c.concept_name, c.subject_id
            FROM questions q
            JOIN concepts c ON q.concept_id = c.concept_id
            WHERE c.subject_id = ?
        """
        params: List[Any] = [subject_id]
        if difficulty and difficulty in ("Easy", "Medium", "Hard"):
            query += " AND q.difficulty = ?"
            params.append(difficulty)
        query += " ORDER BY c.display_order, q.is_recovery, q.question_id"
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def add_question(
    concept_id: int,
    question_text: str,
    option_a: str,
    option_b: str,
    option_c: str,
    option_d: str,
    correct_option: str,
    explanation: str = "",
    difficulty: str = "Medium",
    is_recovery: int = 0,
    db_path: Optional[Path] = None,
) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO questions (
                concept_id, question_text, option_a, option_b, option_c, option_d,
                correct_option, explanation, difficulty, is_recovery
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                concept_id,
                question_text.strip(),
                option_a.strip(),
                option_b.strip(),
                option_c.strip(),
                option_d.strip(),
                correct_option.strip().upper(),
                explanation.strip(),
                difficulty,
                int(is_recovery),
            ),
        )
        return int(cur.lastrowid)


# ------------------------------------------------------------------
# Student Quiz Sessions, Attempts, Predictions, Recommendations & Revisions
# ------------------------------------------------------------------
def record_quiz_attempt(
    student_id: int,
    concept_id: int,
    question_id: int,
    selected_option: str,
    is_correct: int,
    attempt_number: int = 1,
    hint_count: int = 0,
    response_time_ms: int = 15000,
    quiz_type: str = "standard",
    attempted_at: Optional[str] = None,
    quiz_session_id: Optional[str] = None,
    db_path: Optional[Path] = None,
) -> int:
    ts = attempted_at or utc_now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO quiz_attempts (
                student_id, concept_id, question_id, quiz_session_id, selected_option, is_correct,
                attempt_number, hint_count, response_time_ms, quiz_type, attempted_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                student_id,
                concept_id,
                question_id,
                quiz_session_id,
                selected_option,
                int(is_correct),
                int(attempt_number),
                int(hint_count),
                int(max(500, response_time_ms)),
                quiz_type,
                ts,
            ),
        )
        return int(cur.lastrowid)


def submit_quiz_session(
    quiz_session_id: str,
    student_id: int,
    subject_id: Optional[int],
    concept_id: Optional[int],
    quiz_type: str,
    duration_sec: float,
    attempt_items: List[Dict[str, Any]],
    db_path: Optional[Path] = None,
) -> Tuple[bool, Dict[str, Any]]:
    """
    Atomically persist a quiz session and its question attempts.
    Prevents duplicate submission of the same `quiz_session_id`.
    Returns (inserted_new: bool, session_record: dict).
    """
    if not attempt_items:
        raise ValueError("Cannot submit an empty quiz session.")
    total_q = len(attempt_items)
    corr_n = sum(1 for item in attempt_items if int(item["is_correct"]) == 1)
    score_pct = round(corr_n / total_q * 100.0, 2)
    now = utc_now_iso()

    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT * FROM quiz_sessions WHERE quiz_session_id = ?",
            (quiz_session_id,),
        ).fetchone()
        if existing is not None:
            return False, dict(existing)

        conn.execute(
            """
            INSERT INTO quiz_sessions (
                quiz_session_id, student_id, subject_id, concept_id, quiz_type,
                total_questions, correct_count, score_pct, duration_sec, submitted_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                quiz_session_id,
                student_id,
                subject_id,
                concept_id,
                quiz_type,
                total_q,
                corr_n,
                score_pct,
                float(max(0.5, duration_sec)),
                now,
            ),
        )
        for item in attempt_items:
            conn.execute(
                """
                INSERT INTO quiz_attempts (
                    student_id, concept_id, question_id, quiz_session_id, selected_option,
                    is_correct, attempt_number, hint_count, response_time_ms, quiz_type, attempted_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    student_id,
                    int(item["concept_id"]),
                    int(item["question_id"]),
                    quiz_session_id,
                    str(item["selected_option"]),
                    int(item["is_correct"]),
                    int(item.get("attempt_number", 1)),
                    int(item.get("hint_count", 0)),
                    int(max(500, item.get("response_time_ms", 15000))),
                    quiz_type,
                    now,
                ),
            )
        row = conn.execute(
            "SELECT * FROM quiz_sessions WHERE quiz_session_id = ?",
            (quiz_session_id,),
        ).fetchone()
    return True, dict(row)


def get_quiz_session(quiz_session_id: str, db_path: Optional[Path] = None) -> Optional[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM quiz_sessions WHERE quiz_session_id = ?",
            (quiz_session_id,),
        ).fetchone()
    return dict(row) if row else None


def get_student_attempts(
    student_id: int,
    concept_id: Optional[int] = None,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        if concept_id is not None:
            rows = conn.execute(
                """
                SELECT qa.*, c.concept_name, s.subject_name, c.subject_id
                FROM quiz_attempts qa
                JOIN concepts c ON qa.concept_id = c.concept_id
                JOIN subjects s ON c.subject_id = s.subject_id
                WHERE qa.student_id = ? AND qa.concept_id = ?
                ORDER BY qa.attempted_at ASC, qa.attempt_id ASC
                """,
                (student_id, concept_id),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT qa.*, c.concept_name, s.subject_name, c.subject_id
                FROM quiz_attempts qa
                JOIN concepts c ON qa.concept_id = c.concept_id
                JOIN subjects s ON c.subject_id = s.subject_id
                WHERE qa.student_id = ?
                ORDER BY qa.attempted_at ASC, qa.attempt_id ASC
                """,
                (student_id,),
            ).fetchall()
    return [dict(r) for r in rows]


def get_student_concept_stats(student_id: int, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT
                c.concept_id,
                c.concept_name,
                c.aliases,
                c.subject_id,
                s.subject_name,
                c.difficulty_level,
                COUNT(qa.attempt_id) AS attempts,
                COALESCE(SUM(qa.is_correct), 0) AS correct_count,
                CASE WHEN COUNT(qa.attempt_id) > 0
                     THEN AVG(qa.is_correct)
                     ELSE NULL END AS historical_accuracy,
                AVG(qa.response_time_ms) AS avg_response_time_ms,
                MAX(qa.attempted_at) AS last_attempted_at
            FROM concepts c
            JOIN subjects s ON c.subject_id = s.subject_id
            LEFT JOIN quiz_attempts qa
                ON c.concept_id = qa.concept_id AND qa.student_id = ?
            GROUP BY c.concept_id
            ORDER BY c.subject_id, c.display_order, c.concept_id
            """,
            (student_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def save_prediction(
    student_id: int,
    concept_id: int,
    predicted_probability: float,
    risk_level: str,
    historical_accuracy: Optional[float],
    attempt_count: int,
    model_source: str,
    db_path: Optional[Path] = None,
) -> int:
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO predictions (
                student_id, concept_id, predicted_probability, risk_level,
                historical_accuracy, attempt_count, model_source, predicted_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                student_id,
                concept_id,
                float(predicted_probability),
                risk_level,
                historical_accuracy,
                int(attempt_count),
                model_source,
                utc_now_iso(),
            ),
        )
        return int(cur.lastrowid)


def get_latest_predictions(student_id: int, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT p.*, c.concept_name, s.subject_name
            FROM predictions p
            JOIN concepts c ON p.concept_id = c.concept_id
            JOIN subjects s ON c.subject_id = s.subject_id
            WHERE p.prediction_id IN (
                SELECT MAX(prediction_id)
                FROM predictions
                WHERE student_id = ?
                GROUP BY concept_id
            )
            ORDER BY p.predicted_probability ASC
            """,
            (student_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_prediction_history(
    student_id: int,
    concept_id: Optional[int] = None,
    limit: int = 200,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        query = """
            SELECT p.*, c.concept_name, s.subject_name
            FROM predictions p
            JOIN concepts c ON p.concept_id = c.concept_id
            JOIN subjects s ON c.subject_id = s.subject_id
            WHERE p.student_id = ?
        """
        params: List[Any] = [student_id]
        if concept_id is not None:
            query += " AND p.concept_id = ?"
            params.append(concept_id)
        query += " ORDER BY p.predicted_at ASC, p.prediction_id ASC LIMIT ?"
        params.append(int(limit))
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def replace_pending_recommendations(
    student_id: int,
    recs: List[Dict[str, Any]],
    db_path: Optional[Path] = None,
) -> None:
    """Replace pending/in_progress system recommendations for a student while preserving completed history."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            "DELETE FROM recommendations WHERE student_id = ? AND status IN ('pending', 'in_progress')",
            (student_id,),
        )
        for r in recs:
            conn.execute(
                """
                INSERT INTO recommendations (
                    student_id, concept_id, recommendation_type, priority,
                    reason, recommended_action, prerequisite_concept_id,
                    due_date, status, rescheduled_count, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'pending', 0, ?, ?)
                """,
                (
                    student_id,
                    r["concept_id"],
                    r["recommendation_type"],
                    r["priority"],
                    r["reason"],
                    r["recommended_action"],
                    r.get("prerequisite_concept_id"),
                    r["due_date"],
                    now,
                    now,
                ),
            )


def get_recommendations(
    student_id: int,
    status: Optional[str] = None,
    statuses: Optional[List[str]] = None,
    db_path: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        query = """
            SELECT r.*, c.concept_name, s.subject_name, c.subject_id,
                   p.concept_name AS prerequisite_name
            FROM recommendations r
            JOIN concepts c ON r.concept_id = c.concept_id
            JOIN subjects s ON c.subject_id = s.subject_id
            LEFT JOIN concepts p ON r.prerequisite_concept_id = p.concept_id
            WHERE r.student_id = ?
        """
        params: List[Any] = [student_id]
        if statuses:
            placeholders = ",".join("?" for _ in statuses)
            query += f" AND r.status IN ({placeholders})"
            params.extend(statuses)
        elif status is not None:
            query += " AND r.status = ?"
            params.append(status)
        query += " ORDER BY CASE r.priority WHEN 'HIGH' THEN 1 WHEN 'MEDIUM' THEN 2 ELSE 3 END, r.due_date ASC"
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def start_recommendation(student_id: int, recommendation_id: int, db_path: Optional[Path] = None) -> bool:
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE recommendations
            SET status = 'in_progress', updated_at = ?
            WHERE recommendation_id = ? AND student_id = ? AND status = 'pending'
            """,
            (now, recommendation_id, student_id),
        )
        return cur.rowcount > 0


def reschedule_recommendation(
    student_id: int,
    recommendation_id: int,
    new_due_date: str,
    db_path: Optional[Path] = None,
) -> bool:
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            UPDATE recommendations
            SET due_date = ?, rescheduled_count = rescheduled_count + 1, updated_at = ?
            WHERE recommendation_id = ? AND student_id = ? AND status IN ('pending', 'in_progress')
            """,
            (new_due_date, now, recommendation_id, student_id),
        )
        return cur.rowcount > 0


def mark_recommendation_completed(
    student_id: int,
    recommendation_id: int,
    activity_type: str = "revision_completed",
    notes: str = "",
    pre_accuracy: Optional[float] = None,
    post_accuracy: Optional[float] = None,
    db_path: Optional[Path] = None,
) -> None:
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        rec = conn.execute(
            "SELECT concept_id FROM recommendations WHERE recommendation_id = ? AND student_id = ?",
            (recommendation_id, student_id),
        ).fetchone()
        if rec is None:
            return
        conn.execute(
            "UPDATE recommendations SET status = 'completed', updated_at = ? WHERE recommendation_id = ? AND student_id = ?",
            (now, recommendation_id, student_id),
        )
        conn.execute(
            """
            INSERT INTO revision_history (
                student_id, concept_id, recommendation_id, activity_type,
                notes, pre_accuracy, post_accuracy, status, completed_at, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'completed', ?, ?)
            """,
            (
                student_id,
                rec["concept_id"],
                recommendation_id,
                activity_type,
                notes,
                pre_accuracy,
                post_accuracy,
                now,
                now,
            ),
        )


def log_revision_activity(
    student_id: int,
    concept_id: int,
    activity_type: str,
    notes: str = "",
    pre_accuracy: Optional[float] = None,
    post_accuracy: Optional[float] = None,
    recommendation_id: Optional[int] = None,
    db_path: Optional[Path] = None,
) -> int:
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        cur = conn.execute(
            """
            INSERT INTO revision_history (
                student_id, concept_id, recommendation_id, activity_type,
                notes, pre_accuracy, post_accuracy, status, completed_at, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'completed', ?, ?)
            """,
            (
                student_id,
                concept_id,
                recommendation_id,
                activity_type,
                notes,
                pre_accuracy,
                post_accuracy,
                now,
                now,
            ),
        )
        if recommendation_id is not None:
            conn.execute(
                "UPDATE recommendations SET status = 'completed', updated_at = ? WHERE recommendation_id = ? AND student_id = ?",
                (now, recommendation_id, student_id),
            )
        return int(cur.lastrowid)


def get_revision_history(student_id: int, db_path: Optional[Path] = None) -> List[Dict[str, Any]]:
    with get_connection(db_path) as conn:
        rows = conn.execute(
            """
            SELECT rh.*, c.concept_name, s.subject_name
            FROM revision_history rh
            JOIN concepts c ON rh.concept_id = c.concept_id
            JOIN subjects s ON c.subject_id = s.subject_id
            WHERE rh.student_id = ?
            ORDER BY rh.completed_at DESC, rh.revision_id DESC
            """,
            (student_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def get_platform_stats(db_path: Optional[Path] = None) -> Dict[str, int]:
    """Return verified SQLite row counts for public landing page statistics."""
    with get_connection(db_path) as conn:
        row = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM subjects) AS subjects_count,
                (SELECT COUNT(*) FROM concepts) AS concepts_count,
                (SELECT COUNT(*) FROM questions) AS questions_count,
                (SELECT COUNT(*) FROM concept_dependencies) AS dependencies_count,
                (SELECT COUNT(*) FROM students WHERE role = 'student' AND is_active = 1) AS students_count,
                (SELECT COUNT(*) FROM quiz_attempts) AS quiz_attempts_count
            """
        ).fetchone()
    return dict(row) if row else {
        "subjects_count": 0,
        "concepts_count": 0,
        "questions_count": 0,
        "dependencies_count": 0,
        "students_count": 0,
        "quiz_attempts_count": 0,
    }
