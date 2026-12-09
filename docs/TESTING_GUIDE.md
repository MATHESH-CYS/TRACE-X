# CyberTrace AI — Testing Guide

## 1. Rust Backend Tests
```powershell
cd backend
cargo test --tests
```
Covers:
- `rust_health_tests.rs`: PostgreSQL default config, Argon2id password hashing, JWT roundtrip.
- `rust_forensic_tests.rs`: SHA-256 determinism, `TXT`/`CSV`/`JSON`/`EML` parsing & record locators, entity extraction & normalization (`EMAIL`, `IP`, `URL`, `DOMAIN`, `PHONE`, `TRANSACTION_ID`, `FILE_HASH`, `USERNAME`), timestamp quality classification, event classification.
- `rust_ai_tests.rs`: Prompt-injection fencing (`<UNTRUSTED_EVIDENCE_DATA>`), cross-case/hallucinated citation rejection, offline AI provider fallback.

## 2. Frontend Tests & Build
```powershell
cd frontend
npm test
npm run build
```

## 3. Live PostgreSQL Integration
With `DATABASE_URL` configured in `backend/.env` pointing to a running PostgreSQL instance, `cargo run` applies `0001_initial_schema.sql` and `0002_auth_audit_ai.sql` non-destructively and exposes `GET /api/v1/health` (`database: "connected"`).
