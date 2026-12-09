use cybertrace_backend::extraction::extract_entities_from_text;
use cybertrace_backend::parsers::{parse_evidence_bytes, parse_timestamp_metadata};
use cybertrace_backend::routes::evidence::compute_sha256_hex;
use cybertrace_backend::timeline::classify_event_type;

#[test]
fn sha256_hashing_is_deterministic() {
    let h1 = compute_sha256_hex(b"cybertrace-forensic-evidence");
    let h2 = compute_sha256_hex(b"cybertrace-forensic-evidence");
    assert_eq!(h1, h2);
    assert_eq!(h1.len(), 64);
}

#[test]
fn parses_txt_csv_json_and_eml_with_locators() {
    let txt = b"2026-12-09T10:00:00Z Failed password for invalid user admin from 203.0.113.42\n";
    let txt_recs = parse_evidence_bytes("txt", txt).unwrap();
    assert_eq!(txt_recs.len(), 1);
    assert_eq!(txt_recs[0].record_locator, "line:1");
    assert_eq!(txt_recs[0].timestamp_quality, "COMPARABLE");

    let csv_data = b"timestamp,src_ip,tx_id\n2026-12-09T10:05:00Z,198.51.100.7,TXN-998811\n";
    let csv_recs = parse_evidence_bytes("csv", csv_data).unwrap();
    assert_eq!(csv_recs.len(), 3);
    assert_eq!(csv_recs[1].record_locator, "row:2:field:src_ip");

    let json_data = br#"{"alerts":[{"timestamp":"2026-12-09T10:10:00Z","indicator":"https://evil.example.com/drop"}]}"#;
    let json_recs = parse_evidence_bytes("json", json_data).unwrap();
    assert!(json_recs.iter().any(|r| r.record_locator == "$.alerts[0].indicator"));

    let eml_data = b"From: Alice <alice@example.com>\r\nSubject: Wire TXN-123456\r\nDate: Wed, 09 Dec 2026 10:15:00 +0000\r\n\r\nPlease check https://portal.example.org/login\r\n";
    let eml_recs = parse_evidence_bytes("eml", eml_data).unwrap();
    assert!(eml_recs.iter().any(|r| r.record_locator == "eml:header:subject"));
    assert!(eml_recs.iter().any(|r| r.record_locator == "eml:body:line:1"));
}

#[test]
fn extracts_and_normalizes_all_entity_categories() {
    let sample = "user=JSmith contacted Alice@Example.COM from 203.0.113.99 via https://C2.Evil-Domain.org:443/pay?id=1 with TXN-778899 and sha256 e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855 and phone +1 (555) 234-5678";
    let entities = extract_entities_from_text(sample);

    assert!(entities.iter().any(|e| e.entity_type == "EMAIL" && e.normalized_value == "alice@example.com"));
    assert!(entities.iter().any(|e| e.entity_type == "IP" && e.normalized_value == "203.0.113.99"));
    assert!(entities.iter().any(|e| e.entity_type == "URL" && e.normalized_value.contains("c2.evil-domain.org")));
    assert!(entities.iter().any(|e| e.entity_type == "DOMAIN" && e.normalized_value == "c2.evil-domain.org"));
    assert!(entities.iter().any(|e| e.entity_type == "TRANSACTION_ID" && e.normalized_value == "TXN-778899"));
    assert!(entities.iter().any(|e| e.entity_type == "FILE_HASH"));
    assert!(entities.iter().any(|e| e.entity_type == "USERNAME" && e.normalized_value == "jsmith"));
    assert!(entities.iter().any(|e| e.entity_type == "PHONE" && e.normalized_value == "+15552345678"));
}

#[test]
fn timestamp_quality_and_event_classification() {
    assert_eq!(parse_timestamp_metadata("2026-12-09T10:00:00Z").3, "COMPARABLE");
    assert_eq!(parse_timestamp_metadata("2026-12-09 10:00:00").3, "AMBIGUOUS_NO_TIMEZONE");
    assert_eq!(parse_timestamp_metadata("not-a-timestamp").3, "INVALID");
    assert_eq!(parse_timestamp_metadata("").3, "MISSING");

    assert_eq!(classify_event_type("Failed password for root", "log"), "AUTH_FAILED");
    assert_eq!(classify_event_type("Payment TXN-12345 completed", "csv"), "TRANSACTION");
}
