# CyberTrace AI — Development Roadmap

| Milestone | Scope | Key Deliverables | Status |
|---|---|---|---|
| **M1: Repository Audit** | Inspect existing repo, document architecture, gaps, and plan | `docs/IMPLEMENTATION_AUDIT.md`, `docs/TECHNICAL_ARCHITECTURE.md`, `docs/DEVELOPMENT_ROADMAP.md` | **In Progress (Awaiting Approval)** |
| **M2: Rust Backend Foundation** | Initialize Cargo workspace, Axum, Tokio, SQLx, SQLite migrations, config, errors, `/health` | `backend_rust/` (or `backend/`), `migrations/`, unit tests | Pending |
| **M3: Core Application API** | Argon2id + JWT auth, RBAC, case isolation, Case CRUD + archive, Evidence upload + SHA-256, audit logs | Auth, Cases, Evidence endpoints + compatibility tests | Pending |
| **M4: Forensic Processing** | Parsers (`TXT`, `LOG`, `CSV`, `JSON`, `EML`, `PDF`, `XLSX`), entity extraction/normalization, correlation, timeline, graph, detection `R001`–`R005`, PDF reports, research endpoints | Complete `/api/v1` parity + forensic test suite | Pending |
| **M5: Kaggle Training Prep** | `training/` directory, hardware preflight, dataset discovery, licensing audit, quality/redaction pipeline | Notebooks `01`–`03`, `scripts/`, manifests | Pending |
| **M6: Continued Pre-Training** | Run Gemma 4 12B CPT in Kaggle, checkpointing, before/after eval | Notebooks `04`–`05`, CPT eval metrics | Pending |
| **M7: Supervised Fine-Tuning** | SFT dataset prep (Tasks A–F), run SFT from CPT checkpoint, final eval | Notebooks `06`–`09`, `FINAL_EVALUATION_REPORT.md`, `MODEL_CARD.md` | Pending |
| **M8: Model Serving & Rust AI** | Export & validate artifacts, configure inference service, implement `AIProvider` / `GemmaProvider` in Rust | Inference service + grounded AI endpoints + offline fallback tests | Pending |
| **M9: Frontend Integration** | Connect React + Vite frontend to Rust backend, add auth/AI UI states, preserve design system | Updated `frontend/src/services/*`, E2E browser/UI verification | Pending |
| **M10: Security & Release QA** | Full automated test suite, security/isolation/prompt-injection audit, final docs | `docs/API_DOCUMENTATION.md`, `docs/SECURITY_DESIGN.md`, `docs/DEPLOYMENT_GUIDE.md`, `docs/TESTING_GUIDE.md` | Pending |
