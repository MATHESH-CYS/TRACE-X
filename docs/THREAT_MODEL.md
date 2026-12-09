# CyberTrace AI — Threat Model & Security Controls

## 1. Security Posture

CyberTrace AI processes potentially sensitive forensic case metadata and, in future milestones, untrusted digital evidence artifacts. Even in Milestone 1, strict security boundaries are enforced by default.

## 2. STRIDE Threat Analysis & Mitigations

| Threat | Vector | Mitigation in Milestone 1 |
| :--- | :--- | :--- |
| **Information Disclosure** | SQLite DB file or `storage/` exposed via static web server | SQLite DB (`backend/*.db`) and `storage/` are outside `frontend/public/` and never mounted as FastAPI static routes. `.gitignore` excludes `*.db` and `storage/*`. |
| **Information Disclosure** | Stack traces or internal SQL errors leaked in HTTP 500 responses | Centralized FastAPI exception handlers return sanitized JSON error payloads without tracebacks. |
| **Cross-Origin Abuse (CSRF/CORS)** | Wildcard `*` CORS allowing arbitrary websites to query local API | Explicit localhost-only `CORS_ORIGINS` (`http://localhost:5173`, `http://127.0.0.1:5173`) configured via environment settings. |
| **Injection / Malformed Input** | Invalid UUIDs, oversized strings, or SQL injection | SQLAlchemy parameterized ORM queries + strict Pydantic v2 validation (`uuid.UUID`, length bounds, enum literals). |
| **Secret Leakage** | `.env` files or API keys committed to git | `.env.example` templates only; `.env` and `.env.*` excluded in `.gitignore`. |
| **Future Evidence Path Traversal** | Malicious filenames on evidence upload (Milestone 2) | Planned mitigation: UUID-named storage blobs in isolated `storage/` directory, never trusting client filenames as filesystem paths. |

## 3. Configuration Hygiene

- Backend reads settings via `pydantic-settings` from `backend/.env` with safe local defaults.
- Frontend reads `VITE_API_BASE_URL` from `frontend/.env`.
- Production deployments must override `CORS_ORIGINS` and `DATABASE_URL` explicitly.
