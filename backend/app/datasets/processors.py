import csv
import ipaddress
import json
import re
from collections import Counter
from email import policy
from email.parser import Parser as EmailParser
from pathlib import Path
from typing import Any

from app.core.config import Settings
from app.datasets.base import (
    BaseDatasetProcessor,
    DatasetParseResult,
    NormalizedDatasetRecord,
)
from app.services.entity_extraction_service import extract_entities_from_text
from app.services.timeline_service import parse_explicit_timestamp

_OPENSSH_FAILED_RE = re.compile(
    r"Failed password for (?:(?P<invalid>invalid user)\s+)?(?P<user>[A-Za-z0-9_.-]+)\s+from\s+(?P<ip>\S+)(?:\s+port\s+(?P<port>\d+))?",
    re.IGNORECASE,
)
_OPENSSH_ACCEPTED_RE = re.compile(
    r"Accepted\s+\S+\s+for\s+(?P<user>[A-Za-z0-9_.-]+)\s+from\s+(?P<ip>\S+)(?:\s+port\s+(?P<port>\d+))?",
    re.IGNORECASE,
)
_OPENSSH_INVALID_USER_RE = re.compile(
    r"Invalid user\s+(?P<user>[A-Za-z0-9_.-]+)\s+from\s+(?P<ip>\S+)(?:\s+port\s+(?P<port>\d+))?",
    re.IGNORECASE,
)
_SYSLOG_PREFIX_RE = re.compile(
    r"^([A-Z][a-z]{2}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2}|\d{4}-\d{2}-\d{2}T\S+)\s+"
)
_URGENCY_KEYWORDS = ("urgent", "immediately", "verify", "suspended", "password expiration", "expire")


def _indicator_dicts(text: str, settings: Settings) -> list[dict[str, Any]]:
    """Extract passive indicators using deterministic validators (never fetch URLs)."""
    candidates = extract_entities_from_text(text, settings=settings)
    return [
        {
            "entity_type": c.entity_type,
            "original_value": c.original_value,
            "normalized_value": c.normalized_value,
            "extraction_method": c.extraction_method,
        }
        for c in candidates
    ]


def _validate_ip(raw_ip: str | None) -> str | None:
    if not raw_ip:
        return None
    try:
        return str(ipaddress.ip_address(raw_ip.strip()))
    except ValueError:
        return None


def _safe_float(value: Any) -> float | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _safe_int(value: Any) -> int | None:
    if value is None or str(value).strip() == "":
        return None
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


class OpenSSHProcessor(BaseDatasetProcessor):
    """Independent processor for LogHub OpenSSH authentication logs."""

    dataset_id = "loghub_openssh"
    preprocessing_version = "1.0.0"

    def process_file(
        self,
        file_path: Path,
        settings: Settings,
        *,
        limit: int = 500,
    ) -> DatasetParseResult:
        result = DatasetParseResult(
            dataset_id=self.dataset_id,
            preprocessing_version=self.preprocessing_version,
        )
        text = file_path.read_text(encoding="utf-8", errors="replace")
        for line_no, raw_line in enumerate(text.splitlines(), start=1):
            if len(result.records) >= limit:
                break
            line = raw_line.strip()
            if not line:
                continue

            outcome = "ssh_event"
            username = None
            raw_ip = None
            port = None
            invalid_user_flag = False

            if match := _OPENSSH_FAILED_RE.search(line):
                outcome = "login_failure"
                username = match.group("user")
                raw_ip = match.group("ip")
                port = _safe_int(match.group("port"))
                invalid_user_flag = bool(match.group("invalid"))
            elif match := _OPENSSH_ACCEPTED_RE.search(line):
                outcome = "login_success"
                username = match.group("user")
                raw_ip = match.group("ip")
                port = _safe_int(match.group("port"))
            elif match := _OPENSSH_INVALID_USER_RE.search(line):
                outcome = "login_failure"
                username = match.group("user")
                raw_ip = match.group("ip")
                port = _safe_int(match.group("port"))
                invalid_user_flag = True

            ip_addr = _validate_ip(raw_ip)
            ts_match = _SYSLOG_PREFIX_RE.match(line)
            if ts_match:
                raw_ts = ts_match.group(1)
                ts_info = parse_explicit_timestamp(raw_ts, is_explicit_timestamp_field=True)
                if ts_info.timestamp_quality == "MISSING":
                    # Standard BSD syslog lacks year and timezone; never assume UTC silently
                    ts_quality = "AMBIGUOUS_NO_TIMEZONE"
                    orig_ts = raw_ts
                    norm_ts = None
                    tz_label = None
                else:
                    ts_quality = ts_info.timestamp_quality
                    orig_ts = ts_info.original_timestamp
                    norm_ts = ts_info.normalized_timestamp
                    tz_label = ts_info.timezone_info
            else:
                ts_quality = "MISSING"
                orig_ts = None
                norm_ts = None
                tz_label = None

            if outcome == "ssh_event" and ip_addr is None:
                result.invalid_records += 1
                result.errors.append(
                    f"line:{line_no}: unrecognized OpenSSH event without valid IP"
                )
                continue

            indicators = _indicator_dicts(line, settings)
            result.records.append(
                NormalizedDatasetRecord(
                    dataset_id=self.dataset_id,
                    source_record_ref=f"line:{line_no}",
                    record_type=outcome,
                    observed_timestamp=norm_ts,
                    original_timestamp=orig_ts,
                    timezone_info=tz_label,
                    timestamp_quality=ts_quality,
                    fields={
                        "username": username,
                        "ip_address": ip_addr,
                        "port": port,
                        "outcome": outcome,
                        "invalid_user": invalid_user_flag,
                        "raw_line_preview": line[:240],
                    },
                    extracted_indicators=indicators,
                )
            )
        return result


