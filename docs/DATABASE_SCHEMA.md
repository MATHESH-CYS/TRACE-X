# CyberTrace AI — Database Schema

## 1. Persistence Conventions

- **Engine**: SQLite for local development (`sqlite:///./cybertrace.db` or configured via `DATABASE_URL`).
- **Primary Keys**: UUID v4 identifiers stored as 36-character canonical UUID strings (`String(36)`) for portable SQLite compatibility and clean Pydantic `uuid.UUID` validation.
- **Timestamps**: UTC-aware `DateTime(timezone=True)` values generated via `datetime.now(timezone.utc)` (never naive `datetime.utcnow()`).
- **Non-Destructive Startup**: Initialization ensures tables exist (`create_all`) without dropping or truncating existing data.

## 2. Implemented Table (Milestone 1)

### `cases`
Represents a digital forensics investigation container.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `String(36)` | `PRIMARY KEY`, UUID v4 | Unique case identifier |
| `case_number` | `String(64)` | `UNIQUE`, `NOT NULL`, indexed | Human-readable reference code (e.g., `CT-2026-001` or auto-generated) |
| `title` | `String(200)` | `NOT NULL` | Concise investigation title |
| `description` | `Text` | `NULLABLE` | Investigation summary and scope |
| `status` | `String(32)` | `NOT NULL`, default `'open'` | Lifecycle status (`open`, `active`, `in_review`, `closed`, `archived`) |
| `priority` | `String(32)` | `NOT NULL`, default `'medium'` | Triage priority (`low`, `medium`, `high`, `critical`) |
| `lead_investigator` | `String(120)` | `NULLABLE` | Assigned examiner or analyst name |
| `created_at` | `DateTime(timezone=True)` | `NOT NULL` | UTC creation timestamp |
| `updated_at` | `DateTime(timezone=True)` | `NOT NULL` | UTC last-modification timestamp |

## 3. Implemented Table (Milestone 2)

### `evidence_items`
Represents an ingested forensic evidence artifact with controlled storage provenance and SHA-256 integrity hash.

| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `String(36)` | `PRIMARY KEY`, UUID v4 | Unique evidence identifier |
| `case_id` | `String(36)` | `FOREIGN KEY (cases.id)`, `NOT NULL`, indexed | Owning investigation case UUID |
| `original_filename` | `String(255)` | `NOT NULL` | Sanitized client filename preserved as metadata |
| `stored_filename` | `String(255)` | `NOT NULL` | UUID-based internal filename (`{evidence_id}.{ext}`) |
| `storage_path` | `String(512)` | `UNIQUE`, `NOT NULL` | Controlled relative path inside `STORAGE_DIR` |
| `file_type` | `String(16)` | `NOT NULL`, indexed | Lowercase normalized format (`txt`, `log`, `csv`, `json`) |
| `mime_type` | `String(128)` | `NULLABLE` | Reported MIME content type |
| `file_size` | `Integer` | `NOT NULL` | Byte length of the unmodified stored file |
| `sha256_hash` | `String(64)` | `NOT NULL`, indexed | Lowercase hex SHA-256 digest |
| `processing_status` | `String(32)` | `NOT NULL`, default `'stored'` | Processing lifecycle state |
| `is_duplicate_hash` | `Boolean` | `NOT NULL`, default `False` | Flags whether matching SHA-256 existed in the case at upload |
| `uploaded_at` | `DateTime(timezone=True)` | `NOT NULL` | UTC upload timestamp |

## 4. Implemented Tables (Milestone 3 — Parsing & Entity Extraction)

### `analysis_runs`
Tracks each execution of the unified parsing & entity extraction pipeline for a case (`id`, `case_id`, `status`, `total_files`, `processed_files`, `skipped_files`, `failed_files`, `records_created`, `entities_extracted`, `occurrences_created`, `file_results` JSON, `started_at`, `completed_at`).

### `evidence_records`
Unified Evidence Records emitted by `ParserRegistry` parsers (`id`, `analysis_run_id`, `case_id`, `evidence_id`, `original_filename`, `record_locator`, `content`, `parsed_fields` JSON, `observed_timestamp` UTC nullable, `parser_type`, `parsing_status`).

### `entities`
Unique normalized entity identities scoped within a single case (`id`, `case_id`, `entity_type`, `original_value`, `normalized_value`, `first_seen_at`, `last_seen_at`), enforced by `UNIQUE(case_id, entity_type, normalized_value)`.

### `entity_occurrences`
Individual appearances linking an `Entity` back to its `UnifiedEvidenceRecord` and `EvidenceItem` (`id`, `analysis_run_id`, `case_id`, `entity_id`, `evidence_id`, `record_id`, `entity_type`, `original_value`, `normalized_value`, `record_locator`, `context`, `observed_timestamp`, `extraction_method`, `created_at`), deduplicated per run via `UNIQUE(analysis_run_id, entity_id, evidence_id, record_locator, original_value)`.

## 5. Implemented Tables (Milestone 4 — Cross-Source Correlation)

### `correlation_rules`
Audit-ready deterministic rule definitions (`id`, `name`, `description`, `relationship_type`, `is_active`).

### `relationships`
Explainable cross-source correlations (`CROSS_SOURCE_EXACT_MATCH`) and entity-to-evidence graph links (`APPEARS_IN_EVIDENCE`) scoped to `case_id` and `analysis_run_id`, deduplicated per run via `UNIQUE(analysis_run_id, dedup_key)`. Stores `source_entity_id`, `target_entity_id`, `target_evidence_id`, `rule_id`, `explanation`, `source_file_count`, `occurrence_count`, `supporting_occurrence_ids`, `supporting_evidence_ids`, `source_record_references`, and `created_at`.

### `relationship_occurrences`
Normalized join table linking `relationships.id` to supporting `entity_occurrences.id`, `evidence_items.id`, and `evidence_records.id`, enforced via `UNIQUE(relationship_id, occurrence_id)`.

## 6. Implemented Tables (Milestone 5 — Timeline & Suspicious-Pattern Detection)

### `timeline_events`
Chronological and flagged uncomparable events (`id`, `case_id`, `analysis_run_id`, `evidence_id`, `record_id`, `original_filename`, `original_timestamp`, `normalized_timestamp` UTC nullable, `timezone_info`, `timestamp_quality`, `event_type`, `description`, `associated_entity_ids`, `associated_entities_summary`, `source_record_locator`, `source_sequence`).

### `detection_rules`
Explainable rule catalog (`R001`–`R005`) storing `id`, `rule_name`, `description`, `configurable_parameters`, `implementation_logic`, `severity`, `explanation_template`, and `required_evidence_fields`.

### `findings`
Rule-triggered findings (`id`, `case_id`, `analysis_run_id`, `rule_id`, `dedup_key`, `title`, `severity`, `description`, `observation`, `interpretation`, `risk_score`, `review_status`, `supporting_evidence_ids`, `supporting_record_references`, `event_timestamp`, `created_at`), deduplicated per run via `UNIQUE(analysis_run_id, dedup_key)`.

## 7. Implemented Table (Milestone 6 — Traceable Reports)

### `reports`
Stores metadata and provenance of generated ReportLab PDF investigation reports (`id`, `case_id`, `analysis_run_id`, `title`, `report_version`, `filename`, `storage_path`, `file_size`, `sha256_hash`, `analyst_notes`, `generated_at`). Physical PDFs are stored under `storage/reports/{case_id}/` outside `frontend/public/`.
