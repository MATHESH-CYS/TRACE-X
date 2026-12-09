# CyberTrace AI — Implementation Audit

**Repository:** `https://github.com/MATHESH-CYS/TRACE-X`  
**Local Path:** `C:\Users\Surya\OneDrive\Desktop\TRACE-X`  
**Audit Date:** 2026-12-09  
**Target Architecture:** React + Vite frontend -> Rust + Axum backend -> SQLite -> Gemma 4 12B inference service (with Python + Kaggle notebooks for CPT -> SFT -> trained model artifacts)

---

## 1. Existing Architecture

The cloned `TRACE-X` repository is a working, local-first digital forensics investigation platform built through **Milestone 8.1** on a **Python/FastAPI + SQLite + React/Vite** stack:

- **Frontend (`frontend/`)**: React 18.3.1 + Vite + Tailwind CSS + React Router v7 + Axios + `@xyflow/react` + `recharts` + `lucide-react`. All 13 routes in `frontend/src/app/App.jsx` map to live pages backed by centralized service modules (`api.js`, `caseService.js`, `evidenceService.js`, `analysisService.js`, `reportService.js`, `researchService.js`).
- **Backend (`backend/`)**: FastAPI (`>=0.115.0`) + Uvicorn + SQLAlchemy 2.x + Pydantic v2 + SQLite (`sqlite:///./cybertrace.db`), with NetworkX for graph construction and ReportLab + `pypdf` for PDF report generation and verification.
- **Storage (`storage/`)**: Isolated local directory outside `frontend/public/` for uploaded evidence blobs (`storage/evidence/{case_id}/`) and generated PDF reports (`storage/reports/{case_id}/`).
- **Research Subsystem (`datasets/`)**: Isolated public dataset manifests (`datasets/manifests/*.json`), evaluation fixtures (`datasets/evaluation/`), and 6 dataset processors (`LogHub OpenSSH`, `CERT r4.2`, `Enron`, `PaySim`, `CIC-IDS2017`, `Phishing`) with zero foreign keys into operational case tables.

---

## 2. Existing Features

1. **Case Management**: Create, list (with `status` and `search` filters), and retrieve investigation cases (`CT-YYYY-NNN` auto-generation or custom `case_number`).
2. **Multi-File Evidence Ingestion & Integrity**: Multipart upload (up to 20 files/request, 10 MB/file default), filename/path sanitization, extension & structure validation (`txt`, `log`, `csv`, `json`), UUID blob storage, SHA-256 hashing, duplicate-hash flagging, and read-only integrity re-verification.
3. **Unified Parsing & Entity Extraction**: `ParserRegistry` (`TxtEvidenceParser`, `LogEvidenceParser`, `CsvEvidenceParser`, `JsonEvidenceParser`) producing `UnifiedEvidenceRecord` rows with `record_locator` (`line:N`, `row:N:field:X`, `$.path[i].key`), extracting and normalizing `EMAIL`, `PHONE`, `IP` (IPv4/IPv6), `URL`, and `TRANSACTION_ID`.
4. **Cross-Source Correlation**: Deterministic `CROSS_SOURCE_EXACT_MATCH` across >=2 distinct evidence files and `APPEARS_IN_EVIDENCE` / `CO_OCCURS_IN_EVIDENCE` links with full occurrence provenance.
5. **Timeline Reconstruction**: UTC-normalized chronological event ordering with explicit `timestamp_quality` classification (`COMPARABLE`, `AMBIGUOUS_NO_TIMEZONE`, `AMBIGUOUS_FORMAT`, `INVALID`, `MISSING`).
6. **Rule-Based Suspicious Pattern Detection**: Explainable rules `R001`–`R005` (Repeated Failed Login, Multiple Account References from One IP, Unusual Transaction Frequency, Anomalous Transaction Amount, Cross-Source Shared Indicator) plus deduplicated 0–100 triage score.
7. **Interactive Relationship Graph**: NetworkX-backed graph endpoint feeding React Flow (`RelationshipGraphPage.jsx`) with node-type filtering and source-record drill-down.
8. **Traceable PDF Reporting**: Report preview JSON and ReportLab PDF generation/download with SHA-256 checksums and analyst notes.
9. **Isolated Research & Benchmarking (`/research`)**: Dataset manifest sync, 6 format processors, NLP NER benchmarking (`spacy_en_core_web_sm`, `spacy_en_core_web_trf`, `hf_dslim_bert_base_ner`, `deterministic_baseline`), and Isolation Forest anomaly experiments.

