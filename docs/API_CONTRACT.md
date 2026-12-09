# CyberTrace AI — API Contract (`/api/v1`)

## 1. Conventions

- **Base Prefix**: `/api/v1`
- **Content-Type**: `application/json`
- **Identifiers**: UUID v4 strings
- **Timestamps**: ISO-8601 UTC strings (e.g., `2026-12-09T05:30:00Z`)
- **Error Format**: Centralized exception handlers return structured JSON without stack traces:
  ```json
  {
    "error": {
      "code": "NOT_FOUND",
      "message": "Case not found",
      "details": null
    }
  }
  ```

## 2. Implemented Endpoints (Milestone 1)

### 2.1 Health Check
`GET /api/v1/health`

Verifies API process liveness and SQLite database connectivity (`SELECT 1`).

- **Response `200 OK`**:
  ```json
  {
    "status": "healthy",
    "service": "CyberTrace AI API",
    "version": "0.1.0",
    "database": "connected",
    "timestamp": "2026-12-09T05:30:00Z"
  }
  ```
- **Response `503 Service Unavailable`** (if DB check fails):
  ```json
  {
    "status": "degraded",
    "service": "CyberTrace AI API",
    "version": "0.1.0",
    "database": "disconnected",
    "timestamp": "2026-12-09T05:30:00Z"
  }
  ```

### 2.2 List Cases
`GET /api/v1/cases`

Returns persisted investigation cases ordered by `created_at` descending. Supports optional query parameters `status` and `search`.

- **Response `200 OK`**:
  ```json
  {
    "items": [
      {
        "id": "550e8400-e29b-41d4-a716-446655440000",
        "case_number": "CT-2026-001",
        "title": "Suspicious Workstation Exfiltration",
        "description": "Initial triage of outbound DNS tunneling alerts.",
        "status": "open",
        "priority": "high",
        "lead_investigator": "A. Mercer",
        "created_at": "2026-12-09T05:30:00Z",
        "updated_at": "2026-12-09T05:30:00Z"
      }
    ],
    "total": 1
  }
  ```

### 2.3 Create Case
`POST /api/v1/cases`

Creates a new investigation case in SQLite. If `case_number` is omitted, the backend generates a unique reference code.

- **Request Body**:
  ```json
  {
    "title": "Suspicious Workstation Exfiltration",
    "case_number": "CT-2026-001",
    "description": "Initial triage of outbound DNS tunneling alerts.",
    "status": "open",
    "priority": "high",
    "lead_investigator": "A. Mercer"
  }
  ```
- **Validation Rules**:
  - `title`: required, 3–200 chars
  - `status`: `open | active | in_review | closed | archived` (default `open`)
  - `priority`: `low | medium | high | critical` (default `medium`)
  - `case_number`: optional, unique if provided
- **Response `201 Created`**: Returns the created `CaseResponse` object.
- **Response `409 Conflict`**: Duplicate `case_number`.
- **Response `422 Unprocessable Entity`**: Validation error.

### 2.4 Get Case by ID
`GET /api/v1/cases/{case_id}`

Fetches a single investigation case by UUID.

- **Path Parameter**: `case_id` (UUID v4)
- **Response `200 OK`**: `CaseResponse` object.
- **Response `404 Not Found`**: Case does not exist.
- **Response `422 Unprocessable Entity`**: Malformed UUID path parameter.

## 3. Implemented Endpoints (Milestone 2 — Evidence & Integrity)

### 3.1 Multi-File Evidence Upload
`POST /api/v1/cases/{case_id}/evidence`

Accepts `multipart/form-data` with one or more `files` parts. Each file is validated independently for filename/path safety, allowed extension (`txt`, `log`, `csv`, `json`), bounded size, and readable text/CSV/JSON structure. Valid files are saved unmodified under a UUID-named path inside `STORAGE_DIR` (outside `frontend/public/`), hashed with SHA-256, and persisted in `evidence_items`. Duplicate SHA-256 hashes are preserved as separate records and flagged.

