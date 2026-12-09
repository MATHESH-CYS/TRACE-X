# CyberTrace AI — Deployment Guide

## Prerequisites
- **Rust**: Stable toolchain (`rustc 1.97+`, `cargo`)
- **PostgreSQL**: PostgreSQL 18+ running on `127.0.0.1:5432` with database `cybertrace`
- **Node.js**: Node 20+ & npm 10+ (for React + Vite frontend)
- **Kaggle Account + HF Token**: For running `training/notebooks/01..09` on Kaggle Cloud GPUs

## 1. Configure PostgreSQL & Backend Environment
Create `backend/.env` (never commit `.env` to git):
```env
HOST=127.0.0.1
PORT=8000
DATABASE_URL=postgres://<user>:<password>@127.0.0.1:5432/cybertrace
JWT_SECRET=<generate-a-long-random-secret>
AUTH_REQUIRED=false
STORAGE_DIR=../storage
AI_ENABLED=false
AI_INFERENCE_URL=http://127.0.0.1:8080
AI_MODEL_NAME=google/gemma-4-12B
```

Run the Rust backend (SQLx migrations in `backend/migrations/` execute automatically on startup):
```powershell
cd backend
cargo run --release
```

## 2. Run the Frontend
```powershell
cd frontend
Copy-Item .env.example .env
npm install
npm run dev
```

## 3. Optional Gemma 4 12B Inference Service
After completing CPT + SFT in Kaggle (`training/notebooks/`) and exporting the adapter:
```powershell
cd training/scripts
pip install -r ../requirements.txt
$env:GEMMA_ADAPTER_PATH="path/to/exported_adapter"
uvicorn inference_server:app --host 127.0.0.1 --port 8080
```
Then set `AI_ENABLED=true` in `backend/.env`. Deterministic forensic workflows remain 100% operational if the inference service is offline.
