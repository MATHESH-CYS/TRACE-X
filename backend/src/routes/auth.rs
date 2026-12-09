use axum::extract::State;
use axum::http::StatusCode;
use axum::routing::{get, post};
use axum::{Json, Router};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::json;
use uuid::Uuid;

use crate::errors::AppError;
use crate::security::{create_jwt, hash_password, verify_password, AuthUser};
use crate::services::audit_service::log_audit_event;
use crate::AppState;

#[derive(Debug, Deserialize)]
pub struct RegisterRequest {
    pub username: String,
    pub email: String,
    pub password: String,
    pub role: Option<String>,
}

#[derive(Debug, Deserialize)]
pub struct LoginRequest {
    pub username: String,
    pub password: String,
}

#[derive(Debug, Serialize)]
pub struct UserProfile {
    pub id: String,
    pub username: String,
    pub email: String,
    pub role: String,
    pub created_at: String,
}

#[derive(Debug, Serialize)]
pub struct AuthResponse {
    pub access_token: String,
    pub token_type: String,
    pub user: UserProfile,
}

pub fn router() -> Router<AppState> {
    Router::new()
        .route("/auth/register", post(register))
        .route("/auth/login", post(login))
        .route("/auth/me", get(me))
}

async fn register(
    State(state): State<AppState>,
    Json(payload): Json<RegisterRequest>,
) -> Result<(StatusCode, Json<AuthResponse>), AppError> {
    let username = payload.username.trim();
    let email = payload.email.trim().to_lowercase();

    if username.len() < 3 || username.len() > 64 {
        return Err(AppError::validation("Username must be 3 to 64 characters."));
    }
    if !email.contains('@') || email.len() < 5 {
        return Err(AppError::validation("Valid email address is required."));
    }

    let role_name = payload
        .role
        .as_deref()
        .unwrap_or("investigator")
        .trim()
        .to_lowercase();
    let role_id = match role_name.as_str() {
        "investigator" => "role-investigator",
        "analyst" => "role-analyst",
        "admin" => {
            let admin_count: i64 = sqlx::query_scalar(
                "SELECT COUNT(*) FROM users WHERE role_id = 'role-admin'",
            )
            .fetch_one(&state.pool)
            .await?;
            if admin_count > 0 {
                return Err(AppError::forbidden(
                    "Admin registration is restricted once an administrator exists.",
                ));
            }
            "role-admin"
        }
        _ => return Err(AppError::validation("Unsupported role.")),
    };

    let existing: Option<String> =
        sqlx::query_scalar("SELECT id FROM users WHERE username = $1 OR email = $2")
            .bind(username)
            .bind(&email)
            .fetch_optional(&state.pool)
            .await?;
    if existing.is_some() {
        return Err(AppError::conflict(
            "DUPLICATE_USER",
            "Username or email is already registered.",
        ));
    }

    let password_hash = hash_password(&payload.password)?;
    let user_id = Uuid::new_v4().to_string();
    let now = Utc::now();

    sqlx::query(
        "INSERT INTO users (id, username, email, password_hash, role_id, is_active, created_at, updated_at)
         VALUES ($1, $2, $3, $4, $5, TRUE, $6, $7)",
    )
    .bind(&user_id)
    .bind(username)
    .bind(&email)
    .bind(&password_hash)
    .bind(role_id)
    .bind(now)
    .bind(now)
    .execute(&state.pool)
    .await?;

    log_audit_event(
        &state.pool,
        Some(&user_id),
        None,
        "USER_REGISTER",
        "user",
        Some(&user_id),
        json!({ "username": username, "role": role_name }),
    )
    .await;

    let token = create_jwt(
        &user_id,
        username,
        &role_name,
        &state.config.jwt_secret,
        state.config.jwt_expiration_hours,
    )?;

    Ok((
        StatusCode::CREATED,
        Json(AuthResponse {
            access_token: token,
            token_type: "bearer".to_string(),
            user: UserProfile {
                id: user_id,
                username: username.to_string(),
                email,
                role: role_name,
                created_at: now.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
            },
        }),
    ))
}

async fn login(
    State(state): State<AppState>,
    Json(payload): Json<LoginRequest>,
) -> Result<Json<AuthResponse>, AppError> {
    let username = payload.username.trim();
    let row: Option<(String, String, String, String, String, bool, DateTime<Utc>)> = sqlx::query_as(
        "SELECT u.id, u.username, u.email, u.password_hash, r.name, u.is_active, u.created_at
         FROM users u
         JOIN roles r ON u.role_id = r.id
         WHERE u.username = $1 OR u.email = $2",
    )
    .bind(username)
    .bind(username.to_lowercase())
    .fetch_optional(&state.pool)
    .await?;

    let (user_id, uname, email, password_hash, role, is_active, created_at) =
        row.ok_or_else(|| AppError::unauthorized("Invalid username or password."))?;

    if !is_active {
        return Err(AppError::forbidden("User account is disabled."));
    }

    if !verify_password(&payload.password, &password_hash)? {
        return Err(AppError::unauthorized("Invalid username or password."));
    }

    log_audit_event(
        &state.pool,
        Some(&user_id),
        None,
        "USER_LOGIN",
        "user",
        Some(&user_id),
        json!({ "username": uname }),
    )
    .await;

    let token = create_jwt(
        &user_id,
        &uname,
        &role,
        &state.config.jwt_secret,
        state.config.jwt_expiration_hours,
    )?;

    Ok(Json(AuthResponse {
        access_token: token,
        token_type: "bearer".to_string(),
        user: UserProfile {
            id: user_id,
            username: uname,
            email,
            role,
            created_at: created_at.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
        },
    }))
}

async fn me(
    State(state): State<AppState>,
    auth: AuthUser,
) -> Result<Json<UserProfile>, AppError> {
    let row: Option<(String, String, String, String, DateTime<Utc>)> = sqlx::query_as(
        "SELECT u.id, u.username, u.email, r.name, u.created_at
         FROM users u
         JOIN roles r ON u.role_id = r.id
         WHERE u.id = $1",
    )
    .bind(&auth.user_id)
    .fetch_optional(&state.pool)
    .await?;

    let (id, username, email, role, created_at) =
        row.ok_or_else(|| AppError::unauthorized("User not found."))?;

    Ok(Json(UserProfile {
        id,
        username,
        email,
        role,
        created_at: created_at.to_rfc3339_opts(chrono::SecondsFormat::Secs, true),
    }))
}
