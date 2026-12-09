import re
from collections import defaultdict
from statistics import median
from typing import Any, Optional
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.models.analysis import AnalysisRun, EntityOccurrence, UnifiedEvidenceRecord
from app.models.case import Case
from app.models.correlation import Relationship
from app.models.evidence import EvidenceItem
from app.models.timeline_findings import DetectionRule, Finding, TimelineEvent
from app.schemas.timeline_findings import (
    CaseRiskScoreSummary,
    DetectionRuleSchema,
    FindingDetailResponse,
    FindingListResponse,
    FindingRecordReference,
    FindingResponse,
    RuleRiskContribution,
)
from app.utils.datetime_utils import ensure_utc, generate_uuid, utc_now

_USER_FIELD_RE = re.compile(
    r"\b(?:(?:user|username|account|acct|login)\s*[:=]|(?:invalid|for)\s+user)\s*([A-Za-z0-9._@+-]+)",
    re.I,
)
_AMOUNT_KEYS = frozenset(
    {"amount", "tx_amount", "transaction_amount", "total_amount", "value_usd", "amt"}
)
_ACCOUNT_KEYS = frozenset(
    {"user", "username", "account", "account_email", "actor_email", "email"}
)
_AMOUNT_INLINE_RE = re.compile(r"\b(?:amount|tx_amount|amt)\s*[:=]\s*\$?(\d+(?:\.\d+)?)\b", re.I)

RULE_WEIGHTS = {
    ("R001", "HIGH"): 40,
    ("R001", "MEDIUM"): 30,
    ("R002", "MEDIUM"): 20,
    ("R003", "HIGH"): 35,
    ("R003", "MEDIUM"): 25,
    ("R004", "HIGH"): 35,
    ("R004", "MEDIUM"): 25,
    ("R005", "LOW"): 10,
}

SCORING_METHODOLOGY = (
    "0-100 triage prioritization score calculated by summing the maximum point contribution "
    "once per distinct triggered rule (R001:+30/+40, R002:+20, R003:+25/+35, R004:+25/+35, "
    "R005:+10), capped at 100 to prevent double-counting. Not a probability of guilt or crime."
)


def _rule_definitions(settings: Settings) -> list[dict[str, Any]]:
    return [
        {
            "id": "R001",
            "rule_name": "Repeated Failed Login",
            "description": "Detects multiple failed authentication events from the same IP within a configurable time interval.",
            "configurable_parameters": {
                "failed_login_threshold": settings.RULE_R001_FAILED_LOGIN_THRESHOLD,
                "window_seconds": settings.RULE_R001_WINDOW_SECONDS,
            },
            "implementation_logic": (
                "Filters comparable AUTH_FAILED events, groups by source IP, and applies a sliding "
                "time window of window_seconds to identify bursts >= failed_login_threshold."
            ),
            "severity": "MEDIUM",
            "explanation_template": "IP {ip} generated {count} failed login events within {span}s (threshold {threshold}).",
            "required_evidence_fields": ["normalized_timestamp", "event_type=AUTH_FAILED", "IP"],
        },
        {
            "id": "R002",
            "rule_name": "Multiple Account References from One IP",
            "description": "Identifies when a single IP appears in records referencing multiple distinct account identifiers.",
            "configurable_parameters": {
                "account_threshold": settings.RULE_R002_ACCOUNT_THRESHOLD,
            },
            "implementation_logic": (
                "Collects distinct EMAIL entities and explicit user/account fields co-occurring on the "
                "same source record as an IP entity; flags when distinct accounts >= account_threshold."
            ),
            "severity": "MEDIUM",
            "explanation_template": "IP {ip} co-occurred with {count} distinct account identifiers ({accounts}).",
            "required_evidence_fields": ["IP", "EMAIL or user/account field"],
        },
        {
            "id": "R003",
            "rule_name": "Unusual Transaction Frequency",
            "description": "Flags transaction event sequences exceeding a configurable count within a time window.",
            "configurable_parameters": {
                "tx_frequency_threshold": settings.RULE_R003_TX_FREQUENCY_THRESHOLD,
                "tx_window_seconds": settings.RULE_R003_TX_WINDOW_SECONDS,
            },
            "implementation_logic": (
                "Filters comparable TRANSACTION events, groups by associated actor/account if present "
                "(else case stream), and checks sliding window <= tx_window_seconds."
            ),
            "severity": "MEDIUM",
            "explanation_template": "{count} transaction events occurred within {span}s (threshold {threshold}).",
            "required_evidence_fields": ["normalized_timestamp", "event_type=TRANSACTION"],
        },
        {
            "id": "R004",
            "rule_name": "Unusual Transaction Amount",
            "description": "Compares transaction amounts against a leave-one-out median baseline when sufficient transactions exist.",
            "configurable_parameters": {
                "min_baseline_count": settings.RULE_R004_MIN_BASELINE_COUNT,
                "amount_multiplier": settings.RULE_R004_AMOUNT_MULTIPLIER,
            },
            "implementation_logic": (
                "Extracts numeric amounts from transaction records; if count >= min_baseline_count, "
                "flags amounts >= amount_multiplier * median(other_amounts)."
            ),
            "severity": "MEDIUM",
            "explanation_template": "Amount {amount} is {ratio}x the case baseline median ({baseline}).",
            "required_evidence_fields": ["amount/tx_amount numeric field", "min_baseline_count records"],
        },
        {
            "id": "R005",
            "rule_name": "Repeated Cross-Source Entity",
            "description": "Identifies entities appearing across multiple evidence files as a correlation finding.",
            "configurable_parameters": {
                "min_source_files": settings.RULE_R005_MIN_SOURCE_FILES,
            },
            "implementation_logic": (
                "Reads CROSS_SOURCE_EXACT_MATCH correlations spanning >= min_source_files distinct "
                "evidence files and classifies them as LOW-severity review indicators."
            ),
            "severity": "LOW",
            "explanation_template": "{entity_type} '{value}' appeared across {file_count} evidence files.",
            "required_evidence_fields": ["CROSS_SOURCE_EXACT_MATCH relationship"],
        },
    ]