class EnronEmailProcessor(BaseDatasetProcessor):
    """Independent processor for Enron Email corpora (JSON list or RFC-2822 text)."""

    dataset_id = "enron_emails"
    preprocessing_version = "1.0.0"

    def _parse_item(
        self,
        item: dict[str, Any],
        idx: int,
        settings: Settings,
    ) -> NormalizedDatasetRecord | None:
        sender = str(item.get("from") or "").strip().lower() or None
        raw_to = item.get("to") or []
        if isinstance(raw_to, str):
            recipients = [addr.strip().lower() for addr in raw_to.split(",") if addr.strip()]
        elif isinstance(raw_to, list):
            recipients = [str(addr).strip().lower() for addr in raw_to if str(addr).strip()]
        else:
            recipients = []

        if not sender and not recipients:
            return None

        message_id = str(item.get("message_id") or f"enron_msg_{idx}")
        subject = str(item.get("subject") or "").strip()
        body = str(item.get("body") or "").strip()
        raw_date = str(item.get("date") or "").strip()

        ts_info = (
            parse_explicit_timestamp(raw_date, is_explicit_timestamp_field=True)
            if raw_date
            else parse_explicit_timestamp("", is_explicit_timestamp_field=True)
        )
        comm_edges = [
            {"from": sender, "to": rec, "relationship": "COMMUNICATED_WITH"}
            for rec in recipients
            if sender
        ]
        combined_text = f"From: {sender or ''} To: {', '.join(recipients)} Subject: {subject}\n{body}"
        return NormalizedDatasetRecord(
            dataset_id=self.dataset_id,
            source_record_ref=f"msg:{message_id}",
            record_type="email_message",
            observed_timestamp=ts_info.normalized_timestamp,
            original_timestamp=ts_info.original_timestamp,
            timezone_info=ts_info.timezone_info,
            timestamp_quality=ts_info.timestamp_quality,
            fields={
                "message_id": message_id,
                "sender": sender,
                "recipients": recipients,
                "subject": subject,
                "body_preview": body[:400],
                "communication_edges": comm_edges,
            },
            extracted_indicators=_indicator_dicts(combined_text, settings),
        )

    def process_file(
        self,
        file_path: Path,
        settings: Settings,
        *,
        limit: int = 500,
    ) -> DatasetParseResult:
        result = DatasetParseResult(
            dataset_id=self.dataset_id,
            preprocessing_version=self.preprocessing_version,
        )
        raw_text = file_path.read_text(encoding="utf-8", errors="replace").strip()
        if not raw_text:
            result.invalid_records += 1
            result.errors.append("Empty Enron dataset input")
            return result

        if file_path.suffix.lower() == ".json" or raw_text.startswith("[") or raw_text.startswith("{"):
            try:
                loaded = json.loads(raw_text)
                items = loaded if isinstance(loaded, list) else [loaded]
            except json.JSONDecodeError as exc:
                result.invalid_records += 1
                result.errors.append(f"Invalid JSON structure: {exc}")
                return result

            for idx, item in enumerate(items, start=1):
                if len(result.records) >= limit:
                    break
                if not isinstance(item, dict):
                    result.invalid_records += 1
                    result.errors.append(f"record:{idx}: expected JSON object")
                    continue
                rec = self._parse_item(item, idx, settings)
                if rec is None:
                    result.invalid_records += 1
                    result.errors.append(f"record:{idx}: missing sender and recipients")
                    continue
                result.records.append(rec)
        else:
            msg = EmailParser(policy=policy.default).parsestr(raw_text)
            payload_body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        payload_body = part.get_content()
                        break
            else:
                payload_body = msg.get_content() if hasattr(msg, "get_content") else ""
            rec = self._parse_item(
                {
                    "message_id": msg.get("Message-ID") or file_path.name,
                    "from": msg.get("From"),
                    "to": msg.get("To"),
                    "subject": msg.get("Subject"),
                    "date": msg.get("Date"),
                    "body": str(payload_body),
                },
                1,
                settings,
            )
            if rec is None:
                result.invalid_records += 1
                result.errors.append("RFC-2822 email missing From/To headers")
            else:
                result.records.append(rec)
        return result


