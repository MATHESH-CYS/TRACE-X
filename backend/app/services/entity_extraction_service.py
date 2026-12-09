import ipaddress
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from app.core.config import Settings

_URL_RE = re.compile(r"\b((?:https?|ftp)://[^\s<>\"'`\]\)]+)", re.IGNORECASE)
_EMAIL_RE = re.compile(
    r"(?<![A-Za-z0-9._%+-])([A-Za-z0-9][A-Za-z0-9._%+-]{0,62}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+)(?![A-Za-z0-9._%+-])"
)
_IPV4_RE = re.compile(r"(?<![A-Za-z0-9.])((?:\d{1,3}\.){3}\d{1,3})(?![A-Za-z0-9.])")
_IPV6_RE = re.compile(
    r"(?<![A-Za-z0-9:])((?:[0-9A-Fa-f]{0,4}:){2,7}[0-9A-Fa-f]{0,4})(?![A-Za-z0-9:])"
)
_PHONE_PATTERNS = (
    re.compile(r"(?<![A-Za-z0-9.+/-])(\+\d{1,3}(?:[\s.-]?\(?\d{2,4}\)?){2,4})(?![A-Za-z0-9.-])"),
    re.compile(r"(?<![A-Za-z0-9.+/-])(\(\d{3}\)\s?\d{3}[\s.-]\d{4})(?![A-Za-z0-9.-])"),
    re.compile(r"(?<![A-Za-z0-9.:+/-])(\d{3}-\d{3}-\d{4})(?![A-Za-z0-9.:-])"),
)
_TX_FIELD_NAMES = frozenset(
    {"transaction_id", "txn_id", "tx_id", "payment_ref", "trace_id"}
)
_TX_TOKEN_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{4,38}[A-Za-z0-9]$")


@dataclass(frozen=True)
class ExtractedCandidate:
    """Validated and normalized entity candidate extracted from a record."""

    entity_type: str
    original_value: str
    normalized_value: str
    extraction_method: str
    start: int
    end: int


def _overlaps(start: int, end: int, spans: list[tuple[int, int]]) -> bool:
    return any(not (end <= s or start >= e) for s, e in spans)


def _strip_url_trailing_punct(raw_url: str) -> str:
    cleaned = raw_url
    while cleaned and cleaned[-1] in ".,;:!?'\"":
        cleaned = cleaned[:-1]
    while cleaned.endswith(")") and cleaned.count(")") > cleaned.count("("):
        cleaned = cleaned[:-1]
    return cleaned


def _validate_and_normalize_url(raw_url: str) -> str | None:
    try:
        parts = urlsplit(raw_url)
    except ValueError:
        return None

    scheme = parts.scheme.lower()
    if scheme not in {"http", "https", "ftp"} or not parts.netloc:
        return None

    hostname = parts.hostname
    if not hostname:
        return None

    try:
        port = parts.port
    except ValueError:
        return None

    host_lower = hostname.lower()
    is_ip = False
    try:
        ipaddress.ip_address(host_lower)
        is_ip = True
    except ValueError:
        pass

    if not is_ip and host_lower != "localhost":
        if "." not in host_lower:
            return None
        labels = host_lower.split(".")
        if any(not label or label.startswith("-") or label.endswith("-") for label in labels):
            return None
        if len(labels[-1]) < 2 or not labels[-1].isalpha():
            return None

    default_ports = {"http": 80, "https": 443, "ftp": 21}
    auth_prefix = ""
    if parts.username:
        auth_prefix = parts.username
        if parts.password:
            auth_prefix += f":{parts.password}"
        auth_prefix += "@"

    formatted_host = f"[{host_lower}]" if ":" in host_lower else host_lower
    port_suffix = f":{port}" if port is not None and port != default_ports[scheme] else ""
    normalized_netloc = f"{auth_prefix}{formatted_host}{port_suffix}"

    path = parts.path or "/"
    return urlunsplit((scheme, normalized_netloc, path, parts.query, parts.fragment))


def _validate_and_normalize_email(raw_email: str) -> str | None:
    if len(raw_email) > 254 or ".." in raw_email:
        return None
    local, _, domain = raw_email.partition("@")
    if not local or not domain or len(local) > 64:
        return None
    labels = domain.split(".")
    if len(labels) < 2:
        return None
    if any(not lbl or lbl.startswith("-") or lbl.endswith("-") for lbl in labels):
        return None
    tld = labels[-1]
    if len(tld) < 2 or not tld.isalpha():
        return None
    return raw_email.lower()


def _validate_and_normalize_phone(raw_phone: str) -> str | None:
    stripped = raw_phone.strip()
    is_intl = stripped.startswith("+")
    digits = "".join(ch for ch in stripped if ch.isdigit())
    if len(digits) < 7 or len(digits) > 15:
        return None
    if not is_intl and len(digits) != 10:
        return None
    if len(set(digits)) == 1:
        return None
    return f"+{digits}" if is_intl else digits


