use axum::extract::{Path, Query, State};
use axum::http::StatusCode;
use axum::routing::{get, post};
use axum::{Json, Router};
use chrono::{DateTime, Utc};
use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::HashMap;
use uuid::Uuid;

use crate::correlation::build_case_correlations_for_run;
use crate::errors::AppError;
use crate::extraction::extract_entities_from_text;
use crate::forensics::run_detection_rules_for_run;
use crate::parsers::parse_evidence_bytes;
use crate::security::{ensure_case_access, validate_uuid, OptionalAuthUser};
use crate::services::audit_service::log_audit_event;
use crate::timeline::build_timeline_events_for_run;
use crate::AppState;

#[derive(Debug, Deserialize)]
pub struct EntitiesQuery {
    pub entity_type: Option<String>,
    pub search: Option<String>,
    pub analysis_run_id: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct RecordsQuery {
    pub analysis_run_id: Option<String>,
}

pub fn router() -> Router<AppState> {
    Router::new()
        .route(
            "/cases/:case_id/analysis-runs",
            post(trigger_analysis_run).get(list_analysis_runs),
        )
        .route("/analysis-runs/:analysis_run_id", get(get_analysis_run))
        .route("/cases/:case_id/entities", get(list_case_entities))
        .route("/evidence/:evidence_id/records", get(list_evidence_records))
}

async fn trigger_analysis_run(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
) -> Result<(StatusCode, Json<Value>), AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let evidence_items: Vec<(String, String, String, String)> = sqlx::query_as(
        "SELECT id, original_filename, storage_path, file_type FROM evidence_items WHERE case_id = $1 ORDER BY uploaded_at ASC",
    )
    .bind(&case_id)
    .fetch_all(&state.pool)
    .await?;

    let run_id = Uuid::new_v4().to_string();
    let started_at = Utc::now();

    sqlx::query(
        "INSERT INTO analysis_runs (id, case_id, status, total_files, started_at) VALUES ($1, $2, 'running', $3, $4)",
    )
    .bind(&run_id)
    .bind(&case_id)
    .bind(evidence_items.len() as i32)
    .bind(started_at)
    .execute(&state.pool)
    .await?;

    let mut processed_files = 0i32;
    let mut skipped_files = 0i32;
    let mut failed_files = 0i32;
    let mut records_created = 0i32;
    let mut occurrences_created = 0i32;
    let mut file_results = Vec::new();
    let mut entity_cache: HashMap<(String, String), String> = HashMap::new();

    for (ev_id, fname, storage_path, ftype) in &evidence_items {
        let abs_path = state.config.storage_dir.join(storage_path);
        let Ok(bytes) = tokio::fs::read(&abs_path).await else {
            failed_files += 1;
            file_results.push(json!({ "evidence_id": ev_id, "filename": fname, "status": "failed", "reason": "File missing on disk" }));
            continue;
        };

        let parsed = match parse_evidence_bytes(ftype, &bytes) {
            Ok(recs) => recs,
            Err(err) => {
                skipped_files += 1;
                file_results.push(json!({ "evidence_id": ev_id, "filename": fname, "status": "skipped", "reason": err }));
                continue;
            }
        };

        let mut file_recs = 0usize;
        for rec in parsed {
            let rec_id = Uuid::new_v4().to_string();
            sqlx::query(
                "INSERT INTO evidence_records (id, analysis_run_id, case_id, evidence_id, original_filename, record_locator, content, parsed_fields, observed_timestamp, parser_type, parsing_status)
                 VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, 'parsed')",
            )
            .bind(&rec_id)
            .bind(&run_id)
            .bind(&case_id)
            .bind(ev_id)
            .bind(fname)
            .bind(&rec.record_locator)
            .bind(&rec.content)
            .bind(rec.parsed_fields.to_string())
            .bind(rec.observed_timestamp)
            .bind(&rec.parser_type)
            .execute(&state.pool)
            .await?;

            file_recs += 1;
            records_created += 1;

            let candidates = extract_entities_from_text(&rec.content);
            for cand in candidates {
                let key = (cand.entity_type.clone(), cand.normalized_value.clone());
                let entity_id = if let Some(eid) = entity_cache.get(&key) {
                    eid.clone()
                } else {
                    let existing: Option<String> = sqlx::query_scalar(
                        "SELECT id FROM entities WHERE case_id = $1 AND entity_type = $2 AND normalized_value = $3",
                    )
                    .bind(&case_id)
                    .bind(&cand.entity_type)
                    .bind(&cand.normalized_value)
                    .fetch_optional(&state.pool)
                    .await?;

                    let eid = match existing {
                        Some(id) => id,
                        None => {
                            let new_id = Uuid::new_v4().to_string();
                            sqlx::query(
                                "INSERT INTO entities (id, case_id, entity_type, original_value, normalized_value, first_seen_at, last_seen_at)
                                 VALUES ($1, $2, $3, $4, $5, $6, $6)
                                 ON CONFLICT (case_id, entity_type, normalized_value) DO NOTHING",
                            )
                            .bind(&new_id)
                            .bind(&case_id)
                            .bind(&cand.entity_type)
                            .bind(&cand.original_value)
                            .bind(&cand.normalized_value)
                            .bind(rec.observed_timestamp)
                            .execute(&state.pool)
                            .await?;
                            new_id
                        }
                    };
                    entity_cache.insert(key, eid.clone());
                    eid
                };

                let occ_id = Uuid::new_v4().to_string();
                let ctx: String = rec.content.chars().take(180).collect();
                sqlx::query(
                    "INSERT INTO entity_occurrences (id, analysis_run_id, case_id, entity_id, evidence_id, record_id, entity_type, original_value, normalized_value, record_locator, context, observed_timestamp, extraction_method, created_at)
                     VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
                     ON CONFLICT (analysis_run_id, entity_id, evidence_id, record_locator, original_value) DO NOTHING",
                )
                .bind(&occ_id)
                .bind(&run_id)
                .bind(&case_id)
                .bind(&entity_id)
                .bind(ev_id)
                .bind(&rec_id)
                .bind(&cand.entity_type)
                .bind(&cand.original_value)
                .bind(&cand.normalized_value)
                .bind(&rec.record_locator)
                .bind(&ctx)
                .bind(rec.observed_timestamp)
                .bind(&cand.extraction_method)
                .bind(Utc::now())
                .execute(&state.pool)
                .await?;
                occurrences_created += 1;
            }
        }

