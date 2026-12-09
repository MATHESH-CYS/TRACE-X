# CyberTrace AI — Testing Strategy

## 1. Objectives

Ensure every implemented slice is verified automatically against real contracts before advancing milestones:
- Backend API endpoints, validation rules, error handling, and SQLite persistence work reliably.
- Frontend API service layer (`api.js`, `caseService.js`) integrates cleanly with `/api/v1` endpoints.
- Production frontend builds succeed without syntax or import errors.

## 2. Milestone 1 Test Scope

### Backend (`pytest` + FastAPI `TestClient`)
Located in `backend/tests/`:
1. **Health Endpoint**: `GET /api/v1/health` returns HTTP `200`, `status: "healthy"`, and `database: "connected"`.
2. **Database Connectivity**: Direct SQLAlchemy session executes `SELECT 1` cleanly against isolated test SQLite database.
3. **Case Creation**: `POST /api/v1/cases` creates a case, generates a valid UUID and UTC timestamps, persists to SQLite, and returns HTTP `201`. Duplicate `case_number` returns `409`; invalid payload returns `422`.
4. **Case Listing**: `GET /api/v1/cases` returns newly created cases and supports filtering.
5. **Case Lookup**: `GET /api/v1/cases/{case_id}` returns the matching case (`200`).
6. **Invalid Case Lookup**: Non-existent UUID returns `404` with structured error JSON; malformed UUID returns `422`.

### Frontend (`vitest`)
Located in `frontend/src/`:
1. **Centralized API Client & Service Integration**: Verify `api.js` configuration (`VITE_API_BASE_URL` / timeout / headers), `caseService.js` calls, and `evidenceService.js` multipart `FormData` upload & integrity endpoints.
2. **Production Build Verification**: `npm run build` succeeds cleanly.
3. **Live Smoke Verification**: Start FastAPI (`uvicorn`) and Vite dev server, verify `/docs`, create a case, upload the 4 sample evidence files, confirm SQLite records & physical files in `storage/`, and verify SHA-256 integrity.

## 3. Milestone 2 Test Scope (Evidence Upload & Integrity)

