# CyberTrace AI — Product Requirements Document (PRD)

## 1. Executive Summary

**CyberTrace AI** is a local-first, modular digital-forensics investigation platform designed for incident responders, digital forensics examiners, and security operations (SOC) analysts. It consolidates case management, forensic evidence intake, entity extraction, cross-artifact correlation, chronological event reconstruction, suspicious finding triage, and relationship graph visualization into a unified, auditable workspace.

## 2. Problem Statement

Digital investigations frequently span heterogeneous artifacts—disk metadata, browser histories, Windows event logs, network captures, email headers, and chat exports—analyzed across disconnected CLI tools and spreadsheets. Analysts lose time manually cross-referencing indicators (IPs, domains, hashes, accounts, timestamps) and struggle to preserve a clean, reproducible chain of investigation.

## 3. Target Users

- **Digital Forensics Examiner**: Needs deterministic evidence tracking, case isolation, integrity verification, and structured reporting.
- **Incident Responder / SOC Analyst**: Needs rapid triage of suspicious indicators, timeline reconstruction, and relationship graphing across artifacts.
- **Investigation Lead**: Needs high-level visibility into active cases, findings severity, and case status.

## 4. Core Product Capabilities

### 4.1 Investigation & Case Management (Milestone 1)
- Create, list, and inspect forensic investigation cases with unique UUID identifiers, structured metadata (case number/title, description, investigator, priority, status), and UTC timestamps.
- Maintain active case context across navigation views.

### 4.2 Evidence Management (Planned — Milestone 2)
- Upload and catalog forensic artifacts outside the public web root.
- Compute cryptographic hashes (SHA-256) and track chain-of-custody metadata.

### 4.3 Entity Extraction & Exploration (Planned — Milestone 3)
- Extract indicators of compromise (IPs, domains, URLs, emails, file hashes, usernames, hostnames) from ingested evidence.
- Browse, filter, and inspect extracted entities per case.

### 4.4 Correlation & Timeline Reconstruction (Planned — Milestone 4)
- Identify cross-artifact entity co-occurrences and temporal proximity.
- Construct unified UTC event timelines across heterogeneous evidence sources.
- Surface rule-based and AI-assisted suspicious findings with severity and confidence context.

### 4.5 Relationship Graph & Reporting (Planned — Milestones 5–6)
- Interactive node-link relationship graph (React Flow) and analytical summaries (Recharts).
- Export structured forensic investigation reports.

## 5. Non-Functional Requirements

- **Modularity**: Strict separation between presentation (`frontend/`), API transport (`routers/`), business logic (`services/`), and persistence (`models/` + `db/`).
- **Determinism & Integrity**: Use UUID primary keys and UTC-aware timestamps across all persisted records.
- **Honest UI**: Never fabricate live operational statistics; clearly label empty states or synthetic demonstration previews and disable or mark unavailable operations until implemented.
- **Security**: Localhost-scoped CORS in development, sanitized API error responses, no exposure of SQLite database files or raw storage directories via static web endpoints.
