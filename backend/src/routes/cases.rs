use axum::extract::{Path, Query, State};
use axum::http::StatusCode;
use axum::routing::{get, post};
use axum::{Json, Router};
use chrono::{DateTime, Datelike, Utc};
use serde::{Deserialize, Serialize};
use serde_json::json;
use uuid::Uuid;

use crate::errors::AppError;
use crate::security::{ensure_case_access, validate_uuid, OptionalAuthUser};
use crate::services::audit_service::log_audit_event;
use crate::AppState;

const VALID_STATUSES: &[&str] = &["open", "active", "in_review", "closed", "archived"];
const VALID_PRIORITIES: &[&str] = &["low", "medium", "high", "critical"];

#[derive(Debug, Serialize, sqlx::FromRow)]
pub struct CaseRow {
    pub id: String,
    pub case_number: String,
    pub title: String,
    pub description: Option<String>,
    pub status: String,
    pub priority: String,
    pub lead_investigator: Option<String>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

#[derive(Debug, Serialize)]
pub struct CaseResponse {
    pub id: String,
    pub case_number: String,
    pub title: String,
    pub description: Option<String>,
    pub status: String,
    pub priority: String,
    pub lead_investigator: Option<String>,
    pub created_at: String,
    pub updated_at: String,
}

impl From<CaseRow> for CaseResponse {
    fn from(r: CaseRow) -> Self {
        Self {
            id: r.id,
            case_number: r.case_number,
            title: r.title,
            description: r.description,
            status: r.status,
            priority: r.priority,
            lead_investigator: r.lead_investigator,
            created_at: r.created_at.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
            updated_at: r.updated_at.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
        }
    }
}

#[derive(Debug, Serialize)]
pub struct CaseListResponse {
    pub items: Vec<CaseResponse>,
    pub total: usize,
}

#[derive(Debug, Deserialize)]
pub struct CaseListQuery {
    pub status: Option<String>,
    pub search: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct CreateCaseRequest {
    pub title: String,
    pub case_number: Option<String>,
    pub description: Option<String>,
    pub status: Option<String>,
    pub priority: Option<String>,
    pub lead_investigator: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct UpdateCaseRequest {
    pub title: Option<String>,
    pub description: Option<String>,
    pub status: Option<String>,
    pub priority: Option<String>,
    pub lead_investigator: Option<String>,
}

pub fn router() -> Router<AppState> {
    Router::new()
        .route("/cases", get(list_cases).post(create_case))
        .route("/cases/:case_id", get(get_case).patch(update_case))
        .route("/cases/:case_id/archive", post(archive_case))
}

async fn list_cases(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Query(query): Query<CaseListQuery>,
) -> Result<Json<CaseListResponse>, AppError> {
    let status_filter = query
        .status
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty());
    let search_filter = query
        .search
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty())
        .map(|s| format!("%{}%", s.to_lowercase()));

    let rows: Vec<CaseRow> = match &auth.0 {
        Some(user) if user.role != "admin" => {
            sqlx::query_as(
                "SELECT c.id, c.case_number, c.title, c.description, c.status, c.priority,
                        c.lead_investigator, c.created_at, c.updated_at
                 FROM cases c
                 JOIN case_members cm ON cm.case_id = c.id
                 WHERE cm.user_id = $1
                   AND ($2::TEXT IS NULL OR c.status = $2)
                   AND ($3::TEXT IS NULL OR LOWER(c.title) LIKE $3 OR LOWER(c.case_number) LIKE $3)
                 ORDER BY c.created_at DESC",
            )
            .bind(&user.user_id)
            .bind(status_filter)
            .bind(search_filter.as_deref())
            .fetch_all(&state.pool)
            .await?
        }
        _ => {
            sqlx::query_as(
                "SELECT id, case_number, title, description, status, priority,
                        lead_investigator, created_at, updated_at
                 FROM cases
                 WHERE ($1::TEXT IS NULL OR status = $1)
                   AND ($2::TEXT IS NULL OR LOWER(title) LIKE $2 OR LOWER(case_number) LIKE $2)
                 ORDER BY created_at DESC",
            )
            .bind(status_filter)
            .bind(search_filter.as_deref())
            .fetch_all(&state.pool)
            .await?
        }
    };