- **Response `200 OK`**:
  ```json
  {
    "case_id": "550e8400-e29b-41d4-a716-446655440000",
    "total_files": 2,
    "uploaded_count": 1,
    "failed_count": 1,
    "results": [
      {
        "filename": "auth.log",
        "status": "uploaded",
        "message": "Evidence stored and SHA-256 verified.",
        "error_code": null,
        "duplicate_detected": false,
        "matching_evidence_ids": [],
        "evidence": {
          "id": "a1b2c3d4-e5f6-4789-9012-abcdef123456",
          "case_id": "550e8400-e29b-41d4-a716-446655440000",
          "original_filename": "auth.log",
          "stored_filename": "a1b2c3d4-e5f6-4789-9012-abcdef123456.log",
          "storage_path": "evidence/550e8400-e29b-41d4-a716-446655440000/a1b2c3d4-e5f6-4789-9012-abcdef123456.log",
          "file_type": "log",
          "mime_type": "text/plain",
          "file_size": 256,
          "sha256_hash": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
          "processing_status": "stored",
          "is_duplicate_hash": false,
          "duplicate_of_ids": [],
          "uploaded_at": "2026-12-09T06:30:00Z"
        }
      },
      {
        "filename": "payload.exe",
        "status": "failed",
        "message": "Unsupported file extension '.exe'. Allowed formats: CSV, JSON, LOG, TXT.",
        "error_code": "INVALID_EXTENSION",
        "duplicate_detected": false,
        "matching_evidence_ids": [],
        "evidence": null
      }
    ]
  }
  ```
- **Response `404 Not Found`**: Case does not exist.

### 3.2 List Case Evidence
`GET /api/v1/cases/{case_id}/evidence`

Returns evidence inventory for a case ordered newest-first, with optional `?file_type=txt|log|csv|json` query filter.

- **Response `200 OK`**: `{ "items": [EvidenceResponse...], "total": 1 }`
- **Response `404 Not Found`**: Case does not exist.

### 3.3 Get Evidence Metadata
`GET /api/v1/evidence/{evidence_id}`

Returns metadata, provenance, and duplicate-hash cross-references for a single evidence item.

- **Response `200 OK`**: `EvidenceResponse`
- **Response `404 Not Found`**: Evidence item does not exist.

### 3.4 Verify Evidence Integrity
`GET /api/v1/evidence/{evidence_id}/integrity`

Recomputes SHA-256 on the stored file in read-only streaming mode and compares against the recorded digest and byte size.

- **Response `200 OK`**:
  ```json
  {
    "evidence_id": "a1b2c3d4-e5f6-4789-9012-abcdef123456",
    "case_id": "550e8400-e29b-41d4-a716-446655440000",
    "original_filename": "auth.log",
    "recorded_sha256": "...",
    "computed_sha256": "...",
    "file_exists": true,
    "integrity_status": "verified",
    "recorded_size": 256,
    "actual_size": 256,
    "checked_at": "2026-12-09T06:35:00Z"
  }
  ```

## 4. Implemented Endpoints (Milestone 3 — Parsing & Entity Extraction)

### Record Locator Conventions
- **TXT / LOG**: `line:{line_number}` (1-based, e.g., `line:3`)
- **CSV**: `row:{row_number}:field:{field_name}` (header is row 1, data starts at row 2, e.g., `row:2:field:src_ip`)
- **JSON**: RFC-style JSONPath with array index (e.g., `$.alerts[0].indicator`)

### 4.1 Trigger Case Analysis Run
`POST /api/v1/cases/{case_id}/analysis-runs`

Executes the pipeline across all uploaded evidence files in the case, returning `201 Created` with `AnalysisRunResponse` including `processed_files`, `skipped_files`, `failed_files`, `records_created`, `entities_extracted`, `occurrences_created`, and per-file `file_results`.

### 4.2 List Case Analysis Runs
`GET /api/v1/cases/{case_id}/analysis-runs`

Returns analysis runs for the case ordered newest-first.

### 4.3 Get Analysis Run by ID
`GET /api/v1/analysis-runs/{analysis_run_id}`

Returns summary counts and per-file outcomes for a single run (`404` if missing).

