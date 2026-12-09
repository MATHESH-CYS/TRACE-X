# CyberTrace AI — Milestone 7 QA, Performance & Readiness Report

## 1. Audit Summary

CyberTrace AI completed full-stack integration across Milestones 1–6 (`Cases`, `Evidence Upload & Integrity`, `Unified Parsing & Entity Extraction`, `Cross-Source Correlation`, `Event Timeline & Pattern Detection`, `NetworkX + React Flow Graph`, and `ReportLab Traceable PDF Reporting`).

### Frontend Integration Audit
- **Routes**: All 12 routes in `frontend/src/app/App.jsx` map to implemented pages backed by real FastAPI `/api/v1` endpoints; `PlannedModulePage.jsx` is no longer referenced by any route.
- **Centralized HTTP Client**: Single Axios instance in `frontend/src/services/api.js` reading `VITE_API_BASE_URL` with normalized error handling; zero `fetch()` calls or mock API stubs in operational pages.
- **UI States**: Every operational page implements `LoadingState`, `ErrorState` (with retry), and `EmptyState`. No decorative/non-functional action buttons remain.

### Backend Integration Audit
- **Routers & Models**: All routers (`health`, `cases`, `evidence`, `analysis`, `correlations`, `timeline_findings`, `graph_reports`) are mounted under `/api/v1` and all 11 SQLAlchemy tables register via `init_db()`.
- **Integrity & Isolation**: SQLite `PRAGMA foreign_keys=ON` is enforced in both production (`db/session.py`) and tests (`tests/conftest.py`). All queries filter strictly by `case_id`; cross-case entity/finding lookups return `404`.

---

## 2. Final Automated Test Report

| Suite | Command | Result | Scope Covered |
| :--- | :--- | :--- | :--- |
| **Backend (`pytest`)** | `cd backend; .\.venv\Scripts\python.exe -m pytest -v` | **30 passed, 0 failed** | Health & DB, Case CRUD, Multi-file upload/validation/SHA-256, Parsers & Extraction (Precision=1.0, Recall=1.0, F1=1.0 on 3-sample fixture), Correlations (Precision=1.0, Recall=1.0 on synthetic ground truth), Timeline TZ/ambiguity/ordering, Detection rules R001–R005 + benign baseline, NetworkX Graph, ReportLab PDF + `pypdf` verification, Security/XSS/isolation, and 17-step E2E journey |
| **Frontend (`vitest`)** | `cd frontend; npm test` | **7 passed, 0 failed** (4 files) | Centralized `api.js` config & error normalization, `caseService`, `evidenceService`, `analysisService`, `reportService` |
| **Frontend Build** | `cd frontend; npm run build` | **Passed** (`2306 modules`) | Vite production bundle compilation |
| **Live Integration Checks** | `uvicorn` (`127.0.0.1:8000`) + `vite` (`127.0.0.1:5173`) | **Passed** | Real server uploads, SQLite persistence, Graph/Timeline/Findings APIs, ReportLab PDF download, and Vite HTTP `200` responses on all routes |

*Note*: Automated browser GUI click-through (e.g., Playwright driving Chromium) was not executed in this terminal environment; all API/service contracts, Vite build/serving, and component tests were verified.

---

## 3. Performance Report (Controlled Synthetic Benchmark)

### Test Environment
- **OS**: `Windows-11-10.0.26300-SP0`
- **CPU**: `16` logical CPUs
- **Python**: `3.12.10`
- **SQLite**: `3.49.1` (with `PRAGMA foreign_keys=ON`)

### Synthetic Dataset (`50,560` bytes total across 4 files)
- `notes.txt`: `4,789` bytes (`50` lines -> `50` records, `100` entity candidates)
- `auth.log`: `18,799` bytes (`200` lines -> `200` records, `200` entity candidates)
- `transactions.csv`: `14,637` bytes (`200` rows -> `1,000` cell records, `600` entity candidates)
- `alerts.json`: `12,335` bytes (`100` nested objects -> `401` leaf records, `300` entity candidates)
- **Totals**: `1,651` Unified Evidence Records, `219` unique normalized entities, `1,200` entity occurrences.