### Backend (`pytest` in `backend/tests/test_evidence.py`)
1. **Multiple File Upload**: Simultaneous `TXT`, `LOG`, `CSV`, and `JSON` ingestion stores unmodified bytes in isolated storage and records accurate SHA-256 digests.
2. **Partial Batch Resilience**: Disallowed or malformed files fail per-file without discarding valid files uploaded in the same request.
3. **Invalid Extension & Content**: `.exe`, malformed `.json`, and invalid UTF-8/CSV payloads return structured per-file errors.
4. **Oversized & Empty Files**: Rejects 0-byte uploads (`EMPTY_FILE`) and files exceeding `MAX_EVIDENCE_FILE_SIZE_BYTES` (`FILE_TOO_LARGE`).
5. **Missing Case**: Uploading or listing evidence against a non-existent case UUID returns `404`.
6. **Duplicate Hash Preservation**: Uploading identical content twice preserves both records and flags `duplicate_detected` / `is_duplicate_hash`.
7. **Invalid Filename / Path Traversal**: Rejects `..`, `/`, `\`, `:`, null bytes, and leading-dot empty stems (`INVALID_FILENAME`).
8. **Retrieval & Integrity Re-verification**: `GET /api/v1/evidence/{evidence_id}` and `/integrity` confirm stored hash matches disk and detect disk tampering (`mismatch`).

## 4. Milestone 3 Test Scope (Parsing & Entity Extraction)

### Backend (`pytest` in `backend/tests/test_analysis_and_entities.py`)
1. **All Entity Types & Normalization**: Validates `EMAIL` (case-insensitive), `IP` (`ipaddress` IPv4/IPv6), `URL` (`urllib.parse`), conservative `PHONE`, and configurable `TRANSACTION_ID`.
2. **Invalid & Noisy Value Rejection**: Rejects malformed IPs (`999.1.1.1`), version numbers (`v1.2.3.4`), ISO dates as phones (`2026-12-09`), bare long numbers (`98765432101234`), and invalid emails (`bad@1.2`).
3. **Cross-File Occurrence & Case Isolation**: Tracks occurrences across `LOG`, `CSV`, and `JSON` with distinct `record_locator`s and verifies entities are never shared across cases.
4. **Re-run Idempotency**: Re-running analysis creates a separate `analysis_runs` entry without duplicating `Entity` rows or inflating occurrence counts.
5. **Parser Errors, Unsupported Formats & Missing Timestamps**: Handles corrupt files (`failed_files`), unsupported extensions (`skipped_files`), and missing timestamps (`observed_timestamp: null`).
6. **Precision / Recall / F1 Evaluation**: Computes real precision, recall, and F1-score against a labelled ground-truth dataset.

## 5. Milestone 4 Test Scope (Cross-Source Correlation)

### Backend (`pytest` in `backend/tests/test_correlations.py`)
1. **Exact Multi-File Correlation**: Verifies `victim@example.test` across 3 files, `TXN-TEST-001` across 2 files, plus `IP`, `PHONE`, and `URL` normalized cross-source matching.
2. **Supporting Reference & Explanation Integrity**: Confirms `supporting_occurrence_ids`, `supporting_evidence_ids`, `source_record_references`, `relationship_occurrences`, and human-readable explanations match actual records.
3. **Type Separation & Cross-Case Isolation**: Verifies different entity types are never conflated and entities from different cases are never linked (`404` on cross-case `/related` lookup).
4. **Re-Analysis Deduplication**: Re-running analysis preserves prior run history without duplicating displayed relationships.
5. **Precision & Recall**: Computes exact relationship precision and recall against synthetic ground-truth correlations.

## 6. Milestone 5 Test Scope (Timeline & Detection)

### Backend (`pytest` in `backend/tests/test_timeline_and_findings.py`)
1. **Timestamp Handling**: Verifies ISO-8601 (`Z`, `+05:30`), RFC-2822 Email `Date:` headers, naive timestamps flagged as `AMBIGUOUS_NO_TIMEZONE` (not assumed UTC), `INVALID`, `MISSING`, and stable ordering for equal timestamps.
2. **Detection Rules `R001`–`R005`**: Verifies burst failed logins (`R001`), multi-account IP references (`R002`), transaction frequency (`R003`), outlier amount vs baseline median (`R004`), and cross-source correlation findings (`R005` as `LOW`).
3. **Anti-False-Positive Baseline**: Verifies benign activity below thresholds produces zero suspicious findings.
4. **Risk Scoring & Provenance**: Verifies non-double-counted rule contributions, 0–100 cap, and `supporting_record_references` provenance via `GET /findings/{finding_id}`.

## 7. Milestone 6 Test Scope (Relationship Graph & Traceable Reports)

### Backend (`pytest` in `backend/tests/test_graph_and_reports.py`)
1. **Graph Correctness & Isolation**: Verifies NetworkX nodes (`EVIDENCE_FILE`, `EMAIL`, `PHONE`, `IP`, `URL`, `TRANSACTION_ID`), traceable edges (`APPEARS_IN`, `SHARES_ENTITY`, `ASSOCIATED_THROUGH_RECORD`), node-type filters, empty graph state, and zero cross-case contamination.
2. **PDF Generation & Completeness**: Generates a real ReportLab PDF, extracts text across pages via `pypdf`, and verifies case ID, run ID, SHA-256 digests, entities, findings (`R001`, `R004`), supporting locators, analyst notes, `Not Available` fallback for missing fields, and page numbers.
3. **Download & Overview Endpoints**: Verifies `GET /report`, `GET /report?download=true`, `GET /report/preview`, and `POST /report/generate` headers (`Content-Type: application/pdf`, `Content-Disposition`).

## 8. Milestone 7 Test Scope (Security, E2E Journey & Benchmarks)

### Backend (`pytest` in `backend/tests/test_security_and_e2e.py`)
1. **Security & Sanitization**: Verifies malicious HTML/XSS payloads (`<script>`, `onerror`, `&`), untrusted internal/external URLs (`169.254.169.254`) remain passive, error responses never leak tracebacks/paths/secrets, and cross-case access returns empty sets or `404`.
2. **17-Step Complete User Journey**: Exercises health check, case creation, multi-file upload, integrity verification, analysis run, entity/occurrence inspection, correlation, timeline, findings, NetworkX graph, and ReportLab PDF download & verification end-to-end.
3. **Controlled Performance Benchmarks**: Recorded real timings and known issues in `docs/QA_FINAL_REPORT.md`.

## 9. Milestone 8.1 Test Scope (Public Datasets, NLP Evaluation & Isolation Forest)

### Backend (`pytest` in `backend/tests/test_research_milestone81.py`)
1. **Dataset Catalog & All Six Processors**: Verifies manifest sync (`loghub_openssh`, `cert_insider_r42`, `enron_emails`, `paysim`, `cic_ids2017`, `phishing_corpus`), processing of representative samples, `source_record_ref` preservation, passive indicator extraction, syslog/RFC-2822 timestamp parsing, invalid/corrupt record counting, and re-run deduplication.
2. **Gated Raw Datasets & Isolation**: Confirms missing raw files return `422` with `manual_download_instructions` without auto-downloading, and confirms processed dataset records never populate `cases` or `entities`.
3. **NLP Registry, Unavailability & Malformed Output Guard**: Verifies honest `unavailable` status when `spacy` / `transformers` are not installed, real Precision/Recall/F1 metrics on `deterministic_baseline` (`7` TP, `0` FP on indicator subset; incomplete recall across `PERSON`/`ORGANIZATION`/`LOCATION`), and rejection of malformed external model outputs (`malformed_outputs_rejected`).
4. **Isolation Forest Anomaly Experiments**: Verifies median imputation (`missing_values_imputed=1`), z-score normalization, labelled synthetic metrics on `paysim_transactions` and `openssh_logins`, `is_research_only=true`, and non-probability disclaimer.

### Frontend (`vitest` in `frontend/src/services/researchService.test.js`)
1. Verifies `/research/datasets`, `/research/datasets/{id}/process`, `/research/models`, `/research/evaluate-nlp`, and `/research/experiments/isolation-forest` requests use the centralized Axios client cleanly.
