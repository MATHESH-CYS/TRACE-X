-- CyberTrace AI — Auth, RBAC, Case Isolation, Audit Logs, and AI Analyses (PostgreSQL)

CREATE TABLE IF NOT EXISTS roles (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL UNIQUE,
    description TEXT NOT NULL
);

INSERT INTO roles (id, name, description) VALUES
    ('role-admin', 'admin', 'Platform administrator with full system and case access'),
    ('role-investigator', 'investigator', 'Digital forensics investigator with case read/write access'),
    ('role-analyst', 'analyst', 'Read-only or triage analyst assigned to specific cases')
ON CONFLICT (id) DO NOTHING;

CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY NOT NULL,
    username TEXT NOT NULL UNIQUE,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role_id TEXT NOT NULL REFERENCES roles(id),
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_users_username ON users(username);
CREATE INDEX IF NOT EXISTS idx_users_email ON users(email);

CREATE TABLE IF NOT EXISTS case_members (
    id TEXT PRIMARY KEY NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    access_level TEXT NOT NULL DEFAULT 'owner',
    assigned_at TIMESTAMPTZ NOT NULL,
    UNIQUE(case_id, user_id)
);
CREATE INDEX IF NOT EXISTS idx_case_members_case ON case_members(case_id);
CREATE INDEX IF NOT EXISTS idx_case_members_user ON case_members(user_id);

CREATE TABLE IF NOT EXISTS audit_logs (
    id TEXT PRIMARY KEY NOT NULL,
    user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
    case_id TEXT REFERENCES cases(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    resource_type TEXT NOT NULL,
    resource_id TEXT,
    details_json TEXT NOT NULL DEFAULT '{}',
    ip_address TEXT,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_audit_logs_case ON audit_logs(case_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_user ON audit_logs(user_id);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at);

CREATE TABLE IF NOT EXISTS ai_analyses (
    id TEXT PRIMARY KEY NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    analysis_run_id TEXT REFERENCES analysis_runs(id) ON DELETE SET NULL,
    task_type TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT,
    prompt_summary TEXT NOT NULL,
    response_json TEXT NOT NULL,
    cited_evidence_ids TEXT NOT NULL DEFAULT '[]',
    validation_status TEXT NOT NULL,
    validation_notes TEXT,
    created_by TEXT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_ai_analyses_case ON ai_analyses(case_id);
