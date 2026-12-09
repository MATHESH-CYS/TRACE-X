# CyberTrace AI — Development Roadmap

## Milestone 1: Project Foundation, Architecture Templates & Frontend–Backend Integration (Current)
- Full repository structure (`frontend/`, `backend/`, `docs/`, `storage/`, `sample_evidence/`, `scripts/`).
- FastAPI modular core, SQLite + SQLAlchemy `Case` model, `/api/v1/health` and `/api/v1/cases` endpoints.
- React + Vite + Tailwind CSS shell with 12 pages, 12 reusable components, and centralized Axios client (`api.js` + `caseService.js`).
- End-to-end case creation, listing, and lookup persisted in SQLite.
- Automated backend (`pytest`) and frontend (`vitest`) tests + setup documentation.

## Milestone 2: Evidence Upload, Hashing & Storage
- Multipart evidence upload into isolated `storage/` directory.
- SHA-256 integrity hashing and `evidence_items` persistence.
- `Evidence Management` UI activation with real upload progress and metadata table.

## Milestone 3: Artifact Parsing & Entity Extraction
- Modular parsers for logs, browser artifacts, emails, and structured exports.
- Normalization and deduplication of IPs, domains, hashes, URLs, accounts.
- `Entity Explorer` UI activation.

## Milestone 4: Correlation Engine, Event Timeline & Suspicious Findings
- Unified UTC timeline reconstruction across evidence items.
- Cross-artifact entity correlation scoring.
- Detection rules for suspicious behaviors and `Suspicious Findings` triage workflow.

## Milestone 5: Relationship Graph & Forensic Analytics
- Interactive node-link graph powered by React Flow.
- Case and indicator analytics visualizations powered by Recharts.

## Milestone 6: Forensic Reporting & Release Hardening
- Structured HTML/Markdown/PDF investigation report export.
- End-to-end QA, security audit, and deployment packaging.
