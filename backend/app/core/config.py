from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Centralized application settings loaded from environment variables."""

    APP_NAME: str = "CyberTrace AI API"
    APP_VERSION: str = "0.1.0"
    ENVIRONMENT: str = "development"
    DEBUG: bool = False
    API_V1_PREFIX: str = "/api/v1"
    DATABASE_URL: str = "sqlite:///./cybertrace.db"
    CORS_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ]
    STORAGE_DIR: str = "../storage"
    MAX_EVIDENCE_FILE_SIZE_BYTES: int = 10 * 1024 * 1024  # 10 MB
    ALLOWED_EVIDENCE_EXTENSIONS: list[str] = ["txt", "log", "csv", "json"]
    MAX_UPLOAD_FILES_PER_REQUEST: int = 20
    TRANSACTION_ID_PATTERNS: list[str] = [
        r"(?i)\b(?:TXN|TX|TRX|PAY|INV|ORD|REF)[-_][A-Z0-9][A-Z0-9-]{3,31}\b",
        r"(?i)(?:transaction_id|txn_id|tx_id|payment_ref|trace_id)\s*[:=]\s*[\"']?([A-Za-z0-9_-]{6,40})[\"']?",
    ]
    RULE_R001_FAILED_LOGIN_THRESHOLD: int = 3
    RULE_R001_WINDOW_SECONDS: int = 300
    RULE_R002_ACCOUNT_THRESHOLD: int = 2
    RULE_R003_TX_FREQUENCY_THRESHOLD: int = 3
    RULE_R003_TX_WINDOW_SECONDS: int = 300
    RULE_R004_MIN_BASELINE_COUNT: int = 3
    RULE_R004_AMOUNT_MULTIPLIER: float = 3.0
    RULE_R005_MIN_SOURCE_FILES: int = 2
    DATASETS_DIR: str = "../datasets"
    NLP_DEFAULT_MODEL: str = "spacy_en_core_web_sm"
    NLP_ENABLED_MODELS: list[str] = [
        "spacy_en_core_web_sm",
        "spacy_en_core_web_trf",
        "hf_dslim_bert_base_ner",
    ]
    ISOLATION_FOREST_CONTAMINATION: float = 0.2
    ISOLATION_FOREST_RANDOM_STATE: int = 42

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