---

## 3. Existing Working Functionality

Per `docs/QA_FINAL_REPORT.md` and code inspection:
- **Backend (`pytest`)**: 9 test files covering health/DB, cases, evidence upload/integrity, analysis/entities, correlations, timeline/findings, graph/reports, security/E2E (17-step journey), and Milestone 8.1 research endpoints (30 passed in Milestone 7 + Milestone 8.1 suite).
- **Frontend (`vitest` + `vite build`)**: 5 test files (`api.js` and domain services) and Vite production build.
- **Sample Fixtures**: `sample_evidence/` (`sample_notes.txt`, `sample_auth.log`, `sample_netflow.csv`, `sample_alerts.json`) and `datasets/evaluation/samples/` are present and wired for testing.

---

## 4. Incomplete Functionality (Relative to CyberTrace AI Target Requirements)

1. **No Rust Backend**: Current backend is Python/FastAPI; Rust + Axum + Tokio + SQLx backend does not yet exist.
2. **No Authentication, Authorization, or RBAC**: Single-user local mode with no user accounts, password hashing, JWT/session tokens, or case-level ownership/access control.
3. **No Case Update or Archive Endpoints**: Only `GET /cases`, `POST /cases`, and `GET /cases/{case_id}` exist; `PATCH/PUT` update and archive workflows are missing.
4. **Missing Evidence File Formats**: Only `TXT`, `LOG`, `CSV`, `JSON` are supported; `EML`, `PDF`, and `XLSX` parsers are not implemented.
5. **Missing Entity Categories**: `EntityExplorer` / extractor covers `EMAIL`, `PHONE`, `IP`, `URL`, `TRANSACTION_ID`, but does not yet extract `Domain`, `Username`, or `File Hash` (`MD5`/`SHA-1`/`SHA-256`) as first-class entity types.
6. **No Versioned SQL Migrations**: Uses `Base.metadata.create_all(bind=engine)` rather than versioned SQL migrations (`sqlx::migrate!`).
7. **No Audit Log Table**: No dedicated `audit_logs` table recording user actions, logins, uploads, integrity checks, or report exports.
8. **No AI Inference Service or Gemma 4 12B Training**: No `training/` directory, no Kaggle CPT/SFT notebooks, no `AIProvider`/`GemmaProvider` in backend, and no evidence-grounded AI analysis endpoints (`ai_analyses` table).
9. **No Rate Limiting or Security Headers Middleware**: No per-IP/user rate limiting or hardened security response headers.

---

## 5. Broken or Environment-Sensitive Functionality

1. **Frontend Bundle Size**: `vite build` produces a large ~973.5 kB single JS chunk because `@xyflow/react` and `recharts` are eagerly bundled instead of route-level `React.lazy()`.
2. **PDF Table Overflow Mitigation**: ReportLab truncates supporting record locators to 10 items per cell to avoid `LayoutError`.
3. **Windows Sandbox Loopback**: Running `pytest`/`uvicorn` inside restricted sandboxes without loopback sockets fails `asyncio.socketpair()`.
4. **Hardcoded FastAPI Error Strings in Frontend**: `frontend/src/services/api.js` references `"Verify the FastAPI server is responsive"` and `"Confirm FastAPI is running"` in network error messages.
5. **Optional NLP Packages**: `spacy` and `transformers` are not in `backend/requirements.txt`, so NLP benchmarks default to `availability_status="unavailable"` unless installed separately.

---

## 6. Existing API Contracts

All existing endpoints are mounted under `/api/v1` (documented in `docs/API_CONTRACT.md`):

