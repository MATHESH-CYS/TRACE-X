use axum::extract::{Path, Query, State};
use axum::routing::get;
use axum::{Json, Router};
use chrono::Utc;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sqlx::PgPool;
use std::collections::{HashMap, HashSet};
use uuid::Uuid;

use crate::errors::AppError;
use crate::security::{ensure_case_access, validate_uuid, OptionalAuthUser};
use crate::AppState;

pub async fn build_case_correlations_for_run(
    pool: &PgPool,
    case_id: &str,
    run_id: &str,
) -> Result<usize, AppError> {
    sqlx::query(
        "INSERT INTO correlation_rules (id, name, description, relationship_type, is_active) VALUES
         ('RULE_CROSS_SOURCE_EXACT', 'Cross-Source Exact Normalized Match', 'Matches identical normalized entities across 2 or more distinct evidence files.', 'CROSS_SOURCE_EXACT_MATCH', TRUE),
         ('RULE_APPEARS_IN_EVIDENCE', 'Entity Appears In Evidence', 'Links an extracted entity to each evidence file where it was observed.', 'APPEARS_IN_EVIDENCE', TRUE)
         ON CONFLICT (id) DO NOTHING",
    )
    .execute(pool)
    .await?;

    let occs: Vec<(String, String, String, String, String, String, String)> = sqlx::query_as(
        "SELECT eo.id, eo.entity_id, eo.evidence_id, eo.record_id, eo.entity_type, eo.normalized_value, eo.record_locator
         FROM entity_occurrences eo
         WHERE eo.case_id = $1 AND eo.analysis_run_id = $2",
    )
    .bind(case_id)
    .bind(run_id)
    .fetch_all(pool)
    .await?;

    let mut by_entity: HashMap<String, Vec<(String, String, String, String, String, String)>> =
        HashMap::new();
    for (occ_id, entity_id, ev_id, rec_id, etype, norm, loc) in occs {
        by_entity
            .entry(entity_id)
            .or_default()
            .push((occ_id, ev_id, rec_id, etype, norm, loc));
    }

    let now = Utc::now();
    let mut created = 0usize;

    for (entity_id, list) in by_entity {
        let mut by_ev: HashMap<String, Vec<(String, String, String)>> = HashMap::new();
        let etype = list[0].3.clone();
        let norm = list[0].4.clone();

        for (occ_id, ev_id, rec_id, _, _, loc) in &list {
            by_ev
                .entry(ev_id.clone())
                .or_default()
                .push((occ_id.clone(), rec_id.clone(), loc.clone()));
        }

        // 1. APPEARS_IN_EVIDENCE links
        for (ev_id, ev_occs) in &by_ev {
            let rel_id = Uuid::new_v4().to_string();
            let dedup_key = format!("APPEARS_IN:{}:{}", entity_id, ev_id);
            let occ_ids: Vec<String> = ev_occs.iter().map(|o| o.0.clone()).collect();
            let refs: Vec<Value> = ev_occs
                .iter()
                .map(|o| json!({ "evidence_id": ev_id, "record_id": o.1, "record_locator": o.2 }))
                .collect();
            let explanation = format!(
                "{} '{}' observed {} time(s) in evidence {}.",
                etype,
                norm,
                ev_occs.len(),
                ev_id
            );

            sqlx::query(
                "INSERT INTO relationships (id, case_id, analysis_run_id, dedup_key, relationship_type, source_entity_id, target_entity_id, target_evidence_id, rule_id, explanation, source_file_count, occurrence_count, supporting_occurrence_ids, supporting_evidence_ids, source_record_references, created_at)
                 VALUES ($1, $2, $3, $4, 'APPEARS_IN_EVIDENCE', $5, NULL, $6, 'RULE_APPEARS_IN_EVIDENCE', $7, 1, $8, $9, $10, $11, $12)
                 ON CONFLICT (analysis_run_id, dedup_key) DO NOTHING",
            )
            .bind(&rel_id)
            .bind(case_id)
            .bind(run_id)
            .bind(&dedup_key)
            .bind(&entity_id)
            .bind(ev_id)
            .bind(&explanation)
            .bind(ev_occs.len() as i32)
            .bind(serde_json::to_string(&occ_ids).unwrap_or_default())
            .bind(serde_json::to_string(&vec![ev_id]).unwrap_or_default())
            .bind(serde_json::to_string(&refs).unwrap_or_default())
            .bind(now)
            .execute(pool)
            .await?;

            created += 1;
        }

        // 2. CROSS_SOURCE_EXACT_MATCH when >= 2 distinct evidence files
        if by_ev.len() >= 2 {
            let rel_id = Uuid::new_v4().to_string();
            let dedup_key = format!("CROSS_SOURCE:{}", entity_id);
            let ev_ids: Vec<String> = by_ev.keys().cloned().collect();
            let occ_ids: Vec<String> = list.iter().map(|o| o.0.clone()).collect();
            let refs: Vec<Value> = list
                .iter()
                .map(|o| json!({ "evidence_id": o.1, "record_id": o.2, "record_locator": o.5 }))
                .collect();
            let explanation = format!(
                "{} '{}' appears across {} distinct evidence files ({} total occurrences).",
                etype,
                norm,
                ev_ids.len(),
                list.len()
            );

            sqlx::query(
                "INSERT INTO relationships (id, case_id, analysis_run_id, dedup_key, relationship_type, source_entity_id, target_entity_id, target_evidence_id, rule_id, explanation, source_file_count, occurrence_count, supporting_occurrence_ids, supporting_evidence_ids, source_record_references, created_at)
                 VALUES ($1, $2, $3, $4, 'CROSS_SOURCE_EXACT_MATCH', $5, NULL, NULL, 'RULE_CROSS_SOURCE_EXACT', $6, $7, $8, $9, $10, $11, $12)
                 ON CONFLICT (analysis_run_id, dedup_key) DO NOTHING",
            )
            .bind(&rel_id)
            .bind(case_id)
            .bind(run_id)
            .bind(&dedup_key)
            .bind(&entity_id)
            .bind(&explanation)
            .bind(ev_ids.len() as i32)
            .bind(list.len() as i32)
            .bind(serde_json::to_string(&occ_ids).unwrap_or_default())
            .bind(serde_json::to_string(&ev_ids).unwrap_or_default())
            .bind(serde_json::to_string(&refs).unwrap_or_default())
            .bind(now)
            .execute(pool)
            .await?;

            for (occ_id, ev_id, rec_id, _, _, _) in &list {
                let ro_id = Uuid::new_v4().to_string();
                sqlx::query(
                    "INSERT INTO relationship_occurrences (id, relationship_id, occurrence_id, evidence_id, record_id)
                     VALUES ($1, $2, $3, $4, $5) ON CONFLICT (relationship_id, occurrence_id) DO NOTHING",
                )
                .bind(&ro_id)
                .bind(&rel_id)
                .bind(occ_id)
                .bind(ev_id)
                .bind(rec_id)
                .execute(pool)
                .await?;
            }

            created += 1;
        }
    }

    Ok(created)
}