### 4.4 List Extracted Entities for Case
`GET /api/v1/cases/{case_id}/entities`

Supports optional `?entity_type=EMAIL|PHONE|IP|URL|TRANSACTION_ID`, `?search=`, and `?analysis_run_id=` query parameters. Defaults to the latest analysis run so re-runs never inflate occurrence counts.

### 4.5 List Unified Evidence Records
`GET /api/v1/evidence/{evidence_id}/records`

Returns Unified Evidence Records generated for an evidence file (`?analysis_run_id=` optional, defaults to latest parsed run).

## 5. Implemented Endpoints (Milestone 4 — Cross-Source Evidence Correlation)

### 5.1 List Case Correlations
`GET /api/v1/cases/{case_id}/correlations`

Returns explainable cross-source exact normalized matches (`CROSS_SOURCE_EXACT_MATCH`) across two or more distinct evidence files in the case. Supports `?entity_type=`, `?source_file=`, `?search=`, `?sort_by=source_file_count|occurrence_count|entity_type|normalized_value`, `?sort_order=asc|desc`, and `?analysis_run_id=`.

### 5.2 Get Correlation Summary
`GET /api/v1/cases/{case_id}/correlations/summary`

Returns aggregated correlation metrics (`total_correlated_entities`, `total_relationships`, `total_entity_evidence_links`, `total_supporting_occurrences`, `distinct_source_files_involved`, `by_entity_type`, and `rules_applied`). Supports `?entity_type=`, `?source_file=`, and `?analysis_run_id=`.

### 5.3 Get Related Evidence & Co-occurring Entities
`GET /api/v1/cases/{case_id}/entities/{entity_id}/related`

Returns the target entity's cross-source correlation, its `APPEARS_IN_EVIDENCE` graph links, and other entities in the same case co-occurring in shared evidence files (`CO_OCCURS_IN_EVIDENCE`). Supports `?entity_type=`, `?source_file=`, and `?analysis_run_id=`.

## 6. Implemented Endpoints (Milestone 5 — Timeline & Pattern Detection)

### 6.1 Get Case Timeline
`GET /api/v1/cases/{case_id}/timeline`

Returns comparable UTC-normalized chronological events (`items`) alongside quality counts (`comparable_count`, `ambiguous_count`, `missing_count`, `invalid_count`) and flagged uncomparable events (`uncomparable_items`). Supports `?start_date=`, `?end_date=`, `?event_type=`, `?source_file=`, `?entity_id=`, `?include_uncomparable=true|false`, `?sort_order=asc|desc`, `?limit=`, `?offset=`, and `?analysis_run_id=`. Equal timestamps preserve source order stably.

### 6.2 List All Case Events
`GET /api/v1/cases/{case_id}/events`

Lists all extracted events (including `AMBIGUOUS_NO_TIMEZONE`, `AMBIGUOUS_FORMAT`, `INVALID`, and `MISSING` timestamp records) with `?timestamp_quality=` and pagination.

### 6.3 List Case Findings
`GET /api/v1/cases/{case_id}/findings`

Returns paginated rule-based findings (`R001`–`R005`), severity counts (`HIGH`, `MEDIUM`, `LOW`), `rules_catalog`, and a deduplicated 0–100 `risk_score_summary` (`total_score` capped at 100, unique rule contributions, explicit non-probabilistic disclaimer). Supports `?severity=`, `?rule_id=`, `?review_status=`, `?search=`, `?limit=`, `?offset=`, `?analysis_run_id=`.

### 6.4 Get Finding by ID
`GET /api/v1/cases/{case_id}/findings/{finding_id}`

Returns full finding observation, interpretation, rule metadata, and supporting original record references (`404` if missing or wrong case).

## 7. Implemented Endpoints (Milestone 6 — Relationship Graph & Reports)

### 7.1 Get Case Relationship Graph
`GET /api/v1/cases/{case_id}/graph`

