use axum::extract::{Multipart, Path, Query, State};
use axum::routing::{get, post};
use axum::{Json, Router};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::json;
use sha2::{Digest, Sha256};
use std::path::Path as StdPath;
use uuid::Uuid;

use crate::errors::AppError;
use crate::security::{ensure_case_access, validate_uuid, OptionalAuthUser};
use crate::services::audit_service::log_audit_event;
use crate::AppState;

#[derive(Debug, Serialize)]
pub struct EvidenceResponse {
    pub id: String,
    pub case_id: String,
    pub original_filename: String,
    pub stored_filename: String,
    pub storage_path: String,
    pub file_type: String,
    pub mime_type: Option<String>,
    pub file_size: i64,
    pub sha256_hash: String,
    pub processing_status: String,
    pub is_duplicate_hash: bool,
    pub duplicate_of_ids: Vec<String>,
    pub uploaded_at: String,
}

#[derive(Debug, Serialize)]
pub struct EvidenceUploadItemResult {
    pub filename: String,
    pub status: String,
    pub message: String,
    pub error_code: Option<String>,
    pub duplicate_detected: bool,
    pub matching_evidence_ids: Vec<String>,
    pub evidence: Option<EvidenceResponse>,
}

#[derive(Debug, Serialize)]
pub struct EvidenceBatchUploadResponse {
    pub case_id: String,
    pub total_files: usize,
    pub uploaded_count: usize,
    pub failed_count: usize,
    pub results: Vec<EvidenceUploadItemResult>,
}

#[derive(Debug, Serialize)]
pub struct EvidenceListResponse {
    pub items: Vec<EvidenceResponse>,
    pub total: usize,
}

#[derive(Debug, Serialize)]
pub struct EvidenceIntegrityResponse {
    pub evidence_id: String,
    pub case_id: String,
    pub original_filename: String,
    pub recorded_sha256: String,
    pub computed_sha256: Option<String>,
    pub file_exists: bool,
    pub integrity_status: String,
    pub recorded_size: i64,
    pub actual_size: Option<i64>,
    pub checked_at: String,
}

#[derive(Debug, Deserialize)]
pub struct EvidenceListQuery {
    pub file_type: Option<String>,
}

#[derive(Debug, sqlx::FromRow)]
struct EvidenceRow {
    id: String,
    case_id: String,
    original_filename: String,
    stored_filename: String,
    storage_path: String,
    file_type: String,
    mime_type: Option<String>,
    file_size: i64,
    sha256_hash: String,
    processing_status: String,
    is_duplicate_hash: bool,
    uploaded_at: DateTime<Utc>,
}

pub fn router() -> Router<AppState> {
    Router::new()
        .route(
            "/cases/:case_id/evidence",
            post(upload_evidence).get(list_case_evidence),
        )
        .route("/evidence/:evidence_id", get(get_evidence))
        .route(
            "/evidence/:evidence_id/integrity",
            get(verify_evidence_integrity),
        )
}

fn sanitize_filename(raw: &str) -> Option<String> {
    let base = StdPath::new(raw)
        .file_name()
        .and_then(|n| n.to_str())
        .map(str::trim)?;
    if base.is_empty() || base.contains("..") || base.contains('/') || base.contains('\\') {
        return None;
    }
    Some(base.to_string())
}

fn validate_file_content(ext: &str, bytes: &[u8]) -> Result<(), (&'static str, String)> {
    if bytes.is_empty() {
        return Err(("EMPTY_FILE", "Uploaded file is empty (0 bytes).".to_string()));
    }
    match ext {
        "txt" | "log" | "csv" | "eml" => {
            if std::str::from_utf8(bytes).is_err() {
                return Err((
                    "INVALID_ENCODING",
                    format!("File with .{} extension must be valid UTF-8 text.", ext),
                ));
            }
            if ext == "csv" {
                let mut rdr = csv::Reader::from_reader(bytes);
                if rdr.headers().is_err() {
                    return Err(("INVALID_CSV", "Malformed CSV header.".to_string()));
                }
            }
        }
        "json" => {
            if serde_json::from_slice::<serde_json::Value>(bytes).is_err() {
                return Err(("INVALID_JSON", "Malformed JSON content.".to_string()));
            }
        }
        "pdf" => {
            if !bytes.starts_with(b"%PDF-") {
                return Err(("INVALID_PDF", "File does not have a valid %PDF- header.".to_string()));
            }
        }
        "xlsx" => {
            if !bytes.starts_with(b"PK") {
                return Err(("INVALID_XLSX", "File does not have a valid XLSX/ZIP header.".to_string()));
            }
        }
        _ => {}
    }
    Ok(())
}