#[derive(Debug, Deserialize)]
pub struct CorrelationQuery {
    pub entity_type: Option<String>,
    pub search: Option<String>,
    pub analysis_run_id: Option<String>,
}

#[derive(Debug, Serialize)]
pub struct CorrelationItem {
    pub id: String,
    pub entity_id: String,
    pub entity_type: String,
    pub normalized_value: String,
    pub relationship_type: String,
    pub explanation: String,
    pub source_file_count: i32,
    pub occurrence_count: i32,
    pub supporting_evidence_ids: Vec<String>,
    pub source_record_references: Value,
    pub created_at: String,
}

#[derive(Debug, Serialize)]
pub struct CorrelationListResponse {
    pub case_id: String,
    pub analysis_run_id: Option<String>,
    pub items: Vec<CorrelationItem>,
    pub total: usize,
}

#[derive(Debug, Serialize)]
pub struct CorrelationSummaryResponse {
    pub case_id: String,
    pub analysis_run_id: Option<String>,
    pub total_correlated_entities: usize,
    pub total_relationships: usize,
    pub total_entity_evidence_links: usize,
    pub total_supporting_occurrences: i64,
    pub distinct_source_files_involved: usize,
    pub by_entity_type: HashMap<String, usize>,
    pub rules_applied: Vec<String>,
}