- **Health**: `GET /api/v1/health`
- **Cases**: `GET /api/v1/cases`, `POST /api/v1/cases`, `GET /api/v1/cases/{case_id}`
- **Evidence**: `POST /api/v1/cases/{case_id}/evidence`, `GET /api/v1/cases/{case_id}/evidence`, `GET /api/v1/evidence/{evidence_id}`, `GET /api/v1/evidence/{evidence_id}/integrity`
- **Analysis & Entities**: `POST /api/v1/cases/{case_id}/analysis-runs`, `GET /api/v1/cases/{case_id}/analysis-runs`, `GET /api/v1/analysis-runs/{analysis_run_id}`, `GET /api/v1/cases/{case_id}/entities`, `GET /api/v1/evidence/{evidence_id}/records`
- **Correlations**: `GET /api/v1/cases/{case_id}/correlations`, `GET /api/v1/cases/{case_id}/correlations/summary`, `GET /api/v1/cases/{case_id}/entities/{entity_id}/related`
- **Timeline & Findings**: `GET /api/v1/cases/{case_id}/timeline`, `GET /api/v1/cases/{case_id}/events`, `GET /api/v1/cases/{case_id}/findings`, `GET /api/v1/cases/{case_id}/findings/{finding_id}`
- **Graph & Reports**: `GET /api/v1/cases/{case_id}/graph`, `GET /api/v1/cases/{case_id}/report`, `GET /api/v1/cases/{case_id}/report/preview`, `POST /api/v1/cases/{case_id}/report/generate`
- **Research (Milestone 8.1)**: `GET /api/v1/research/datasets`, `POST /api/v1/research/datasets/{dataset_id}/process`, `GET /api/v1/research/datasets/{dataset_id}/records`, `GET /api/v1/research/models`, `POST /api/v1/research/evaluate-nlp`, `GET /api/v1/research/benchmarks`, `POST /api/v1/research/experiments/isolation-forest`, `GET /api/v1/research/experiments`

Standard error envelope:
```json
{ "error": { "code": "NOT_FOUND", "message": "Case not found", "details": null } }
```

---

## 7. Database Structure

SQLite (`cybertrace.db`) with `PRAGMA foreign_keys=ON`, UUID v4 `String(36)` primary keys, and UTC ISO timestamps:

- **Operational Tables (11)**: `cases`, `evidence_items`, `analysis_runs`, `evidence_records`, `entities`, `entity_occurrences`, `correlation_rules`, `relationships`, `relationship_occurrences`, `timeline_events`, `detection_rules`, `findings`, `reports` (13 operational tables total).
- **Research Tables (4, zero FKs to operational tables)**: `research_dataset_manifests`, `research_normalized_records`, `research_nlp_benchmarks`, `research_anomaly_experiments`.

---

## 8. Dependencies

- **Local Toolchain Verified**: `rustc 1.97.1`, `cargo 1.97.1`, `node v24.18.0`.
- **Frontend (`frontend/package.json`)**: `react` 18.3.1, `react-dom` 18.3.1, `react-router-dom` 7.1.1, `axios` 1.7.9, `@xyflow/react` 12.3.5, `recharts` 2.15.0, `lucide-react` 0.468.0, `tailwindcss` 3.4.17, `vite` 6.x / `@vitejs/plugin-react` 4.3.4, `vitest` 2.1.8, `jsdom` 25.0.1.
- **Existing Python Backend (`backend/requirements.txt`)**: `fastapi`, `uvicorn[standard]`, `sqlalchemy`, `pydantic`, `pydantic-settings`, `python-dotenv`, `python-multipart`, `networkx`, `reportlab`, `pypdf`, `pytest`, `httpx`.
- **Planned Rust Backend Crates**: `axum`, `tokio`, `sqlx` (sqlite, runtime-tokio, tls-rustls, uuid, chrono, migrate), `serde`, `serde_json`, `tower`, `tower-http`, `tracing`, `tracing-subscriber`, `reqwest`, `sha2`, `hex`, `argon2`, `jsonwebtoken`, `uuid`, `chrono`, `regex`, `csv`, `calamine` (XLSX), `mail-parser` (EML), `lopdf`/`pdf-extract` (PDF), `printpdf` or `genpdf` (PDF report generation), `thiserror`, `anyhow`.

---

## 9. Security Weaknesses

1. **No Authentication / Authorization**: Any caller on localhost can read/write all cases and evidence.
2. **No Case-Level Access Control**: No `user_id` / `case_members` ownership checks.
3. **No Audit Trail**: No immutable `audit_logs` table for forensic chain-of-custody actions.
4. **No Rate Limiting**: Upload, analysis, and report generation endpoints are unthrottled.
5. **No AI Prompt-Injection Isolation Yet**: Untrusted evidence text must be strictly fenced when Gemma 4 12B integration is added.

---

## 10. Migration Plan from FastAPI to Rust

