use std::env;
use std::path::PathBuf;

#[derive(Debug, Clone)]
pub struct AppConfig {
    pub app_name: String,
    pub app_version: String,
    pub environment: String,
    pub host: String,
    pub port: u16,
    pub api_v1_prefix: String,
    pub database_url: String,
    pub cors_origins: Vec<String>,
    pub storage_dir: PathBuf,
    pub datasets_dir: PathBuf,
    pub max_evidence_file_size_bytes: usize,
    pub allowed_evidence_extensions: Vec<String>,
    pub max_upload_files_per_request: usize,
    pub jwt_secret: String,
    pub jwt_expiration_hours: i64,
    pub auth_required: bool,
    pub ai_enabled: bool,
    pub ai_inference_url: String,
    pub ai_model_name: String,
    pub ai_timeout_secs: u64,
    pub rule_r001_failed_login_threshold: usize,
    pub rule_r001_window_seconds: i64,
    pub rule_r002_account_threshold: usize,
    pub rule_r003_tx_frequency_threshold: usize,
    pub rule_r003_tx_window_seconds: i64,
    pub rule_r004_min_baseline_count: usize,
    pub rule_r004_amount_multiplier: f64,
    pub rule_r005_min_source_files: usize,
}

impl AppConfig {
    pub fn from_env() -> Self {
        let _ = dotenvy::dotenv();

        let cors_raw = env::var("CORS_ORIGINS")
            .unwrap_or_else(|_| "http://localhost:5173,http://127.0.0.1:5173".to_string());
        let cors_origins = parse_list_env(&cors_raw);

        let ext_raw = env::var("ALLOWED_EVIDENCE_EXTENSIONS")
            .unwrap_or_else(|_| "txt,log,csv,json,eml,pdf,xlsx".to_string());
        let allowed_evidence_extensions = parse_list_env(&ext_raw)
            .into_iter()
            .map(|s| s.to_lowercase())
            .collect();

        Self {
            app_name: env_or("APP_NAME", "CyberTrace AI API"),
            app_version: env_or("APP_VERSION", "0.2.0"),
            environment: env_or("ENVIRONMENT", "development"),
            host: env_or("HOST", "127.0.0.1"),
            port: env_parse("PORT", 8000),
            api_v1_prefix: env_or("API_V1_PREFIX", "/api/v1"),
            database_url: env_or(
                "DATABASE_URL",
                "postgres://postgres:postgres@127.0.0.1:5432/cybertrace",
            ),
            cors_origins,
            storage_dir: PathBuf::from(env_or("STORAGE_DIR", "../storage")),
            datasets_dir: PathBuf::from(env_or("DATASETS_DIR", "../datasets")),
            max_evidence_file_size_bytes: env_parse("MAX_EVIDENCE_FILE_SIZE_BYTES", 10 * 1024 * 1024),
            allowed_evidence_extensions,
            max_upload_files_per_request: env_parse("MAX_UPLOAD_FILES_PER_REQUEST", 20),
            jwt_secret: env_or(
                "JWT_SECRET",
                "dev-only-change-in-production-cybertrace-secret-key",
            ),
            jwt_expiration_hours: env_parse("JWT_EXPIRATION_HOURS", 24),
            auth_required: env_parse("AUTH_REQUIRED", false),
            ai_enabled: env_parse("AI_ENABLED", false),
            ai_inference_url: env_or("AI_INFERENCE_URL", "http://127.0.0.1:8080"),
            ai_model_name: env_or("AI_MODEL_NAME", "google/gemma-4-12B"),
            ai_timeout_secs: env_parse("AI_TIMEOUT_SECS", 60),
            rule_r001_failed_login_threshold: env_parse("RULE_R001_FAILED_LOGIN_THRESHOLD", 3),
            rule_r001_window_seconds: env_parse("RULE_R001_WINDOW_SECONDS", 300),
            rule_r002_account_threshold: env_parse("RULE_R002_ACCOUNT_THRESHOLD", 2),
            rule_r003_tx_frequency_threshold: env_parse("RULE_R003_TX_FREQUENCY_THRESHOLD", 3),
            rule_r003_tx_window_seconds: env_parse("RULE_R003_TX_WINDOW_SECONDS", 300),
            rule_r004_min_baseline_count: env_parse("RULE_R004_MIN_BASELINE_COUNT", 3),
            rule_r004_amount_multiplier: env_parse("RULE_R004_AMOUNT_MULTIPLIER", 3.0),
            rule_r005_min_source_files: env_parse("RULE_R005_MIN_SOURCE_FILES", 2),
        }
    }
}

fn env_or(key: &str, default: &str) -> String {
    env::var(key).unwrap_or_else(|_| default.to_string())
}

fn env_parse<T: std::str::FromStr>(key: &str, default: T) -> T {
    env::var(key)
        .ok()
        .and_then(|v| v.parse::<T>().ok())
        .unwrap_or(default)
}

fn parse_list_env(raw: &str) -> Vec<String> {
    let trimmed = raw.trim();
    if trimmed.starts_with('[') {
        if let Ok(parsed) = serde_json::from_str::<Vec<String>>(trimmed) {
            return parsed;
        }
    }
    trimmed
        .split(',')
        .map(|s| s.trim().trim_matches('"').trim_matches('\'').to_string())
        .filter(|s| !s.is_empty())
        .collect()
}