pub fn compute_sha256_hex(bytes: &[u8]) -> String {
    let mut hasher = Sha256::new();
    hasher.update(bytes);
    hex::encode(hasher.finalize())
}

async fn upload_evidence(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    mut multipart: Multipart,
) -> Result<Json<EvidenceBatchUploadResponse>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let case_dir = state.config.storage_dir.join("evidence").join(&case_id);
    tokio::fs::create_dir_all(&case_dir)
        .await
        .map_err(|e| AppError::Internal(format!("Failed to create evidence directory: {}", e)))?;

    let mut results = Vec::new();
    let mut uploaded_count = 0usize;
    let mut failed_count = 0usize;

    while let Some(field) = multipart
        .next_field()
        .await
        .map_err(|e| AppError::BadRequest {
            code: "INVALID_MULTIPART".to_string(),
            message: format!("Malformed multipart upload: {}", e),
        })?
    {
        if results.len() >= state.config.max_upload_files_per_request {
            return Err(AppError::validation(format!(
                "Maximum {} files allowed per upload request.",
                state.config.max_upload_files_per_request
            )));
        }

        let raw_name = field.file_name().unwrap_or("unnamed").to_string();
        let mime_type = field.content_type().map(|m| m.to_string());
        let data = field.bytes().await.map_err(|e| AppError::BadRequest {
            code: "UPLOAD_READ_ERROR".to_string(),
            message: format!("Failed reading uploaded file '{}': {}", raw_name, e),
        })?;

        let Some(clean_name) = sanitize_filename(&raw_name) else {
            failed_count += 1;
            results.push(EvidenceUploadItemResult {
                filename: raw_name,
                status: "failed".to_string(),
                message: "Invalid filename or unsafe path characters.".to_string(),
                error_code: Some("INVALID_FILENAME".to_string()),
                duplicate_detected: false,
                matching_evidence_ids: vec![],
                evidence: None,
            });
            continue;
        };

        let ext = StdPath::new(&clean_name)
            .extension()
            .and_then(|e| e.to_str())
            .map(|e| e.to_lowercase())
            .unwrap_or_default();

        if !state.config.allowed_evidence_extensions.contains(&ext) {
            failed_count += 1;
            results.push(EvidenceUploadItemResult {
                filename: clean_name,
                status: "failed".to_string(),
                message: format!(
                    "Unsupported file extension '.{}'. Allowed: {}.",
                    ext,
                    state.config.allowed_evidence_extensions.join(", ").to_uppercase()
                ),
                error_code: Some("INVALID_EXTENSION".to_string()),
                duplicate_detected: false,
                matching_evidence_ids: vec![],
                evidence: None,
            });
            continue;
        }

        if data.len() > state.config.max_evidence_file_size_bytes {
            failed_count += 1;
            results.push(EvidenceUploadItemResult {
                filename: clean_name,
                status: "failed".to_string(),
                message: format!(
                    "File exceeds maximum size of {} bytes.",
                    state.config.max_evidence_file_size_bytes
                ),
                error_code: Some("FILE_TOO_LARGE".to_string()),
                duplicate_detected: false,
                matching_evidence_ids: vec![],
                evidence: None,
            });
            continue;
        }

        if let Err((err_code, err_msg)) = validate_file_content(&ext, &data) {
            failed_count += 1;
            results.push(EvidenceUploadItemResult {
                filename: clean_name,
                status: "failed".to_string(),
                message: err_msg,
                error_code: Some(err_code.to_string()),
                duplicate_detected: false,
                matching_evidence_ids: vec![],
                evidence: None,
            });
            continue;
        }

        let sha256_hash = compute_sha256_hex(&data);
        let matching_ids: Vec<String> = sqlx::query_scalar(
            "SELECT id FROM evidence_items WHERE case_id = $1 AND sha256_hash = $2",
        )
        .bind(&case_id)
        .bind(&sha256_hash)
        .fetch_all(&state.pool)
        .await?;

        let is_duplicate = !matching_ids.is_empty();
        let evidence_id = Uuid::new_v4().to_string();
        let stored_filename = format!("{}.{}", evidence_id, ext);
        let rel_storage_path = format!("evidence/{}/{}", case_id, stored_filename);
        let abs_path = case_dir.join(&stored_filename);

        tokio::fs::write(&abs_path, &data)
            .await
            .map_err(|e| AppError::Internal(format!("Failed writing evidence blob: {}", e)))?;

        let now = Utc::now();
        let file_size = data.len() as i64;

        sqlx::query(
            "INSERT INTO evidence_items (id, case_id, original_filename, stored_filename, storage_path, file_type, mime_type, file_size, sha256_hash, processing_status, is_duplicate_hash, uploaded_at)
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, 'stored', $10, $11)",
        )
        .bind(&evidence_id)
        .bind(&case_id)
        .bind(&clean_name)
        .bind(&stored_filename)
        .bind(&rel_storage_path)
        .bind(&ext)
        .bind(&mime_type)
        .bind(file_size)
        .bind(&sha256_hash)
        .bind(is_duplicate)
        .bind(now)
        .execute(&state.pool)
        .await?;

        log_audit_event(
            &state.pool,
            auth.0.as_ref().map(|u| u.user_id.as_str()),
            Some(&case_id),
            "EVIDENCE_UPLOAD",
            "evidence",
            Some(&evidence_id),
            json!({ "filename": clean_name, "sha256": sha256_hash, "size": file_size }),
        )
        .await;

        uploaded_count += 1;
        results.push(EvidenceUploadItemResult {
            filename: clean_name.clone(),
            status: "uploaded".to_string(),
            message: "Evidence stored and SHA-256 verified.".to_string(),
            error_code: None,
            duplicate_detected: is_duplicate,
            matching_evidence_ids: matching_ids.clone(),
            evidence: Some(EvidenceResponse {
                id: evidence_id,
                case_id: case_id.clone(),
                original_filename: clean_name,
                stored_filename,
                storage_path: rel_storage_path,
                file_type: ext,
                mime_type,
                file_size,
                sha256_hash,
                processing_status: "stored".to_string(),
                is_duplicate_hash: is_duplicate,
                duplicate_of_ids: matching_ids,
                uploaded_at: now.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
            }),
        });
    }

    Ok(Json(EvidenceBatchUploadResponse {
        case_id,
        total_files: results.len(),
        uploaded_count,
        failed_count,
        results,
    }))
}

