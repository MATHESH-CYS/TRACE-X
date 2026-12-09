use chrono::Utc;
use serde_json::Value;
use sqlx::PgPool;
use uuid::Uuid;

pub async fn log_audit_event(
    pool: &PgPool,
    user_id: Option<&str>,
    case_id: Option<&str>,
    action: &str,
    resource_type: &str,
    resource_id: Option<&str>,
    details: Value,
) {
    let id = Uuid::new_v4().to_string();
    let now = Utc::now();
    let details_json = details.to_string();

    if let Err(err) = sqlx::query(
        "INSERT INTO audit_logs (id, user_id, case_id, action, resource_type, resource_id, details_json, ip_address, created_at)
         VALUES ($1, $2, $3, $4, $5, $6, $7, NULL, $8)",
    )
    .bind(&id)
    .bind(user_id)
    .bind(case_id)
    .bind(action)
    .bind(resource_type)
    .bind(resource_id)
    .bind(&details_json)
    .bind(now)
    .execute(pool)
    .await
    {
        tracing::warn!(error = %err, action = action, "Failed to write audit log");
    }
}
