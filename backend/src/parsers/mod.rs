use calamine::{open_workbook_auto_from_rs, Reader};
use chrono::{DateTime, NaiveDateTime, Utc};
use lopdf::Document;
use mail_parser::MessageParser;
use regex::Regex;
use serde_json::{json, Value};
use std::io::Cursor;
use std::sync::OnceLock;

#[derive(Debug, Clone)]
pub struct ParsedRecord {
    pub record_locator: String,
    pub content: String,
    pub parsed_fields: Value,
    pub observed_timestamp: Option<DateTime<Utc>>,
    pub original_timestamp: Option<String>,
    pub timezone_info: Option<String>,
    pub timestamp_quality: String,
    pub parser_type: String,
}

static ISO_TZ_RE: OnceLock<Regex> = OnceLock::new();
static ISO_NAIVE_RE: OnceLock<Regex> = OnceLock::new();

pub fn parse_timestamp_metadata(
    raw: &str,
) -> (Option<DateTime<Utc>>, Option<String>, Option<String>, String) {
    let trimmed = raw.trim();
    if trimmed.is_empty() {
        return (None, None, None, "MISSING".to_string());
    }

    if let Ok(dt) = DateTime::parse_from_rfc3339(trimmed) {
        let tz = if trimmed.ends_with('Z') || trimmed.ends_with('z') {
            "UTC".to_string()
        } else {
            dt.offset().to_string()
        };
        return (
            Some(dt.with_timezone(&Utc)),
            Some(trimmed.to_string()),
            Some(tz),
            "COMPARABLE".to_string(),
        );
    }

    if let Ok(dt) = DateTime::parse_from_rfc2822(trimmed) {
        return (
            Some(dt.with_timezone(&Utc)),
            Some(trimmed.to_string()),
            Some(dt.offset().to_string()),
            "COMPARABLE".to_string(),
        );
    }

    for fmt in [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
    ] {
        if let Ok(naive) = NaiveDateTime::parse_from_str(trimmed, fmt) {
            let _ = naive;
            return (
                None,
                Some(trimmed.to_string()),
                None,
                "AMBIGUOUS_NO_TIMEZONE".to_string(),
            );
        }
    }

    (
        None,
        Some(trimmed.to_string()),
        None,
        "INVALID".to_string(),
    )
}

pub fn extract_timestamp_from_text(
    text: &str,
) -> (Option<DateTime<Utc>>, Option<String>, Option<String>, String) {
    let iso_tz = ISO_TZ_RE.get_or_init(|| {
        Regex::new(r"\b(\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2}))\b")
            .unwrap()
    });
    if let Some(cap) = iso_tz.captures(text) {
        if let Some(m) = cap.get(1) {
            let normalized = m.as_str().replace(' ', "T");
            return parse_timestamp_metadata(&normalized);
        }
    }

    let iso_naive = ISO_NAIVE_RE.get_or_init(|| {
        Regex::new(r"\b(\d{4}[-/]\d{2}[-/]\d{2}[T ]\d{2}:\d{2}:\d{2})\b").unwrap()
    });
    if let Some(cap) = iso_naive.captures(text) {
        if let Some(m) = cap.get(1) {
            return parse_timestamp_metadata(m.as_str());
        }
    }

    (None, None, None, "MISSING".to_string())
}

pub fn parse_evidence_bytes(file_type: &str, bytes: &[u8]) -> Result<Vec<ParsedRecord>, String> {
    match file_type.to_lowercase().as_str() {
        "txt" => parse_txt(bytes, "txt"),
        "log" => parse_txt(bytes, "log"),
        "csv" => parse_csv(bytes),
        "json" => parse_json(bytes),
        "eml" => parse_eml(bytes),
        "pdf" => parse_pdf(bytes),
        "xlsx" => parse_xlsx(bytes),
        other => Err(format!("Unsupported file type '{}'", other)),
    }
}

fn parse_txt(bytes: &[u8], parser_type: &str) -> Result<Vec<ParsedRecord>, String> {
    let text = std::str::from_utf8(bytes).map_err(|e| format!("Invalid UTF-8: {}", e))?;
    let mut records = Vec::new();
    for (idx, line) in text.lines().enumerate() {
        let trimmed = line.trim();
        if trimmed.is_empty() {
            continue;
        }
        let (ts, orig_ts, tz, quality) = extract_timestamp_from_text(trimmed);
        records.push(ParsedRecord {
            record_locator: format!("line:{}", idx + 1),
            content: trimmed.to_string(),
            parsed_fields: json!({ "line_number": idx + 1, "raw": trimmed }),
            observed_timestamp: ts,
            original_timestamp: orig_ts,
            timezone_info: tz,
            timestamp_quality: quality,
            parser_type: parser_type.to_string(),
        });
    }
    Ok(records)
}