        sqlx::query("UPDATE evidence_items SET processing_status = 'processed' WHERE id = $1")
            .bind(ev_id)
            .execute(&state.pool)
            .await?;

        processed_files += 1;
        file_results.push(json!({ "evidence_id": ev_id, "filename": fname, "status": "processed", "records_created": file_recs }));
    }

    let _ = build_case_correlations_for_run(&state.pool, &case_id, &run_id).await?;
    let _ = build_timeline_events_for_run(&state.pool, &case_id, &run_id).await?;
    let _ = run_detection_rules_for_run(&state.pool, &state.config, &case_id, &run_id).await?;

    let completed_at = Utc::now();
    let entities_extracted = entity_cache.len() as i32;

    sqlx::query(
        "UPDATE analysis_runs SET status = 'completed', processed_files = $1, skipped_files = $2, failed_files = $3,
                records_created = $4, entities_extracted = $5, occurrences_created = $6, file_results = $7, completed_at = $8
         WHERE id = $9",
    )
    .bind(processed_files)
    .bind(skipped_files)
    .bind(failed_files)
    .bind(records_created)
    .bind(entities_extracted)
    .bind(occurrences_created)
    .bind(serde_json::to_string(&file_results).unwrap_or_default())
    .bind(completed_at)
    .bind(&run_id)
    .execute(&state.pool)
    .await?;

    log_audit_event(
        &state.pool,
        auth.0.as_ref().map(|u| u.user_id.as_str()),
        Some(&case_id),
        "ANALYSIS_RUN",
        "analysis_run",
        Some(&run_id),
        json!({ "processed_files": processed_files, "records_created": records_created, "entities_extracted": entities_extracted }),
    )
    .await;

    Ok((
        StatusCode::CREATED,
        Json(json!({
            "id": run_id,
            "case_id": case_id,
            "status": "completed",
            "total_files": evidence_items.len(),
            "processed_files": processed_files,
            "skipped_files": skipped_files,
            "failed_files": failed_files,
            "records_created": records_created,
            "entities_extracted": entities_extracted,
            "occurrences_created": occurrences_created,
            "file_results": file_results,
            "started_at": started_at.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
            "completed_at": completed_at.to_rfc3339_opts(chrono::SecondsFormat::Secs, true)
        })),
    ))
}

async fn list_analysis_runs(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
) -> Result<Json<Value>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let rows: Vec<(String, String, i32, i32, i32, i32, i32, i32, i32, DateTime<Utc>, Option<DateTime<Utc>>)> = sqlx::query_as(
        "SELECT id, status, total_files, processed_files, skipped_files, failed_files, records_created, entities_extracted, occurrences_created, started_at, completed_at
         FROM analysis_runs WHERE case_id = $1 ORDER BY started_at DESC",
    )
    .bind(&case_id)
    .fetch_all(&state.pool)
    .await?;

    let items: Vec<Value> = rows
        .into_iter()
        .map(|r| {
            json!({
                "id": r.0,
                "case_id": case_id,
                "status": r.1,
                "total_files": r.2,
                "processed_files": r.3,
                "skipped_files": r.4,
                "failed_files": r.5,
                "records_created": r.6,
                "entities_extracted": r.7,
                "occurrences_created": r.8,
                "started_at": r.9.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
                "completed_at": r.10.map(|dt| dt.to_rfc3339_opts(chrono::SecondsFormat::Secs, true))
            })
        })
        .collect();

    Ok(Json(json!({ "items": items, "total": items.len() })))
}

