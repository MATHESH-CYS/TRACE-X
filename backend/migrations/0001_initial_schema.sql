-- CyberTrace AI — Initial PostgreSQL Schema (Preserves Existing Operational & Research Tables)

CREATE TABLE IF NOT EXISTS cases (
    id TEXT PRIMARY KEY NOT NULL,
    case_number TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    description TEXT,
    status TEXT NOT NULL DEFAULT 'open',
    priority TEXT NOT NULL DEFAULT 'medium',
    lead_investigator TEXT,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cases_case_number ON cases(case_number);
CREATE INDEX IF NOT EXISTS idx_cases_status ON cases(status);

CREATE TABLE IF NOT EXISTS evidence_items (
    id TEXT PRIMARY KEY NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    original_filename TEXT NOT NULL,
    stored_filename TEXT NOT NULL,
    storage_path TEXT NOT NULL UNIQUE,
    file_type TEXT NOT NULL,
    mime_type TEXT,
    file_size BIGINT NOT NULL,
    sha256_hash TEXT NOT NULL,
    processing_status TEXT NOT NULL DEFAULT 'stored',
    is_duplicate_hash BOOLEAN NOT NULL DEFAULT FALSE,
    uploaded_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_evidence_case_id ON evidence_items(case_id);
CREATE INDEX IF NOT EXISTS idx_evidence_file_type ON evidence_items(file_type);
CREATE INDEX IF NOT EXISTS idx_evidence_sha256 ON evidence_items(sha256_hash);

CREATE TABLE IF NOT EXISTS analysis_runs (
    id TEXT PRIMARY KEY NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    status TEXT NOT NULL DEFAULT 'completed',
    total_files INTEGER NOT NULL DEFAULT 0,
    processed_files INTEGER NOT NULL DEFAULT 0,
    skipped_files INTEGER NOT NULL DEFAULT 0,
    failed_files INTEGER NOT NULL DEFAULT 0,
    records_created INTEGER NOT NULL DEFAULT 0,
    entities_extracted INTEGER NOT NULL DEFAULT 0,
    occurrences_created INTEGER NOT NULL DEFAULT 0,
    file_results TEXT NOT NULL DEFAULT '[]',
    started_at TIMESTAMPTZ NOT NULL,
    completed_at TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_analysis_runs_case_id ON analysis_runs(case_id);

CREATE TABLE IF NOT EXISTS evidence_records (
    id TEXT PRIMARY KEY NOT NULL,
    analysis_run_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    evidence_id TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    original_filename TEXT NOT NULL,
    record_locator TEXT NOT NULL,
    content TEXT NOT NULL,
    parsed_fields TEXT NOT NULL DEFAULT '{}',
    observed_timestamp TIMESTAMPTZ,
    parser_type TEXT NOT NULL,
    parsing_status TEXT NOT NULL DEFAULT 'parsed'
);
CREATE INDEX IF NOT EXISTS idx_evidence_records_case_run ON evidence_records(case_id, analysis_run_id);
CREATE INDEX IF NOT EXISTS idx_evidence_records_evidence ON evidence_records(evidence_id);

CREATE TABLE IF NOT EXISTS entities (
    id TEXT PRIMARY KEY NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    entity_type TEXT NOT NULL,
    original_value TEXT NOT NULL,
    normalized_value TEXT NOT NULL,
    first_seen_at TIMESTAMPTZ,
    last_seen_at TIMESTAMPTZ,
    UNIQUE(case_id, entity_type, normalized_value)
);
CREATE INDEX IF NOT EXISTS idx_entities_case_type ON entities(case_id, entity_type);

CREATE TABLE IF NOT EXISTS entity_occurrences (
    id TEXT PRIMARY KEY NOT NULL,
    analysis_run_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    entity_id TEXT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    evidence_id TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    record_id TEXT NOT NULL REFERENCES evidence_records(id) ON DELETE CASCADE,
    entity_type TEXT NOT NULL,
    original_value TEXT NOT NULL,
    normalized_value TEXT NOT NULL,
    record_locator TEXT NOT NULL,
    context TEXT NOT NULL DEFAULT '',
    observed_timestamp TIMESTAMPTZ,
    extraction_method TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE(analysis_run_id, entity_id, evidence_id, record_locator, original_value)
);
CREATE INDEX IF NOT EXISTS idx_occurrences_case_run ON entity_occurrences(case_id, analysis_run_id);
CREATE INDEX IF NOT EXISTS idx_occurrences_entity ON entity_occurrences(entity_id);

CREATE TABLE IF NOT EXISTS correlation_rules (
    id TEXT PRIMARY KEY NOT NULL,
    name TEXT NOT NULL,
    description TEXT NOT NULL,
    relationship_type TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE
);

CREATE TABLE IF NOT EXISTS relationships (
    id TEXT PRIMARY KEY NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    analysis_run_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    dedup_key TEXT NOT NULL,
    relationship_type TEXT NOT NULL,
    source_entity_id TEXT NOT NULL REFERENCES entities(id) ON DELETE CASCADE,
    target_entity_id TEXT REFERENCES entities(id) ON DELETE CASCADE,
    target_evidence_id TEXT REFERENCES evidence_items(id) ON DELETE CASCADE,
    rule_id TEXT REFERENCES correlation_rules(id),
    explanation TEXT NOT NULL,
    source_file_count INTEGER NOT NULL DEFAULT 1,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    supporting_occurrence_ids TEXT NOT NULL DEFAULT '[]',
    supporting_evidence_ids TEXT NOT NULL DEFAULT '[]',
    source_record_references TEXT NOT NULL DEFAULT '[]',
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE(analysis_run_id, dedup_key)
);
CREATE INDEX IF NOT EXISTS idx_relationships_case_run ON relationships(case_id, analysis_run_id);

CREATE TABLE IF NOT EXISTS relationship_occurrences (
    id TEXT PRIMARY KEY NOT NULL,
    relationship_id TEXT NOT NULL REFERENCES relationships(id) ON DELETE CASCADE,
    occurrence_id TEXT NOT NULL REFERENCES entity_occurrences(id) ON DELETE CASCADE,
    evidence_id TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    record_id TEXT NOT NULL REFERENCES evidence_records(id) ON DELETE CASCADE,
    UNIQUE(relationship_id, occurrence_id)
);

CREATE TABLE IF NOT EXISTS timeline_events (
    id TEXT PRIMARY KEY NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    analysis_run_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    evidence_id TEXT NOT NULL REFERENCES evidence_items(id) ON DELETE CASCADE,
    record_id TEXT NOT NULL REFERENCES evidence_records(id) ON DELETE CASCADE,
    original_filename TEXT NOT NULL,
    original_timestamp TEXT,
    normalized_timestamp TIMESTAMPTZ,
    timezone_info TEXT,
    timestamp_quality TEXT NOT NULL,
    event_type TEXT NOT NULL,
    description TEXT NOT NULL,
    associated_entity_ids TEXT NOT NULL DEFAULT '[]',
    associated_entities_summary TEXT NOT NULL DEFAULT '[]',
    source_record_locator TEXT NOT NULL,
    source_sequence INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_timeline_case_run ON timeline_events(case_id, analysis_run_id);

CREATE TABLE IF NOT EXISTS detection_rules (
    id TEXT PRIMARY KEY NOT NULL,
    rule_name TEXT NOT NULL,
    description TEXT NOT NULL,
    configurable_parameters TEXT NOT NULL DEFAULT '{}',
    implementation_logic TEXT NOT NULL,
    severity TEXT NOT NULL,
    explanation_template TEXT NOT NULL,
    required_evidence_fields TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS findings (
    id TEXT PRIMARY KEY NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    analysis_run_id TEXT NOT NULL REFERENCES analysis_runs(id) ON DELETE CASCADE,
    rule_id TEXT NOT NULL REFERENCES detection_rules(id),
    dedup_key TEXT NOT NULL,
    title TEXT NOT NULL,
    severity TEXT NOT NULL,
    description TEXT NOT NULL,
    observation TEXT NOT NULL,
    interpretation TEXT NOT NULL,
    risk_score INTEGER NOT NULL DEFAULT 0,
    review_status TEXT NOT NULL DEFAULT 'open',
    supporting_evidence_ids TEXT NOT NULL DEFAULT '[]',
    supporting_record_references TEXT NOT NULL DEFAULT '[]',
    event_timestamp TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE(analysis_run_id, dedup_key)
);
CREATE INDEX IF NOT EXISTS idx_findings_case_run ON findings(case_id, analysis_run_id);

CREATE TABLE IF NOT EXISTS reports (
    id TEXT PRIMARY KEY NOT NULL,
    case_id TEXT NOT NULL REFERENCES cases(id) ON DELETE CASCADE,
    analysis_run_id TEXT REFERENCES analysis_runs(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    report_version INTEGER NOT NULL DEFAULT 1,
    filename TEXT NOT NULL,
    storage_path TEXT NOT NULL UNIQUE,
    file_size BIGINT NOT NULL,
    sha256_hash TEXT NOT NULL,
    analyst_notes TEXT,
    generated_at TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_reports_case_id ON reports(case_id);

-- Isolated Research Tables (zero foreign keys to operational tables)
CREATE TABLE IF NOT EXISTS research_dataset_manifests (
    dataset_id TEXT PRIMARY KEY NOT NULL,
    dataset_name TEXT NOT NULL,
    original_source TEXT NOT NULL,
    download_date TEXT,
    dataset_version TEXT NOT NULL,
    license_or_usage_terms TEXT NOT NULL,
    sha256_checksum TEXT,
    original_file_size BIGINT,
    selected_subset TEXT,
    processing_status TEXT NOT NULL DEFAULT 'not_processed',
    preprocessing_version TEXT NOT NULL DEFAULT '1.0',
    requires_authentication BOOLEAN NOT NULL DEFAULT FALSE,
    data_classification TEXT NOT NULL DEFAULT 'public_research',
    manual_download_instructions TEXT,
    last_record_count INTEGER NOT NULL DEFAULT 0,
    last_processed_at TIMESTAMPTZ,
    updated_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS research_normalized_records (
    id TEXT PRIMARY KEY NOT NULL,
    dataset_id TEXT NOT NULL REFERENCES research_dataset_manifests(dataset_id) ON DELETE CASCADE,
    data_origin TEXT NOT NULL,
    source_record_ref TEXT NOT NULL,
    record_type TEXT NOT NULL,
    observed_timestamp TIMESTAMPTZ,
    original_timestamp TEXT,
    timezone_info TEXT,
    timestamp_quality TEXT NOT NULL,
    fields_json TEXT NOT NULL DEFAULT '{}',
    extracted_indicators_json TEXT NOT NULL DEFAULT '{}',
    preprocessing_version TEXT NOT NULL DEFAULT '1.0',
    created_at TIMESTAMPTZ NOT NULL,
    UNIQUE(dataset_id, source_record_ref, preprocessing_version)
);

CREATE TABLE IF NOT EXISTS research_nlp_benchmarks (
    id TEXT PRIMARY KEY NOT NULL,
    model_id TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT,
    model_config_json TEXT NOT NULL DEFAULT '{}',
    availability_status TEXT NOT NULL,
    processing_time_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    supported_entity_types_json TEXT NOT NULL DEFAULT '[]',
    confidence_notes TEXT,
    is_deterministic BOOLEAN NOT NULL DEFAULT FALSE,
    is_experimental_ai BOOLEAN NOT NULL DEFAULT FALSE,
    sample_count INTEGER NOT NULL DEFAULT 0,
    malformed_outputs_rejected INTEGER NOT NULL DEFAULT 0,
    overall_metrics_json TEXT,
    per_entity_metrics_json TEXT,
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS research_anomaly_experiments (
    id TEXT PRIMARY KEY NOT NULL,
    experiment_type TEXT NOT NULL,
    data_origin TEXT NOT NULL,
    model_name TEXT NOT NULL,
    model_version TEXT,
    feature_names_json TEXT NOT NULL DEFAULT '[]',
    preprocessing_notes TEXT,
    missing_value_strategy TEXT,
    baseline_assumptions TEXT,
    sample_count INTEGER NOT NULL DEFAULT 0,
    anomaly_count INTEGER NOT NULL DEFAULT 0,
    contamination DOUBLE PRECISION NOT NULL DEFAULT 0.2,
    processing_time_ms DOUBLE PRECISION NOT NULL DEFAULT 0.0,
    evaluation_metrics_json TEXT NOT NULL DEFAULT '{}',
    scored_samples_json TEXT NOT NULL DEFAULT '[]',
    is_research_only BOOLEAN NOT NULL DEFAULT TRUE,
    disclaimer TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL
);