fn parse_csv(bytes: &[u8]) -> Result<Vec<ParsedRecord>, String> {
    let mut rdr = csv::ReaderBuilder::new()
        .flexible(true)
        .from_reader(bytes);
    let headers: Vec<String> = rdr
        .headers()
        .map_err(|e| format!("CSV header error: {}", e))?
        .iter()
        .map(|h| h.trim().to_string())
        .collect();

    let mut records = Vec::new();
    for (row_idx, result) in rdr.records().enumerate() {
        let row = result.map_err(|e| format!("CSV row {} error: {}", row_idx + 2, e))?;
        let row_num = row_idx + 2;

        let mut row_map = serde_json::Map::new();
        let mut row_ts = (None, None, None, "MISSING".to_string());

        for (col_idx, val) in row.iter().enumerate() {
            let header = headers
                .get(col_idx)
                .cloned()
                .unwrap_or_else(|| format!("col_{}", col_idx));
            row_map.insert(header.clone(), Value::String(val.to_string()));
            if row_ts.3 == "MISSING"
                && (header.to_lowercase().contains("time")
                    || header.to_lowercase().contains("date")
                    || header.to_lowercase() == "ts")
            {
                let parsed = parse_timestamp_metadata(val);
                if parsed.3 != "MISSING" {
                    row_ts = parsed;
                }
            }
        }

        let row_fields = Value::Object(row_map);
        for (col_idx, val) in row.iter().enumerate() {
            let trimmed = val.trim();
            if trimmed.is_empty() {
                continue;
            }
            let header = headers
                .get(col_idx)
                .cloned()
                .unwrap_or_else(|| format!("col_{}", col_idx));
            records.push(ParsedRecord {
                record_locator: format!("row:{}:field:{}", row_num, header),
                content: format!("{}: {}", header, trimmed),
                parsed_fields: row_fields.clone(),
                observed_timestamp: row_ts.0,
                original_timestamp: row_ts.1.clone(),
                timezone_info: row_ts.2.clone(),
                timestamp_quality: row_ts.3.clone(),
                parser_type: "csv".to_string(),
            });
        }
    }
    Ok(records)
}

fn parse_json(bytes: &[u8]) -> Result<Vec<ParsedRecord>, String> {
    let val: Value =
        serde_json::from_slice(bytes).map_err(|e| format!("Invalid JSON: {}", e))?;
    let mut records = Vec::new();
    flatten_json_value(&val, "$", &mut records, None);
    Ok(records)
}

fn flatten_json_value(
    val: &Value,
    path: &str,
    records: &mut Vec<ParsedRecord>,
    inherited_ts: Option<(Option<DateTime<Utc>>, Option<String>, Option<String>, String)>,
) {
    match val {
        Value::Object(map) => {
            let mut obj_ts = inherited_ts;
            for key in ["timestamp", "time", "created_at", "observed_at", "date", "ts"] {
                if let Some(Value::String(s)) = map.get(key) {
                    let parsed = parse_timestamp_metadata(s);
                    if parsed.3 != "MISSING" {
                        obj_ts = Some(parsed);
                        break;
                    }
                }
            }
            for (k, v) in map {
                let next_path = format!("{}.{}", path, k);
                flatten_json_value(v, &next_path, records, obj_ts.clone());
            }
        }
        Value::Array(arr) => {
            for (idx, item) in arr.iter().enumerate() {
                let next_path = format!("{}[{}]", path, idx);
                flatten_json_value(item, &next_path, records, inherited_ts.clone());
            }
        }
        Value::String(s) => {
            let ts_info = inherited_ts.unwrap_or_else(|| extract_timestamp_from_text(s));
            records.push(ParsedRecord {
                record_locator: path.to_string(),
                content: s.clone(),
                parsed_fields: json!({ "path": path, "value": s }),
                observed_timestamp: ts_info.0,
                original_timestamp: ts_info.1,
                timezone_info: ts_info.2,
                timestamp_quality: ts_info.3,
                parser_type: "json".to_string(),
            });
        }
        Value::Number(n) => {
            let ts_info = inherited_ts.unwrap_or((None, None, None, "MISSING".to_string()));
            records.push(ParsedRecord {
                record_locator: path.to_string(),
                content: n.to_string(),
                parsed_fields: json!({ "path": path, "value": n }),
                observed_timestamp: ts_info.0,
                original_timestamp: ts_info.1,
                timezone_info: ts_info.2,
                timestamp_quality: ts_info.3,
                parser_type: "json".to_string(),
            });
        }
        Value::Bool(b) => {
            let ts_info = inherited_ts.unwrap_or((None, None, None, "MISSING".to_string()));
            records.push(ParsedRecord {
                record_locator: path.to_string(),
                content: b.to_string(),
                parsed_fields: json!({ "path": path, "value": b }),
                observed_timestamp: ts_info.0,
                original_timestamp: ts_info.1,
                timezone_info: ts_info.2,
                timestamp_quality: ts_info.3,
                parser_type: "json".to_string(),
            });
        }
        Value::Null => {}
    }
}

