use axum::extract::{Path, Query, State};
use axum::http::{header, HeaderMap, HeaderValue, StatusCode};
use axum::response::IntoResponse;
use axum::routing::{get, post};
use axum::{Json, Router};
use chrono::{DateTime, Utc};
use printpdf::{BuiltinFont, Mm, PdfDocument};
use serde::Deserialize;
use serde_json::{json, Value};
use std::io::BufWriter;
use uuid::Uuid;

use crate::errors::AppError;
use crate::routes::evidence::compute_sha256_hex;
use crate::security::{ensure_case_access, validate_uuid, OptionalAuthUser};
use crate::services::audit_service::log_audit_event;
use crate::AppState;

#[derive(Debug, Deserialize)]
pub struct ReportOverviewQuery {
    pub download: Option<bool>,
}

#[derive(Debug, Deserialize)]
pub struct ReportPreviewQuery {
    pub analyst_notes: Option<String>,
    pub analysis_run_id: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct ReportGenerateRequest {
    pub analyst_notes: Option<String>,
    pub analysis_run_id: Option<String>,
}

pub fn router() -> Router<AppState> {
    Router::new()
        .route("/cases/:case_id/report", get(get_report_overview))
        .route("/cases/:case_id/report/preview", get(preview_report))
        .route("/cases/:case_id/report/generate", post(generate_report))
}

async fn assemble_report_payload(
    state: &AppState,
    case_id: &str,
    analyst_notes: Option<&str>,
    requested_run_id: Option<&str>,
) -> Result<Value, AppError> {
    let case_row: (String, String, Option<String>, String, String, Option<String>, DateTime<Utc>) =
        sqlx::query_as(
            "SELECT case_number, title, description, status, priority, lead_investigator, created_at
             FROM cases WHERE id = $1",
        )
        .bind(case_id)
        .fetch_one(&state.pool)
        .await?;

    let run_id: Option<String> = match requested_run_id {
        Some(id) => Some(validate_uuid(id, "analysis_run_id")?),
        None => {
            sqlx::query_scalar(
                "SELECT id FROM analysis_runs WHERE case_id = $1 ORDER BY started_at DESC LIMIT 1",
            )
            .bind(case_id)
            .fetch_optional(&state.pool)
            .await?
        }
    };

    let evidence_rows: Vec<(String, String, String, i64, String, DateTime<Utc>)> = sqlx::query_as(
        "SELECT id, original_filename, file_type, file_size, sha256_hash, uploaded_at
         FROM evidence_items WHERE case_id = $1 ORDER BY uploaded_at DESC",
    )
    .bind(case_id)
    .fetch_all(&state.pool)
    .await?;

    let evidence_inventory: Vec<Value> = evidence_rows
        .into_iter()
        .map(|(id, name, ft, sz, sha, ts)| {
            json!({
                "id": id,
                "filename": name,
                "file_type": ft,
                "file_size": sz,
                "sha256_hash": sha,
                "uploaded_at": ts.to_rfc3339_opts(chrono::SecondsFormat::Secs, true)
            })
        })
        .collect();

    let entities: Vec<(String, String, String)> = sqlx::query_as(
        "SELECT id, entity_type, normalized_value FROM entities WHERE case_id = $1 ORDER BY entity_type, normalized_value LIMIT 200",
    )
    .bind(case_id)
    .fetch_all(&state.pool)
    .await?;

    let findings: Vec<(String, String, String, String, i32)> = if let Some(ref rid) = run_id {
        sqlx::query_as(
            "SELECT id, rule_id, title, severity, risk_score FROM findings WHERE case_id = $1 AND analysis_run_id = $2 ORDER BY risk_score DESC",
        )
        .bind(case_id)
        .bind(rid)
        .fetch_all(&state.pool)
        .await?
    } else {
        vec![]
    };

    let ai_rows: Vec<(String, String, String, String)> = sqlx::query_as(
        "SELECT id, task_type, model_name, response_json FROM ai_analyses WHERE case_id = $1 ORDER BY created_at DESC LIMIT 5",
    )
    .bind(case_id)
    .fetch_all(&state.pool)
    .await?;

    Ok(json!({
        "case": {
            "id": case_id,
            "case_number": case_row.0,
            "title": case_row.1,
            "description": case_row.2.unwrap_or_else(|| "Not Available".to_string()),
            "status": case_row.3,
            "priority": case_row.4,
            "lead_investigator": case_row.5.unwrap_or_else(|| "Not Available".to_string()),
            "created_at": case_row.6.to_rfc3339_opts(chrono::SecondsFormat::Secs, true)
        },
        "analysis_run_id": run_id,
        "evidence_inventory": evidence_inventory,
        "entities_count": entities.len(),
        "entities_sample": entities.into_iter().take(50).map(|(id, et, nv)| json!({"id": id, "entity_type": et, "normalized_value": nv})).collect::<Vec<_>>(),
        "findings": findings.into_iter().map(|(id, rid, t, sev, sc)| json!({"id": id, "rule_id": rid, "title": t, "severity": sev, "risk_score": sc})).collect::<Vec<_>>(),
        "analyst_notes": analyst_notes.unwrap_or("Not Available"),
        "ai_commentary": ai_rows.into_iter().map(|(id, tt, mn, rj)| json!({"id": id, "task_type": tt, "model_name": mn, "response": serde_json::from_str::<Value>(&rj).unwrap_or(Value::String(rj))})).collect::<Vec<_>>(),
        "methodology": "Deterministic parsing, regex/RFC entity normalization, exact cross-source correlation, UTC timeline ordering, and rule-based detection (R001-R005). Optional AI commentary is advisory and evidence-grounded.",
        "limitations": "Rule-based triage scores are non-probabilistic. Naive timestamps without timezone offsets are flagged as uncomparable rather than guessed.",
        "generated_at": Utc::now().to_rfc3339_opts(chrono::SecondsFormat::Secs, true)
    }))
}

fn render_pdf_bytes(payload: &Value) -> Result<Vec<u8>, AppError> {
    let case_num = payload["case"]["case_number"].as_str().unwrap_or("CASE");
    let title = payload["case"]["title"].as_str().unwrap_or("Investigation Report");
    let (doc, page1, layer1) =
        PdfDocument::new(&format!("CyberTrace Report {}", case_num), Mm(210.0), Mm(297.0), "Layer 1");
    let font = doc
        .add_builtin_font(BuiltinFont::Helvetica)
        .map_err(|e| AppError::Internal(format!("PDF font error: {}", e)))?;
    let font_bold = doc
        .add_builtin_font(BuiltinFont::HelveticaBold)
        .map_err(|e| AppError::Internal(format!("PDF font error: {}", e)))?;

    let layer = doc.get_page(page1).get_layer(layer1);
    let mut y = 275.0_f32;

    layer.use_text("CYBERTRACE AI - FORENSIC INVESTIGATION REPORT", 14.0, Mm(15.0), Mm(y), &font_bold);
    y -= 10.0;

    let lines = vec![
        format!("Case Number: {}", case_num),
        format!("Title: {}", title),
        format!("Status: {} | Priority: {}", payload["case"]["status"].as_str().unwrap_or("-"), payload["case"]["priority"].as_str().unwrap_or("-")),
        format!("Lead Investigator: {}", payload["case"]["lead_investigator"].as_str().unwrap_or("Not Available")),
        format!("Generated At: {}", payload["generated_at"].as_str().unwrap_or("-")),
        format!("Evidence Items: {}", payload["evidence_inventory"].as_array().map(|a| a.len()).unwrap_or(0)),
        format!("Extracted Entities: {}", payload["entities_count"].as_u64().unwrap_or(0)),
        format!("Detection Findings: {}", payload["findings"].as_array().map(|a| a.len()).unwrap_or(0)),
        format!("Analyst Notes: {}", payload["analyst_notes"].as_str().unwrap_or("Not Available")),
        "--- Evidence Inventory (SHA-256) ---".to_string(),
    ];

    for line in lines {
        if y < 20.0 {
            break;
        }
        layer.use_text(line, 10.0, Mm(15.0), Mm(y), &font);
        y -= 6.5;
    }

    if let Some(evs) = payload["evidence_inventory"].as_array() {
        for ev in evs.iter().take(15) {
            if y < 20.0 {
                break;
            }
            let line = format!(
                "- {} ({}) SHA256: {}",
                ev["filename"].as_str().unwrap_or("-"),
                ev["file_type"].as_str().unwrap_or("-"),
                ev["sha256_hash"].as_str().unwrap_or("-")
            );
            layer.use_text(line, 8.5, Mm(15.0), Mm(y), &font);
            y -= 5.5;
        }
    }

    if y > 25.0 {
        y -= 4.0;
        layer.use_text("--- Findings Summary ---", 10.0, Mm(15.0), Mm(y), &font_bold);
        y -= 6.0;
        if let Some(findings) = payload["findings"].as_array() {
            for f in findings.iter().take(12) {
                if y < 20.0 {
                    break;
                }
                let line = format!(
                    "[{}] {} ({}) - Score {}",
                    f["rule_id"].as_str().unwrap_or("-"),
                    f["title"].as_str().unwrap_or("-"),
                    f["severity"].as_str().unwrap_or("-"),
                    f["risk_score"].as_i64().unwrap_or(0)
                );
                layer.use_text(line, 8.5, Mm(15.0), Mm(y), &font);
                y -= 5.5;
            }
        }
    }

    let mut buf = BufWriter::new(Vec::new());
    doc.save(&mut buf)
        .map_err(|e| AppError::Internal(format!("Failed saving PDF: {}", e)))?;
    buf.into_inner()
        .map_err(|e| AppError::Internal(format!("PDF buffer error: {}", e)))
}

async fn get_report_overview(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Query(query): Query<ReportOverviewQuery>,
) -> Result<impl IntoResponse, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let rows: Vec<(String, String, i32, String, String, i64, String, Option<String>, DateTime<Utc>)> =
        sqlx::query_as(
            "SELECT id, title, report_version, filename, storage_path, file_size, sha256_hash, analyst_notes, generated_at
             FROM reports WHERE case_id = $1 ORDER BY generated_at DESC",
        )
        .bind(&case_id)
        .fetch_all(&state.pool)
        .await?;

