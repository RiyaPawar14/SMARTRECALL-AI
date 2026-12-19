"""
Comprehensive automated pytest suite for the student-only SmartRecall AI platform.
Covers ML integrity & cold-start fallback, student-only registration/login/session
lifecycle, exact Show Password layout ordering & independent toggle behavior,
SQLite schema integrity, quiz duplicate prevention, revision planner, learning
recovery, alias search, exact 10-item sidebar, and removal of Teacher / Project Info.
"""
from __future__ import annotations

import json
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import config
from database import db
from database.seed_data import seed_database
from ml.predict import RetentionPredictor
from modules.auth_service import (
    evaluate_password_strength,
    login_account,
    register_account,
)
from modules.search_utils import matches_query, normalize_query, search_concepts, search_records
from recommendations.dependency_engine import DependencyEngine
from recommendations.revision_engine import RevisionEngine


class TestMLAndArtifacts(unittest.TestCase):
    def test_required_artifacts_and_no_target_leakage(self) -> None:
        self.assertTrue(config.RAW_DATA_PATH.exists())
        self.assertTrue(config.CLEANED_DATA_PATH.exists())
        self.assertTrue(config.RF_MODEL_PATH.exists())
        self.assertTrue(config.LR_MODEL_PATH.exists())
        self.assertTrue(config.FEATURE_COLUMNS_PATH.exists())
        self.assertTrue(config.MODEL_METADATA_PATH.exists())

        feature_cols = json.loads(config.FEATURE_COLUMNS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(len(feature_cols), 18)
        for forbidden in ("correct", "target_correct", "user_id", "order_id", "problem_id"):
            self.assertNotIn(forbidden, feature_cols)

    def test_predictor_inference_fallback_and_confidence(self) -> None:
        predictor = RetentionPredictor()
        self.assertTrue(predictor.loaded)

        cold1 = predictor.predict_concept_performance([], [], concept_difficulty=0.72)
        cold2 = predictor.predict_concept_performance([], [], concept_difficulty=0.72)
        self.assertTrue(cold1["is_fallback"])
        self.assertEqual(cold1["history_status"], "insufficient")
        self.assertEqual(cold1["predicted_probability"], cold2["predicted_probability"])
        self.assertEqual(cold1["predicted_probability"], 0.72)

        strong_hist = [{"is_correct": 1, "attempt_number": 1, "hint_count": 0, "response_time_ms": 11000}] * 6
        weak_hist = [{"is_correct": 0, "attempt_number": 3, "hint_count": 2, "response_time_ms": 48000}] * 6

        p_strong = predictor.predict_concept_performance(strong_hist, strong_hist, concept_difficulty=0.80)
        p_weak = predictor.predict_concept_performance(weak_hist, weak_hist, concept_difficulty=0.50)
        self.assertFalse(p_strong["is_fallback"])
        self.assertEqual(p_strong["history_status"], "sufficient")
        self.assertGreater(p_strong["predicted_probability"], p_weak["predicted_probability"])
        self.assertEqual(predictor.classify_risk(0.40), "HIGH RISK")
        self.assertEqual(predictor.classify_risk(0.65), "MEDIUM RISK")
        self.assertEqual(predictor.classify_risk(0.85), "LOW RISK")


class TestStudentOnlyAuthDatabaseAndSearch(unittest.TestCase):
    def test_student_only_registration_login_and_session_lifecycle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            test_db = Path(td) / "student_auth.db"
            seed_database(db_path=test_db)

            # Confirm obsolete teacher tables & teacher rows do NOT exist
            with db.get_connection(db_path=test_db) as conn:
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
                self.assertNotIn("classes", tables)
                self.assertNotIn("class_enrollments", tables)
                non_students = conn.execute("SELECT COUNT(*) FROM students WHERE role != 'student'").fetchone()[0]
                self.assertEqual(non_students, 0)
                # Schema CHECK constraint rejects non-student insertion directly at DB level
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute(
                        "INSERT INTO students (username, full_name, email, password_hash, role) VALUES (?, ?, ?, ?, ?)",
                        ("bad_t", "Bad Teacher", "bad@uni.edu", "x$y", "teacher"),
                    )

            # Empty fields rejected
            ok, errs, user = register_account("", "", "", "", db_path=test_db)
            self.assertFalse(ok)
            self.assertIn("full_name", errs)
            self.assertIn("email", errs)
            self.assertIn("password", errs)
            self.assertIn("confirm_password", errs)
            self.assertIsNone(user)

            # Weak password & mismatch rejected
            self.assertFalse(evaluate_password_strength("abc")["is_acceptable"])
            ok, errs, _ = register_account("Alice Doe", "alice@uni.edu", "weakpass", "weakpass", db_path=test_db)
            self.assertFalse(ok)
            self.assertIn("password", errs)

            ok, errs, _ = register_account("Alice Doe", "alice@uni.edu", "StrongPass1!", "Different1!", db_path=test_db)
            self.assertFalse(ok)
            self.assertIn("confirm_password", errs)

            # Valid student registration succeeds with auto-derived unique username & hashed password
            ok, errs, created = register_account("Alice Doe", "Alice@Uni.EDU", "StrongPass1!", "StrongPass1!", db_path=test_db)
            self.assertTrue(ok, msg=f"Unexpected errors: {errs}")
            self.assertIsNotNone(created)
            self.assertEqual(created["role"], "student")
            self.assertEqual(created["email"], "alice@uni.edu")

            with db.get_connection(db_path=test_db) as conn:
                pw_hash = conn.execute(
                    "SELECT password_hash FROM students WHERE student_id = ?", (created["student_id"],)
                ).fetchone()["password_hash"]
            self.assertNotIn("StrongPass1!", pw_hash)
            self.assertIn("$", pw_hash)

            # Duplicate email rejected
            ok, errs, _ = register_account("Alice Two", "alice@uni.edu", "StrongPass1!", "StrongPass1!", db_path=test_db)
            self.assertFalse(ok)
            self.assertIn("email", errs)

            # Login by email and username with remember-me token
            ok, msg, logged_in, tok = login_account("alice@uni.edu", "StrongPass1!", remember_me=True, db_path=test_db)
            self.assertTrue(ok, msg=msg)
            self.assertEqual(logged_in["role"], "student")
            self.assertIsNotNone(tok)
            self.assertEqual(db.validate_session_token(tok, db_path=test_db)["email"], "alice@uni.edu")

            ok2, _, _, _ = login_account(created["username"], "StrongPass1!", db_path=test_db)
            self.assertTrue(ok2)

            # Wrong password & unknown email return identical generic error (no enumeration)
            ok_wp, msg_wp, _, _ = login_account("alice@uni.edu", "WrongPass99", db_path=test_db)
            ok_uk, msg_uk, _, _ = login_account("nobody@uni.edu", "WrongPass99", db_path=test_db)
            self.assertFalse(ok_wp)
            self.assertFalse(ok_uk)
            self.assertEqual(msg_wp, msg_uk)

            # Logout revokes persistent token; inactive account blocked
            db.revoke_session_token(tok, db_path=test_db)
            self.assertIsNone(db.validate_session_token(tok, db_path=test_db))
            db.set_user_active(created["student_id"], False, db_path=test_db)
            ok_inact, _, _, _ = login_account("alice@uni.edu", "StrongPass1!", db_path=test_db)
            self.assertFalse(ok_inact)

    def test_profile_preferences_quiz_duplicates_and_revisions(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            test_db = Path(td) / "full_flow.db"
            seed_database(db_path=test_db)

            sid = db.create_user("bob_s", "Bob Student", "bob@uni.edu", "PassWord123", db_path=test_db)
            updated = db.update_user_profile(sid, "Robert Student", "robert@uni.edu", db_path=test_db)
            self.assertEqual(updated["full_name"], "Robert Student")
            self.assertEqual(updated["email"], "robert@uni.edu")

            self.assertFalse(db.change_user_password(sid, "WrongCurrent", "NewPass123!", db_path=test_db))
            self.assertTrue(db.change_user_password(sid, "PassWord123", "NewPass123!", db_path=test_db))
            self.assertIsNotNone(db.authenticate_user("bob_s", "NewPass123!", db_path=test_db))

            prefs = db.update_user_preferences(sid, "compact", False, True, True, 15, db_path=test_db)
            self.assertEqual(prefs["theme"], "compact")
            self.assertEqual(prefs["daily_goal_questions"], 15)

            # Atomic Quiz Session & Duplicate Prevention
            concepts = {c["concept_name"]: c["concept_id"] for c in db.get_concepts(db_path=test_db)}
            fd_id = concepts["Functional Dependencies"]
            norm_id = concepts["Normalization"]
            fd_qs = db.get_questions_for_concept(fd_id, db_path=test_db)
            norm_qs = db.get_questions_for_concept(norm_id, db_path=test_db)

            items = [
                {
                    "concept_id": fd_id,
                    "question_id": q["question_id"],
                    "selected_option": "A" if q["correct_option"] != "A" else "B",
                    "is_correct": 0,
                    "response_time_ms": 20000,
                }
                for q in fd_qs[:3]
            ]
            ins1, sess1 = db.submit_quiz_session("sess-unique-1", sid, None, fd_id, "standard", 60.0, items, db_path=test_db)
            ins2, sess2 = db.submit_quiz_session("sess-unique-1", sid, None, fd_id, "standard", 99.0, items, db_path=test_db)
            self.assertTrue(ins1)
            self.assertFalse(ins2)
            self.assertEqual(sess1["score_pct"], sess2["score_pct"])
            self.assertEqual(len(db.get_student_attempts(sid, db_path=test_db)), 3)

            for q in norm_qs[:3]:
                wrong_opt = "A" if q["correct_option"] != "A" else "B"
                db.record_quiz_attempt(sid, norm_id, q["question_id"], wrong_opt, 0, db_path=test_db)

            rev_engine = RevisionEngine(dependency_engine=DependencyEngine(db_path=test_db), db_path=test_db)
            rev_engine.evaluate_and_recommend(sid, persist=True)
            recs = db.get_recommendations(sid, status="pending", db_path=test_db)
            norm_recs = [r for r in recs if r["concept_id"] == norm_id]
            self.assertTrue(norm_recs)
            self.assertEqual(norm_recs[0]["recommendation_type"], "revise_prerequisite")
            self.assertEqual(norm_recs[0]["prerequisite_concept_id"], fd_id)

            rid = norm_recs[0]["recommendation_id"]
            self.assertTrue(db.start_recommendation(sid, rid, db_path=test_db))
            new_due = (datetime.now(timezone.utc).date() + timedelta(days=3)).isoformat()
            self.assertTrue(db.reschedule_recommendation(sid, rid, new_due, db_path=test_db))
            db.mark_recommendation_completed(sid, rid, activity_type="revise_prerequisite", notes="Done", pre_accuracy=0.0, post_accuracy=1.0, db_path=test_db)
            self.assertGreaterEqual(len(db.get_revision_history(sid, db_path=test_db)), 1)

    def test_search_normalization_and_alias_matching(self) -> None:
        self.assertEqual(normalize_query("  3NF   normal  "), "3nf normal")
        self.assertTrue(matches_query("  acid ", "Transactions and ACID"))
        with tempfile.TemporaryDirectory() as td:
            test_db = Path(td) / "search.db"
            seed_database(db_path=test_db)
            concepts = db.get_concepts(db_path=test_db)
            self.assertTrue(any(c["concept_name"] == "Normalization" for c in search_concepts(concepts, "  BCNF ")))
            self.assertTrue(any(c["concept_name"] == "Stacks" for c in search_concepts(concepts, "lifo")))
            self.assertEqual(search_concepts(concepts, "nonexistent_xyz_concept"), [])
            self.assertEqual(len(search_records(concepts, "dbms", ["subject_name"])), 7)


class TestStudentOnlyStreamlitUI(unittest.TestCase):
    def test_all_student_pages_and_exact_10_item_sidebar(self) -> None:
        from streamlit.testing.v1 import AppTest

        seed_database()
        at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=25)
        at.run()
        self.assertFalse(at.exception)

        # Public pages render without Teacher or Project Information references
        for pub_page in ("Landing", "Login", "Register"):
            at.session_state["nav_page"] = pub_page
            at.run()
            self.assertFalse(at.exception, msg=f"Error on {pub_page}: {at.exception}")
            all_labels = [b.label for b in at.button]
            self.assertFalse(any("Project Information" in lbl for lbl in all_labels))
            self.assertFalse(any("Teacher" in lbl for lbl in all_labels))

        # Verify exact 10 sidebar items for authenticated student
        demo_student = db.authenticate_user("demo_student", "Student@123")
        self.assertIsNotNone(demo_student)

        expected_pages = [
            "Student Dashboard",
            "Subject & Concept Explorer",
            "Quiz",
            "Performance Prediction",
            "Revision Planner",
            "Learning Recovery",
            "Concept Dependency Graph",
            "My Profile",
            "Settings",
        ]
        expected_sidebar_keys = [f"snav_{p}" for p in expected_pages] + ["sidebar_logout_btn"]

        for page in expected_pages:
            at.session_state["user"] = demo_student
            at.session_state["nav_page"] = page
            at.run()
            self.assertFalse(at.exception, msg=f"Exception on {page}: {at.exception}")
            sidebar_btns = [b.key for b in at.sidebar.button]
            self.assertEqual(sidebar_btns, expected_sidebar_keys, msg=f"Unexpected sidebar on {page}: {sidebar_btns}")

        # Removed pages redirect safely to Student Dashboard
        for removed in ("Teacher Dashboard", "Project Information"):
            at.session_state["user"] = demo_student
            at.session_state["nav_page"] = removed
            at.run()
            self.assertFalse(at.exception)
            self.assertEqual(at.session_state["nav_page"], "Student Dashboard")

    def test_show_password_alignment_and_student_registration_login_flow(self) -> None:
        from streamlit.testing.v1 import AppTest

        with tempfile.TemporaryDirectory() as td:
            isolated_db = Path(td) / "e2e_student_ui.db"
            seed_database(db_path=isolated_db)

            with patch.object(config, "DB_PATH", isolated_db):
                # --- REGISTRATION PAGE: Exact field ordering & independent Show Password toggles ---
                at = AppTest.from_file(str(PROJECT_ROOT / "app.py"), default_timeout=25)
                at.session_state["nav_page"] = "Register"
                at.run()
                self.assertFalse(at.exception)

                # No role selector exists on student-only registration
                self.assertEqual(len(at.radio), 0)

                # Confirm password fields default to hidden
                pw1_w = [t for t in at.text_input if t.key == "reg_pw1"][0]
                pw2_w = [t for t in at.text_input if t.key == "reg_pw2"][0]
                self.assertEqual(pw1_w.proto.type, 1)  # PASSWORD
                self.assertEqual(pw2_w.proto.type, 1)  # PASSWORD

                # Fill details & verify toggling Show Password does NOT erase other fields and works independently
                [t for t in at.text_input if t.key == "reg_full_name"][0].set_value("Meera Joshi")
                [t for t in at.text_input if t.key == "reg_email"][0].set_value("meera.joshi@uni.edu")
                [t for t in at.text_input if t.key == "reg_pw1"][0].set_value("StudentPass1!")
                [t for t in at.text_input if t.key == "reg_pw2"][0].set_value("StudentPass1!")
                [c for c in at.checkbox if c.key == "reg_show_pw"][0].set_value(True).run()

                self.assertEqual([t for t in at.text_input if t.key == "reg_pw1"][0].proto.type, 0)  # DEFAULT (visible)
                self.assertEqual([t for t in at.text_input if t.key == "reg_pw2"][0].proto.type, 1)  # still hidden!
                self.assertEqual([t for t in at.text_input if t.key == "reg_full_name"][0].value, "Meera Joshi")
                self.assertEqual([t for t in at.text_input if t.key == "reg_email"][0].value, "meera.joshi@uni.edu")

                # Toggle Show Confirm Password independently
                [c for c in at.checkbox if c.key == "reg_show_cpw"][0].set_value(True).run()
                self.assertEqual([t for t in at.text_input if t.key == "reg_pw2"][0].proto.type, 0)  # visible

                # Submit registration & verify SQLite persistence with role='student'
                [b for b in at.button if b.key == "reg_submit_btn"][0].click().run()
                self.assertFalse(at.exception)
                self.assertEqual(at.session_state["nav_page"], "Login")

                created = db.authenticate_user("meera.joshi@uni.edu", "StudentPass1!", db_path=isolated_db)
                self.assertIsNotNone(created)
                self.assertEqual(created["role"], "student")

                # --- LOGIN PAGE: Show Password toggle & Login to Student Dashboard ---
                self.assertEqual([t for t in at.text_input if t.key == "login_password_input"][0].proto.type, 1)
                [t for t in at.text_input if t.key == "login_email_input"][0].set_value("meera.joshi@uni.edu")
                [t for t in at.text_input if t.key == "login_password_input"][0].set_value("StudentPass1!")
                [c for c in at.checkbox if c.key == "login_show_pw"][0].set_value(True).run()
                self.assertEqual([t for t in at.text_input if t.key == "login_password_input"][0].proto.type, 0)
                self.assertEqual([t for t in at.text_input if t.key == "login_email_input"][0].value, "meera.joshi@uni.edu")

                [b for b in at.button if b.key == "login_submit_btn"][0].click().run()
                self.assertFalse(at.exception)
                self.assertEqual(at.session_state["nav_page"], "Student Dashboard")
                self.assertEqual(at.session_state["user"]["email"], "meera.joshi@uni.edu")


if __name__ == "__main__":
    unittest.main()
