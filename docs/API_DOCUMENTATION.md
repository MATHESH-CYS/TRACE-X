# CyberTrace AI — API Documentation (`/api/v1`)

All endpoints return JSON (except PDF downloads) and use the standardized error envelope:
```json
{ "error": { "code": "NOT_FOUND", "message": "Case not found", "details": null } }
```

## Health & Authentication
- `GET /api/v1/health` — Returns API liveness and PostgreSQL (`SELECT 1`) connectivity (`200 OK` or `503 Service Unavailable`).
- `POST /api/v1/auth/register` — Registers a user (`username`, `email`, `password`, optional `role`: `investigator` | `analyst` | `admin` if first admin). Hashes password with Argon2id, returns JWT `access_token`.
- `POST /api/v1/auth/login` — Authenticates credentials and returns JWT `access_token`.
- `GET /api/v1/auth/me` — Requires `Authorization: Bearer <token>`, returns current user profile.

## Cases
- `GET /api/v1/cases` — Lists cases scoped to user (`?status=`, `?search=`).
- `POST /api/v1/cases` — Creates a case (`title`, optional `case_number`, `description`, `status`, `priority`, `lead_investigator`).
- `GET /api/v1/cases/{case_id}` — Retrieves case details (UUID validated, case-isolated).
- `PATCH /api/v1/cases/{case_id}` — Updates case metadata/status.
- `POST /api/v1/cases/{case_id}/archive` — Archives a case.

## Evidence & Integrity
- `POST /api/v1/cases/{case_id}/evidence` — Multipart upload (`files`), validates filename safety, extension (`txt`, `log`, `csv`, `json`, `eml`, `pdf`, `xlsx`), size, and structure; stores unmodified bytes and records SHA-256.
- `GET /api/v1/cases/{case_id}/evidence` — Lists case evidence (`?file_type=`).
- `GET /api/v1/evidence/{evidence_id}` — Retrieves evidence metadata & duplicate-hash cross-references.
- `GET /api/v1/evidence/{evidence_id}/integrity` — Recomputes SHA-256 in read-only mode against stored bytes.

## Forensic Analysis, Correlation, Timeline, Graph, Findings & Reports
- `POST /api/v1/cases/{case_id}/analysis-runs` — Executes deterministic parsing, entity extraction/normalization, cross-source correlation, timeline reconstruction, and `R001`–`R005` detection.
- `GET /api/v1/cases/{case_id}/analysis-runs` / `GET /api/v1/analysis-runs/{analysis_run_id}`
- `GET /api/v1/cases/{case_id}/entities` / `GET /api/v1/evidence/{evidence_id}/records`
- `GET /api/v1/cases/{case_id}/correlations` / `GET /api/v1/cases/{case_id}/correlations/summary` / `GET /api/v1/cases/{case_id}/entities/{entity_id}/related`
- `GET /api/v1/cases/{case_id}/timeline` / `GET /api/v1/cases/{case_id}/events`
- `GET /api/v1/cases/{case_id}/findings` / `GET /api/v1/cases/{case_id}/findings/{finding_id}`
- `GET /api/v1/cases/{case_id}/graph`
- `GET /api/v1/cases/{case_id}/report` (`?download=true`) / `GET /api/v1/cases/{case_id}/report/preview` / `POST /api/v1/cases/{case_id}/report/generate`

## AI Assistance (Optional, Evidence-Grounded)
- `GET /api/v1/ai/health` — Checks `GemmaProvider` availability.
- `POST /api/v1/cases/{case_id}/ai-analyze` — Runs prompt-fenced, citation-validated analysis via Gemma 4 12B.
- `GET /api/v1/cases/{case_id}/ai-analyses` — Lists recorded AI analyses for the case.