    if query.download.unwrap_or(false) {
        let latest = rows
            .first()
            .ok_or_else(|| AppError::not_found("No generated report found for this case."))?;
        let full_path = state.config.storage_dir.join(&latest.4);
        let bytes = tokio::fs::read(&full_path)
            .await
            .map_err(|_| AppError::not_found("Generated report file not found on disk."))?;

        let mut headers = HeaderMap::new();
        headers.insert(header::CONTENT_TYPE, HeaderValue::from_static("application/pdf"));
        if let Ok(cd) = HeaderValue::from_str(&format!("attachment; filename=\"{}\"", latest.3)) {
            headers.insert(header::CONTENT_DISPOSITION, cd);
        }
        if let Ok(rid) = HeaderValue::from_str(&latest.0) {
            headers.insert("x-report-id", rid);
        }
        if let Ok(sha) = HeaderValue::from_str(&latest.6) {
            headers.insert("x-report-sha256", sha);
        }
        return Ok((StatusCode::OK, headers, bytes).into_response());
    }

    let reports: Vec<Value> = rows
        .into_iter()
        .map(|r| {
            json!({
                "id": r.0,
                "title": r.1,
                "report_version": r.2,
                "filename": r.3,
                "file_size": r.5,
                "sha256_hash": r.6,
                "analyst_notes": r.7,
                "generated_at": r.8.to_rfc3339_opts(chrono::SecondsFormat::Secs, true)
            })
        })
        .collect();