class CertInsiderProcessor(BaseDatasetProcessor):
    """Independent processor for CERT Insider Threat r4.2 logon/email/http CSVs."""

    dataset_id = "cert_insider_r42"
    preprocessing_version = "1.0.0"

    def process_file(
        self,
        file_path: Path,
        settings: Settings,
        *,
        limit: int = 500,
    ) -> DatasetParseResult:
        result = DatasetParseResult(
            dataset_id=self.dataset_id,
            preprocessing_version=self.preprocessing_version,
        )
        with file_path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle)
            if not reader.fieldnames:
                result.invalid_records += 1
                result.errors.append("Missing CSV header in CERT input")
                return result

            for row_num, row in enumerate(reader, start=2):
                if len(result.records) >= limit:
                    break
                rec_id = (row.get("id") or "").strip() or f"row:{row_num}"
                user = (row.get("user") or "").strip() or None
                pc = (row.get("pc") or "").strip() or None
                raw_date = (row.get("date") or "").strip()
                activity = (row.get("activity") or "").strip()
                url = (row.get("url") or "").strip() or None
                to_addr = (row.get("to") or "").strip() or None

                if not user:
                    result.invalid_records += 1
                    result.errors.append(f"row:{row_num}: missing required CERT user field")
                    continue

                if activity:
                    record_type = f"cert_{activity.lower()}"
                elif url:
                    record_type = "cert_http"
                elif to_addr:
                    record_type = "cert_email"
                else:
                    record_type = "cert_activity"

                ts_info = parse_explicit_timestamp(raw_date, is_explicit_timestamp_field=True)
                row_text = " ".join(v for v in (user, pc, activity, url, to_addr) if v)
                result.records.append(
                    NormalizedDatasetRecord(
                        dataset_id=self.dataset_id,
                        source_record_ref=rec_id,
                        record_type=record_type,
                        observed_timestamp=ts_info.normalized_timestamp,
                        original_timestamp=ts_info.original_timestamp,
                        timezone_info=ts_info.timezone_info,
                        timestamp_quality=ts_info.timestamp_quality,
                        fields={
                            "cert_record_id": rec_id,
                            "user": user,
                            "pc": pc,
                            "activity": activity or record_type,
                            "to": to_addr,
                            "url": url,
                            "correlation_key": f"{user}@{pc}" if pc else user,
                        },
                        extracted_indicators=_indicator_dicts(row_text, settings),
                    )
                )
        return result


