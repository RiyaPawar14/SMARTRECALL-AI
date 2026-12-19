PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS students (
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

CREATE TABLE IF NOT EXISTS user_preferences (
    student_id INTEGER PRIMARY KEY,
    theme TEXT NOT NULL DEFAULT 'light' CHECK (theme IN ('light', 'slate', 'compact')),
    email_notifications INTEGER NOT NULL DEFAULT 1 CHECK (email_notifications IN (0, 1)),
    high_risk_alerts INTEGER NOT NULL DEFAULT 1 CHECK (high_risk_alerts IN (0, 1)),
    revision_reminders INTEGER NOT NULL DEFAULT 1 CHECK (revision_reminders IN (0, 1)),
    daily_goal_questions INTEGER NOT NULL DEFAULT 10,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS user_sessions (
    session_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    token_hash TEXT NOT NULL UNIQUE,
    expires_at TEXT NOT NULL,
    revoked INTEGER NOT NULL DEFAULT 0 CHECK (revoked IN (0, 1)),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS subjects (
    subject_id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL DEFAULT '',
    icon TEXT NOT NULL DEFAULT '📘',
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS concepts (
    concept_id INTEGER PRIMARY KEY AUTOINCREMENT,
    subject_id INTEGER NOT NULL,
    concept_name TEXT NOT NULL,
    aliases TEXT NOT NULL DEFAULT '',
    description TEXT NOT NULL,
    learning_explanation TEXT NOT NULL,
    difficulty_level REAL NOT NULL DEFAULT 0.70,
    estimated_minutes INTEGER NOT NULL DEFAULT 20,
    display_order INTEGER NOT NULL DEFAULT 1,
    is_custom INTEGER NOT NULL DEFAULT 0 CHECK (is_custom IN (0, 1)),
    created_by INTEGER,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (subject_id) REFERENCES subjects(subject_id) ON DELETE CASCADE,
    FOREIGN KEY (created_by) REFERENCES students(student_id) ON DELETE SET NULL,
    UNIQUE (subject_id, concept_name)
);

CREATE TABLE IF NOT EXISTS questions (
    question_id INTEGER PRIMARY KEY AUTOINCREMENT,
    concept_id INTEGER NOT NULL,
    question_text TEXT NOT NULL,
    option_a TEXT NOT NULL,
    option_b TEXT NOT NULL,
    option_c TEXT NOT NULL,
    option_d TEXT NOT NULL,
    correct_option TEXT NOT NULL CHECK (correct_option IN ('A', 'B', 'C', 'D')),
    explanation TEXT NOT NULL DEFAULT '',
    difficulty TEXT NOT NULL DEFAULT 'Medium' CHECK (difficulty IN ('Easy', 'Medium', 'Hard')),
    is_recovery INTEGER NOT NULL DEFAULT 0 CHECK (is_recovery IN (0, 1)),
    FOREIGN KEY (concept_id) REFERENCES concepts(concept_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS quiz_sessions (
    quiz_session_id TEXT PRIMARY KEY,
    student_id INTEGER NOT NULL,
    subject_id INTEGER,
    concept_id INTEGER,
    quiz_type TEXT NOT NULL DEFAULT 'standard' CHECK (quiz_type IN ('standard', 'practice', 'recovery')),
    total_questions INTEGER NOT NULL,
    correct_count INTEGER NOT NULL,
    score_pct REAL NOT NULL,
    duration_sec REAL NOT NULL,
    submitted_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS quiz_attempts (
    attempt_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    concept_id INTEGER NOT NULL,
    question_id INTEGER NOT NULL,
    quiz_session_id TEXT,
    selected_option TEXT NOT NULL CHECK (selected_option IN ('A', 'B', 'C', 'D')),
    is_correct INTEGER NOT NULL CHECK (is_correct IN (0, 1)),
    attempt_number INTEGER NOT NULL DEFAULT 1,
    hint_count INTEGER NOT NULL DEFAULT 0,
    response_time_ms INTEGER NOT NULL DEFAULT 15000,
    quiz_type TEXT NOT NULL DEFAULT 'standard' CHECK (quiz_type IN ('standard', 'practice', 'recovery')),
    attempted_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (concept_id) REFERENCES concepts(concept_id) ON DELETE CASCADE,
    FOREIGN KEY (question_id) REFERENCES questions(question_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS concept_dependencies (
    dependency_id INTEGER PRIMARY KEY AUTOINCREMENT,
    concept_id INTEGER NOT NULL,
    prerequisite_concept_id INTEGER NOT NULL,
    weight REAL NOT NULL DEFAULT 1.0,
    FOREIGN KEY (concept_id) REFERENCES concepts(concept_id) ON DELETE CASCADE,
    FOREIGN KEY (prerequisite_concept_id) REFERENCES concepts(concept_id) ON DELETE CASCADE,
    UNIQUE (concept_id, prerequisite_concept_id),
    CHECK (concept_id != prerequisite_concept_id)
);

CREATE TABLE IF NOT EXISTS predictions (
    prediction_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    concept_id INTEGER NOT NULL,
    predicted_probability REAL NOT NULL,
    risk_level TEXT NOT NULL CHECK (risk_level IN ('LOW RISK', 'MEDIUM RISK', 'HIGH RISK')),
    historical_accuracy REAL,
    attempt_count INTEGER NOT NULL DEFAULT 0,
    model_source TEXT NOT NULL DEFAULT 'RandomForestClassifier',
    predicted_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (concept_id) REFERENCES concepts(concept_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS recommendations (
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

CREATE TABLE IF NOT EXISTS revision_history (
    revision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL,
    concept_id INTEGER NOT NULL,
    recommendation_id INTEGER,
    activity_type TEXT NOT NULL,
    notes TEXT NOT NULL DEFAULT '',
    pre_accuracy REAL,
    post_accuracy REAL,
    status TEXT NOT NULL DEFAULT 'completed' CHECK (status IN ('pending', 'completed')),
    completed_at TEXT NOT NULL DEFAULT (datetime('now')),
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (student_id) REFERENCES students(student_id) ON DELETE CASCADE,
    FOREIGN KEY (concept_id) REFERENCES concepts(concept_id) ON DELETE CASCADE,
    FOREIGN KEY (recommendation_id) REFERENCES recommendations(recommendation_id) ON DELETE SET NULL
);

CREATE INDEX IF NOT EXISTS idx_quiz_attempts_student ON quiz_attempts(student_id, concept_id, attempted_at);
CREATE INDEX IF NOT EXISTS idx_quiz_attempts_session ON quiz_attempts(quiz_session_id);
CREATE INDEX IF NOT EXISTS idx_predictions_student ON predictions(student_id, concept_id, predicted_at);
CREATE INDEX IF NOT EXISTS idx_recommendations_student ON recommendations(student_id, status, priority);
CREATE INDEX IF NOT EXISTS idx_revision_student ON revision_history(student_id, concept_id);
CREATE INDEX IF NOT EXISTS idx_user_sessions_token ON user_sessions(token_hash);
