from io import BytesIO
from pathlib import Path
from typing import Any, Optional
from uuid import UUID
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import NotFoundError
from app.models.report import ReportRecord
from app.schemas.graph_report import (
    ReportGraphSummary,
    ReportOverviewResponse,
    ReportPreviewResponse,
    ReportRecordResponse,
)
from app.services import (
    analysis_service,
    case_service,
    correlation_service,
    detection_service,
    evidence_service,
    graph_service,
    timeline_service,
)
from app.services.evidence_storage_service import get_storage_root
from app.services.hashing_service import calculate_sha256_bytes
from app.utils.datetime_utils import generate_uuid, utc_now

REPORT_TITLE = "CyberTrace AI - Digital Forensics Investigation Report"
REPORT_VERSION = "1.0"


def _fmt_dt(dt) -> str:
    if dt is None:
        return "Not Available"
    return dt.strftime("%Y-%m-%d %H:%M:%S UTC")


def _safe_text(val: Optional[str]) -> str:
    if val is None or not str(val).strip():
        return "Not Available"
    return str(val).strip()


def _cell_p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(str(text)).replace("\n", "<br/>"), style)


def _format_bounded_locators(refs: list[Any], max_items: int = 10) -> str:
    """Keep table cells within single-page height on large evidence batches."""
    if not refs:
        return "Not Available"
    shown = [f"{r.original_filename} [{r.record_locator}]" for r in refs[:max_items]]
    text = "; ".join(shown)
    if len(refs) > max_items:
        text += f" ... (+{len(refs) - max_items} more record(s))"
    return text


def build_report_preview(
    db: Session,
    *,
    case_id: UUID,
    analyst_notes: Optional[str] = None,
    analysis_run_id: Optional[UUID] = None,
) -> ReportPreviewResponse:
    """Assemble the complete, strictly factual investigation report preview."""
    case_data = case_service.get_case_by_id(db, case_id)
    evidence_list = evidence_service.list_case_evidence(db, case_id=case_id)
    runs_list = analysis_service.list_case_analysis_runs(db, case_id=case_id)

    selected_run = None
    if analysis_run_id is not None:
        selected_run = analysis_service.get_analysis_run(db, analysis_run_id=analysis_run_id)
        if selected_run.case_id != case_id:
            raise NotFoundError(
                f"Analysis run '{analysis_run_id}' does not belong to case '{case_id}'."
            )
    elif runs_list.items:
        selected_run = runs_list.items[0]

    target_run_id = selected_run.id if selected_run else None

    entities_resp = analysis_service.list_case_entities(
        db,
        case_id=case_id,
        analysis_run_id=target_run_id,
    )
    correlations_resp = correlation_service.list_case_correlations(
        db,
        case_id=case_id,
        analysis_run_id=target_run_id,
    )
    timeline_resp = timeline_service.get_case_timeline(
        db,
        case_id=case_id,
        analysis_run_id=target_run_id,
        include_uncomparable=True,
        limit=250,
    )
    findings_resp = detection_service.list_case_findings(
        db,
        case_id=case_id,
        analysis_run_id=target_run_id,
        limit=250,
    )
    graph_resp = graph_service.build_case_graph(
        db,
        case_id=case_id,
        analysis_run_id=target_run_id,
    )

    top_nodes = sorted(
        graph_resp.nodes,
        key=lambda n: (-n.degree, n.node_type, n.display_label),
    )[:10]

    graph_summary = ReportGraphSummary(
        node_count=len(graph_resp.nodes),
        edge_count=len(graph_resp.edges),
        node_type_counts=graph_resp.node_type_counts,
        edge_type_counts=graph_resp.edge_type_counts,
        top_connected_nodes=[
            {
                "node_type": n.node_type,
                "label": n.display_label,
                "degree": n.degree,
            }
            for n in top_nodes
        ],
    )

    # Use provided notes, else fall back to most recently persisted report notes if any.
    effective_notes = _safe_text(analyst_notes)
    if effective_notes == "Not Available":
        latest_saved = db.scalar(
            select(ReportRecord)
            .where(ReportRecord.case_id == str(case_id))
            .order_by(ReportRecord.generated_at.desc())
            .limit(1)
        )
        if latest_saved and latest_saved.analyst_notes and latest_saved.analyst_notes.strip():
            effective_notes = latest_saved.analyst_notes.strip()

    methodology_notes = [
        "Evidence Integrity: Uploaded files are preserved unmodified outside public web roots and hashed with SHA-256.",
        "Unified Parsing: Files are dispatched by extension (TXT, LOG, CSV, JSON) to emit Unified Evidence Records with exact source locators.",
        "Entity Extraction & Normalization: Regex candidate detection paired with ipaddress (IPv4/IPv6), urllib.parse (URL), case-insensitive EMAIL normalization, conservative PHONE matching, and configurable TRANSACTION_ID patterns.",
        "Cross-Source Correlation: Exact normalized matches of the same entity type appearing across >=2 distinct evidence files within the same case.",
        "Timeline Reconstruction: Explicit timezone offsets are normalized to UTC; naive or ambiguous timestamps are flagged and excluded from chronological sorting.",
        f"Risk Prioritization: {findings_resp.risk_score_summary.scoring_methodology}",
    ]

    limitations_and_uncertainty = [
        "Correlations establish shared identifier presence across files; they do not prove common human identity, intent, or causal guilt.",
        "Records lacking explicit timezone offsets (AMBIGUOUS_NO_TIMEZONE) or valid date syntax (INVALID/MISSING) cannot be safely ordered on the UTC timeline.",
        "Detection rules R001-R005 are deterministic heuristics tuned to configured thresholds; benign operational bursts may require analyst validation.",
        "Unsupported file formats are skipped during parsing and recorded in the Analysis Run status.",
    ]

    return ReportPreviewResponse(
        report_title=REPORT_TITLE,
        report_version=REPORT_VERSION,
        generated_at=utc_now(),
        case=case_data,
        investigator_display=_safe_text(case_data.lead_investigator),
        analysis_run_id=target_run_id,
        analysis_run=selected_run,
        evidence_inventory=evidence_list.items,
        extracted_entities=entities_resp.items,
        correlations=correlations_resp.items,
        timeline_events=timeline_resp.items,
        timeline_quality_counts={
            "comparable": timeline_resp.comparable_count,
            "ambiguous": timeline_resp.ambiguous_count,
            "missing": timeline_resp.missing_count,
            "invalid": timeline_resp.invalid_count,
        },
        findings=findings_resp.items,
        risk_score_summary=findings_resp.risk_score_summary,
        rules_catalog=findings_resp.rules_catalog,
        graph_summary=graph_summary,
        methodology_notes=methodology_notes,
        limitations_and_uncertainty=limitations_and_uncertainty,
        analyst_notes=effective_notes,
        ai_commentary="Not Available (AI commentary not enabled in deterministic forensic mode)",
    )


