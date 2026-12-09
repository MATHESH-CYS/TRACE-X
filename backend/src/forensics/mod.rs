use axum::extract::{Path, Query, State};
use axum::routing::get;
use axum::{Json, Router};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sqlx::PgPool;
use std::collections::{HashMap, HashSet};
use uuid::Uuid;

use crate::config::AppConfig;
use crate::errors::AppError;
use crate::security::{ensure_case_access, validate_uuid, OptionalAuthUser};
use crate::AppState;

const SCORING_METHODOLOGY: &str = "0-100 triage prioritization score calculated by summing the maximum point contribution once per distinct triggered rule (R001:+30/+40, R002:+20, R003:+25/+35, R004:+25/+35, R005:+10), capped at 100. Not a probability of guilt or crime.";

pub async fn run_detection_rules_for_run(
    pool: &PgPool,
    config: &AppConfig,
    case_id: &str,
    run_id: &str,
) -> Result<usize, AppError> {
    sqlx::query(
        "INSERT INTO detection_rules (id, rule_name, description, configurable_parameters, implementation_logic, severity, explanation_template, required_evidence_fields) VALUES
         ('R001', 'Repeated Failed Login', 'Detects multiple failed authentication events from the same IP within a configurable time interval.', '{}', 'Sliding window over AUTH_FAILED events grouped by IP.', 'MEDIUM', 'IP {ip} generated {count} failed logins.', '[\"normalized_timestamp\",\"AUTH_FAILED\",\"IP\"]'),
         ('R002', 'Multiple Account References from One IP', 'Identifies when a single IP appears in records referencing multiple distinct account identifiers.', '{}', 'Distinct EMAIL/USERNAME co-occurring with IP.', 'MEDIUM', 'IP {ip} co-occurred with {count} accounts.', '[\"IP\",\"EMAIL or USERNAME\"]'),
         ('R003', 'Unusual Transaction Frequency', 'Flags transaction event sequences exceeding a configurable count within a time window.', '{}', 'Sliding window over TRANSACTION events.', 'MEDIUM', 'High transaction burst detected.', '[\"normalized_timestamp\",\"TRANSACTION\"]'),
         ('R004', 'Anomalous Transaction Amount', 'Flags transaction amounts significantly above case median baseline.', '{}', 'Amount >= median * multiplier.', 'HIGH', 'Transaction amount exceeds baseline.', '[\"TRANSACTION\",\"amount\"]'),
         ('R005', 'Cross-Source Shared Indicator', 'Highlights indicators appearing across multiple distinct evidence files.', '{}', 'Cross-source exact normalized match.', 'LOW', 'Indicator shared across multiple files.', '[\"CROSS_SOURCE_EXACT_MATCH\"]')
         ON CONFLICT (id) DO NOTHING",
    )
    .execute(pool)
    .await?;

    let now = Utc::now();
    let mut created = 0usize;

    // R001: Repeated Failed Logins from same IP
    let auth_failed: Vec<(String, String, String, Option<DateTime<Utc>>, String)> = sqlx::query_as(
        "SELECT te.evidence_id, te.record_id, te.source_record_locator, te.normalized_timestamp, eo.normalized_value
         FROM timeline_events te
         JOIN entity_occurrences eo ON eo.record_id = te.record_id AND eo.entity_type = 'IP'
         WHERE te.case_id = $1 AND te.analysis_run_id = $2 AND te.event_type = 'AUTH_FAILED'
         ORDER BY te.normalized_timestamp ASC NULLS LAST",
    )
    .bind(case_id)
    .bind(run_id)
    .fetch_all(pool)
    .await?;

    let mut by_ip: HashMap<String, Vec<(String, String, String, Option<DateTime<Utc>>)>> =
        HashMap::new();
    for (ev_id, rec_id, loc, ts, ip) in auth_failed {
        by_ip.entry(ip).or_default().push((ev_id, rec_id, loc, ts));
    }

    for (ip, events) in by_ip {
        if events.len() >= config.rule_r001_failed_login_threshold {
            let fid = Uuid::new_v4().to_string();
            let dedup = format!("R001:{}", ip);
            let severity = if events.len() >= config.rule_r001_failed_login_threshold * 2 {
                "HIGH"
            } else {
                "MEDIUM"
            };
            let score = if severity == "HIGH" { 40 } else { 30 };
            let ev_ids: Vec<String> = events
                .iter()
                .map(|e| e.0.clone())
                .collect::<HashSet<_>>()
                .into_iter()
                .collect();
            let refs: Vec<Value> = events
                .iter()
                .map(|e| json!({ "evidence_id": e.0, "record_id": e.1, "record_locator": e.2 }))
                .collect();

            sqlx::query(
                "INSERT INTO findings (id, case_id, analysis_run_id, rule_id, dedup_key, title, severity, description, observation, interpretation, risk_score, review_status, supporting_evidence_ids, supporting_record_references, event_timestamp, created_at)
                 VALUES ($1, $2, $3, 'R001', $4, $5, $6, $7, $8, $9, $10, 'open', $11, $12, $13, $14)
                 ON CONFLICT (analysis_run_id, dedup_key) DO NOTHING",
            )
            .bind(&fid)
            .bind(case_id)
            .bind(run_id)
            .bind(&dedup)
            .bind(format!("Repeated failed logins from IP {}", ip))
            .bind(severity)
            .bind(format!("IP {} appeared in {} failed authentication records.", ip, events.len()))
            .bind(format!("Observed {} AUTH_FAILED records referencing IP {}.", events.len(), ip))
            .bind("May indicate brute-force/credential-stuffing attempts or misconfigured automated service; requires host/account context.")
            .bind(score)
            .bind(serde_json::to_string(&ev_ids).unwrap_or_default())
            .bind(serde_json::to_string(&refs).unwrap_or_default())
            .bind(events.first().and_then(|e| e.3))
            .bind(now)
            .execute(pool)
            .await?;
            created += 1;
        }
    }

    // R005: Cross-source shared indicators
    let cross_rels: Vec<(String, String, i32, String, String)> = sqlx::query_as(
        "SELECT e.entity_type, e.normalized_value, r.source_file_count, r.supporting_evidence_ids, r.source_record_references
         FROM relationships r
         JOIN entities e ON e.id = r.source_entity_id
         WHERE r.case_id = $1 AND r.analysis_run_id = $2
           AND r.relationship_type = 'CROSS_SOURCE_EXACT_MATCH'
           AND r.source_file_count >= $3",
    )
    .bind(case_id)
    .bind(run_id)
    .bind(config.rule_r005_min_source_files as i32)
    .fetch_all(pool)
    .await?;

    for (etype, norm, fcount, ev_json, refs_json) in cross_rels {
        let fid = Uuid::new_v4().to_string();
        let dedup = format!("R005:{}:{}", etype, norm);
        sqlx::query(
            "INSERT INTO findings (id, case_id, analysis_run_id, rule_id, dedup_key, title, severity, description, observation, interpretation, risk_score, review_status, supporting_evidence_ids, supporting_record_references, event_timestamp, created_at)
             VALUES ($1, $2, $3, 'R005', $4, $5, 'LOW', $6, $7, $8, 10, 'open', $9, $10, NULL, $11)
             ON CONFLICT (analysis_run_id, dedup_key) DO NOTHING",
        )
        .bind(&fid)
        .bind(case_id)
        .bind(run_id)
        .bind(&dedup)
        .bind(format!("Cross-source shared {} ({})", etype, norm))
        .bind(format!("{} '{}' appears across {} distinct evidence files.", etype, norm, fcount))
        .bind(format!("Exact normalized match of {} '{}' across {} evidence artifacts.", etype, norm, fcount))
        .bind("Shared indicators across independent artifacts warrant correlation review, though they may reflect legitimate infrastructure.")
        .bind(&ev_json)
        .bind(&refs_json)
        .bind(now)
        .execute(pool)
        .await?;
        created += 1;
    }

    Ok(created)
}