def _ensure_detection_rules(db: Session, settings: Settings) -> dict[str, DetectionRule]:
    defs = _rule_definitions(settings)
    existing = {r.id: r for r in db.scalars(select(DetectionRule)).all()}
    for d in defs:
        row = existing.get(d["id"])
        if row is None:
            row = DetectionRule(**d)
            db.add(row)
            existing[row.id] = row
        else:
            row.configurable_parameters = d["configurable_parameters"]
    db.flush()
    return existing


def _make_ref(
    *,
    evidence_id: str,
    original_filename: str,
    record_id: str,
    record_locator: str,
    original_timestamp: Optional[str],
    context: str,
) -> dict[str, Any]:
    return FindingRecordReference(
        evidence_id=UUID(evidence_id),
        original_filename=original_filename,
        record_id=UUID(record_id),
        record_locator=record_locator,
        original_timestamp=original_timestamp,
        context=context[:500],
    ).model_dump(mode="json")


def _sliding_window_cluster(
    sorted_items: list[tuple[Any, Any]],
    *,
    threshold: int,
    window_seconds: int,
) -> Optional[list[tuple[Any, Any]]]:
    """Return the maximal burst cluster >= threshold within window_seconds, or None."""
    if len(sorted_items) < threshold:
        return None
    best: Optional[list[tuple[Any, Any]]] = None
    left = 0
    for right in range(len(sorted_items)):
        while (
            ensure_utc(sorted_items[right][0]) - ensure_utc(sorted_items[left][0])
        ).total_seconds() > window_seconds:
            left += 1
        window = sorted_items[left : right + 1]
        if len(window) >= threshold and (best is None or len(window) > len(best)):
            best = window
    return best


def _extract_amount(ev: TimelineEvent, rec_fields_by_ev: dict[tuple[str, str], dict[str, Any]]) -> Optional[float]:
    fields = rec_fields_by_ev.get((ev.evidence_id, ev.source_record_locator), {})
    row = fields.get("row") if isinstance(fields.get("row"), dict) else fields
    if isinstance(row, dict):
        for k, v in row.items():
            if k and k.lower() in _AMOUNT_KEYS:
                try:
                    val = float(str(v).replace("$", "").replace(",", "").strip())
                    if val > 0:
                        return val
                except ValueError:
                    pass
    match = _AMOUNT_INLINE_RE.search(ev.description)
    if match:
        try:
            val = float(match.group(1))
            if val > 0:
                return val
        except ValueError:
            pass
    return None