    Ok(Json(json!({
        "case_id": case_id,
        "has_generated_report": !reports.is_empty(),
        "latest_report": reports.first().cloned(),
        "reports": reports
    }))
    .into_response())
}

async fn preview_report(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Query(query): Query<ReportPreviewQuery>,
) -> Result<Json<Value>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;
    let payload = assemble_report_payload(
        &state,
        &case_id,
        query.analyst_notes.as_deref(),
        query.analysis_run_id.as_deref(),
    )
    .await?;
    Ok(Json(payload))
}

async fn generate_report(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    body: Option<Json<ReportGenerateRequest>>,
) -> Result<impl IntoResponse, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let req = body.map(|b| b.0).unwrap_or(ReportGenerateRequest {
        analyst_notes: None,
        analysis_run_id: None,
    });

    let payload = assemble_report_payload(
        &state,
        &case_id,
        req.analyst_notes.as_deref(),
        req.analysis_run_id.as_deref(),
    )
    .await?;

    let pdf_bytes = render_pdf_bytes(&payload)?;
    let sha256_hash = compute_sha256_hex(&pdf_bytes);
    let report_id = Uuid::new_v4().to_string();
    let case_num = payload["case"]["case_number"].as_str().unwrap_or("CASE");
    let filename = format!("CyberTrace_Report_{}.pdf", case_num);
    let rel_path = format!("reports/{}/{}.pdf", case_id, report_id);
    let abs_dir = state.config.storage_dir.join("reports").join(&case_id);
    tokio::fs::create_dir_all(&abs_dir)
        .await
        .map_err(|e| AppError::Internal(format!("Failed creating report directory: {}", e)))?;
    tokio::fs::write(abs_dir.join(format!("{}.pdf", report_id)), &pdf_bytes)
        .await
        .map_err(|e| AppError::Internal(format!("Failed writing report PDF: {}", e)))?;

    let version: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM reports WHERE case_id = $1")
        .bind(&case_id)
        .fetch_one(&state.pool)
        .await?;

    let now = Utc::now();
    sqlx::query(
        "INSERT INTO reports (id, case_id, analysis_run_id, title, report_version, filename, storage_path, file_size, sha256_hash, analyst_notes, generated_at)
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11)",
    )
    .bind(&report_id)
    .bind(&case_id)
    .bind(payload["analysis_run_id"].as_str())
    .bind(format!("CyberTrace Investigation Report - {}", case_num))
    .bind((version + 1) as i32)
    .bind(&filename)
    .bind(&rel_path)
    .bind(pdf_bytes.len() as i64)
    .bind(&sha256_hash)
    .bind(req.analyst_notes.as_deref())
    .bind(now)
    .execute(&state.pool)
    .await?;

    log_audit_event(
        &state.pool,
        auth.0.as_ref().map(|u| u.user_id.as_str()),
        Some(&case_id),
        "REPORT_GENERATE",
        "report",
        Some(&report_id),
        json!({ "filename": filename, "sha256": sha256_hash }),
    )
    .await;

    let mut headers = HeaderMap::new();
    headers.insert(header::CONTENT_TYPE, HeaderValue::from_static("application/pdf"));
    if let Ok(cd) = HeaderValue::from_str(&format!("attachment; filename=\"{}\"", filename)) {
        headers.insert(header::CONTENT_DISPOSITION, cd);
    }
    if let Ok(rid) = HeaderValue::from_str(&report_id) {
        headers.insert("x-report-id", rid);
    }
    if let Ok(sha) = HeaderValue::from_str(&sha256_hash) {
        headers.insert("x-report-sha256", sha);
    }

    Ok((StatusCode::OK, headers, pdf_bytes))
}