Builds a case-scoped NetworkX graph from persisted evidence files, entities, occurrences, relationships, and timeline records without inventing edges. Supports `?node_types=EVIDENCE_FILE,EMAIL,PHONE,IP,URL,TRANSACTION_ID`, `?search=`, `?max_nodes=150`, and `?analysis_run_id=`. Edge types: `APPEARS_IN`, `SHARES_ENTITY`, `ASSOCIATED_THROUGH_RECORD`.

### 7.2 Get Report Overview or Download Latest PDF
`GET /api/v1/cases/{case_id}/report`

Returns generated report archive metadata (`has_generated_report`, `latest_report`, `reports`). Pass `?download=true` to stream the latest generated PDF (`application/pdf`).

### 7.3 Preview Investigation Report
`GET /api/v1/cases/{case_id}/report/preview`

Assembles the full structured investigation report payload directly from SQLite (`Not Available` for missing fields) distinguishing direct observations, computed correlations, rule-based findings, analyst notes, and optional AI commentary.

### 7.4 Generate & Download PDF Report
`POST /api/v1/cases/{case_id}/report/generate`

Accepts optional JSON body `{ "analyst_notes": "...", "analysis_run_id": "..." }`, renders a paginated ReportLab PDF saved under `storage/reports/{case_id}/`, records metadata in `reports`, and returns the downloadable PDF (`application/pdf`, `Content-Disposition: attachment; filename="CyberTrace_Report_<case_number>.pdf"`).

## 8. Implemented Endpoints (Milestone 8.1 — Research Datasets, NLP Evaluation & Anomaly Benchmarks)

All Milestone 8.1 endpoints live under `/api/v1/research` and remain strictly isolated from operational case evidence.

### 8.1 List Dataset Manifests
`GET /api/v1/research/datasets`

Syncs `datasets/manifests/*.json` into `research_dataset_manifests` and returns all 6 supported research datasets with raw/sample file availability, checksums, license terms, and `isolation_notice`.

### 8.2 Process Research or Sample Dataset
`POST /api/v1/research/datasets/{dataset_id}/process`

Accepts `{ "source_mode": "sample" | "raw", "limit": 1..5000 }`. Computes read-only SHA-256 checksums, runs the independent dataset processor, saves deduplicated normalized records with `data_origin`, and writes a summary under `datasets/processed/`. Returns `422` with `manual_download_instructions` when a raw gated file is not present locally (never auto-downloads restricted corpora).

### 8.3 List Normalized Research Records
`GET /api/v1/research/datasets/{dataset_id}/records`

Returns paginated isolated records (`?limit=`, `?offset=`) preserving `source_record_ref` and passive extracted indicators.

### 8.4 List Registered NLP & Deterministic Models
`GET /api/v1/research/models`

Lists configured models (`spacy_en_core_web_sm` default, `spacy_en_core_web_trf`, `hf_dslim_bert_base_ner`, `deterministic_baseline`) with runtime availability status, versions, and confidence non-comparability notes.

### 8.5 Run NLP Entity Evaluation Benchmark
`POST /api/v1/research/evaluate-nlp`

Accepts `{ "model_id": "...", "include_deterministic": true }`. Evaluates against `datasets/evaluation/nlp_labelled_samples.json`, rejects malformed predictions (`malformed_outputs_rejected`), computes Precision / Recall / F1 for available models, and records `unavailable` status with `null` metrics if weights/packages are absent.

### 8.6 List Recorded NLP Benchmarks
`GET /api/v1/research/benchmarks`

Returns reverse-chronological NLP benchmark history (`?limit=`).

### 8.7 Run Experimental Isolation Forest Benchmark
`POST /api/v1/research/experiments/isolation-forest`

Accepts `{ "experiment_type": "paysim_transactions" | "openssh_logins", "contamination": 0.2 }`. Applies median imputation and z-score standardization, runs `sklearn.ensemble.IsolationForest` (or deterministic pure-Python Isolation Forest when scikit-learn is absent), and returns labelled synthetic Precision / Recall / F1 / ROC-AUC with `is_research_only=true` and non-probability disclaimer.

### 8.8 List Recorded Anomaly Experiments
`GET /api/v1/research/experiments`

Returns reverse-chronological Isolation Forest experiment runs (`?limit=`).