def _extract_accounts_for_event(
    ev: TimelineEvent,
    rec_fields_by_ev: dict[tuple[str, str], dict[str, Any]],
) -> set[str]:
    accounts: set[str] = set()
    for ent in ev.associated_entities_summary or []:
        if ent.get("entity_type") == "EMAIL":
            accounts.add(str(ent["normalized_value"]).lower())

    fields = rec_fields_by_ev.get((ev.evidence_id, ev.source_record_locator), {})
    row = fields.get("row") if isinstance(fields.get("row"), dict) else fields
    if isinstance(row, dict):
        for k, v in row.items():
            if k and k.lower() in _ACCOUNT_KEYS and str(v).strip():
                accounts.add(str(v).strip().lower())
    kv = fields.get("key_values") if isinstance(fields.get("key_values"), dict) else {}
    for k, v in kv.items():
        if k.lower() in _ACCOUNT_KEYS and str(v).strip():
            accounts.add(str(v).strip().lower())

    for m in _USER_FIELD_RE.findall(ev.description):
        if m.strip():
            accounts.add(m.strip().lower())
    return accounts


def run_detection_rules_for_run(
    db: Session,
    *,
    case_id: UUID,
    analysis_run_id: UUID,
    settings: Settings,
) -> list[Finding]:
    """Evaluate rules R001-R005 for an analysis run without duplicating findings."""
    _ensure_detection_rules(db, settings)
    case_id_str = str(case_id)
    run_id_str = str(analysis_run_id)

    existing_keys = set(
        db.scalars(
            select(Finding.dedup_key).where(Finding.analysis_run_id == run_id_str)
        ).all()
    )

    events = db.scalars(
        select(TimelineEvent)
        .where(
            TimelineEvent.case_id == case_id_str,
            TimelineEvent.analysis_run_id == run_id_str,
        )
        .order_by(TimelineEvent.source_sequence.asc())
    ).all()

    raw_records = db.scalars(
        select(UnifiedEvidenceRecord).where(
            UnifiedEvidenceRecord.case_id == case_id_str,
            UnifiedEvidenceRecord.analysis_run_id == run_id_str,
        )
    ).all()

    rec_fields_by_ev: dict[tuple[str, str], dict[str, Any]] = {}
    for r in raw_records:
        if r.parser_type == "csv":
            row_num = (r.parsed_fields or {}).get("row_number")
            rec_fields_by_ev[(r.evidence_id, f"row:{row_num}")] = r.parsed_fields or {}
        elif r.parser_type == "json":
            gkey = r.record_locator.rpartition(".")[0] if "." in r.record_locator else r.record_locator
            bucket = rec_fields_by_ev.setdefault((r.evidence_id, gkey or "$"), {})
            fname = (r.parsed_fields or {}).get("field_name")
            if fname:
                bucket[str(fname)] = r.content
        else:
            rec_fields_by_ev[(r.evidence_id, r.record_locator)] = r.parsed_fields or {}

    created: list[Finding] = []

    def add_finding(
        *,
        rule_id: str,
        dedup_key: str,
        title: str,
        severity: str,
        description: str,
        observation: str,
        interpretation: str,
        refs: list[dict[str, Any]],
        event_ts: Any,
    ) -> None:
        if dedup_key in existing_keys:
            return
        existing_keys.add(dedup_key)
        score = RULE_WEIGHTS.get((rule_id, severity), 10)
        ev_ids = sorted({r["evidence_id"] for r in refs})
        row = Finding(
            id=generate_uuid(),
            case_id=case_id_str,
            analysis_run_id=run_id_str,
            rule_id=rule_id,
            dedup_key=dedup_key,
            title=title,
            severity=severity,
            description=description,
            observation=observation,
            interpretation=interpretation,
            risk_score=score,
            review_status="open",
            supporting_evidence_ids=ev_ids,
            supporting_record_references=refs,
            event_timestamp=event_ts,
            created_at=utc_now(),
        )
        db.add(row)
        created.append(row)

    # --- R001: Repeated Failed Login from same IP within window ---
    failed_by_ip: dict[str, list[tuple[Any, TimelineEvent]]] = defaultdict(list)
    for ev in events:
        if ev.event_type != "AUTH_FAILED" or ev.normalized_timestamp is None:
            continue
        ips = [
            e["normalized_value"]
            for e in (ev.associated_entities_summary or [])
            if e.get("entity_type") == "IP"
        ]
        for ip in ips:
            failed_by_ip[ip].append((ensure_utc(ev.normalized_timestamp), ev))

    for ip, items in failed_by_ip.items():
        items.sort(key=lambda pair: (pair[0], pair[1].source_sequence))
        cluster = _sliding_window_cluster(
            items,
            threshold=settings.RULE_R001_FAILED_LOGIN_THRESHOLD,
            window_seconds=settings.RULE_R001_WINDOW_SECONDS,
        )
        if cluster:
            span = int((cluster[-1][0] - cluster[0][0]).total_seconds())
            sev = "HIGH" if len(cluster) >= settings.RULE_R001_FAILED_LOGIN_THRESHOLD * 2 else "MEDIUM"
            refs = [
                _make_ref(
                    evidence_id=ev.evidence_id,
                    original_filename=ev.original_filename,
                    record_id=ev.record_id,
                    record_locator=ev.source_record_locator,
                    original_timestamp=ev.original_timestamp,
                    context=ev.description,
                )
                for _, ev in cluster
            ]
            add_finding(
                rule_id="R001",
                dedup_key=f"R001:{ip}",
                title=f"Repeated failed logins from {ip}",
                severity=sev,
                description="Multiple failed authentication events detected from the same IP within the configured window.",
                observation=(
                    f"IP {ip} generated {len(cluster)} failed login events within {span}s "
                    f"(threshold: {settings.RULE_R001_FAILED_LOGIN_THRESHOLD} in {settings.RULE_R001_WINDOW_SECONDS}s)."
                ),
                interpretation=(
                    "May indicate brute-force or credential-stuffing attempts from this IP; "
                    "review authentication logs and confirm whether the source is an authorized scanner or host."
                ),
                refs=refs,
                event_ts=cluster[0][0],
            )

    # --- R002: Multiple Account References from One IP ---
    accounts_by_ip: dict[str, set[str]] = defaultdict(set)
    events_by_ip: dict[str, list[TimelineEvent]] = defaultdict(list)
    for ev in events:
        ips = [
            e["normalized_value"]
            for e in (ev.associated_entities_summary or [])
            if e.get("entity_type") == "IP"
        ]
        if not ips:
            continue
        accs = _extract_accounts_for_event(ev, rec_fields_by_ev)
        if not accs:
            continue
        for ip in ips:
            accounts_by_ip[ip].update(accs)
            events_by_ip[ip].append(ev)

    for ip, accs in accounts_by_ip.items():
        if len(accs) >= settings.RULE_R002_ACCOUNT_THRESHOLD:
            ev_list = events_by_ip[ip]
            sorted_accs = sorted(accs)
            refs = [
                _make_ref(
                    evidence_id=ev.evidence_id,
                    original_filename=ev.original_filename,
                    record_id=ev.record_id,
                    record_locator=ev.source_record_locator,
                    original_timestamp=ev.original_timestamp,
                    context=ev.description,
                )
                for ev in ev_list
            ]
            first_ts = next((e.normalized_timestamp for e in ev_list if e.normalized_timestamp), None)
            add_finding(
                rule_id="R002",
                dedup_key=f"R002:{ip}",
                title=f"Multiple account references linked to IP {ip}",
                severity="MEDIUM",
                description="Single IP appears in records referencing multiple distinct account identifiers.",
                observation=(
                    f"IP {ip} co-occurred with {len(sorted_accs)} distinct account identifiers "
                    f"({', '.join(sorted_accs)})."
                ),
                interpretation=(
                    "Flagged for review only, not proof of an attack. Multiple accounts on one IP "
                    "can reflect shared corporate NAT/VPN gateways, administrative access, or credential reuse."
                ),
                refs=refs,
                event_ts=first_ts,
            )

    # --- R003: Unusual Transaction Frequency ---
    tx_by_actor: dict[str, list[tuple[Any, TimelineEvent]]] = defaultdict(list)
    for ev in events:
        if ev.event_type != "TRANSACTION" or ev.normalized_timestamp is None:
            continue
        accs = sorted(_extract_accounts_for_event(ev, rec_fields_by_ev))
        actor_key = accs[0] if accs else "case_transactions"
        tx_by_actor[actor_key].append((ensure_utc(ev.normalized_timestamp), ev))

    for actor_key, items in tx_by_actor.items():
        items.sort(key=lambda pair: (pair[0], pair[1].source_sequence))
        cluster = _sliding_window_cluster(
            items,
            threshold=settings.RULE_R003_TX_FREQUENCY_THRESHOLD,
            window_seconds=settings.RULE_R003_TX_WINDOW_SECONDS,
        )
        if cluster:
            span = int((cluster[-1][0] - cluster[0][0]).total_seconds())
            sev = "HIGH" if len(cluster) >= settings.RULE_R003_TX_FREQUENCY_THRESHOLD * 2 else "MEDIUM"
            refs = [
                _make_ref(
                    evidence_id=ev.evidence_id,
                    original_filename=ev.original_filename,
                    record_id=ev.record_id,
                    record_locator=ev.source_record_locator,
                    original_timestamp=ev.original_timestamp,
                    context=ev.description,
                )
                for _, ev in cluster
            ]
            label = actor_key if actor_key != "case_transactions" else "case transaction stream"
            add_finding(
                rule_id="R003",
                dedup_key=f"R003:{actor_key}",
                title=f"Unusual transaction frequency ({label})",
                severity=sev,
                description="Transaction burst exceeded the configured frequency threshold within the time window.",
                observation=(
                    f"{len(cluster)} transaction records observed for '{label}' within {span}s "
                    f"(threshold: {settings.RULE_R003_TX_FREQUENCY_THRESHOLD} in {settings.RULE_R003_TX_WINDOW_SECONDS}s)."
                ),
                interpretation=(
                    "Elevated transaction velocity requires review to distinguish automated batch "
                    "processing from unauthorized or scripted transfers."
                ),
                refs=refs,
                event_ts=cluster[0][0],
            )

    # --- R004: Unusual Transaction Amount vs explicit baseline ---
    tx_amounts: list[tuple[TimelineEvent, float]] = []
    for ev in events:
        amt = _extract_amount(ev, rec_fields_by_ev)
        if amt is not None:
            tx_amounts.append((ev, amt))

    if len(tx_amounts) >= settings.RULE_R004_MIN_BASELINE_COUNT:
        for idx, (ev, amt) in enumerate(tx_amounts):
            other_amounts = [a for j, (_, a) in enumerate(tx_amounts) if j != idx]
            baseline_med = median(other_amounts)
            if baseline_med <= 0:
                continue
            ratio = amt / baseline_med
            if ratio >= settings.RULE_R004_AMOUNT_MULTIPLIER:
                sev = "HIGH" if ratio >= settings.RULE_R004_AMOUNT_MULTIPLIER * 2 else "MEDIUM"
                refs = [
                    _make_ref(
                        evidence_id=ev.evidence_id,
                        original_filename=ev.original_filename,
                        record_id=ev.record_id,
                        record_locator=ev.source_record_locator,
                        original_timestamp=ev.original_timestamp,
                        context=ev.description,
                    )
                ]
                add_finding(
                    rule_id="R004",
                    dedup_key=f"R004:{ev.evidence_id}:{ev.source_record_locator}",
                    title=f"Unusual transaction amount ({amt:.2f})",
                    severity=sev,
                    description="Transaction amount substantially exceeds the case baseline median.",
                    observation=(
                        f"Transaction amount {amt:.2f} at {ev.original_filename} ({ev.source_record_locator}) "
                        f"is {ratio:.2f}x the case baseline median ({baseline_med:.2f} across {len(other_amounts)} other records)."
                    ),
                    interpretation=(
                        "Outlier monetary value relative to other case transactions; verify business "
                        "authorization and counterparty legitimacy."
                    ),
                    refs=refs,
                    event_ts=ev.normalized_timestamp,
                )

    # --- R005: Repeated Cross-Source Entity (LOW correlation finding) ---
    cross_rels = db.scalars(
        select(Relationship).where(
            Relationship.case_id == case_id_str,
            Relationship.analysis_run_id == run_id_str,
            Relationship.relationship_type == "CROSS_SOURCE_EXACT_MATCH",
            Relationship.source_file_count >= settings.RULE_R005_MIN_SOURCE_FILES,
        )
    ).all()

    for rel in cross_rels:
        refs = [
            _make_ref(
                evidence_id=r["evidence_id"],
                original_filename=r["original_filename"],
                record_id=r["record_id"],
                record_locator=r["record_locator"],
                original_timestamp=(
                    r["observed_timestamp"] if isinstance(r.get("observed_timestamp"), str) else None
                ),
                context=r["context"],
            )
            for r in (rel.source_record_references or [])
        ]
        add_finding(
            rule_id="R005",
            dedup_key=f"R005:{rel.source_entity_id}",
            title=f"Cross-source entity across {rel.source_file_count} files",
            severity="LOW",
            description="Entity appears across multiple distinct evidence files in the investigation.",
            observation=rel.explanation,
            interpretation=(
                "Classified as a correlation finding only, not automatically malicious activity. "
                "Shared identifiers connect artifacts for analyst review."
            ),
            refs=refs,
            event_ts=None,
        )

    db.commit()
    return created