def extract_entities_from_text(
    text: str,
    *,
    settings: Settings,
    parsed_fields: dict[str, Any] | None = None,
) -> list[ExtractedCandidate]:
    """Extract, validate, and normalize entities from a Unified Evidence Record."""
    if not text:
        return []

    results: list[ExtractedCandidate] = []
    seen_spans: set[tuple[str, int, int, str]] = set()
    url_spans: list[tuple[int, int]] = []
    ip_spans: list[tuple[int, int]] = []

    def add_candidate(candidate: ExtractedCandidate) -> None:
        key = (
            candidate.entity_type,
            candidate.start,
            candidate.end,
            candidate.normalized_value,
        )
        if key not in seen_spans:
            seen_spans.add(key)
            results.append(candidate)

    # 1. URLs
    for match in _URL_RE.finditer(text):
        cleaned = _strip_url_trailing_punct(match.group(1))
        normalized = _validate_and_normalize_url(cleaned)
        if normalized is None:
            continue
        start = match.start(1)
        end = start + len(cleaned)
        url_spans.append((start, end))
        add_candidate(
            ExtractedCandidate(
                entity_type="URL",
                original_value=cleaned,
                normalized_value=normalized,
                extraction_method="regex+urllib",
                start=start,
                end=end,
            )
        )

    # 2. Emails (skip matches inside URLs to prevent false positives on user:pass@host)
    for match in _EMAIL_RE.finditer(text):
        start, end = match.span(1)
        if _overlaps(start, end, url_spans):
            continue
        raw_email = match.group(1)
        normalized = _validate_and_normalize_email(raw_email)
        if normalized is None:
            continue
        add_candidate(
            ExtractedCandidate(
                entity_type="EMAIL",
                original_value=raw_email,
                normalized_value=normalized,
                extraction_method="regex+email_validation",
                start=start,
                end=end,
            )
        )

    # 3. IPv4 & IPv6 validated via stdlib ipaddress
    for match in _IPV4_RE.finditer(text):
        raw_ip = match.group(1)
        try:
            ip_obj = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        start, end = match.span(1)
        ip_spans.append((start, end))
        add_candidate(
            ExtractedCandidate(
                entity_type="IP",
                original_value=raw_ip,
                normalized_value=str(ip_obj),
                extraction_method="regex+ipaddress",
                start=start,
                end=end,
            )
        )

    for match in _IPV6_RE.finditer(text):
        raw_ip = match.group(1)
        if "::" not in raw_ip and raw_ip.count(":") < 4:
            continue
        try:
            ip_obj = ipaddress.ip_address(raw_ip)
        except ValueError:
            continue
        start, end = match.span(1)
        ip_spans.append((start, end))
        add_candidate(
            ExtractedCandidate(
                entity_type="IP",
                original_value=raw_ip,
                normalized_value=str(ip_obj),
                extraction_method="regex+ipaddress",
                start=start,
                end=end,
            )
        )

    # 4. Conservative Phones (avoid overlapping URLs and IPs)
    for pattern in _PHONE_PATTERNS:
        for match in pattern.finditer(text):
            start, end = match.span(1)
            if _overlaps(start, end, url_spans) or _overlaps(start, end, ip_spans):
                continue
            raw_phone = match.group(1)
            normalized = _validate_and_normalize_phone(raw_phone)
            if normalized is None:
                continue
            add_candidate(
                ExtractedCandidate(
                    entity_type="PHONE",
                    original_value=raw_phone,
                    normalized_value=normalized,
                    extraction_method="conservative_phone_regex",
                    start=start,
                    end=end,
                )
            )

    # 5. Configurable Transaction IDs
    tx_matched_here = False
    for raw_pattern in settings.TRANSACTION_ID_PATTERNS:
        compiled = re.compile(raw_pattern)
        for match in compiled.finditer(text):
            group_idx = 1 if compiled.groups >= 1 else 0
            raw_tx = match.group(group_idx).strip()
            if not _TX_TOKEN_RE.match(raw_tx) or not any(ch.isdigit() for ch in raw_tx):
                continue
            start, end = match.span(group_idx)
            if _overlaps(start, end, url_spans) or _overlaps(start, end, ip_spans):
                continue
            tx_matched_here = True
            add_candidate(
                ExtractedCandidate(
                    entity_type="TRANSACTION_ID",
                    original_value=raw_tx,
                    normalized_value=raw_tx.upper(),
                    extraction_method="configured_tx_pattern",
                    start=start,
                    end=end,
                )
            )

    # Keyed CSV/JSON field extraction for explicit transaction ID columns/keys
    if not tx_matched_here and parsed_fields:
        field_name = str(parsed_fields.get("field_name") or "").strip().lower()
        if field_name in _TX_FIELD_NAMES:
            candidate_val = text.strip()
            if (
                _TX_TOKEN_RE.match(candidate_val)
                and any(ch.isdigit() for ch in candidate_val)
                and not _overlaps(0, len(candidate_val), url_spans)
                and not _overlaps(0, len(candidate_val), ip_spans)
            ):
                add_candidate(
                    ExtractedCandidate(
                        entity_type="TRANSACTION_ID",
                        original_value=candidate_val,
                        normalized_value=candidate_val.upper(),
                        extraction_method="field_key_pattern",
                        start=0,
                        end=len(candidate_val),
                    )
                )

    return results
