"""
Student-only authentication, registration validation, password strength analysis,
and persistent session management service for SmartRecall AI.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import config
from database import db

logger = config.get_logger(__name__)

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")
USERNAME_REGEX = re.compile(r"^[A-Za-z0-9_.\-]{3,32}$")


def is_valid_email(email: str) -> bool:
    return bool(EMAIL_REGEX.match((email or "").strip()))


def is_valid_username(username: str) -> bool:
    return bool(USERNAME_REGEX.match((username or "").strip()))


def derive_unique_username(email: str, db_path: Optional[Path] = None) -> str:
    """Derive a clean, unique student username from an email address."""
    local = (email or "student").split("@", 1)[0].strip().lower()
    cleaned = re.sub(r"[^a-z0-9_.\-]", "_", local).strip("_.-")
    if len(cleaned) < 3:
        cleaned = f"student_{cleaned}" if cleaned else "student"
    base = cleaned[:26]
    candidate = base
    suffix = 1
    while db.username_exists(candidate, db_path=db_path):
        suffix += 1
        candidate = f"{base}_{suffix}"
    return candidate


def evaluate_password_strength(password: str) -> Dict[str, Any]:
    """Evaluate password strength on 5 security criteria without external deps."""
    pw = password or ""
    checks = {
        "length_8": len(pw) >= 8,
        "uppercase": bool(re.search(r"[A-Z]", pw)),
        "lowercase": bool(re.search(r"[a-z]", pw)),
        "digit": bool(re.search(r"\d", pw)),
        "special": bool(re.search(r"[^A-Za-z0-9\s]", pw)),
    }
    score = sum(1 for ok in checks.values() if ok)
    if len(pw) < 6:
        label = "Too Short"
        color = "#DC2626"
    elif score <= 2:
        label = "Weak"
        color = "#DC2626"
    elif score == 3:
        label = "Fair"
        color = "#B45309"
    elif score == 4:
        label = "Good"
        color = "#2563EB"
    else:
        label = "Strong"
        color = "#15803D"

    missing: List[str] = []
    if not checks["length_8"]:
        missing.append("at least 8 characters")
    if not checks["uppercase"]:
        missing.append("an uppercase letter")
    if not checks["lowercase"]:
        missing.append("a lowercase letter")
    if not checks["digit"]:
        missing.append("a number")
    if not checks["special"]:
        missing.append("a special character")

    is_acceptable = len(pw) >= 8 and checks["uppercase"] and checks["lowercase"] and checks["digit"]
    return {
        "score": score,
        "max_score": 5,
        "label": label,
        "color": color,
        "checks": checks,
        "missing": missing,
        "is_acceptable": is_acceptable,
    }


def validate_registration_fields(
    full_name: str,
    email: str,
    password: str,
    confirm_password: str,
    username: Optional[str] = None,
    accept_terms: bool = True,
) -> Dict[str, str]:
    """Return field-level validation error messages keyed by field name."""
    errors: Dict[str, str] = {}

    if not (full_name or "").strip() or len(full_name.strip()) < 2:
        errors["full_name"] = "Full name is required (minimum 2 characters)."

    clean_email = (email or "").strip()
    if not clean_email:
        errors["email"] = "Email address is required."
    elif not is_valid_email(clean_email):
        errors["email"] = "Enter a valid email address (e.g., name@university.edu)."

    if username is not None and username.strip():
        if not is_valid_username(username.strip()):
            errors["username"] = "Username must be 3–32 characters using letters, numbers, '.', '_', or '-' with no spaces."

    pw_info = evaluate_password_strength(password or "")
    if not password:
        errors["password"] = "Password is required."
    elif not pw_info["is_acceptable"]:
        errors["password"] = (
            "Password is too weak. Include at least 8 characters with uppercase, lowercase, and a number."
        )

    if not confirm_password:
        errors["confirm_password"] = "Please confirm your password."
    elif password != confirm_password:
        errors["confirm_password"] = "Passwords do not match."

    if not accept_terms:
        errors["terms"] = "You must accept the SmartRecall AI Terms of Use to register."

    return errors


def register_account(
    full_name: str,
    email: str,
    password: str,
    confirm_password: str,
    username: Optional[str] = None,
    accept_terms: bool = True,
    db_path: Optional[Path] = None,
) -> Tuple[bool, Dict[str, str], Optional[Dict[str, Any]]]:
    """
    Create a new student account securely:
    validate fields, verify email/username uniqueness, hash password with PBKDF2-SHA256,
    insert into SQLite with role='student', verify insertion, and return created student dict.
    """
    errors = validate_registration_fields(
        full_name=full_name,
        email=email,
        password=password,
        confirm_password=confirm_password,
        username=username,
        accept_terms=accept_terms,
    )
    if errors:
        return False, errors, None

    clean_email = email.strip().lower()
    try:
        if db.email_exists(clean_email, db_path=db_path):
            return False, {"email": "An account with this email address already exists."}, None

        if username is not None and username.strip():
            clean_user = username.strip().lower()
            if db.username_exists(clean_user, db_path=db_path):
                return False, {"username": "This username is already taken. Please choose another."}, None
        else:
            clean_user = derive_unique_username(clean_email, db_path=db_path)

        uid = db.create_user(
            username=clean_user,
            full_name=full_name.strip(),
            email=clean_email,
            password=password,
            db_path=db_path,
        )
        created = db.get_student_by_id(uid, db_path=db_path)
        if created is None or created.get("role") != "student":
            logger.error("Student account verification failed for email=%s", clean_email)
            return False, {"general": "Account could not be verified after saving. Please try again."}, None
        return True, {}, created
    except sqlite3.IntegrityError as exc:
        logger.warning("Registration integrity error: %s", exc)
        return False, {"general": "That email address or username is already registered."}, None
    except Exception as exc:
        logger.exception("Unexpected error during registration: %s", exc)
        return False, {"general": "A database error occurred while creating your account. Please try again."}, None


def login_account(
    email_or_username: str,
    password: str,
    remember_me: bool = False,
    db_path: Optional[Path] = None,
) -> Tuple[bool, str, Optional[Dict[str, Any]], Optional[str]]:
    """
    Authenticate an active student account without leaking whether an email exists.
    Returns (success, error_message, student_dict, session_token_or_none).
    """
    if not (email_or_username or "").strip() or not password:
        return False, "Please enter both your email address and password.", None, None

    try:
        user = db.authenticate_user(email_or_username, password, db_path=db_path)
        if user is None:
            return False, "Invalid credentials or inactive account. Please verify your details and try again.", None, None

        token = None
        if remember_me:
            token = db.create_session_token(user["student_id"], db_path=db_path)
        return True, "", user, token
    except Exception as exc:
        logger.exception("Database error during login: %s", exc)
        return False, "Unable to sign in right now due to a database error.", None, None