def _ensure_case_exists(db: Session, case_id: UUID) -> Case:
    case = db.get(Case, str(case_id))
    if case is None:
        raise NotFoundError(f"Case '{case_id}' was not found.")
    return case


def _resolve_target_run_id(
    db: Session,
    *,
    case_id: str,
    requested_run_id: Optional[UUID],
) -> Optional[str]:
    if requested_run_id is not None:
        run = db.get(AnalysisRun, str(requested_run_id))
        if run is None or run.case_id != case_id:
            raise NotFoundError(
                f"Analysis run '{requested_run_id}' was not found for case '{case_id}'."
            )
        return run.id

    latest_run = db.scalar(
        select(AnalysisRun)
        .where(AnalysisRun.case_id == case_id)
        .order_by(AnalysisRun.started_at.desc())
        .limit(1)
    )
    return latest_run.id if latest_run else None


def _serialize_finding(
    row: Finding,
    rules_map: dict[str, DetectionRule],
    filename_map: dict[str, str],
) -> FindingResponse:
    refs = [FindingRecordReference(**r) for r in (row.supporting_record_references or [])]
    filenames = sorted(
        {filename_map.get(ev_id, "unknown") for ev_id in (row.supporting_evidence_ids or [])}
    )
    rule = rules_map.get(row.rule_id)
    return FindingResponse(
        finding_id=UUID(row.id),
        case_id=UUID(row.case_id),
        analysis_run_id=UUID(row.analysis_run_id),
        rule_id=row.rule_id,
        rule_name=rule.rule_name if rule else row.rule_id,
        title=row.title,
        severity=row.severity,
        description=row.description,
        observation=row.observation,
        interpretation=row.interpretation,
        risk_score=row.risk_score,
        review_status=row.review_status,
        supporting_evidence_ids=[UUID(x) for x in (row.supporting_evidence_ids or [])],
        supporting_filenames=filenames,
        supporting_record_references=refs,
        timestamp=row.event_timestamp,
        created_at=row.created_at,
    )


