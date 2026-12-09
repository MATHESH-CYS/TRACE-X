"""Reusable dataset quality, redaction, deduplication, and manifest pipeline for CPT & SFT."""
import hashlib
import json
import re
from pathlib import Path
from typing import Iterable

SECRET_PATTERNS = [
    (re.compile(r"(?i)(api[_-]?key|secret|token|password|passwd)\s*[:=]\s*['\"]?[A-Za-z0-9_\-./+=]{8,}['\"]?"), r"\1=[REDACTED_SECRET]"),
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----"), "[REDACTED_PRIVATE_KEY]"),
    (re.compile(r"\b(?:ghp|gho|github_pat|sk-|AIza)[A-Za-z0-9_\-]{16,}\b"), "[REDACTED_TOKEN]"),
]

def redact_credentials(text: str) -> str:
    cleaned = text
    for pattern, repl in SECRET_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned

def normalize_and_clean(text: str) -> str:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return redact_credentials(text.strip())

def process_documents(docs: Iterable[dict], min_chars: int = 100) -> tuple[list[dict], dict]:
    seen_hashes = set()
    kept = []
    stats = {
        "input_count": 0,
        "dropped_empty_or_short": 0,
        "dropped_duplicate": 0,
        "kept_count": 0,
    }
    for doc in docs:
        stats["input_count"] += 1
        raw = doc.get("text", "")
        if not isinstance(raw, str):
            stats["dropped_empty_or_short"] += 1
            continue
        cleaned = normalize_and_clean(raw)
        if len(cleaned) < min_chars:
            stats["dropped_empty_or_short"] += 1
            continue
        digest = hashlib.sha256(cleaned.encode("utf-8")).hexdigest()
        if digest in seen_hashes:
            stats["dropped_duplicate"] += 1
            continue
        seen_hashes.add(digest)
        kept.append({
            "source_id": doc.get("source_id", "unknown"),
            "license": doc.get("license", "unknown"),
            "text": cleaned,
            "sha256": digest,
        })
        stats["kept_count"] += 1
    return kept, stats

def write_manifest(path: Path, metadata: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")
