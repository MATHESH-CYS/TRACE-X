# CyberTrace AI — Security Design

1. **Authentication & Password Hashing**: Passwords are hashed using **Argon2id** (`argon2` crate with OS CSPRNG salt). Sessions use HMAC-SHA256 signed **JWT** tokens (`jsonwebtoken`) with configurable expiration (`JWT_EXPIRATION_HOURS`).
2. **Case-Level Data Isolation**: `ensure_case_access` verifies both case existence and `case_members` membership (or `admin` role) for every case, evidence, entity, correlation, timeline, finding, graph, report, and AI request. Unauthorized lookups return `404 Not Found` to prevent ID enumeration.
3. **Evidence Immutability & Path Traversal Prevention**: Uploaded filenames are stripped to basename and checked against `..`, `/`, and `\\`. Blobs are stored under `storage/evidence/{case_id}/{evidence_id}.{ext}` outside `frontend/public/` and hashed with SHA-256.
4. **Prompt-Injection & AI Grounding**: All evidence text sent to Gemma 4 12B is wrapped in `<UNTRUSTED_EVIDENCE_DATA>` delimiters (`build_fenced_prompt`). Model outputs are validated by `validate_and_ground_output`, rejecting any `cited_evidence_ids` that do not belong to the active case.
5. **Audit Logging**: Security-sensitive actions (`USER_REGISTER`, `USER_LOGIN`, `CASE_CREATE`, `CASE_UPDATE`, `CASE_ARCHIVE`, `EVIDENCE_UPLOAD`, `EVIDENCE_INTEGRITY_CHECK`, `ANALYSIS_RUN`, `REPORT_GENERATE`, `AI_ANALYZE`) are recorded in PostgreSQL `audit_logs`.
6. **Secret Hygiene**: All secrets (`DATABASE_URL`, `JWT_SECRET`) are loaded from environment variables; `.env` is git-ignored.