    let items: Vec<CaseResponse> = rows.into_iter().map(CaseResponse::from).collect();
    let total = items.len();
    Ok(Json(CaseListResponse { items, total }))
}

async fn create_case(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Json(payload): Json<CreateCaseRequest>,
) -> Result<(StatusCode, Json<CaseResponse>), AppError> {
    let title = payload.title.trim();
    if title.len() < 3 || title.len() > 200 {
        return Err(AppError::validation(
            "Case title must be between 3 and 200 characters.",
        ));
    }

    let status = payload
        .status
        .as_deref()
        .unwrap_or("open")
        .trim()
        .to_lowercase();
    if !VALID_STATUSES.contains(&status.as_str()) {
        return Err(AppError::validation("Invalid case status."));
    }

    let priority = payload
        .priority
        .as_deref()
        .unwrap_or("medium")
        .trim()
        .to_lowercase();
    if !VALID_PRIORITIES.contains(&priority.as_str()) {
        return Err(AppError::validation("Invalid case priority."));
    }

    let now = Utc::now();
    let case_id = Uuid::new_v4().to_string();
    let case_number = match payload
        .case_number
        .as_deref()
        .map(str::trim)
        .filter(|s| !s.is_empty())
    {
        Some(cn) => {
            if cn.len() > 64 {
                return Err(AppError::validation(
                    "case_number must not exceed 64 characters.",
                ));
            }
            let dup: Option<String> =
                sqlx::query_scalar("SELECT id FROM cases WHERE case_number = $1")
                    .bind(cn)
                    .fetch_optional(&state.pool)
                    .await?;
            if dup.is_some() {
                return Err(AppError::conflict(
                    "CONFLICT",
                    format!("Case number '{}' already exists.", cn),
                ));
            }
            cn.to_string()
        }
        None => {
            let count: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM cases")
                .fetch_one(&state.pool)
                .await?;
            format!("CT-{}-{:03}", now.year(), count + 1)
        }
    };

    let mut tx = state.pool.begin().await?;

    sqlx::query(
        "INSERT INTO cases (id, case_number, title, description, status, priority, lead_investigator, created_at, updated_at)
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
    )
    .bind(&case_id)
    .bind(&case_number)
    .bind(title)
    .bind(payload.description.as_deref().map(str::trim))
    .bind(&status)
    .bind(&priority)
    .bind(payload.lead_investigator.as_deref().map(str::trim))
    .bind(now)
    .bind(now)
    .execute(&mut *tx)
    .await?;

    if let Some(user) = &auth.0 {
        let member_id = Uuid::new_v4().to_string();
        sqlx::query(
            "INSERT INTO case_members (id, case_id, user_id, access_level, assigned_at)
             VALUES ($1, $2, $3, 'owner', $4)",
        )
        .bind(&member_id)
        .bind(&case_id)
        .bind(&user.user_id)
        .bind(now)
        .execute(&mut *tx)
        .await?;
    }

    tx.commit().await?;

    log_audit_event(
        &state.pool,
        auth.0.as_ref().map(|u| u.user_id.as_str()),
        Some(&case_id),
        "CASE_CREATE",
        "case",
        Some(&case_id),
        json!({ "case_number": case_number, "title": title }),
    )
    .await;

    let row: CaseRow = sqlx::query_as(
        "SELECT id, case_number, title, description, status, priority, lead_investigator, created_at, updated_at
         FROM cases WHERE id = $1",
    )
    .bind(&case_id)
    .fetch_one(&state.pool)
    .await?;

    Ok((StatusCode::CREATED, Json(CaseResponse::from(row))))
}

async fn get_case(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
) -> Result<Json<CaseResponse>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let row: CaseRow = sqlx::query_as(
        "SELECT id, case_number, title, description, status, priority, lead_investigator, created_at, updated_at
         FROM cases WHERE id = $1",
    )
    .bind(&case_id)
    .fetch_one(&state.pool)
    .await?;