async fn list_case_evidence(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Query(query): Query<EvidenceListQuery>,
) -> Result<Json<EvidenceListResponse>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let ft = query
        .file_type
        .as_deref()
        .map(|s| s.trim().to_lowercase())
        .filter(|s| !s.is_empty());

    let rows: Vec<EvidenceRow> = sqlx::query_as(
        "SELECT id, case_id, original_filename, stored_filename, storage_path, file_type,
                mime_type, file_size, sha256_hash, processing_status, is_duplicate_hash, uploaded_at
         FROM evidence_items
         WHERE case_id = $1 AND ($2::TEXT IS NULL OR file_type = $2)
         ORDER BY uploaded_at DESC",
    )
    .bind(&case_id)
    .bind(ft.as_deref())
    .fetch_all(&state.pool)
    .await?;

    let items: Vec<EvidenceResponse> = rows
        .into_iter()
        .map(|r| EvidenceResponse {
            id: r.id,
            case_id: r.case_id,
            original_filename: r.original_filename,
            stored_filename: r.stored_filename,
            storage_path: r.storage_path,
            file_type: r.file_type,
            mime_type: r.mime_type,
            file_size: r.file_size,
            sha256_hash: r.sha256_hash,
            processing_status: r.processing_status,
            is_duplicate_hash: r.is_duplicate_hash,
            duplicate_of_ids: vec![],
            uploaded_at: r.uploaded_at.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
        })
        .collect();

    let total = items.len();
    Ok(Json(EvidenceListResponse { items, total }))
}

