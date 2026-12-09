use axum::extract::{Path, Query, State};
use axum::routing::get;
use axum::{Json, Router};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::Value;
use sqlx::PgPool;
use uuid::Uuid;

use crate::errors::AppError;
use crate::security::{ensure_case_access, validate_uuid, OptionalAuthUser};
use crate::AppState;

pub fn classify_event_type(content: &str, parser_type: &str) -> String {
    let lower = content.to_lowercase();
    if lower.contains("failed password")
        || lower.contains("authentication failure")
        || lower.contains("auth_failed")
        || lower.contains("invalid user")
        || lower.contains("login failed")
    {
        return "AUTH_FAILED".to_string();
    }
    if lower.contains("accepted password")
        || lower.contains("accepted publickey")
        || lower.contains("login succeeded")
    {
        return "AUTH_SUCCESS".to_string();
    }
    if lower.contains("txn")
        || lower.contains("transaction")
        || lower.contains("payment")
        || lower.contains("transfer")
    {
        return "TRANSACTION".to_string();
    }
    if lower.contains("alert") || lower.contains("malware") || lower.contains("exfil") {
        return "ALERT".to_string();
    }
    if parser_type == "eml" {
        return "EMAIL_EVENT".to_string();
    }
    if parser_type == "pdf" || parser_type == "xlsx" {
        return "DOCUMENT_EVENT".to_string();
    }
    "GENERAL_EVENT".to_string()
}

pub async fn build_timeline_events_for_run(
    pool: &PgPool,
    case_id: &str,
    run_id: &str,
) -> Result<usize, AppError> {
    let records: Vec<(
        String,
        String,
        String,
        String,
        String,
        Option<DateTime<Utc>>,
        String,
    )> = sqlx::query_as(
        "SELECT id, evidence_id, original_filename, record_locator, content, observed_timestamp, parser_type
         FROM evidence_records
         WHERE case_id = $1 AND analysis_run_id = $2
         ORDER BY id ASC",
    )
    .bind(case_id)
    .bind(run_id)
    .fetch_all(pool)
    .await?;

    let mut created = 0usize;
    for (seq, (rec_id, ev_id, fname, locator, content, obs_ts, ptype)) in
        records.into_iter().enumerate()
    {
        let (quality, tz_info, orig_ts) = match obs_ts {
            Some(dt) => (
                "COMPARABLE".to_string(),
                Some("UTC".to_string()),
                Some(dt.to_rfc3339_opts(chrono::SecondsFormat::Secs, true)),
            ),
            None => ("MISSING".to_string(), None, None),
        };

        let event_type = classify_event_type(&content, &ptype);
        let desc: String = content.chars().take(240).collect();

        let occs: Vec<(String, String, String)> = sqlx::query_as(
            "SELECT DISTINCT entity_id, entity_type, normalized_value
             FROM entity_occurrences
             WHERE record_id = $1",
        )
        .bind(&rec_id)
        .fetch_all(pool)
        .await?;

        let entity_ids: Vec<String> = occs.iter().map(|o| o.0.clone()).collect();
        let summary: Vec<String> = occs
            .iter()
            .map(|o| format!("{}: {}", o.1, o.2))
            .collect();

        let te_id = Uuid::new_v4().to_string();
        sqlx::query(
            "INSERT INTO timeline_events (id, case_id, analysis_run_id, evidence_id, record_id, original_filename, original_timestamp, normalized_timestamp, timezone_info, timestamp_quality, event_type, description, associated_entity_ids, associated_entities_summary, source_record_locator, source_sequence)
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16)",
        )
        .bind(&te_id)
        .bind(case_id)
        .bind(run_id)
        .bind(&ev_id)
        .bind(&rec_id)
        .bind(&fname)
        .bind(&orig_ts)
        .bind(obs_ts)
        .bind(&tz_info)
        .bind(&quality)
        .bind(&event_type)
        .bind(&desc)
        .bind(serde_json::to_string(&entity_ids).unwrap_or_default())
        .bind(serde_json::to_string(&summary).unwrap_or_default())
        .bind(&locator)
        .bind(seq as i32)
        .execute(pool)
        .await?;

        created += 1;
    }

    Ok(created)
}

#[derive(Debug, Deserialize)]
pub struct TimelineQuery {
    pub event_type: Option<String>,
    pub source_file: Option<String>,
    pub include_uncomparable: Option<bool>,
    pub sort_order: Option<String>,
    pub limit: Option<i64>,
    pub offset: Option<i64>,
    pub analysis_run_id: Option<String>,
    pub timestamp_quality: Option<String>,
}

