# CyberTrace AI

**CyberTrace AI** is a local-first digital-forensics investigation platform designed for incident responders, digital forensics examiners, and SOC analysts. Milestone 1 established the modular foundation and case management, and **Milestone 2** adds multi-file forensic evidence ingestion, controlled storage, and SHA-256 integrity verification.

---

## Technology Stack

### Frontend
- **React 18 + Vite** (JavaScript)
- **Tailwind CSS** (Dark navy & charcoal forensic UI)
- **React Router** (`react-router-dom`)
- **Axios** (centralized HTTP client in `frontend/src/services/api.js`)
- **Lucide React** (icons)
- **React Flow** (`@xyflow/react`) & **Recharts** (preconfigured for Milestones 5+)
- **Vitest** (frontend service & integration tests)

### Backend
- **FastAPI** (versioned `/api/v1` REST API)
- **SQLAlchemy 2.x + SQLite** (UUID primary keys, UTC-aware timestamps)
- **Pydantic v2 + pydantic-settings** (strict request/response schemas & environment config)
- **Uvicorn** (ASGI server)
- **Pytest + HTTPX** (API & database test suite)

---

## Prerequisites (Windows)

- **Python** `3.11+` (tested on Python `3.12.10`)
- **Node.js** `20+` and **npm** `10+` (tested on Node `24.18.1` / npm `11.16.0`)
- **PowerShell** (Windows PowerShell or PowerShell 7)

---

## Folder Structure

```text
INTERNAL_RMKCET/
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── app/          # App router, CaseContext, NotificationContext
│   │   ├── components/   # Reusable forensic UI components
│   │   ├── hooks/        # Context & health polling hooks
│   │   ├── layouts/      # Sidebar, Header, Breadcrumbs, AppLayout
│   │   ├── pages/        # 12 route views (live Cases + planned module templates)
│   │   ├── services/     # Centralized Axios client (api.js) & domain services
│   │   ├── styles/       # Tailwind entry styles
│   │   └── utils/        # Formatters & navigation metadata
│   ├── package.json
│   └── .env.example
├── backend/
│   ├── app/
│   │   ├── api/routers/  # FastAPI v1 routes (/health, /cases)
│   │   ├── core/         # Centralized settings & sanitized exception handlers
│   │   ├── db/           # SQLAlchemy Base, SessionLocal, non-destructive init_db
│   │   ├── models/       # SQLAlchemy ORM models (Case)
│   │   ├── schemas/      # Pydantic request/response schemas
│   │   ├── services/     # Case business logic layer
│   │   ├── utils/        # UTC & UUID helpers
│   │   └── main.py       # FastAPI app factory & CORS configuration
│   ├── tests/            # Automated pytest suite
│   ├── requirements.txt
│   └── .env.example
├── docs/                 # Approved architecture, schema, API, design, threat model
├── sample_evidence/      # Reserved for Milestone 2+ sample artifacts
├── storage/              # Isolated local runtime storage (git-ignored)
├── scripts/              # Local PowerShell developer helpers
├── .gitignore
├── PROJECT_GUIDELINES.md # Mandatory engineering rules & milestone checklist
└── README.md
```

---

## Installation Instructions (Windows PowerShell)

### 1. Backend Setup

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
```

### 2. Frontend Setup

```powershell
cd frontend
npm install
Copy-Item .env.example .env
```

---

## Running the Application

Open two PowerShell terminals (or run `.\scripts\dev.ps1`).

### Start Backend (FastAPI)

```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- **Backend API Base URL**: `http://127.0.0.1:8000/api/v1`
- **Swagger / OpenAPI Docs**: `http://127.0.0.1:8000/docs`
- **ReDoc**: `http://127.0.0.1:8000/redoc`

### Start Frontend (Vite)

```powershell
cd frontend
npm run dev
```

- **Frontend UI URL**: `http://127.0.0.1:5173` (or `http://localhost:5173`)