async fn get_analysis_run(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(analysis_run_id): Path<String>,
) -> Result<Json<Value>, AppError> {
    let run_id = validate_uuid(&analysis_run_id, "analysis_run_id")?;
    let row: (String, String, String, i32, i32, i32, i32, i32, i32, i32, String, DateTime<Utc>, Option<DateTime<Utc>>) = sqlx::query_as(
        "SELECT id, case_id, status, total_files, processed_files, skipped_files, failed_files, records_created, entities_extracted, occurrences_created, file_results, started_at, completed_at
         FROM analysis_runs WHERE id = $1",
    )
    .bind(&run_id)
    .fetch_optional(&state.pool)
    .await?
    .ok_or_else(|| AppError::not_found("Analysis run not found"))?;

    ensure_case_access(&state.pool, &row.1, &auth).await?;

    Ok(Json(json!({
        "id": row.0,
        "case_id": row.1,
        "status": row.2,
        "total_files": row.3,
        "processed_files": row.4,
        "skipped_files": row.5,
        "failed_files": row.6,
        "records_created": row.7,
        "entities_extracted": row.8,
        "occurrences_created": row.9,
        "file_results": serde_json::from_str::<Value>(&row.10).unwrap_or(json!([])),
        "started_at": row.11.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
        "completed_at": row.12.map(|dt| dt.to_rfc3339_opts(chrono::SecondsFormat::Secs, true))
    })))
}

async fn list_case_entities(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Query(query): Query<EntitiesQuery>,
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
        return Ok(Json(json!({ "case_id": case_id, "analysis_run_id": null, "items": [], "total": 0 })));
    };

    let rows: Vec<(String, String, String, String, i64, i64)> = sqlx::query_as(
        "SELECT e.id, e.entity_type, e.original_value, e.normalized_value,
                COUNT(eo.id) as occ_count, COUNT(DISTINCT eo.evidence_id) as file_count
         FROM entities e
         JOIN entity_occurrences eo ON eo.entity_id = e.id AND eo.analysis_run_id = $2
         WHERE e.case_id = $1
           AND ($3::TEXT IS NULL OR e.entity_type = $3)
           AND ($4::TEXT IS NULL OR LOWER(e.normalized_value) LIKE $4)
         GROUP BY e.id, e.entity_type, e.original_value, e.normalized_value
         ORDER BY occ_count DESC",
    )
    .bind(&case_id)
    .bind(rid)
    .bind(query.entity_type.as_deref().map(str::to_uppercase))
    .bind(query.search.as_deref().map(|s| format!("%{}%", s.trim().to_lowercase())))
    .fetch_all(&state.pool)
    .await?;

    let items: Vec<Value> = rows
        .into_iter()
        .map(|(id, et, ov, nv, oc, fc)| {
            json!({
                "id": id,
                "entity_type": et,
                "original_value": ov,
                "normalized_value": nv,
                "occurrence_count": oc,
                "source_file_count": fc
            })
        })
        .collect();

    Ok(Json(json!({ "case_id": case_id, "analysis_run_id": run_id, "items": items, "total": items.len() })))
}

async fn list_evidence_records(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(evidence_id): Path<String>,
    Query(query): Query<RecordsQuery>,
) -> Result<Json<Value>, AppError> {
    let evidence_id = validate_uuid(&evidence_id, "evidence_id")?;
    let case_id: String = sqlx::query_scalar("SELECT case_id FROM evidence_items WHERE id = $1")
        .bind(&evidence_id)
        .fetch_optional(&state.pool)
        .await?
        .ok_or_else(|| AppError::not_found("Evidence item not found"))?;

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
        return Ok(Json(json!({ "evidence_id": evidence_id, "items": [], "total": 0 })));
    };

    let rows: Vec<(String, String, String, String, Option<DateTime<Utc>>, String)> = sqlx::query_as(
        "SELECT id, record_locator, content, parsed_fields, observed_timestamp, parser_type
         FROM evidence_records WHERE evidence_id = $1 AND analysis_run_id = $2 ORDER BY id ASC LIMIT 500",
    )
    .bind(&evidence_id)
    .bind(rid)
    .fetch_all(&state.pool)
    .await?;

    let items: Vec<Value> = rows
        .into_iter()
        .map(|(id, loc, content, pf, ts, pt)| {
            json!({
                "id": id,
                "record_locator": loc,
                "content": content,
                "parsed_fields": serde_json::from_str::<Value>(&pf).unwrap_or(json!({})),
                "observed_timestamp": ts.map(|dt| dt.to_rfc3339_opts(chrono::SecondsFormat::Secs, true)),
                "parser_type": pt
            })
        })
        .collect();

    Ok(Json(json!({ "evidence_id": evidence_id, "analysis_run_id": run_id, "items": items, "total": items.len() })))
}