    Ok(Json(CaseResponse::from(row)))
}

async fn update_case(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
    Json(payload): Json<UpdateCaseRequest>,
) -> Result<Json<CaseResponse>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    if let Some(ref title) = payload.title {
        let t = title.trim();
        if t.len() < 3 || t.len() > 200 {
            return Err(AppError::validation(
                "Case title must be between 3 and 200 characters.",
            ));
        }
    }
    if let Some(ref status) = payload.status {
        if !VALID_STATUSES.contains(&status.trim().to_lowercase().as_str()) {
            return Err(AppError::validation("Invalid case status."));
        }
    }
    if let Some(ref priority) = payload.priority {
        if !VALID_PRIORITIES.contains(&priority.trim().to_lowercase().as_str()) {
            return Err(AppError::validation("Invalid case priority."));
        }
    }

    let existing: CaseRow = sqlx::query_as(
        "SELECT id, case_number, title, description, status, priority, lead_investigator, created_at, updated_at
         FROM cases WHERE id = $1",
    )
    .bind(&case_id)
    .fetch_one(&state.pool)
    .await?;

    let new_title = payload
        .title
        .as_deref()
        .map(|s| s.trim().to_string())
        .unwrap_or(existing.title);
    let new_desc = payload
        .description
        .as_deref()
        .map(|s| s.trim().to_string())
        .or(existing.description);
    let new_status = payload
        .status
        .as_deref()
        .map(|s| s.trim().to_lowercase())
        .unwrap_or(existing.status);
    let new_priority = payload
        .priority
        .as_deref()
        .map(|s| s.trim().to_lowercase())
        .unwrap_or(existing.priority);
    let new_lead = payload
        .lead_investigator
        .as_deref()
        .map(|s| s.trim().to_string())
        .or(existing.lead_investigator);
    let now = Utc::now();

    sqlx::query(
        "UPDATE cases SET title = $1, description = $2, status = $3, priority = $4, lead_investigator = $5, updated_at = $6
         WHERE id = $7",
    )
    .bind(&new_title)
    .bind(&new_desc)
    .bind(&new_status)
    .bind(&new_priority)
    .bind(&new_lead)
    .bind(now)
    .bind(&case_id)
    .execute(&state.pool)
    .await?;

    log_audit_event(
        &state.pool,
        auth.0.as_ref().map(|u| u.user_id.as_str()),
        Some(&case_id),
        "CASE_UPDATE",
        "case",
        Some(&case_id),
        json!({ "status": new_status, "priority": new_priority }),
    )
    .await;

    let updated: CaseRow = sqlx::query_as(
        "SELECT id, case_number, title, description, status, priority, lead_investigator, created_at, updated_at
         FROM cases WHERE id = $1",
    )
    .bind(&case_id)
    .fetch_one(&state.pool)
    .await?;

    Ok(Json(CaseResponse::from(updated)))
}

async fn archive_case(
    State(state): State<AppState>,
    auth: OptionalAuthUser,
    Path(case_id): Path<String>,
) -> Result<Json<CaseResponse>, AppError> {
    let case_id = validate_uuid(&case_id, "case_id")?;
    ensure_case_access(&state.pool, &case_id, &auth).await?;

    let now = Utc::now();
    sqlx::query("UPDATE cases SET status = 'archived', updated_at = $1 WHERE id = $2")
        .bind(now)
        .bind(&case_id)
        .execute(&state.pool)
        .await?;

    log_audit_event(
        &state.pool,
        auth.0.as_ref().map(|u| u.user_id.as_str()),
        Some(&case_id),
        "CASE_ARCHIVE",
        "case",
        Some(&case_id),
        json!({ "status": "archived" }),
    )
    .await;

    let row: CaseRow = sqlx::query_as(
        "SELECT id, case_number, title, description, status, priority, lead_investigator, created_at, updated_at
         FROM cases WHERE id = $1",
    )
    .bind(&case_id)
    .fetch_one(&state.pool)
    .await?;

    Ok(Json(CaseResponse::from(row)))
}