class PaySimProcessor(BaseDatasetProcessor):
    """Independent processor for PaySim transaction logs with engineered feature sets."""

    dataset_id = "paysim"
    preprocessing_version = "1.0.0"

    def process_file(
        self,
        file_path: Path,
        settings: Settings,
        *,
        limit: int = 500,
    ) -> DatasetParseResult:
        result = DatasetParseResult(
            dataset_id=self.dataset_id,
            preprocessing_version=self.preprocessing_version,
        )
        with file_path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            rows = list(csv.DictReader(handle))

        if not rows:
            result.invalid_records += 1
            result.errors.append("No transaction rows found in PaySim CSV")
            return result

        origin_counts = Counter((r.get("nameOrig") or "").strip() for r in rows if r.get("nameOrig"))

        for row_num, row in enumerate(rows, start=2):
            if len(result.records) >= limit:
                break
            tx_type = (row.get("type") or "").strip()
            amount = _safe_float(row.get("amount"))
            step = _safe_int(row.get("step"))
            origin = (row.get("nameOrig") or "").strip()
            dest = (row.get("nameDest") or "").strip()

            if not tx_type or amount is None or not origin or not dest:
                result.invalid_records += 1
                result.errors.append(
                    f"row:{row_num}: missing required PaySim field (type/amount/nameOrig/nameDest)"
                )
                continue

            old_orig = _safe_float(row.get("oldbalanceOrg")) or 0.0
            new_orig = _safe_float(row.get("newbalanceOrig")) or 0.0
            old_dest = _safe_float(row.get("oldbalanceDest")) or 0.0
            new_dest = _safe_float(row.get("newbalanceDest")) or 0.0
            is_fraud = _safe_int(row.get("isFraud"))
            is_flagged = _safe_int(row.get("isFlaggedFraud"))

            result.records.append(
                NormalizedDatasetRecord(
                    dataset_id=self.dataset_id,
                    source_record_ref=f"step:{step}:row:{row_num}:{origin}",
                    record_type="paysim_transaction",
                    observed_timestamp=None,
                    original_timestamp=f"step={step}" if step is not None else None,
                    timezone_info=None,
                    timestamp_quality="AMBIGUOUS_FORMAT",
                    fields={
                        "step": step,
                        "transaction_type": tx_type,
                        "transaction_amount": amount,
                        "origin_id": origin,
                        "destination_id": dest,
                        "is_fraud_label": is_fraud,
                        "is_flagged_fraud_label": is_flagged,
                        "features": {
                            "transaction_amount": amount,
                            "transaction_frequency": origin_counts.get(origin, 1),
                            "orig_balance_delta": round(new_orig - old_orig, 4),
                            "dest_balance_delta": round(new_dest - old_dest, 4),
                        },
                    },
                    extracted_indicators=[],
                )
            )
        return result


class CicIds2017Processor(BaseDatasetProcessor):
    """Optional processor for CIC-IDS2017 network flow CSV schemas."""

    dataset_id = "cic_ids2017"
    preprocessing_version = "1.0.0"
    is_optional = True

    def process_file(
        self,
        file_path: Path,
        settings: Settings,
        *,
        limit: int = 500,
    ) -> DatasetParseResult:
        result = DatasetParseResult(
            dataset_id=self.dataset_id,
            preprocessing_version=self.preprocessing_version,
        )
        with file_path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
            reader = csv.DictReader(handle)
            headers = {h.strip(): h for h in (reader.fieldnames or [])}
            port_col = headers.get("Destination Port") or headers.get("destination_port")
            dur_col = headers.get("Flow Duration") or headers.get("flow_duration")
            fwd_col = headers.get("Total Fwd Packets") or headers.get("total_fwd_packets")
            bwd_col = headers.get("Total Backward Packets") or headers.get("total_backward_packets")
            label_col = headers.get("Label") or headers.get("label")

            if not port_col or not dur_col or not label_col:
                result.invalid_records += 1
                result.errors.append(
                    "CIC-IDS2017 schema check failed: missing required flow columns"
                )
                return result

            for row_num, row in enumerate(reader, start=2):
                if len(result.records) >= limit:
                    break
                dest_port = _safe_int(row.get(port_col))
                flow_duration = _safe_float(row.get(dur_col))
                label = (row.get(label_col) or "").strip()
                if dest_port is None or flow_duration is None or not label:
                    result.invalid_records += 1
                    result.errors.append(f"row:{row_num}: malformed CIC-IDS2017 flow values")
                    continue

                result.records.append(
                    NormalizedDatasetRecord(
                        dataset_id=self.dataset_id,
                        source_record_ref=f"flow:row:{row_num}",
                        record_type="cic_network_flow",
                        observed_timestamp=None,
                        original_timestamp=None,
                        timezone_info=None,
                        timestamp_quality="MISSING",
                        fields={
                            "destination_port": dest_port,
                            "flow_duration": flow_duration,
                            "total_fwd_packets": _safe_int(row.get(fwd_col)) if fwd_col else None,
                            "total_backward_packets": _safe_int(row.get(bwd_col)) if bwd_col else None,
                            "label": label,
                            "optional_processor": True,
                        },
                        extracted_indicators=[],
                    )
                )
        return result