1. **Preserve Existing Python Reference**: Keep existing `backend/app/` intact during initial Rust scaffolding or archive cleanly into `legacy_backend/` only after Rust parity is verified and approved.
2. **SQLite Schema Compatibility**: Use `sqlx` migrations (`migrations/0001_initial_schema.sql` etc.) that preserve all existing 17 tables non-destructively and add `users`, `roles`, `case_members`, `audit_logs`, and `ai_analyses`.
3. **1:1 `/api/v1` Contract Parity**: Implement all existing endpoints in Axum with identical JSON field names, UUID formats, UTC timestamps, and `{ "error": { "code", "message", "details" } }` envelopes.
4. **Additive Security & Features**: Add `/api/v1/auth/*` (Argon2id + JWT), `PATCH /cases/{id}`, `EML`/`PDF`/`XLSX` parsers, `DOMAIN`/`USERNAME`/`FILE_HASH` entities, and optional `/api/v1/cases/{id}/ai-analyze` endpoints.
5. **Frontend Cutover**: Point existing React + Vite frontend (`VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1`) directly at the Rust Axum server and run full E2E verification.

---

## 11. Model Training Requirements (`google/gemma-4-12B`)

- **Base Model**: `google/gemma-4-12B` (pretrained base checkpoint, NOT `-it`, for Stage 1 CPT).
- **Stage 1 (CPT)**: Unlabeled cybersecurity & digital forensics corpora (papers, standards, advisories, sanitized logs, threat intel) -> document cleaning, deduplication, official Gemma 4 tokenizer, sequence packing, train/val split, loss monitoring, checkpointing.
- **Stage 2 (SFT)**: Start from best validated CPT checkpoint -> instruction-response pairs for Tasks A–F (summarization, entity relationship analysis, timeline interpretation, suspicious activity explanation, report drafting, strict JSON output).
- **Evaluation**: Held-out benchmark before CPT, after CPT, and after SFT measuring terminology, log interpretation, JSON validity, citation accuracy, hallucination rate, unsupported claim rate, and prompt-injection resistance.

---

## 12. Kaggle Resource & Compatibility Risks

1. **VRAM Limits**: Kaggle free tier provides T4 x2 (16 GB VRAM each, not unified 32 GB) or P100 (16 GB). A 12B model in 4-bit QLoRA (~7–8 GB weights alone) + activations + optimizer states at 2,048 tokens is tight on 16 GB; requires `01_environment_preflight.ipynb` to test actual forward/backward pass, gradient checkpointing, micro-batch size 1, and sequence length tuning before full training.
2. **Gemma 4 Architecture Support**: Must verify `transformers`, `peft`, `trl`, and `bitsandbytes` versions in Kaggle actually support `google/gemma-4-12B` and its attention/quantization kernels.
3. **Session & Disk Limits**: Kaggle sessions time out (9–12h) and `/kaggle/working` has ~20 GB limit; requires frequent checkpoint saving and resume-from-checkpoint logic.
4. **Gated Model Access**: `google/gemma-4-12B` on Hugging Face requires license acceptance and HF token; user authorization will be requested when running in Kaggle.

---

## 13. Development Milestones

1. **Milestone 1**: Repository Audit & Architecture/Roadmap Docs *(Current)*
2. **Milestone 2**: Rust Backend Foundation (Axum, Tokio, SQLx, SQLite migrations, health, config, errors)
3. **Milestone 3**: Core Application API (Auth, RBAC, Case CRUD, Evidence upload, SHA-256, API parity)
4. **Milestone 4**: Forensic Processing (Parsers incl. EML/PDF/XLSX, Entity extraction, Correlation, Timeline, Graph, Detection rules R001–R005, PDF Reports)
5. **Milestone 5**: Kaggle Training Preparation (`training/` structure, preflight, dataset discovery, preprocessing)
6. **Milestone 6**: Continued Pre-Training (CPT) in Kaggle + evaluation
7. **Milestone 7**: Supervised Fine-Tuning (SFT) in Kaggle + evaluation
8. **Milestone 8**: Model Serving & Rust `AIProvider`/`GemmaProvider` Integration
9. **Milestone 9**: Frontend Integration (Auth UI, AI insights UI, E2E verification)
10. **Milestone 10**: Security & Release Testing (Full automated tests, security audit, final docs)