#[derive(Debug, Deserialize)]
pub struct FindingsQuery {
    pub severity: Option<String>,
    pub rule_id: Option<String>,
    pub review_status: Option<String>,
    pub search: Option<String>,
    pub analysis_run_id: Option<String>,
}

#[derive(Debug, Serialize)]
pub struct FindingItem {
    pub id: String,
    pub rule_id: String,
    pub title: String,
    pub severity: String,
    pub description: String,
    pub observation: String,
    pub interpretation: String,
    pub risk_score: i32,
    pub review_status: String,
    pub supporting_evidence_ids: Vec<String>,
    pub supporting_record_references: Value,
    pub event_timestamp: Option<String>,
    pub created_at: String,
}

pub fn router() -> Router<AppState> {
    Router::new()
        .route("/cases/:case_id/findings", get(list_findings))
        .route("/cases/:case_id/findings/:finding_id", get(get_finding))
}

async fn list_findings(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Query(query): Query<FindingsQuery>,
) -> Result<Json<Value>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let run_id: Option<String> = match query.analysis_run_id.as_deref() {
        Some(id) => Some(validate_uuid(id, "analysis_run_id")?),
        None => {
            sqlx::query_scalar(
                "SELECT id FROM analysis_runs WHERE case_id = $1 ORDER BY started_at DESC LIMIT 1",
            )
            .bind(&case_id)
            .fetch_optional(&state.pool)
            .await?
        }
    };

    let Some(ref rid) = run_id else {
        return Ok(Json(json!({
            "case_id": case_id,
            "analysis_run_id": null,
            "items": [],
            "total": 0,
            "severity_counts": { "HIGH": 0, "MEDIUM": 0, "LOW": 0 },
            "risk_score_summary": {
                "total_score": 0,
                "max_possible": 100,
                "methodology": SCORING_METHODOLOGY,
                "rule_contributions": []
            }
        })));
    };

    let rows: Vec<(
        String,
        String,
        String,
        String,
        String,
        String,
        String,
        i32,
        String,
        String,
        String,
        Option<DateTime<Utc>>,
        DateTime<Utc>,
    )> = sqlx::query_as(
        "SELECT id, rule_id, title, severity, description, observation, interpretation, risk_score,
                review_status, supporting_evidence_ids, supporting_record_references, event_timestamp, created_at
         FROM findings
         WHERE case_id = $1 AND analysis_run_id = $2
           AND ($3::TEXT IS NULL OR severity = $3)
           AND ($4::TEXT IS NULL OR rule_id = $4)
           AND ($5::TEXT IS NULL OR review_status = $5)
           AND ($6::TEXT IS NULL OR LOWER(title) LIKE $6 OR LOWER(description) LIKE $6)
         ORDER BY risk_score DESC, created_at DESC",
    )
    .bind(&case_id)
    .bind(rid)
    .bind(query.severity.as_deref().map(str::to_uppercase))
    .bind(query.rule_id.as_deref().map(str::to_uppercase))
    .bind(query.review_status.as_deref().map(str::to_lowercase))
    .bind(
        query
            .search
            .as_deref()
            .map(|s| format!("%{}%", s.trim().to_lowercase())),
    )
    .fetch_all(&state.pool)
    .await?;

    let mut high = 0usize;
    let mut medium = 0usize;
    let mut low = 0usize;
    let mut rule_max: HashMap<String, i32> = HashMap::new();

    let items: Vec<FindingItem> = rows
        .into_iter()
        .map(|r| {
            match r.3.as_str() {
                "HIGH" => high += 1,
                "MEDIUM" => medium += 1,
                _ => low += 1,
            }
            let entry = rule_max.entry(r.1.clone()).or_insert(0);
            if r.7 > *entry {
                *entry = r.7;
            }
            FindingItem {
                id: r.0,
                rule_id: r.1,
                title: r.2,
                severity: r.3,
                description: r.4,
                observation: r.5,
                interpretation: r.6,
                risk_score: r.7,
                review_status: r.8,
                supporting_evidence_ids: serde_json::from_str(&r.9).unwrap_or_default(),
                supporting_record_references: serde_json::from_str(&r.10).unwrap_or(json!([])),
                event_timestamp: r
                    .11
                    .map(|dt| dt.to_rfc3339_opts(chrono::SecondsFormat::Secs, true)),
                created_at: r.12.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
            }
        })
        .collect();

    let total_score: i32 = rule_max.values().sum::<i32>().min(100);
    let contributions: Vec<Value> = rule_max
        .into_iter()
        .map(|(rule_id, points)| json!({ "rule_id": rule_id, "points": points }))
        .collect();

    let total = items.len();
    Ok(Json(json!({
        "case_id": case_id,
        "analysis_run_id": run_id,
        "items": items,
        "total": total,
        "severity_counts": { "HIGH": high, "MEDIUM": medium, "LOW": low },
        "risk_score_summary": {
            "total_score": total_score,
            "max_possible": 100,
            "methodology": SCORING_METHODOLOGY,
            "rule_contributions": contributions
        }
    })))
}