class PhishingEmailProcessor(BaseDatasetProcessor):
    """Independent processor for documented phishing email corpora (never visits URLs)."""

    dataset_id = "phishing_corpus"
    preprocessing_version = "1.0.0"

    def process_file(
        self,
        file_path: Path,
        settings: Settings,
        *,
        limit: int = 500,
    ) -> DatasetParseResult:
        result = DatasetParseResult(
            dataset_id=self.dataset_id,
            preprocessing_version=self.preprocessing_version,
        )
        raw_text = file_path.read_text(encoding="utf-8", errors="replace").strip()
        try:
            loaded = json.loads(raw_text)
            items = loaded if isinstance(loaded, list) else [loaded]
        except json.JSONDecodeError as exc:
            result.invalid_records += 1
            result.errors.append(f"Invalid phishing corpus JSON: {exc}")
            return result

        for idx, item in enumerate(items, start=1):
            if len(result.records) >= limit:
                break
            if not isinstance(item, dict):
                result.invalid_records += 1
                result.errors.append(f"record:{idx}: expected JSON object")
                continue

            sender = str(item.get("from") or "").strip().lower() or None
            raw_to = item.get("to") or []
            recipients = (
                [str(r).strip().lower() for r in raw_to if str(r).strip()]
                if isinstance(raw_to, list)
                else [str(raw_to).strip().lower()] if raw_to else []
            )
            subject = str(item.get("subject") or "").strip()
            body = str(item.get("body") or "").strip()
            raw_date = str(item.get("date") or "").strip()
            msg_id = str(item.get("message_id") or f"phish_{idx}")

            if not sender and not subject and not body:
                result.invalid_records += 1
                result.errors.append(f"record:{idx}: empty phishing message")
                continue

            ts_info = parse_explicit_timestamp(raw_date, is_explicit_timestamp_field=True)
            combined = f"From: {sender or ''} Subject: {subject}\n{body}"
            indicators = _indicator_dicts(combined, settings)
            extracted_urls = [
                ind["normalized_value"]
                for ind in indicators
                if ind["entity_type"] == "URL"
            ]
            urgency_hits = [
                kw for kw in _URGENCY_KEYWORDS if kw in f"{subject} {body}".lower()
            ]

            result.records.append(
                NormalizedDatasetRecord(
                    dataset_id=self.dataset_id,
                    source_record_ref=f"phish:{msg_id}",
                    record_type="phishing_email",
                    observed_timestamp=ts_info.normalized_timestamp,
                    original_timestamp=ts_info.original_timestamp,
                    timezone_info=ts_info.timezone_info,
                    timestamp_quality=ts_info.timestamp_quality,
                    fields={
                        "message_id": msg_id,
                        "sender": sender,
                        "recipients": recipients,
                        "subject": subject,
                        "extracted_urls": extracted_urls,
                        "urls_fetched": False,
                        "message_indicators": {
                            "url_count": len(extracted_urls),
                            "urgency_keywords": urgency_hits,
                            "has_ip_literal_url": any(
                                re.search(r"https?://\d+\.\d+\.\d+\.\d+", u)
                                for u in extracted_urls
                            ),
                        },
                    },
                    extracted_indicators=indicators,
                )
            )
        return result
