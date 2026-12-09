# CyberTrace AI — Hackathon Demonstration Scenario

## 1. Purpose

This walkthrough demonstrates the complete end-to-end digital-forensics investigation workflow using real local FastAPI, SQLite, NetworkX, ReportLab, and React components with the sanitized fixtures in `sample_evidence/`.

---

## 2. Pre-Demo Startup (Windows PowerShell)

Start both servers from the repository root (or run `.\scripts\dev.ps1`):

**Terminal 1 — Backend API**
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 — Frontend UI**
```powershell
cd frontend
npm run dev
```

Verify:
- Frontend UI: `http://127.0.0.1:5173`
- Backend Swagger Docs: `http://127.0.0.1:8000/docs`

---

## 3. Live 17-Step Judge Walkthrough

1. **System Health (`Settings / About`)**: Open `/settings` and confirm API status shows `healthy` and SQLite `connected`.
2. **Create Investigation (`Investigations` / `Create Investigation`)**:
   - Title: `Workstation WS-042 Exfiltration & Beacon Triage`
   - Priority: `High`
   - Lead Investigator: `A. Mercer`
   - Submit and confirm the new case appears in the list and becomes the **Active Case** in the top header.
3. **Upload Multiple Evidence Files (`Evidence Management`)**:
   - Drag and drop all four files from `sample_evidence/`:
     - `sample_notes.txt`
     - `sample_auth.log`
     - `sample_netflow.csv`
     - `sample_alerts.json`
   - Confirm staged file sizes, click **Upload 4 File(s)**, and show per-file `uploaded` status.
4. **Verify SHA-256 & Inventory**:
   - Click **Metadata** on `sample_auth.log` to inspect its UUID, controlled `storage/evidence/...` path, and 64-char SHA-256 digest.
   - Click **Recheck Integrity** and confirm `integrity_status: verified`.
5. **Run Analysis Pipeline (`Analyze Evidence`)**:
   - Click **Analyze Evidence** and review the `Analysis Run Summary` (`processed_files: 4`, `records_created: 35`, `entities_extracted: 3`, `occurrences_created: 9`).
6. **Explore Entities & Source Records (`Entity Explorer`)**:
   - Filter or search `198.51.100.24`, click the row to inspect all 4 occurrences across `sample_auth.log`, `sample_netflow.csv`, and `sample_alerts.json`.
   - Click **View Source Record** to navigate to the exact `line:1`, `row:2:field:dst_ip`, or `$.alerts[1].indicator` record.
7. **Inspect Cross-Source Correlations (`Evidence Correlations`)**:
   - View `198.51.100.24` (3 source files) and `10.10.1.44` (2 source files).
   - Click a row to view the Supporting Evidence Table and factual explanation.
8. **Inspect Chronological Timeline (`Event Timeline`)**:
   - Show the 8 UTC-ordered comparable events alongside the 4 `MISSING`-timestamp records separated into the Uncomparable panel.
   - Filter by `NETWORK_FLOW` or `AUTH_FAILED`.
9. **Review Suspicious Findings (`Suspicious Findings`)**:
   - Review the `0–100` triage prioritization score breakdown (`R005` correlation finding, `LOW` severity) and click a finding to inspect its supporting record references.
10. **Explore Interactive Topology (`Relationship Graph`)**:
    - Zoom/pan the React Flow graph, click node `198.51.100.24` to highlight connected evidence files (`APPEARS_IN`, `SHARES_ENTITY`), and click **Open Evidence Record**.
11. **Generate & Download Traceable PDF (`Reports`)**:
    - Enter Analyst Review Notes (e.g., `"Confirmed synthetic WS-042 triage exercise."`), review the live report preview, click **Generate & Download PDF**, and open the downloaded `CyberTrace_Report_<case_number>.pdf` showing matching SHA-256 digests, findings, and source locators.
