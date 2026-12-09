# CyberTrace AI — Technical Architecture

## 1. End-to-End System Topology

```text
[React 18 + Vite + Tailwind Frontend]
        │  REST/JSON + Multipart over HTTP (/api/v1)
        │  Centralized Axios client (frontend/src/services/api.js)
        ▼
[Rust + Axum + Tokio Application Backend]
        ├── Auth & RBAC Middleware (Argon2id + JWT + Case Isolation)
        ├── Evidence Ingestion & SHA-256 Integrity Engine
        ├── Deterministic Parsers (TXT, LOG, CSV, JSON, EML, PDF, XLSX)
        ├── Entity Extraction & Normalization Engine
        ├── Cross-Source Correlation & Timeline Engines
        ├── Graph Engine & Rule-Based Detection (R001–R005)
        ├── Traceable PDF Report Generator & Audit Logger
        └── Optional AIProvider Trait (GemmaProvider -> HTTP)
        │                                       │
        ▼                                       ▼
[SQLite Database (SQLx)]        [Isolated Gemma 4 12B Inference Service]
  - Operational tables            - Dedicated runtime (e.g. vLLM / Transformers)
  - Auth & audit tables           - Loads CPT + SFT artifacts
  - Isolated research tables      - Optional; offline-safe fallback
```

## 2. Offline Training Pipeline (Kaggle Cloud)

```text
[Public Datasets (HF / Kaggle / Advisories)]
        │  02_dataset_discovery.ipynb + 03_dataset_preprocessing.ipynb
        ▼
[Cleaned, Deduplicated, Redacted Corpora + Manifests]
        │  04_cpt_training.ipynb (google/gemma-4-12B base)
        ▼
[Validated CPT Checkpoint] ──▶ 05_cpt_evaluation.ipynb
        │  06_sft_dataset_preparation.ipynb + 07_sft_training.ipynb
        ▼
[Trained SFT Adapter / Merged Weights]
        │  08_final_model_evaluation.ipynb + 09_export_and_artifact_validation.ipynb
        ▼
[Exported Model Artifacts + Checksums + MODEL_CARD.md]
```

## 3. Core Architectural Principles

1. **Rust Owns Business Logic**: All API routing, authentication, case isolation, evidence hashing, deterministic forensics, SQLite persistence, and AI prompt construction/validation live in Rust.
2. **Deterministic Forensics Independent of AI**: Parsing, entity extraction, correlation, timeline reconstruction, detection rules, graph generation, and PDF reporting work 100% deterministically even when the AI inference service is offline.
3. **Strict Case Isolation**: Every operational query, file path, graph, report, and AI prompt is scoped by `case_id` and verified against user permissions.
4. **Evidence Immutability**: Original uploaded bytes are stored outside web roots in `storage/evidence/{case_id}/` and read only in streaming/read-only mode.
5. **Prompt-Injection & Grounding Guardrails**: Untrusted evidence text is wrapped in explicit data delimiters; AI outputs are schema-validated (JSON) and checked so every cited `evidence_id` belongs to the active case.