pub fn router() -> Router<AppState> {
    Router::new()
        .route("/cases/:case_id/correlations", get(list_correlations))
        .route(
            "/cases/:case_id/correlations/summary",
            get(correlation_summary),
        )
        .route(
            "/cases/:case_id/entities/:entity_id/related",
            get(related_entities),
        )
}

async fn resolve_latest_run(
    pool: &PgPool,
    case_id: &str,
    requested: Option<&str>,
) -> Result<Option<String>, AppError> {
    if let Some(id) = requested {
        let valid = validate_uuid(id, "analysis_run_id")?;
        return Ok(Some(valid));
    }
    let latest: Option<String> = sqlx::query_scalar(
        "SELECT id FROM analysis_runs WHERE case_id = $1 ORDER BY started_at DESC LIMIT 1",
    )
    .bind(case_id)
    .fetch_optional(pool)
    .await?;
    Ok(latest)
}

async fn list_correlations(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Query(query): Query<CorrelationQuery>,
) -> Result<Json<CorrelationListResponse>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let run_id = resolve_latest_run(&state.pool, &case_id, query.analysis_run_id.as_deref()).await?;
    let Some(ref rid) = run_id else {
        return Ok(Json(CorrelationListResponse {
            case_id,
            analysis_run_id: None,
            items: vec![],
            total: 0,
        }));
    };

    let rows: Vec<(
        String,
        String,
        String,
        String,
        String,
        String,
        i32,
        i32,
        String,
        String,
        chrono::DateTime<Utc>,
    )> = sqlx::query_as(
        "SELECT r.id, r.source_entity_id, e.entity_type, e.normalized_value, r.relationship_type,
                r.explanation, r.source_file_count, r.occurrence_count, r.supporting_evidence_ids,
                r.source_record_references, r.created_at
         FROM relationships r
         JOIN entities e ON e.id = r.source_entity_id
         WHERE r.case_id = $1 AND r.analysis_run_id = $2
           AND r.relationship_type = 'CROSS_SOURCE_EXACT_MATCH'
           AND ($3::TEXT IS NULL OR e.entity_type = $3)
           AND ($4::TEXT IS NULL OR LOWER(e.normalized_value) LIKE $4)
         ORDER BY r.source_file_count DESC, r.occurrence_count DESC",
    )
    .bind(&case_id)
    .bind(rid)
    .bind(query.entity_type.as_deref().map(str::to_uppercase))
    .bind(
        query
            .search
            .as_deref()
            .map(|s| format!("%{}%", s.trim().to_lowercase())),
    )
    .fetch_all(&state.pool)
    .await?;

    let items: Vec<CorrelationItem> = rows
        .into_iter()
        .map(|r| CorrelationItem {
            id: r.0,
            entity_id: r.1,
            entity_type: r.2,
            normalized_value: r.3,
            relationship_type: r.4,
            explanation: r.5,
            source_file_count: r.6,
            occurrence_count: r.7,
            supporting_evidence_ids: serde_json::from_str(&r.8).unwrap_or_default(),
            source_record_references: serde_json::from_str(&r.9).unwrap_or(json!([])),
            created_at: r.10.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
        })
        .collect();

    let total = items.len();
    Ok(Json(CorrelationListResponse {
        case_id,
        analysis_run_id: run_id,
        items,
        total,
    }))
}

