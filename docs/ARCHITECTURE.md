# CyberTrace AI — System Architecture

## 1. Architectural Principles

CyberTrace AI follows a clean, layered client–server architecture optimized for local-first forensic workflows, maintainability, and incremental milestone delivery:

1. **Separation of Concerns**: Presentation, HTTP routing, domain services, and persistence live in dedicated modules.
2. **Contract-Driven Integration**: Frontend communicates exclusively through a centralized HTTP client (`frontend/src/services/api.js`) targeting versioned backend endpoints (`/api/v1`).
3. **Database Abstraction**: SQLAlchemy ORM models and Pydantic schemas remain strictly decoupled—API handlers never return raw ORM objects directly without schema serialization.
4. **Storage Isolation**: Evidence files (`storage/`) and the SQLite database reside outside `frontend/public/` and are never statically served.

## 2. Approved Technology Stack

### Frontend
- **Runtime / Bundler**: React 18+ with Vite (JavaScript)
- **Styling**: Tailwind CSS
- **Routing**: React Router (`react-router-dom`)
- **HTTP Client**: Axios (centralized instance in `src/services/api.js`)
- **Icons**: Lucide React (`lucide-react`)
- **Future Visualization Dependencies**: React Flow (`@xyflow/react` / `reactflow`) and Recharts (`recharts`)

### Backend
- **Framework**: FastAPI
- **ASGI Server**: Uvicorn
- **ORM & Persistence**: SQLAlchemy 2.x + SQLite (development database; configurable via `DATABASE_URL`)
- **Validation & Serialization**: Pydantic v2 + `pydantic-settings`
- **Testing**: `pytest` + `httpx` (FastAPI `TestClient`)

## 3. Repository Layout

```text
CyberTrace-AI/
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── app/          # App root, router configuration, case context provider
│   │   ├── components/   # Reusable UI primitives (StatCard, DataTable, StatusBadge, etc.)
│   │   ├── layouts/      # Common shell (Sidebar, Header, Breadcrumbs, Case context bar)
│   │   ├── pages/        # Route-level views
│   │   ├── services/     # Centralized Axios client & domain service modules
│   │   ├── hooks/        # Reusable React hooks (e.g., case context, async state)
│   │   ├── utils/        # Formatters, constants, navigation metadata
│   │   └── styles/       # Global Tailwind entry & forensic theme tokens
│   ├── package.json
│   └── .env.example
├── backend/
│   ├── app/
│   │   ├── api/
│   │   │   └── routers/  # Versioned FastAPI route handlers (/api/v1)
│   │   ├── core/         # Settings, CORS, logging, exception handlers
│   │   ├── db/           # SQLAlchemy engine, Base, SessionLocal, init logic
│   │   ├── models/       # SQLAlchemy ORM models
│   │   ├── parsers/      # ParserRegistry & file-type parsers (TXT, LOG, CSV, JSON)
│   │   ├── schemas/      # Pydantic request/response & common envelope schemas
│   │   ├── services/     # Business logic layer
│   │   ├── utils/        # Shared helpers (UUID/UTC utilities)
│   │   └── main.py       # FastAPI application factory & wiring
│   ├── tests/            # Automated pytest suite
│   ├── requirements.txt
│   └── .env.example
├── docs/                 # Approved architecture & design documentation
├── sample_evidence/      # Non-sensitive sample fixtures for future milestones
├── storage/              # Local runtime file storage (git-ignored)
├── scripts/              # Developer convenience scripts
├── .gitignore
└── README.md
```

## 4. Request & Data Flow (Milestone 1)

```text
[React Page (Investigations)]
        │  calls caseService.listCases() / createCase()
        ▼
[frontend/src/services/api.js (Axios)]
        │  HTTP JSON -> VITE_API_BASE_URL (/api/v1/cases)
        ▼
[FastAPI Router (backend/app/api/routers/cases.py)]
        │  validates payload via Pydantic CaseCreate schema
        ▼
[Case Service (backend/app/services/case_service.py)]
        │  applies business rules, generates UUID / UTC timestamps
        ▼
[SQLAlchemy Session + Case Model (backend/app/models/case.py)]
        │  persists to SQLite via DATABASE_URL
        ▼
[Pydantic CaseResponse] -> JSON response back to React UI
```

## 5. Milestone 3 Parsing & Entity Extraction Pipeline

```text
[Uploaded Evidence (storage/evidence/<case_id>/)]
        │
        ▼
[ParserRegistry (backend/app/parsers/registry.py)]
        │  dispatches by file_type -> TxtEvidenceParser | LogEvidenceParser | CsvEvidenceParser | JsonEvidenceParser
        ▼
[Unified Evidence Records (evidence_records)]
        │  preserves record_locator (line:N, row:N:field:X, $.path[i].key)
        ▼
[Entity Extraction & Validation (entity_extraction_service.py)]
        │  EMAIL, PHONE, IP (ipaddress), URL (urllib.parse), TRANSACTION_ID (configurable)
        ▼
[Case-Scoped Entity & Occurrence Storage (entities + entity_occurrences)]
        │
        ├──▶ [Cross-Source Correlation (correlation_service.py -> relationships)]
        ├──▶ [Timeline Reconstruction (timeline_service.py -> timeline_events)]
        │       (explicit TZ -> UTC comparable; naive/ambiguous/missing flagged)
        └──▶ [Rule-Based Pattern Detection (detection_service.py -> findings)]
                (R001-R005 + deduplicated 0-100 triage prioritization score)
        │
        ├──▶ [NetworkX Relationship Graph (graph_service.py)] -> React Flow UI
        └──▶ [Traceable ReportLab PDF Reporting (report_service.py -> storage/reports/)]
```

## 6. Milestone 8.1 Research Dataset, NLP & Anomaly Benchmarking Subsystem

```text
[datasets/manifests/*.json + datasets/{raw,evaluation/samples}/]  (Isolated from storage/)
        │
        ▼
[DatasetProcessorRegistry (backend/app/datasets/registry.py)]
        │  OpenSSHProcessor | EnronEmailProcessor | CertInsiderProcessor |
        │  PaySimProcessor | CicIds2017Processor (optional) | PhishingEmailProcessor
        ▼
[Research Storage (research_dataset_manifests + research_normalized_records)]
        │  Strictly separated from operational cases/evidence_items
        │
        ├──▶ [NLP Model Registry & Benchmark (nlp_evaluation_service.py)]
        │       spacy en_core_web_sm (default), en_core_web_trf, hf dslim/bert-base-NER
        │       vs. deterministic_baseline on datasets/evaluation/nlp_labelled_samples.json
        │       -> Precision / Recall / F1 (research_nlp_benchmarks)
        │
        └──▶ [Isolation Forest Experiments (anomaly_experiment_service.py)]
                Median imputation + z-score standardization -> sklearn or pure-Python IF
                -> research-only metrics & explicit non-probability disclaimer
                (research_anomaly_experiments)
```

## 7. Schema Initialization Strategy

In Milestones 1–8.1, `Base.metadata.create_all(bind=engine)` is invoked non-destructively on startup via `init_db()`, creating operational investigation tables (`cases` through `reports`) as well as isolated research tables (`research_dataset_manifests`, `research_normalized_records`, `research_nlp_benchmarks`, `research_anomaly_experiments`) and ensuring both `storage/` and `datasets/` directories exist.