---

## Environment Variables

### Backend (`backend/.env`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `APP_NAME` | `CyberTrace AI API` | Service display name |
| `APP_VERSION` | `0.1.0` | API semantic version |
| `ENVIRONMENT` | `development` | Runtime environment label |
| `DEBUG` | `false` | Verbose debug flag |
| `API_V1_PREFIX` | `/api/v1` | Versioned API route prefix |
| `DATABASE_URL` | `sqlite:///./cybertrace.db` | SQLAlchemy database connection URL |
| `CORS_ORIGINS` | `["http://localhost:5173","http://127.0.0.1:5173"]` | Explicit localhost CORS origins |
| `STORAGE_DIR` | `../storage` | Local file storage outside `frontend/public` |
| `MAX_EVIDENCE_FILE_SIZE_BYTES` | `10485760` | Maximum per-file upload size (10 MB default) |
| `ALLOWED_EVIDENCE_EXTENSIONS` | `["txt","log","csv","json"]` | Allowed forensic evidence file extensions |
| `MAX_UPLOAD_FILES_PER_REQUEST` | `20` | Maximum files accepted in a single multipart batch |

### Frontend (`frontend/.env`)

| Variable | Default | Description |
| :--- | :--- | :--- |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000/api/v1` | Backend REST API base URL used by `src/services/api.js` |
| `VITE_APP_NAME` | `CyberTrace AI` | Application title |

---

## Sample Evidence Files (`sample_evidence/`)

Four sanitized sample fixtures are included for end-to-end upload testing:
- `sample_notes.txt`
- `sample_auth.log`
- `sample_netflow.csv`
- `sample_alerts.json`

---

## Database Initialization Approach

`app/db/init_db.py` runs `Base.metadata.create_all(bind=engine)` during FastAPI lifespan startup. This creates missing SQLite tables (`cases`, `evidence_items`) non-destructively without overwriting or deleting existing records.

---

## Running Automated Tests

### Backend Tests (`pytest`)

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

### Frontend Tests & Production Build

```powershell
cd frontend
npm test
npm run build
```

---

## Development Roadmap

1. **Milestone 1 (Complete)**: Project foundation, FastAPI + SQLite case API, React UI shell, live case creation/listing/lookup, automated tests.
2. **Milestone 2 (Complete)**: Multi-evidence upload, validation, controlled storage, SHA-256 hashing, duplicate hash tracking, and integrity verification.
3. **Milestone 3 (Complete)**: Parser registry (`TXT`, `LOG`, `CSV`, `JSON`), Unified Evidence Records, entity extraction & normalization (`Entity Explorer`).
4. **Milestone 4 (Complete)**: Cross-source exact normalized correlation engine, entity-to-evidence graph links, explainable relationships, and `Evidence Correlations` UI.
5. **Milestone 5 (Complete)**: Event timeline reconstruction (`Event Timeline`), rule-based suspicious-pattern detection `R001`–`R005` (`Suspicious Findings`), and deduplicated 0–100 prioritization scoring.
6. **Milestone 6 (Complete)**: Interactive NetworkX + React Flow `Relationship Graph` and ReportLab traceable PDF `Reports` with preview and download.
7. **Milestone 7 (Complete)**: Full-stack QA audit, security & 17-step E2E tests, performance benchmarking, [DEMO_SCENARIO.md](docs/DEMO_SCENARIO.md), and [QA_FINAL_REPORT.md](docs/QA_FINAL_REPORT.md).
8. **Milestone 8.1 (Complete)**: Isolated public dataset ingestion (`datasets/`), 6 independent format processors (`LogHub OpenSSH`, `CERT r4.2`, `Enron`, `PaySim`, `CIC-IDS2017`, `Phishing`), NLP model registry & Precision/Recall/F1 evaluation, Isolation Forest research experiments, and `Datasets & Evaluation` page (`/research`). See [datasets/README.md](datasets/README.md).