async fn correlation_summary(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Query(query): Query<CorrelationQuery>,
) -> Result<Json<CorrelationSummaryResponse>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let run_id = resolve_latest_run(&state.pool, &case_id, query.analysis_run_id.as_deref()).await?;
    let Some(ref rid) = run_id else {
        return Ok(Json(CorrelationSummaryResponse {
            case_id,
            analysis_run_id: None,
            total_correlated_entities: 0,
            total_relationships: 0,
            total_entity_evidence_links: 0,
            total_supporting_occurrences: 0,
            distinct_source_files_involved: 0,
            by_entity_type: HashMap::new(),
            rules_applied: vec![],
        }));
    };

    let rows: Vec<(String, String, i32, String)> = sqlx::query_as(
        "SELECT r.relationship_type, e.entity_type, r.occurrence_count, r.supporting_evidence_ids
         FROM relationships r
         JOIN entities e ON e.id = r.source_entity_id
         WHERE r.case_id = $1 AND r.analysis_run_id = $2",
    )
    .bind(&case_id)
    .bind(rid)
    .fetch_all(&state.pool)
    .await?;

    let mut cross_count = 0usize;
    let mut link_count = 0usize;
    let mut total_occ = 0i64;
    let mut ev_set = HashSet::new();
    let mut by_type: HashMap<String, usize> = HashMap::new();

    for (rtype, etype, occ_cnt, ev_json) in rows {
        if rtype == "CROSS_SOURCE_EXACT_MATCH" {
            cross_count += 1;
            total_occ += occ_cnt as i64;
            *by_type.entry(etype).or_insert(0) += 1;
            let evs: Vec<String> = serde_json::from_str(&ev_json).unwrap_or_default();
            for e in evs {
                ev_set.insert(e);
            }
        } else {
            link_count += 1;
        }
    }

    Ok(Json(CorrelationSummaryResponse {
        case_id,
        analysis_run_id: run_id,
        total_correlated_entities: cross_count,
        total_relationships: cross_count,
        total_entity_evidence_links: link_count,
        total_supporting_occurrences: total_occ,
        distinct_source_files_involved: ev_set.len(),
        by_entity_type: by_type,
        rules_applied: vec!["CROSS_SOURCE_EXACT_MATCH".to_string()],
    }))
}

async fn related_entities(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path((case_id, entity_id)): Path<(String, String)>,
    Query(query): Query<CorrelationQuery>,
) -> Result<Json<Value>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    let entity_id = validate_uuid(&entity_id, "entity_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let entity_exists: Option<(String, String)> = sqlx::query_as(
        "SELECT entity_type, normalized_value FROM entities WHERE id = $1 AND case_id = $2",
    )
    .bind(&entity_id)
    .bind(&case_id)
    .fetch_optional(&state.pool)
    .await?;

    let (etype, norm) =
        entity_exists.ok_or_else(|| AppError::not_found("Entity not found in this case"))?;

    let run_id = resolve_latest_run(&state.pool, &case_id, query.analysis_run_id.as_deref()).await?;
    let Some(ref rid) = run_id else {
        return Ok(json!({
            "entity_id": entity_id,
            "entity_type": etype,
            "normalized_value": norm,
            "evidence_links": [],
            "co_occurring_entities": []
        })
        .into());
    };

    let ev_ids: Vec<String> = sqlx::query_scalar(
        "SELECT DISTINCT evidence_id FROM entity_occurrences
         WHERE case_id = $1 AND analysis_run_id = $2 AND entity_id = $3",
    )
    .bind(&case_id)
    .bind(rid)
    .bind(&entity_id)
    .fetch_all(&state.pool)
    .await?;

    let co_rows: Vec<(String, String, String, i64)> = sqlx::query_as(
        "SELECT e.id, e.entity_type, e.normalized_value, COUNT(*) as cnt
         FROM entity_occurrences eo
         JOIN entities e ON e.id = eo.entity_id
         WHERE eo.case_id = $1 AND eo.analysis_run_id = $2
           AND eo.entity_id <> $3
           AND eo.evidence_id = ANY($4)
         GROUP BY e.id, e.entity_type, e.normalized_value
         ORDER BY cnt DESC
         LIMIT 50",
    )
    .bind(&case_id)
    .bind(rid)
    .bind(&entity_id)
    .bind(&ev_ids)
    .fetch_all(&state.pool)
    .await?;

    let co_occurring: Vec<Value> = co_rows
        .into_iter()
        .map(|(id, et, nv, cnt)| {
            json!({
                "entity_id": id,
                "entity_type": et,
                "normalized_value": nv,
                "relationship_type": "CO_OCCURS_IN_EVIDENCE",
                "shared_occurrence_count": cnt
            })
        })
        .collect();

    Ok(Json(json!({
        "entity_id": entity_id,
        "entity_type": etype,
        "normalized_value": norm,
        "evidence_ids": ev_ids,
        "co_occurring_entities": co_occurring
    })))
}