def _compute_risk_summary(
    findings: list[Finding],
    rules_map: dict[str, DetectionRule],
) -> CaseRiskScoreSummary:
    """Compute deduplicated 0-100 prioritization score across distinct triggered rules."""
    max_per_rule: dict[str, tuple[int, str, int]] = {}
    for f in findings:
        prev = max_per_rule.get(f.rule_id)
        if prev is None:
            max_per_rule[f.rule_id] = (f.risk_score, f.severity, 1)
        else:
            best_score = max(prev[0], f.risk_score)
            best_sev = prev[1]
            if f.risk_score > prev[0]:
                best_sev = f.severity
            max_per_rule[f.rule_id] = (best_score, best_sev, prev[2] + 1)

    contributions: list[RuleRiskContribution] = []
    raw_total = 0
    for rule_id in sorted(max_per_rule.keys()):
        pts, sev, cnt = max_per_rule[rule_id]
        raw_total += pts
        rule = rules_map.get(rule_id)
        contributions.append(
            RuleRiskContribution(
                rule_id=rule_id,
                rule_name=rule.rule_name if rule else rule_id,
                severity=sev,
                points=pts,
                finding_count=cnt,
            )
        )

    return CaseRiskScoreSummary(
        total_score=min(100, raw_total),
        max_possible_score=100,
        scoring_methodology=SCORING_METHODOLOGY,
        contributions=contributions,
    )