fn parse_eml(bytes: &[u8]) -> Result<Vec<ParsedRecord>, String> {
    let msg = MessageParser::default()
        .parse(bytes)
        .ok_or_else(|| "Failed to parse EML message.".to_string())?;

    let mut records = Vec::new();
    let email_ts = msg
        .date()
        .and_then(|d| DateTime::from_timestamp(d.to_timestamp(), 0))
        .map(|dt| {
            (
                Some(dt),
                Some(dt.to_rfc3339_opts(chrono::SecondsFormat::Secs, true)),
                Some("UTC".to_string()),
                "COMPARABLE".to_string(),
            )
        })
        .unwrap_or((None, None, None, "MISSING".to_string()));

    if let Some(subj) = msg.subject() {
        records.push(ParsedRecord {
            record_locator: "eml:header:subject".to_string(),
            content: format!("Subject: {}", subj),
            parsed_fields: json!({ "header": "subject", "value": subj }),
            observed_timestamp: email_ts.0,
            original_timestamp: email_ts.1.clone(),
            timezone_info: email_ts.2.clone(),
            timestamp_quality: email_ts.3.clone(),
            parser_type: "eml".to_string(),
        });
    }

    if let Some(from) = msg.from() {
        let from_str = format!("{:?}", from);
        records.push(ParsedRecord {
            record_locator: "eml:header:from".to_string(),
            content: format!("From: {}", from_str),
            parsed_fields: json!({ "header": "from", "value": from_str }),
            observed_timestamp: email_ts.0,
            original_timestamp: email_ts.1.clone(),
            timezone_info: email_ts.2.clone(),
            timestamp_quality: email_ts.3.clone(),
            parser_type: "eml".to_string(),
        });
    }

    if let Some(body) = msg.body_text(0) {
        for (idx, line) in body.lines().enumerate() {
            let trimmed = line.trim();
            if trimmed.is_empty() {
                continue;
            }
            let line_ts = extract_timestamp_from_text(trimmed);
            let ts = if line_ts.3 != "MISSING" {
                line_ts
            } else {
                email_ts.clone()
            };
            records.push(ParsedRecord {
                record_locator: format!("eml:body:line:{}", idx + 1),
                content: trimmed.to_string(),
                parsed_fields: json!({ "line_number": idx + 1, "raw": trimmed }),
                observed_timestamp: ts.0,
                original_timestamp: ts.1,
                timezone_info: ts.2,
                timestamp_quality: ts.3,
                parser_type: "eml".to_string(),
            });
        }
    }

    Ok(records)
}

fn parse_pdf(bytes: &[u8]) -> Result<Vec<ParsedRecord>, String> {
    let doc = Document::load_mem(bytes).map_err(|e| format!("Failed to load PDF: {}", e))?;
    let pages = doc.get_pages();
    let mut records = Vec::new();
    for (page_num, _) in pages {
        if let Ok(text) = doc.extract_text(&[page_num]) {
            for (line_idx, line) in text.lines().enumerate() {
                let trimmed = line.trim();
                if trimmed.is_empty() {
                    continue;
                }
                let (ts, orig_ts, tz, quality) = extract_timestamp_from_text(trimmed);
                records.push(ParsedRecord {
                    record_locator: format!("pdf:page:{}:line:{}", page_num, line_idx + 1),
                    content: trimmed.to_string(),
                    parsed_fields: json!({ "page": page_num, "line": line_idx + 1 }),
                    observed_timestamp: ts,
                    original_timestamp: orig_ts,
                    timezone_info: tz,
                    timestamp_quality: quality,
                    parser_type: "pdf".to_string(),
                });
            }
        }
    }
    Ok(records)
}

fn parse_xlsx(bytes: &[u8]) -> Result<Vec<ParsedRecord>, String> {
    let cursor = Cursor::new(bytes);
    let mut workbook = open_workbook_auto_from_rs(cursor)
        .map_err(|e| format!("Failed to open XLSX workbook: {}", e))?;

    let mut records = Vec::new();
    let sheet_names = workbook.sheet_names().to_vec();
    for sheet in sheet_names {
        if let Ok(range) = workbook.worksheet_range(&sheet) {
            for (r_idx, row) in range.rows().enumerate() {
                for (c_idx, cell) in row.iter().enumerate() {
                    let s = cell.to_string();
                    let trimmed = s.trim();
                    if trimmed.is_empty() {
                        continue;
                    }
                    let (ts, orig_ts, tz, quality) = extract_timestamp_from_text(trimmed);
                    records.push(ParsedRecord {
                        record_locator: format!("xlsx:{}:row:{}:col:{}", sheet, r_idx + 1, c_idx + 1),
                        content: trimmed.to_string(),
                        parsed_fields: json!({ "sheet": sheet, "row": r_idx + 1, "col": c_idx + 1, "value": trimmed }),
                        observed_timestamp: ts,
                        original_timestamp: orig_ts,
                        timezone_info: tz,
                        timestamp_quality: quality,
                        parser_type: "xlsx".to_string(),
                    });
                }
            }
        }
    }
    Ok(records)
}
