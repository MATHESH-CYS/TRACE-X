use regex::Regex;
use std::collections::HashSet;
use std::net::IpAddr;
use std::sync::OnceLock;
use url::Url;

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ExtractedEntityCandidate {
    pub entity_type: String,
    pub original_value: String,
    pub normalized_value: String,
    pub extraction_method: String,
}

static URL_RE: OnceLock<Regex> = OnceLock::new();
static EMAIL_RE: OnceLock<Regex> = OnceLock::new();
static IPV4_RE: OnceLock<Regex> = OnceLock::new();
static IPV6_RE: OnceLock<Regex> = OnceLock::new();
static PHONE_RE: OnceLock<Regex> = OnceLock::new();
static TX_RE: OnceLock<Regex> = OnceLock::new();
static HASH_SHA256_RE: OnceLock<Regex> = OnceLock::new();
static HASH_MD5_RE: OnceLock<Regex> = OnceLock::new();
static USER_RE: OnceLock<Regex> = OnceLock::new();

pub fn extract_entities_from_text(text: &str) -> Vec<ExtractedEntityCandidate> {
    let mut results = Vec::new();
    let mut seen = HashSet::new();

    let url_re = URL_RE
        .get_or_init(|| Regex::new(r#"(?i)\b((?:https?|ftp)://[^\s<>"'`\]\)]+)"#).unwrap());
    let email_re = EMAIL_RE.get_or_init(|| {
        Regex::new(r"\b([A-Za-z0-9][A-Za-z0-9._%+-]{0,62}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)\b")
            .unwrap()
    });
    let ipv4_re = IPV4_RE.get_or_init(|| Regex::new(r"\b((?:\d{1,3}\.){3}\d{1,3})\b").unwrap());
    let ipv6_re = IPV6_RE.get_or_init(|| {
        Regex::new(r"\b((?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4})\b").unwrap()
    });
    let phone_re = PHONE_RE.get_or_init(|| {
        Regex::new(r"(\+\d{1,3}(?:[\s.-]?\(?\d{2,4}\)?){2,4}|\(\d{3}\)\s?\d{3}[\s.-]\d{4}|\b\d{3}-\d{3}-\d{4}\b)")
            .unwrap()
    });
    let tx_re = TX_RE.get_or_init(|| {
        Regex::new(r"(?i)\b((?:TXN|TX|TRX|PAY|INV|ORD|REF)[-_][A-Z0-9][A-Z0-9-]{3,31})\b")
            .unwrap()
    });
    let sha256_re = HASH_SHA256_RE.get_or_init(|| Regex::new(r"\b([a-fA-F0-9]{64})\b").unwrap());
    let md5_re = HASH_MD5_RE.get_or_init(|| Regex::new(r"\b([a-fA-F0-9]{32})\b").unwrap());
    let user_re = USER_RE.get_or_init(|| {
        Regex::new(r"(?i)\b(?:(?:user|username|account|acct|login)\s*[:=]|(?:invalid|for)\s+user\s+)([A-Za-z0-9._@-]{2,64})\b")
            .unwrap()
    });

    // 1. URLs (+ Domain extraction)
    for cap in url_re.captures_iter(text) {
        let raw = cap[1].trim_end_matches(|c: char| ".,;:!?'\"()".contains(c));
        if let Ok(mut parsed) = Url::parse(raw) {
            if let Some(host) = parsed.host_str().map(|h| h.to_lowercase()) {
                let norm = parsed.as_str().to_string();
                let key = ("URL".to_string(), norm.clone());
                if seen.insert(key) {
                    results.push(ExtractedEntityCandidate {
                        entity_type: "URL".to_string(),
                        original_value: raw.to_string(),
                        normalized_value: norm,
                        extraction_method: "regex_url_parse".to_string(),
                    });
                }
                if host.parse::<IpAddr>().is_err() && host.contains('.') {
                    let dkey = ("DOMAIN".to_string(), host.clone());
                    if seen.insert(dkey) {
                        results.push(ExtractedEntityCandidate {
                            entity_type: "DOMAIN".to_string(),
                            original_value: host.clone(),
                            normalized_value: host,
                            extraction_method: "url_hostname".to_string(),
                        });
                    }
                }
            }
            let _ = parsed.set_fragment(None);
        }
    }

    // 2. Emails (+ Domain extraction)
    for cap in email_re.captures_iter(text) {
        let raw = &cap[1];
        let norm = raw.to_lowercase();
        let key = ("EMAIL".to_string(), norm.clone());
        if seen.insert(key) {
            results.push(ExtractedEntityCandidate {
                entity_type: "EMAIL".to_string(),
                original_value: raw.to_string(),
                normalized_value: norm.clone(),
                extraction_method: "regex_email".to_string(),
            });
        }
        if let Some((_, domain)) = norm.split_once('@') {
            let dkey = ("DOMAIN".to_string(), domain.to_string());
            if seen.insert(dkey) {
                results.push(ExtractedEntityCandidate {
                    entity_type: "DOMAIN".to_string(),
                    original_value: domain.to_string(),
                    normalized_value: domain.to_string(),
                    extraction_method: "email_domain".to_string(),
                });
            }
        }
    }

    // 3. IPv4 & IPv6
    for cap in ipv4_re.captures_iter(text) {
        let raw = &cap[1];
        if let Ok(ip) = raw.parse::<IpAddr>() {
            let norm = ip.to_string();
            if seen.insert(("IP".to_string(), norm.clone())) {
                results.push(ExtractedEntityCandidate {
                    entity_type: "IP".to_string(),
                    original_value: raw.to_string(),
                    normalized_value: norm,
                    extraction_method: "regex_ipaddress".to_string(),
                });
            }
        }
    }
    for cap in ipv6_re.captures_iter(text) {
        let raw = &cap[1];
        if let Ok(ip) = raw.parse::<IpAddr>() {
            let norm = ip.to_string();
            if seen.insert(("IP".to_string(), norm.clone())) {
                results.push(ExtractedEntityCandidate {
                    entity_type: "IP".to_string(),
                    original_value: raw.to_string(),
                    normalized_value: norm,
                    extraction_method: "regex_ipaddress".to_string(),
                });
            }
        }
    }

    // 4. Phone numbers
    for cap in phone_re.captures_iter(text) {
        let raw = &cap[1];
        let digits: String = raw.chars().filter(|c| c.is_ascii_digit()).collect();
        if digits.len() >= 10 && digits.len() <= 15 {
            let norm = if raw.trim().starts_with('+') {
                format!("+{}", digits)
            } else {
                digits
            };
            if seen.insert(("PHONE".to_string(), norm.clone())) {
                results.push(ExtractedEntityCandidate {
                    entity_type: "PHONE".to_string(),
                    original_value: raw.to_string(),
                    normalized_value: norm,
                    extraction_method: "regex_phone".to_string(),
                });
            }
        }
    }

    // 5. Transaction IDs
    for cap in tx_re.captures_iter(text) {
        let raw = &cap[1];
        let norm = raw.to_uppercase();
        if seen.insert(("TRANSACTION_ID".to_string(), norm.clone())) {
            results.push(ExtractedEntityCandidate {
                entity_type: "TRANSACTION_ID".to_string(),
                original_value: raw.to_string(),
                normalized_value: norm,
                extraction_method: "regex_transaction_id".to_string(),
            });
        }
    }

    // 6. File Hashes (SHA-256 & MD5)
    for cap in sha256_re.captures_iter(text) {
        let raw = &cap[1];
        let norm = raw.to_lowercase();
        if seen.insert(("FILE_HASH".to_string(), norm.clone())) {
            results.push(ExtractedEntityCandidate {
                entity_type: "FILE_HASH".to_string(),
                original_value: raw.to_string(),
                normalized_value: norm,
                extraction_method: "regex_sha256".to_string(),
            });
        }
    }
    for cap in md5_re.captures_iter(text) {
        let raw = &cap[1];
        let norm = raw.to_lowercase();
        if seen.insert(("FILE_HASH".to_string(), norm.clone())) {
            results.push(ExtractedEntityCandidate {
                entity_type: "FILE_HASH".to_string(),
                original_value: raw.to_string(),
                normalized_value: norm,
                extraction_method: "regex_md5".to_string(),
            });
        }
    }

    // 7. Usernames
    for cap in user_re.captures_iter(text) {
        let raw = &cap[1];
        let norm = raw.to_lowercase();
        if !norm.contains('@') && seen.insert(("USERNAME".to_string(), norm.clone())) {
            results.push(ExtractedEntityCandidate {
                entity_type: "USERNAME".to_string(),
                original_value: raw.to_string(),
                normalized_value: norm,
                extraction_method: "regex_username".to_string(),
            });
        }
    }

    results
}