def _styled_table(data: list[list[Any]], col_widths: list[float]) -> Table:
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.whitesmoke),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    return table


def render_report_pdf(preview: ReportPreviewResponse) -> bytes:
    """Render a traceable, paginated forensic PDF report using ReportLab."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.75 * inch,
        bottomMargin=0.7 * inch,
        title=f"{preview.report_title} - {preview.case.case_number}",
        author="CyberTrace AI",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "CTTitle",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "CTH2",
        parent=styles["Heading2"],
        fontSize=11.5,
        textColor=colors.HexColor("#0F766E"),
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "CTBody",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=12,
        textColor=colors.HexColor("#1E293B"),
    )
    cell_style = ParagraphStyle(
        "CTCell",
        parent=styles["Normal"],
        fontSize=7.5,
        leading=10,
        textColor=colors.HexColor("#0F172A"),
    )
    mono_cell_style = ParagraphStyle(
        "CTMonoCell",
        parent=cell_style,
        fontName="Courier",
        fontSize=7.0,
    )

    story: list[Any] = []

    # 1-4: Title, Version, Case Details, Investigator, Generation Timestamp, Run ID
    story.append(Paragraph(escape(preview.report_title), title_style))
    story.append(
        Paragraph(
            f"Report Version: {escape(preview.report_version)} | Generated: {escape(_fmt_dt(preview.generated_at))}",
            body_style,
        )
    )
    story.append(Spacer(1, 8))

    case_rows = [
        [_cell_p("Field", cell_style), _cell_p("Value", cell_style)],
        [_cell_p("Case Number / ID", cell_style), _cell_p(f"{preview.case.case_number} ({preview.case.id})", mono_cell_style)],
        [_cell_p("Case Title", cell_style), _cell_p(preview.case.title, cell_style)],
        [_cell_p("Status / Priority", cell_style), _cell_p(f"{preview.case.status.upper()} / {preview.case.priority.upper()}", cell_style)],
        [_cell_p("Lead Investigator", cell_style), _cell_p(preview.investigator_display, cell_style)],
        [_cell_p("Case Description", cell_style), _cell_p(_safe_text(preview.case.description), cell_style)],
        [_cell_p("Analysis Run ID", cell_style), _cell_p(str(preview.analysis_run_id) if preview.analysis_run_id else "Not Available", mono_cell_style)],
    ]
    story.append(_styled_table(case_rows, [1.8 * inch, 5.5 * inch]))

    # 5-6: Evidence Inventory & SHA-256
    story.append(Paragraph("1. Evidence Inventory (Direct Evidence Observations)", h2_style))
    if preview.evidence_inventory:
        ev_rows = [[
            _cell_p("Filename", cell_style),
            _cell_p("Type / Size", cell_style),
            _cell_p("SHA-256 Digest", cell_style),
            _cell_p("Uploaded (UTC)", cell_style),
        ]]
        for ev in preview.evidence_inventory:
            ev_rows.append([
                _cell_p(ev.original_filename, cell_style),
                _cell_p(f"{ev.file_type.upper()} / {ev.file_size} B", cell_style),
                _cell_p(ev.sha256_hash, mono_cell_style),
                _cell_p(_fmt_dt(ev.uploaded_at), mono_cell_style),
            ])
        story.append(_styled_table(ev_rows, [1.6 * inch, 1.0 * inch, 3.3 * inch, 1.4 * inch]))
    else:
        story.append(Paragraph("Not Available - No evidence files uploaded for this case.", body_style))

    # 8: Extracted Entities
    story.append(Paragraph("2. Extracted Entities (Direct Evidence Observations)", h2_style))
    if preview.extracted_entities:
        ent_rows = [[
            _cell_p("Type", cell_style),
            _cell_p("Normalized Value", cell_style),
            _cell_p("Observed Original", cell_style),
            _cell_p("Occurrences", cell_style),
            _cell_p("Source Files", cell_style),
        ]]
        for ent in preview.extracted_entities[:100]:
            ent_rows.append([
                _cell_p(ent.entity_type, cell_style),
                _cell_p(ent.normalized_value, mono_cell_style),
                _cell_p(ent.original_value, mono_cell_style),
                _cell_p(str(ent.occurrence_count), cell_style),
                _cell_p(", ".join(ent.source_filenames) or "Not Available", cell_style),
            ])
        story.append(_styled_table(ent_rows, [1.15 * inch, 1.95 * inch, 1.65 * inch, 0.75 * inch, 1.8 * inch]))
    else:
        story.append(Paragraph("Not Available - No entities extracted.", body_style))

    # 9: Cross-Source Correlations
    story.append(Paragraph("3. Cross-Source Correlations (Computed Correlations)", h2_style))
    if preview.correlations:
        corr_rows = [[
            _cell_p("Entity", cell_style),
            _cell_p("Files", cell_style),
            _cell_p("Explanation", cell_style),
            _cell_p("Source Locators", cell_style),
        ]]
        for c in preview.correlations:
            loc_str = _format_bounded_locators(c.source_record_references)
            corr_rows.append([
                _cell_p(f"{c.entity_type}: {c.normalized_value}", mono_cell_style),
                _cell_p(str(c.source_file_count), cell_style),
                _cell_p(c.explanation[:500], cell_style),
                _cell_p(loc_str, mono_cell_style),
            ])
        story.append(_styled_table(corr_rows, [1.7 * inch, 0.5 * inch, 2.5 * inch, 2.3 * inch]))
    else:
        story.append(Paragraph("Not Available - No cross-source entity correlations detected.", body_style))

    # 10: Event Timeline
    story.append(Paragraph("4. Reconstructed Event Timeline (Direct Evidence Observations)", h2_style))
    q_counts = preview.timeline_quality_counts
    story.append(
        Paragraph(
            f"Comparable UTC Events: {q_counts.get('comparable', 0)} | "
            f"Ambiguous: {q_counts.get('ambiguous', 0)} | "
            f"Missing: {q_counts.get('missing', 0)} | "
            f"Invalid: {q_counts.get('invalid', 0)}",
            body_style,
        )
    )
    story.append(Spacer(1, 4))
    if preview.timeline_events:
        tl_rows = [[
            _cell_p("Timestamp (UTC)", cell_style),
            _cell_p("Event Type", cell_style),
            _cell_p("Source & Locator", cell_style),
            _cell_p("Description", cell_style),
        ]]
        for ev in preview.timeline_events[:100]:
            tl_rows.append([
                _cell_p(_fmt_dt(ev.normalized_timestamp), mono_cell_style),
                _cell_p(ev.event_type, cell_style),
                _cell_p(f"{ev.original_filename} ({ev.source_record_locator})", mono_cell_style),
                _cell_p(ev.description[:240], cell_style),
            ])
        story.append(_styled_table(tl_rows, [1.4 * inch, 1.1 * inch, 1.8 * inch, 3.0 * inch]))
    else:
        story.append(Paragraph("Not Available - No comparable UTC timeline events available.", body_style))

    # 11-12: Suspicious Findings & Supporting Source References
    story.append(Paragraph("5. Suspicious Findings & Supporting Source References (Rule-Based Findings)", h2_style))
    story.append(
        Paragraph(
            f"Case Triage Prioritization Score: {preview.risk_score_summary.total_score} / 100 "
            "(Non-probabilistic rule triage score).",
            body_style,
        )
    )
    story.append(Spacer(1, 4))
    if preview.findings:
        f_rows = [[
            _cell_p("Rule / Sev", cell_style),
            _cell_p("Title & Observation", cell_style),
            _cell_p("Analyst Interpretation", cell_style),
            _cell_p("Supporting Source References", cell_style),
        ]]
        for f in preview.findings:
            refs_text = _format_bounded_locators(f.supporting_record_references)
            f_rows.append([
                _cell_p(f"{f.rule_id}\n{f.severity} (+{f.risk_score})", cell_style),
                _cell_p(f"{f.title}\nObservation: {f.observation[:400]}", cell_style),
                _cell_p(f.interpretation[:400], cell_style),
                _cell_p(refs_text, mono_cell_style),
            ])
        story.append(_styled_table(f_rows, [0.9 * inch, 2.2 * inch, 1.9 * inch, 2.0 * inch]))
    else:
        story.append(Paragraph("No suspicious-pattern rules triggered for this case.", body_style))

    # Graph Summary
    story.append(Paragraph("6. Relationship Graph Summary", h2_style))
    gs = preview.graph_summary
    story.append(
        Paragraph(
            f"Nodes: {gs.node_count} ({gs.node_type_counts}) | Edges: {gs.edge_count} ({gs.edge_type_counts})",
            body_style,
        )
    )
    if gs.top_connected_nodes:
        g_rows = [[
            _cell_p("Node Type", cell_style),
            _cell_p("Label", cell_style),
            _cell_p("Connected Edges (Degree)", cell_style),
        ]]
        for item in gs.top_connected_nodes:
            g_rows.append([
                _cell_p(item["node_type"], cell_style),
                _cell_p(item["label"], mono_cell_style),
                _cell_p(str(item["degree"]), cell_style),
            ])
        story.append(Spacer(1, 4))
        story.append(_styled_table(g_rows, [1.5 * inch, 4.3 * inch, 1.5 * inch]))

    # 13: Methodology & Rules
    story.append(Paragraph("7. Methodology & Detection Rules", h2_style))
    for note in preview.methodology_notes:
        story.append(Paragraph(f"- {escape(note)}", body_style))
    if preview.rules_catalog:
        story.append(Spacer(1, 4))
        r_rows = [[
            _cell_p("Rule ID", cell_style),
            _cell_p("Name & Severity", cell_style),
            _cell_p("Logic & Parameters", cell_style),
        ]]
        for r in preview.rules_catalog:
            r_rows.append([
                _cell_p(r.rule_id, mono_cell_style),
                _cell_p(f"{r.rule_name} ({r.severity})", cell_style),
                _cell_p(f"{r.implementation_logic} Params: {r.configurable_parameters}", cell_style),
            ])
        story.append(_styled_table(r_rows, [0.7 * inch, 1.8 * inch, 4.8 * inch]))

    # 14: Limitations & Uncertainty
    story.append(Paragraph("8. Limitations & Analytical Uncertainty", h2_style))
    for lim in preview.limitations_and_uncertainty:
        story.append(Paragraph(f"- {escape(lim)}", body_style))

    # 15: Analyst Review Notes & Optional AI Commentary
    story.append(Paragraph("9. Analyst Review Notes & Commentary", h2_style))
    story.append(Paragraph(f"<b>Analyst Interpretations / Notes:</b> {escape(preview.analyst_notes)}", body_style))
    story.append(Spacer(1, 3))
    story.append(Paragraph(f"<b>Optional AI-Generated Commentary:</b> {escape(preview.ai_commentary)}", body_style))

    def _draw_page_footer(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(
            0.6 * inch,
            0.4 * inch,
            f"CyberTrace AI v{preview.report_version} | Case {preview.case.case_number}",
        )
        canvas.drawRightString(
            LETTER[0] - 0.6 * inch,
            0.4 * inch,
            f"Page {doc_obj.page}",
        )
        canvas.restoreState()

    doc.build(story, onFirstPage=_draw_page_footer, onLaterPages=_draw_page_footer)
    return buffer.getvalue()


def generate_and_store_report(
    db: Session,
    *,
    case_id: UUID,
    settings: Settings,
    analyst_notes: Optional[str] = None,
    analysis_run_id: Optional[UUID] = None,
) -> tuple[ReportRecordResponse, bytes]:
    """Generate a ReportLab PDF, persist it safely in storage/reports, and record metadata."""
    preview = build_report_preview(
        db,
        case_id=case_id,
        analyst_notes=analyst_notes,
        analysis_run_id=analysis_run_id,
    )
    pdf_bytes = render_report_pdf(preview)
    pdf_sha256 = calculate_sha256_bytes(pdf_bytes)

    report_id = generate_uuid()
    safe_case_num = "".join(
        ch if ch.isalnum() or ch in "-_" else "_" for ch in preview.case.case_number
    )
    download_filename = f"CyberTrace_Report_{safe_case_num}.pdf"

    storage_root = get_storage_root(settings)
    report_dir = (storage_root / "reports" / str(case_id)).resolve()
    if not report_dir.is_relative_to(storage_root):
        raise ValueError("Resolved report directory escapes controlled storage root.")
    report_dir.mkdir(parents=True, exist_ok=True)

    stored_file = (report_dir / f"{report_id}.pdf").resolve()
    if not stored_file.is_relative_to(report_dir):
        raise ValueError("Resolved report path escapes report directory.")
    stored_file.write_bytes(pdf_bytes)

    relative_path = stored_file.relative_to(storage_root).as_posix()
    cleaned_notes = analyst_notes.strip() if analyst_notes and analyst_notes.strip() else None

    row = ReportRecord(
        id=report_id,
        case_id=str(case_id),
        analysis_run_id=str(preview.analysis_run_id) if preview.analysis_run_id else None,
        title=preview.report_title,
        report_version=preview.report_version,
        filename=download_filename,
        storage_path=relative_path,
        file_size=len(pdf_bytes),
        sha256_hash=pdf_sha256,
        analyst_notes=cleaned_notes,
        generated_at=preview.generated_at,
    )
    db.add(row)
    db.commit()
    db.refresh(row)

    return _serialize_report_record(row), pdf_bytes


def _serialize_report_record(row: ReportRecord) -> ReportRecordResponse:
    return ReportRecordResponse(
        report_id=UUID(row.id),
        case_id=UUID(row.case_id),
        analysis_run_id=UUID(row.analysis_run_id) if row.analysis_run_id else None,
        title=row.title,
        report_version=row.report_version,
        filename=row.filename,
        file_size=row.file_size,
        sha256_hash=row.sha256_hash,
        analyst_notes=row.analyst_notes,
        generated_at=row.generated_at,
    )


def get_case_report_overview(db: Session, *, case_id: UUID) -> ReportOverviewResponse:
    """List generated PDF reports and latest report status for a case."""
    case_service.get_case_by_id(db, case_id)
    rows = db.scalars(
        select(ReportRecord)
        .where(ReportRecord.case_id == str(case_id))
        .order_by(ReportRecord.generated_at.desc())
    ).all()
    items = [_serialize_report_record(r) for r in rows]
    return ReportOverviewResponse(
        case_id=case_id,
        has_generated_report=len(items) > 0,
        latest_report=items[0] if items else None,
        reports=items,
    )


def get_latest_report_pdf(
    db: Session,
    *,
    case_id: UUID,
    settings: Settings,
) -> tuple[ReportRecordResponse, bytes]:
    """Read the latest persisted PDF report bytes from controlled storage."""
    case_service.get_case_by_id(db, case_id)
    row = db.scalar(
        select(ReportRecord)
        .where(ReportRecord.case_id == str(case_id))
        .order_by(ReportRecord.generated_at.desc())
        .limit(1)
    )
    if row is None:
        raise NotFoundError(f"No generated report found for case '{case_id}'.")

    storage_root = get_storage_root(settings)
    pdf_path = (storage_root / row.storage_path).resolve()
    if not pdf_path.is_relative_to(storage_root) or not pdf_path.exists():
        raise NotFoundError("Stored PDF report file is missing from controlled storage.")

    return _serialize_report_record(row), pdf_path.read_bytes()
