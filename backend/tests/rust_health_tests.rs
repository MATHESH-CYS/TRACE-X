use cybertrace_backend::config::AppConfig;
use cybertrace_backend::security::{create_jwt, decode_jwt, hash_password, verify_password};

#[test]
fn config_uses_postgres_default_and_expected_limits() {
    let config = AppConfig::from_env();
    assert!(config.database_url.starts_with("postgres://"));
    assert_eq!(config.api_v1_prefix, "/api/v1");
    assert!(config.allowed_evidence_extensions.contains(&"eml".to_string()));
    assert!(config.allowed_evidence_extensions.contains(&"pdf".to_string()));
    assert!(config.allowed_evidence_extensions.contains(&"xlsx".to_string()));
}

#[test]
fn argon2_password_hashing_and_jwt_roundtrip() {
    let hash = hash_password("ForensicPass#2026").expect("hash should succeed");
    assert!(hash.starts_with("$argon2"));
    assert!(verify_password("ForensicPass#2026", &hash).unwrap());
    assert!(!verify_password("WrongPass#2026", &hash).unwrap());

    let token = create_jwt("user-1", "alice", "investigator", "test-secret", 2)
        .expect("jwt should encode");
    let claims = decode_jwt(&token, "test-secret").expect("jwt should decode");
    assert_eq!(claims.sub, "user-1");
    assert_eq!(claims.username, "alice");
    assert_eq!(claims.role, "investigator");
}