def list_case_findings(
    db: Session,
    *,
    case_id: UUID,
    severity: Optional[str] = None,
    rule_id: Optional[str] = None,
    review_status: Optional[str] = None,
    search: Optional[str] = None,
    analysis_run_id: Optional[UUID] = None,
    limit: int = 50,
    offset: int = 0,
) -> FindingListResponse:
    """List findings for a case with filtering, pagination, and risk score breakdown."""
    _ensure_case_exists(db, case_id)
    case_id_str = str(case_id)
    target_run_id = _resolve_target_run_id(
        db,
        case_id=case_id_str,
        requested_run_id=analysis_run_id,
    )

    rules_rows = db.scalars(select(DetectionRule)).all()
    rules_map = {r.id: r for r in rules_rows}
    rules_catalog = [
        DetectionRuleSchema(
            rule_id=r.id,
            rule_name=r.rule_name,
            description=r.description,
            configurable_parameters=r.configurable_parameters or {},
            implementation_logic=r.implementation_logic,
            severity=r.severity,
            explanation_template=r.explanation_template,
            required_evidence_fields=r.required_evidence_fields or [],
        )
        for r in sorted(rules_rows, key=lambda x: x.id)
    ]

    if target_run_id is None:
        return FindingListResponse(
            case_id=case_id,
            analysis_run_id=None,
            items=[],
            total=0,
            limit=limit,
            offset=offset,
            severity_counts={"HIGH": 0, "MEDIUM": 0, "LOW": 0},
            risk_score_summary=CaseRiskScoreSummary(
                total_score=0,
                scoring_methodology=SCORING_METHODOLOGY,
                contributions=[],
            ),
            rules_catalog=rules_catalog,
        )

    all_run_findings = db.scalars(
        select(Finding).where(
            Finding.case_id == case_id_str,
            Finding.analysis_run_id == target_run_id,
        )
    ).all()

    evidence_rows = db.scalars(
        select(EvidenceItem).where(EvidenceItem.case_id == case_id_str)
    ).all()
    filename_map = {ev.id: ev.original_filename for ev in evidence_rows}

    severity_rank = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
    sev_filter = severity.strip().upper() if severity and severity.strip() else None
    rule_filter = rule_id.strip().upper() if rule_id and rule_id.strip() else None
    status_filter = review_status.strip().lower() if review_status and review_status.strip() else None
    term = search.strip().lower() if search and search.strip() else None

    filtered = []
    for row in all_run_findings:
        if sev_filter and row.severity != sev_filter:
            continue
        if rule_filter and row.rule_id != rule_filter:
            continue
        if status_filter and row.review_status != status_filter:
            continue
        if term:
            matches = (
                term in row.title.lower()
                or term in row.observation.lower()
                or term in row.interpretation.lower()
                or term in row.rule_id.lower()
            )
            if not matches:
                continue
        filtered.append(row)

    filtered.sort(key=lambda r: (severity_rank.get(r.severity, 9), -r.risk_score, r.rule_id, r.title))

    sev_counts = {"HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for r in all_run_findings:
        if r.severity in sev_counts:
            sev_counts[r.severity] += 1

    paged = filtered[offset : offset + limit]
    return FindingListResponse(
        case_id=case_id,
        analysis_run_id=UUID(target_run_id),
        items=[_serialize_finding(r, rules_map, filename_map) for r in paged],
        total=len(filtered),
        limit=limit,
        offset=offset,
        severity_counts=sev_counts,
        risk_score_summary=_compute_risk_summary(list(all_run_findings), rules_map),
        rules_catalog=rules_catalog,
    )


def get_case_finding(
    db: Session,
    *,
    case_id: UUID,
    finding_id: UUID,
) -> FindingDetailResponse:
    """Retrieve a single finding with full rule metadata and supporting record references."""
    _ensure_case_exists(db, case_id)
    row = db.get(Finding, str(finding_id))
    if row is None or row.case_id != str(case_id):
        raise NotFoundError(f"Finding '{finding_id}' was not found for case '{case_id}'.")

    rules_rows = db.scalars(select(DetectionRule)).all()
    rules_map = {r.id: r for r in rules_rows}
    evidence_rows = db.scalars(
        select(EvidenceItem).where(EvidenceItem.case_id == str(case_id))
    ).all()
    filename_map = {ev.id: ev.original_filename for ev in evidence_rows}

    base = _serialize_finding(row, rules_map, filename_map)
    rule_row = rules_map.get(row.rule_id)
    rule_schema = (
        DetectionRuleSchema(
            rule_id=rule_row.id,
            rule_name=rule_row.rule_name,
            description=rule_row.description,
            configurable_parameters=rule_row.configurable_parameters or {},
            implementation_logic=rule_row.implementation_logic,
            severity=rule_row.severity,
            explanation_template=rule_row.explanation_template,
            required_evidence_fields=rule_row.required_evidence_fields or [],
        )
        if rule_row
        else None
    )
    return FindingDetailResponse(**base.model_dump(), rule=rule_schema)
