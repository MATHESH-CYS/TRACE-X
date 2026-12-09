# CyberTrace AI — Project Development Rules & Guidelines

This document defines the mandatory engineering rules for all current and future implementation tasks in the **CyberTrace AI** repository. Every milestone must adhere strictly to these guidelines to maintain a stable, modular, forensically sound, and fully integrated application.

---

## Core Engineering Rules

1. **Read Approved Documentation First**: Read the existing architecture (`docs/ARCHITECTURE.md`), API contract (`docs/API_CONTRACT.md`), database schema (`docs/DATABASE_SCHEMA.md`), threat model (`docs/THREAT_MODEL.md`), testing strategy (`docs/TESTING_STRATEGY.md`), and roadmap (`docs/ROADMAP.md`) before making changes.
2. **Preserve Working Modules**: Do not rewrite working modules unnecessarily. Extend cleanly through established interfaces and service boundaries.
3. **Strict Milestone Scope**: Implement only the requested milestone. Do not build unrequested future modules prematurely.
4. **Maintain API Contracts**: Maintain the established `/api/v1` frontend/backend API contract and centralized Axios client (`frontend/src/services/api.js`).
5. **Maintain Schema Consistency**: Maintain consistent SQLAlchemy relationships, UUID identifiers, UTC-aware timestamps, and Pydantic entity schemas.
6. **No Hardcoded Results**: Never use hardcoded or fabricated results in place of real backend functionality.
7. **Separate Demo Data from Operational Records**: Keep demonstration/synthetic fixtures (`sample_evidence/`, `docs/DEMO_SCENARIO.md`) strictly separate from operational investigation records.
8. **Preserve Original Evidence**: Never alter original uploaded evidence bytes on disk; always compute cryptographic hashes (SHA-256) in read-only mode.
9. **Maintain Full Source Provenance**: Maintain traceable source provenance (`evidence_id`, `record_id`, `record_locator`, `original_value`, `observed_timestamp`) for every extracted occurrence, correlation relationship, timeline event, graph edge, and generated finding.
10. **Strict Case Isolation**: Never mix or join entities, evidence, events, correlations, findings, graphs, or reports belonging to different investigation cases.
11. **Keep AI Features Optional & Independent**: Keep any AI-assisted commentary strictly optional and decoupled from the deterministic forensic parsing, extraction, correlation, timeline, and rule-based detection engine.
12. **Justify Stack Changes**: Do not change the approved technology stack (React + Vite + Tailwind + Axios + React Flow + Recharts; FastAPI + SQLAlchemy + SQLite + NetworkX + ReportLab) without explaining and justifying the change.
13. **Write Automated Tests**: Write automated tests (`pytest` for backend, `vitest` for frontend) covering all new functionality, edge cases, and negative/security scenarios.
14. **Verify After Every Milestone**: Run relevant backend tests (`pytest`) and frontend tests/builds (`npm test`, `npm run build`) after every milestone.
15. **Verify End-to-End Integration**: Check full frontend/backend integration—not only isolated module unit tests—before declaring a milestone complete.
16. **Keep API Contract Synchronized**: Update `docs/API_CONTRACT.md` whenever any endpoint, query parameter, or request/response schema changes.
17. **Keep Database Documentation Synchronized**: Update `docs/DATABASE_SCHEMA.md` whenever any SQLAlchemy model or table constraint changes.
18. **Keep README Synchronized**: Update `README.md` with any new prerequisites, environment variables, or setup/startup instructions.
19. **Treat All Evidence as Untrusted**: Use safe, non-executing file handling; prevent path traversal (`storage/` outside `frontend/public/`); sanitize HTML/XML in previews and PDFs; never automatically fetch untrusted URLs found inside evidence.
20. **Honest Verification Only**: Do not claim that a feature works until it has been executed and verified against the real implementation.

---

## Mandatory End-of-Milestone Reporting Format

At the completion of every milestone, produce a structured summary covering:

- **Completed features**
- **Files created**
- **Files modified**
- **Database changes**
- **API changes**
- **Tests executed**
- **Test results**
- **Known issues**
- **Remaining work**
- **Recommended next milestone**

Stop at the end of each milestone and wait for the next implementation instruction.