async fn get_finding(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path((case_id, finding_id)): Path<(String, String)>,
) -> Result<Json<FindingItem>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    let finding_id = validate_uuid(&finding_id, "finding_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let r: (
        String,
        String,
        String,
        String,
        String,
        String,
        String,
        i32,
        String,
        String,
        String,
        Option<DateTime<Utc>>,
        DateTime<Utc>,
    ) = sqlx::query_as(
        "SELECT id, rule_id, title, severity, description, observation, interpretation, risk_score,
                review_status, supporting_evidence_ids, supporting_record_references, event_timestamp, created_at
         FROM findings
         WHERE id = $1 AND case_id = $2",
    )
    .bind(&finding_id)
    .bind(&case_id)
    .fetch_optional(&state.pool)
    .await?
    .ok_or_else(|| AppError::not_found("Finding not found"))?;

    Ok(Json(FindingItem {
        id: r.0,
        rule_id: r.1,
        title: r.2,
        severity: r.3,
        description: r.4,
        observation: r.5,
        interpretation: r.6,
        risk_score: r.7,
        review_status: r.8,
        supporting_evidence_ids: serde_json::from_str(&r.9).unwrap_or_default(),
        supporting_record_references: serde_json::from_str(&r.10).unwrap_or(json!([])),
        event_timestamp: r
            .11
            .map(|dt| dt.to_rfc3339_opts(chrono::SecondsFormat::Secs, true)),
        created_at: r.12.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
    }))
}