### Measured Timings

| Pipeline Stage | Measured Time (ms) | Notes |
| :--- | :---: | :--- |
| Multipart Upload (`POST /evidence`, 4 files + SHA-256) | `72.78 ms` | Includes validation, disk write, and SHA-256 |
| Parse `notes.txt` / Extract | `2.78 ms` / `2.37 ms` | `50` records |
| Parse `auth.log` / Extract | `10.03 ms` / `4.13 ms` | `200` records |
| Parse `transactions.csv` / Extract | `12.82 ms` / `6.69 ms` | `1,000` cell records |
| Parse `alerts.json` / Extract | `19.64 ms` / `3.70 ms` | `401` leaf records |
| Cross-Source Correlation (`build_case_correlations_for_run`) | `281.10 ms` | Builds graph links + cross-source matches |
| Timeline Reconstruction (`build_timeline_events_for_run`) | `102.24 ms` | Explicit TZ normalization & event classification |
| Detection Rules `R001`–`R005` (`run_detection_rules_for_run`) | `67.21 ms` | Rule evaluation + 0–100 triage score |
| **Total End-to-End Case Analysis Run** | **`1158.40 ms` (~1.16 s)** | Full `POST /analysis-runs` round-trip |
| ReportLab PDF Generation (`POST /report/generate`) | `779.25 ms` | Generated `79,874`-byte PDF |

---

## 4. Known Issues List

1. **Frontend Bundle Size Warning**: `vite build` reports a single main JS chunk (`973.50 kB` minified / `280.29 kB` gzipped) due to `@xyflow/react` and `recharts` being bundled eagerly rather than route-level `React.lazy()` code splitting.
2. **Additional File Format Parsers**: Milestone 3 optional parsers (`EML`, `PDF`, `XLSX`) are not yet registered; only `TXT`, `LOG`, `CSV`, and `JSON` are active in `ParserRegistry` and `ALLOWED_EVIDENCE_EXTENSIONS`.
3. **PDF Table Locator Truncation for Large Cases**: To avoid ReportLab single-row page overflow (`LayoutError`), PDF summary cells display the first 10 supporting record locators with `(+N more record(s))`; full lists remain accessible via API and UI.
4. **Windows Sandbox Loopback**: Running `pytest` or `uvicorn` inside a restricted Windows sandbox without loopback sockets blocks `asyncio` `socketpair()`; backend tests and servers must run with loopback allowed.

---

## 5. Security Limitations List

1. **Single-User Local Mode (No Auth/RBAC)**: Milestone 1–7 targets local-first forensic execution without user authentication, JWT sessions, or role-based access control.
2. **Localhost CORS Scope**: CORS is restricted to `http://localhost:5173` and `http://127.0.0.1:5173`; production multi-host deployments must configure HTTPS, authentication, and strict origin policies.
3. **SQLite Concurrency**: SQLite serves single-node investigations cleanly but is not intended for high-concurrency multi-analyst write workloads (migrate `DATABASE_URL` to PostgreSQL + Alembic for team deployments).
4. **Passive Content Handling Only**: Uploaded files are never executed and extracted URLs are never fetched; however, no external AV/YARA malware scanner is integrated prior to storage.

---

## 6. Hackathon Demonstration Checklist

- [ ] Verify clean start: `backend/.env` and `frontend/.env` present; `backend/.venv` activated.
- [ ] Start FastAPI (`uvicorn app.main:app --reload --host 127.0.0.1 --port 8000`) and Vite (`npm run dev`).
- [ ] Confirm `http://127.0.0.1:8000/docs` opens cleanly and `/settings` shows API `healthy` + SQLite `connected`.
- [ ] Create a live case in `/investigations/new`.
- [ ] Upload all 4 fixtures from `sample_evidence/` in `/evidence` and run **Recheck Integrity**.
- [ ] Click **Analyze Evidence**, inspect `/entities`, `/correlations`, `/timeline`, `/findings`, and `/graph`.
- [ ] Click a graph node and navigate back to its source evidence record.
- [ ] Open `/reports`, add Analyst Review Notes, and click **Generate & Download PDF** to present the final report.