#[derive(Debug, Serialize)]
pub struct TimelineEventItem {
    pub id: String,
    pub evidence_id: String,
    pub record_id: String,
    pub original_filename: String,
    pub original_timestamp: Option<String>,
    pub normalized_timestamp: Option<String>,
    pub timezone_info: Option<String>,
    pub timestamp_quality: String,
    pub event_type: String,
    pub description: String,
    pub associated_entity_ids: Vec<String>,
    pub associated_entities_summary: Vec<String>,
    pub source_record_locator: String,
}

#[derive(Debug, Serialize)]
pub struct TimelineResponse {
    pub case_id: String,
    pub analysis_run_id: Option<String>,
    pub comparable_count: usize,
    pub ambiguous_count: usize,
    pub missing_count: usize,
    pub invalid_count: usize,
    pub items: Vec<TimelineEventItem>,
    pub uncomparable_items: Vec<TimelineEventItem>,
}

pub fn router() -> Router<AppState> {
    Router::new()
        .route("/cases/:case_id/timeline", get(get_timeline))
        .route("/cases/:case_id/events", get(list_events))
}

async fn get_timeline(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Query(query): Query<TimelineQuery>,
) -> Result<Json<TimelineResponse>, AppError> {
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
        return Ok(Json(TimelineResponse {
            case_id,
            analysis_run_id: None,
            comparable_count: 0,
            ambiguous_count: 0,
            missing_count: 0,
            invalid_count: 0,
            items: vec![],
            uncomparable_items: vec![],
        }));
    };

    let desc = query
        .sort_order
        .as_deref()
        .map(|s| s.eq_ignore_ascii_case("desc"))
        .unwrap_or(false);

    let rows: Vec<(
        String,
        String,
        String,
        String,
        Option<String>,
        Option<DateTime<Utc>>,
        Option<String>,
        String,
        String,
        String,
        String,
        String,
        String,
    )> = sqlx::query_as(
        "SELECT id, evidence_id, record_id, original_filename, original_timestamp, normalized_timestamp,
                timezone_info, timestamp_quality, event_type, description, associated_entity_ids,
                associated_entities_summary, source_record_locator
         FROM timeline_events
         WHERE case_id = $1 AND analysis_run_id = $2
           AND ($3::TEXT IS NULL OR event_type = $3)
           AND ($4::TEXT IS NULL OR original_filename = $4)
         ORDER BY normalized_timestamp ASC NULLS LAST, source_sequence ASC",
    )
    .bind(&case_id)
    .bind(rid)
    .bind(query.event_type.as_deref())
    .bind(query.source_file.as_deref())
    .fetch_all(&state.pool)
    .await?;

    let mut comparable = Vec::new();
    let mut uncomparable = Vec::new();
    let mut ambiguous_count = 0usize;
    let mut missing_count = 0usize;
    let mut invalid_count = 0usize;

    for r in rows {
        let item = TimelineEventItem {
            id: r.0,
            evidence_id: r.1,
            record_id: r.2,
            original_filename: r.3,
            original_timestamp: r.4,
            normalized_timestamp: r
                .5
                .map(|dt| dt.to_rfc3339_opts(chrono::SecondsFormat::Secs, true)),
            timezone_info: r.6,
            timestamp_quality: r.7.clone(),
            event_type: r.8,
            description: r.9,
            associated_entity_ids: serde_json::from_str(&r.10).unwrap_or_default(),
            associated_entities_summary: serde_json::from_str(&r.11).unwrap_or_default(),
            source_record_locator: r.12,
        };
        match r.7.as_str() {
            "COMPARABLE" => comparable.push(item),
            "AMBIGUOUS_NO_TIMEZONE" | "AMBIGUOUS_FORMAT" => {
                ambiguous_count += 1;
                uncomparable.push(item);
            }
            "INVALID" => {
                invalid_count += 1;
                uncomparable.push(item);
            }
            _ => {
                missing_count += 1;
                uncomparable.push(item);
            }
        }
    }

    if desc {
        comparable.reverse();
    }

    let comparable_count = comparable.len();
    let include_uncomp = query.include_uncomparable.unwrap_or(true);
    Ok(Json(TimelineResponse {
        case_id,
        analysis_run_id: run_id,
        comparable_count,
        ambiguous_count,
        missing_count,
        invalid_count,
        items: comparable,
        uncomparable_items: if include_uncomp {
            uncomparable
        } else {
            vec![]
        },
    }))
}

async fn list_events(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Query(query): Query<TimelineQuery>,
) -> Result<Json<Value>, AppError> {
    let Json(tl) = get_timeline(State(state), auth, Path(case_id), Query(query)).await?;
    let mut all = tl.items;
    all.extend(tl.uncomparable_items);
    let total = all.len();
    Ok(Json(serde_json::json!({
        "case_id": tl.case_id,
        "analysis_run_id": tl.analysis_run_id,
        "items": all,
        "total": total
    })))
}
