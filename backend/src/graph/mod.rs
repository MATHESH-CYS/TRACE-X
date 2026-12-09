use axum::extract::{Path, Query, State};
use axum::routing::get;
use axum::{Json, Router};
use serde::Deserialize;
use serde_json::{json, Value};
use std::collections::{HashMap, HashSet};

use crate::errors::AppError;
use crate::security::{ensure_case_access, validate_uuid, OptionalAuthUser};
use crate::AppState;

#[derive(Debug, Deserialize)]
pub struct GraphQuery {
    pub node_types: Option<String>,
    pub search: Option<String>,
    pub max_nodes: Option<usize>,
    pub analysis_run_id: Option<String>,
}

pub fn router() -> Router<AppState> {
    Router::new().route("/cases/:case_id/graph", get(get_case_graph))
}

async fn get_case_graph(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Query(query): Query<GraphQuery>,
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

    let allowed_types: Option<HashSet<String>> = query.node_types.as_deref().map(|s| {
        s.split(',')
            .map(|t| t.trim().to_uppercase())
            .filter(|t| !t.is_empty())
            .collect()
    });
    let search_lower = query
        .search
        .as_deref()
        .map(|s| s.trim().to_lowercase())
        .filter(|s| !s.is_empty());
    let max_nodes = query.max_nodes.unwrap_or(150).min(500);

    let ev_rows: Vec<(String, String, String, String)> = sqlx::query_as(
        "SELECT id, original_filename, file_type, sha256_hash FROM evidence_items WHERE case_id = $1",
    )
    .bind(&case_id)
    .fetch_all(&state.pool)
    .await?;

    let mut nodes: Vec<Value> = Vec::new();
    let mut edges: Vec<Value> = Vec::new();
    let mut node_ids: HashSet<String> = HashSet::new();

    for (ev_id, fname, ftype, sha) in ev_rows {
        if let Some(ref allow) = allowed_types {
            if !allow.contains("EVIDENCE_FILE") {
                continue;
            }
        }
        if let Some(ref s) = search_lower {
            if !fname.to_lowercase().contains(s) {
                continue;
            }
        }
        if nodes.len() >= max_nodes {
            break;
        }
        let nid = format!("evidence:{}", ev_id);
        node_ids.insert(nid.clone());
        nodes.push(json!({
            "id": nid,
            "node_type": "EVIDENCE_FILE",
            "label": fname,
            "metadata": { "evidence_id": ev_id, "file_type": ftype, "sha256_hash": sha }
        }));
    }

    if let Some(ref rid) = run_id {
        let occ_rows: Vec<(String, String, String, String, String)> = sqlx::query_as(
            "SELECT eo.entity_id, e.entity_type, e.normalized_value, eo.evidence_id, eo.record_locator
             FROM entity_occurrences eo
             JOIN entities e ON e.id = eo.entity_id
             WHERE eo.case_id = $1 AND eo.analysis_run_id = $2",
        )
        .bind(&case_id)
        .bind(rid)
        .fetch_all(&state.pool)
        .await?;

        let mut edge_counts: HashMap<(String, String), usize> = HashMap::new();
        for (ent_id, etype, norm, ev_id, _loc) in occ_rows {
            if let Some(ref allow) = allowed_types {
                if !allow.contains(&etype) {
                    continue;
                }
            }
            if let Some(ref s) = search_lower {
                if !norm.to_lowercase().contains(s) {
                    continue;
                }
            }
            let ent_nid = format!("entity:{}", ent_id);
            if !node_ids.contains(&ent_nid) && nodes.len() < max_nodes {
                node_ids.insert(ent_nid.clone());
                nodes.push(json!({
                    "id": ent_nid,
                    "node_type": etype,
                    "label": norm,
                    "metadata": { "entity_id": ent_id, "entity_type": etype }
                }));
            }
            let ev_nid = format!("evidence:{}", ev_id);
            if node_ids.contains(&ent_nid) && node_ids.contains(&ev_nid) {
                *edge_counts.entry((ent_nid, ev_nid)).or_insert(0) += 1;
            }
        }

        for ((src, dst), weight) in edge_counts {
            edges.push(json!({
                "id": format!("edge:{}:{}", src, dst),
                "source": src,
                "target": dst,
                "edge_type": "APPEARS_IN",
                "weight": weight
            }));
        }
    }

    Ok(Json(json!({
        "case_id": case_id,
        "analysis_run_id": run_id,
        "node_count": nodes.len(),
        "edge_count": edges.len(),
        "nodes": nodes,
        "edges": edges
    })))
}