async fn get_evidence(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(evidence_id): Path<String>,
) -> Result<Json<EvidenceResponse>, AppError> {
    let evidence_id = validate_uuid(&evidence_id, "evidence_id")?;
    let row: EvidenceRow = sqlx::query_as(
        "SELECT id, case_id, original_filename, stored_filename, storage_path, file_type,
                mime_type, file_size, sha256_hash, processing_status, is_duplicate_hash, uploaded_at
         FROM evidence_items WHERE id = $1",
    )
    .bind(&evidence_id)
    .fetch_optional(&state.pool)
    .await?
    .ok_or_else(|| AppError::not_found("Evidence item not found"))?;

    ensure_case_access(&state.pool, &row.case_id, &auth).await?;

    let dup_ids: Vec<String> = sqlx::query_scalar(
        "SELECT id FROM evidence_items WHERE case_id = $1 AND sha256_hash = $2 AND id <> $3",
    )
    .bind(&row.case_id)
    .bind(&row.sha256_hash)
    .bind(&row.id)
    .fetch_all(&state.pool)
    .await?;

    Ok(Json(EvidenceResponse {
        id: row.id,
        case_id: row.case_id,
        original_filename: row.original_filename,
        stored_filename: row.stored_filename,
        storage_path: row.storage_path,
        file_type: row.file_type,
        mime_type: row.mime_type,
        file_size: row.file_size,
        sha256_hash: row.sha256_hash,
        processing_status: row.processing_status,
        is_duplicate_hash: row.is_duplicate_hash,
        duplicate_of_ids: dup_ids,
        uploaded_at: row.uploaded_at.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
    }))
}

async fn verify_evidence_integrity(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(evidence_id): Path<String>,
) -> Result<Json<EvidenceIntegrityResponse>, AppError> {
    let evidence_id = validate_uuid(&evidence_id, "evidence_id")?;
    let row: EvidenceRow = sqlx::query_as(
        "SELECT id, case_id, original_filename, stored_filename, storage_path, file_type,
                mime_type, file_size, sha256_hash, processing_status, is_duplicate_hash, uploaded_at
         FROM evidence_items WHERE id = $1",
    )
    .bind(&evidence_id)
    .fetch_optional(&state.pool)
    .await?
    .ok_or_else(|| AppError::not_found("Evidence item not found"))?;

    ensure_case_access(&state.pool, &row.case_id, &auth).await?;

    let full_path = state.config.storage_dir.join(&row.storage_path);
    let (file_exists, computed_sha256, actual_size, integrity_status) =
        match tokio::fs::read(&full_path).await {
            Ok(bytes) => {
                let hash = compute_sha256_hex(&bytes);
                let sz = bytes.len() as i64;
                let status = if hash == row.sha256_hash && sz == row.file_size {
                    "verified"
                } else {
                    "mismatch"
                };
                (true, Some(hash), Some(sz), status.to_string())
            }
            Err(_) => (false, None, None, "missing_file".to_string()),
        };

    log_audit_event(
        &state.pool,
        auth.0.as_ref().map(|u| u.user_id.as_str()),
        Some(&row.case_id),
        "EVIDENCE_INTEGRITY_CHECK",
        "evidence",
        Some(&row.id),
        json!({ "integrity_status": integrity_status }),
    )
    .await;

    Ok(Json(EvidenceIntegrityResponse {
        evidence_id: row.id,
        case_id: row.case_id,
        original_filename: row.original_filename,
        recorded_sha256: row.sha256_hash,
        computed_sha256,
        file_exists,
        integrity_status,
        recorded_size: row.file_size,
        actual_size,
        checked_at: Utc::now().to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
    }))
}
