from dataclasses import dataclass
import importlib.util
import json
import math
import time
from typing import Any, Callable, Optional

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError, NotFoundError
from app.models.research import NlpBenchmarkRun
from app.schemas.research import (
    EntityMetricBreakdown,
    EvaluateNlpResponse,
    NlpBenchmarkListResponse,
    NlpBenchmarkResultResponse,
    NlpModelInfo,
    NlpModelRegistryResponse,
    OverallEntityMetrics,
)
from app.services.dataset_service import resolve_datasets_root
from app.services.entity_extraction_service import extract_entities_from_text

ALL_EVALUATION_TYPES = (
    "PERSON",
    "ORGANIZATION",
    "LOCATION",
    "EMAIL",
    "IP",
    "URL",
    "PHONE",
    "TRANSACTION_ID",
)

DETERMINISTIC_TYPES = ["EMAIL", "IP", "URL", "PHONE", "TRANSACTION_ID"]
NLP_SEMANTIC_TYPES = ["PERSON", "ORGANIZATION", "LOCATION"]

CONFIDENCE_CALIBRATION_NOTE = (
    "Confidence scores from probabilistic NLP models (e.g. Hugging Face logits/softmax "
    "or spaCy scores) and deterministic rule outputs are NOT directly comparable on the "
    "same scale."
)


@dataclass(frozen=True)
class ModelSpec:
    model_id: str
    model_name: str
    backend: str
    package_name: Optional[str]
    model_identifier: str
    supported_entity_types: list[str]
    is_deterministic: bool
    is_experimental_ai: bool


MODEL_CATALOG: dict[str, ModelSpec] = {
    "spacy_en_core_web_sm": ModelSpec(
        model_id="spacy_en_core_web_sm",
        model_name="spaCy en_core_web_sm",
        backend="spacy",
        package_name="spacy",
        model_identifier="en_core_web_sm",
        supported_entity_types=NLP_SEMANTIC_TYPES,
        is_deterministic=False,
        is_experimental_ai=True,
    ),
    "spacy_en_core_web_trf": ModelSpec(
        model_id="spacy_en_core_web_trf",
        model_name="spaCy en_core_web_trf",
        backend="spacy",
        package_name="spacy",
        model_identifier="en_core_web_trf",
        supported_entity_types=NLP_SEMANTIC_TYPES,
        is_deterministic=False,
        is_experimental_ai=True,
    ),
    "hf_dslim_bert_base_ner": ModelSpec(
        model_id="hf_dslim_bert_base_ner",
        model_name="Hugging Face dslim/bert-base-NER",
        backend="transformers",
        package_name="transformers",
        model_identifier="dslim/bert-base-NER",
        supported_entity_types=NLP_SEMANTIC_TYPES,
        is_deterministic=False,
        is_experimental_ai=True,
    ),
    "deterministic_baseline": ModelSpec(
        model_id="deterministic_baseline",
        model_name="CyberTrace Deterministic Forensic Extractor",
        backend="deterministic",
        package_name=None,
        model_identifier="cybertrace-deterministic-v1",
        supported_entity_types=DETERMINISTIC_TYPES,
        is_deterministic=True,
        is_experimental_ai=False,
    ),
}

SPACY_LABEL_MAP = {
    "PERSON": "PERSON",
    "ORG": "ORGANIZATION",
    "GPE": "LOCATION",
    "LOC": "LOCATION",
}

HF_LABEL_MAP = {
    "PER": "PERSON",
    "PERSON": "PERSON",
    "ORG": "ORGANIZATION",
    "ORGANIZATION": "ORGANIZATION",
    "LOC": "LOCATION",
    "LOCATION": "LOCATION",
}


def _check_model_availability(
    spec: ModelSpec,
) -> tuple[str, Optional[str], Optional[str]]:
    """Inspect environment without auto-downloading weights or faking availability."""
    if spec.backend == "deterministic":
        return "available", "1.0.0", None

    assert spec.package_name is not None
    pkg_spec = importlib.util.find_spec(spec.package_name)
    if pkg_spec is None:
        return (
            "unavailable",
            None,
            f"Python package '{spec.package_name}' is not installed in the active environment.",
        )

    if spec.backend == "spacy":
        import spacy  # type: ignore

        version = getattr(spacy, "__version__", "unknown")
        if not spacy.util.is_package(spec.model_identifier):
            return (
                "unavailable",
                version,
                f"spaCy is installed ({version}), but language model '{spec.model_identifier}' is not downloaded locally.",
            )
        return "available", version, None

    if spec.backend == "transformers":
        import transformers  # type: ignore

        version = getattr(transformers, "__version__", "unknown")
        torch_available = importlib.util.find_spec("torch") is not None
        if not torch_available:
            return (
                "unavailable",
                version,
                "PyTorch ('torch') runtime required by Hugging Face NER pipeline is not installed.",
            )
        return "available", version, None

    return "unavailable", None, "Unsupported backend."


def list_nlp_models(settings: Settings) -> NlpModelRegistryResponse:
    """Return all configured NLP & deterministic models with honest runtime availability."""
    items: list[NlpModelInfo] = []
    enabled_set = set(settings.NLP_ENABLED_MODELS) | {"deterministic_baseline"}

    for model_id, spec in MODEL_CATALOG.items():
        status, version, reason = _check_model_availability(spec)
        items.append(
            NlpModelInfo(
                model_id=spec.model_id,
                model_name=spec.model_name,
                backend=spec.backend,
                is_default=(model_id == settings.NLP_DEFAULT_MODEL),
                is_enabled=(model_id in enabled_set),
                availability_status=status,
                model_version=version,
                model_configuration={
                    "model_identifier": spec.model_identifier,
                    "backend": spec.backend,
                    "configured_default": model_id == settings.NLP_DEFAULT_MODEL,
                },
                supported_entity_types=list(spec.supported_entity_types),
                confidence_notes=CONFIDENCE_CALIBRATION_NOTE,
                is_deterministic=spec.is_deterministic,
                is_experimental_ai=spec.is_experimental_ai,
                unavailable_reason=reason,
            )
        )

    return NlpModelRegistryResponse(
        default_model_id=settings.NLP_DEFAULT_MODEL,
        models=items,
    )


def _normalize_predicted_value(entity_type: str, text: str) -> str:
    cleaned = " ".join(text.strip().split())
    if entity_type in {"PERSON", "ORGANIZATION", "LOCATION", "EMAIL"}:
        return cleaned.lower()
    if entity_type == "PHONE":
        digits = "".join(ch for ch in cleaned if ch.isdigit())
        return f"+{digits}" if cleaned.startswith("+") else digits
    return cleaned


def _validate_external_predictions(
    raw_output: Any,
) -> tuple[list[tuple[str, str]], int]:
    """Validate untrusted model outputs and reject malformed items cleanly."""
    if not isinstance(raw_output, list):
        return [], 1

    valid: list[tuple[str, str]] = []
    rejected = 0
    allowed = set(ALL_EVALUATION_TYPES)

    for item in raw_output:
        if not isinstance(item, dict):
            rejected += 1
            continue
        entity_type = item.get("entity_type")
        text = item.get("text")
        if (
            not isinstance(entity_type, str)
            or not isinstance(text, str)
            or not text.strip()
        ):
            rejected += 1
            continue
        normalized_type = entity_type.strip().upper()
        if normalized_type not in allowed:
            rejected += 1
            continue

        confidence = item.get("confidence")
        if confidence is not None:
            if (
                isinstance(confidence, bool)
                or not isinstance(confidence, (int, float))
                or math.isnan(float(confidence))
                or float(confidence) < 0.0
                or float(confidence) > 1.0
            ):
                rejected += 1
                continue

        norm_val = item.get("normalized_value")
        if isinstance(norm_val, str) and norm_val.strip():
            canonical = _normalize_predicted_value(normalized_type, norm_val)
        else:
            canonical = _normalize_predicted_value(normalized_type, text)
        valid.append((normalized_type, canonical))

    return valid, rejected


def _compute_prf(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (
        (2.0 * precision * recall) / (precision + recall)
        if (precision + recall) > 0.0
        else 0.0
    )
    return round(precision, 4), round(recall, 4), round(f1, 4)


def _run_model_on_text(
    spec: ModelSpec,
    text: str,
    settings: Settings,
    *,
    loaded_pipeline: Any = None,
) -> tuple[list[dict[str, Any]], int]:
    if spec.backend == "deterministic":
        candidates = extract_entities_from_text(text, settings=settings)
        return (
            [
                {
                    "entity_type": cand.entity_type,
                    "text": cand.original_value,
                    "normalized_value": cand.normalized_value,
                }
                for cand in candidates
            ],
            0,
        )

    if spec.backend == "spacy":
        doc = loaded_pipeline(text)
        preds: list[dict[str, Any]] = []
        for ent in doc.ents:
            mapped = SPACY_LABEL_MAP.get(ent.label_)
            if mapped:
                preds.append({"entity_type": mapped, "text": ent.text})
        return preds, 0

    if spec.backend == "transformers":
        outputs = loaded_pipeline(text)
        preds = []
        for item in outputs:
            group = str(item.get("entity_group") or item.get("entity") or "").upper()
            mapped = HF_LABEL_MAP.get(group)
            word = str(item.get("word") or "").strip()
            score = item.get("score")
            if mapped and word:
                preds.append(
                    {"entity_type": mapped, "text": word, "confidence": score}
                )
        return preds, 0

    return [], 0


def _benchmark_row_to_response(row: NlpBenchmarkRun) -> NlpBenchmarkResultResponse:
    overall = (
        OverallEntityMetrics(**row.overall_metrics_json)
        if row.overall_metrics_json is not None
        else None
    )
    per_entity = [EntityMetricBreakdown(**item) for item in row.per_entity_metrics_json]
    return NlpBenchmarkResultResponse(
        id=row.id,
        model_id=row.model_id,
        model_name=row.model_name,
        model_version=row.model_version,
        model_configuration=row.model_config_json,
        availability_status=row.availability_status,
        processing_time_ms=row.processing_time_ms,
        supported_entity_types=list(row.supported_entity_types_json),
        confidence_notes=row.confidence_notes,
        is_deterministic=row.is_deterministic,
        is_experimental_ai=row.is_experimental_ai,
        sample_count=row.sample_count,
        malformed_outputs_rejected=row.malformed_outputs_rejected,
        overall_metrics=overall,
        per_entity_metrics=per_entity,
        error_message=row.error_message,
        created_at=row.created_at,
    )


def evaluate_nlp_model(
    db: Session,
    settings: Settings,
    *,
    model_id: str,
    include_deterministic: bool = True,
    custom_runner: Optional[Callable[[str], Any]] = None,
) -> EvaluateNlpResponse:
    """Evaluate a registered NLP model and/or deterministic baseline on labelled samples."""
    if model_id not in MODEL_CATALOG:
        raise NotFoundError(f"NLP model '{model_id}' is not registered.")

    datasets_root = resolve_datasets_root(settings)
    eval_path = datasets_root / "evaluation" / "nlp_labelled_samples.json"
    if not eval_path.is_file():
        raise AppError(
            f"Labelled NLP evaluation dataset not found at '{eval_path}'.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
        )

    payload = json.loads(eval_path.read_text(encoding="utf-8"))
    samples: list[dict[str, Any]] = payload.get("samples", [])
    dataset_name = payload.get("dataset_name", "nlp_labelled_samples")
    data_origin = payload.get("data_origin", "synthetic_dataset")

    runs_to_execute = [model_id]
    if include_deterministic and model_id != "deterministic_baseline":
        runs_to_execute.append("deterministic_baseline")

    results: list[NlpBenchmarkResultResponse] = []

    for current_id in runs_to_execute:
        spec = MODEL_CATALOG[current_id]
        use_custom = custom_runner is not None and current_id == model_id
        if use_custom:
            availability_status = "available"
            model_version = "custom-runner"
            unavailable_reason = None
        else:
            availability_status, model_version, unavailable_reason = (
                _check_model_availability(spec)
            )

        if availability_status != "available":
            row = NlpBenchmarkRun(
                model_id=spec.model_id,
                model_name=spec.model_name,
                model_version=model_version,
                model_config_json={
                    "model_identifier": spec.model_identifier,
                    "backend": spec.backend,
                },
                availability_status="unavailable",
                processing_time_ms=None,
                supported_entity_types_json=list(spec.supported_entity_types),
                confidence_notes=CONFIDENCE_CALIBRATION_NOTE,
                is_deterministic=spec.is_deterministic,
                is_experimental_ai=spec.is_experimental_ai,
                sample_count=len(samples),
                malformed_outputs_rejected=0,
                overall_metrics_json=None,
                per_entity_metrics_json=[],
                error_message=unavailable_reason,
            )
            db.add(row)
            db.flush()
            results.append(_benchmark_row_to_response(row))
            continue

        loaded_pipeline: Any = None
        load_error: Optional[str] = None
        if not use_custom:
            try:
                if spec.backend == "spacy":
                    import spacy  # type: ignore

                    loaded_pipeline = spacy.load(spec.model_identifier)
                elif spec.backend == "transformers":
                    from transformers import pipeline  # type: ignore

                    loaded_pipeline = pipeline(
                        "ner",
                        model=spec.model_identifier,
                        aggregation_strategy="simple",
                    )
            except Exception as exc:  # pragma: no cover - defensive runtime guard
                load_error = f"Model load error: {exc}"

        if load_error is not None:
            row = NlpBenchmarkRun(
                model_id=spec.model_id,
                model_name=spec.model_name,
                model_version=model_version,
                model_config_json={
                    "model_identifier": spec.model_identifier,
                    "backend": spec.backend,
                },
                availability_status="error",
                processing_time_ms=None,
                supported_entity_types_json=list(spec.supported_entity_types),
                confidence_notes=CONFIDENCE_CALIBRATION_NOTE,
                is_deterministic=spec.is_deterministic,
                is_experimental_ai=spec.is_experimental_ai,
                sample_count=len(samples),
                malformed_outputs_rejected=0,
                overall_metrics_json=None,
                per_entity_metrics_json=[],
                error_message=load_error,
            )
            db.add(row)
            db.flush()
            results.append(_benchmark_row_to_response(row))
            continue

        counts = {etype: {"tp": 0, "fp": 0, "fn": 0} for etype in ALL_EVALUATION_TYPES}
        malformed_rejected_total = 0

        started = time.perf_counter()
        try:
            for sample in samples:
                text = str(sample.get("text", ""))
                gt_items = sample.get("ground_truth", [])
                gt_set = {
                    (
                        str(item["entity_type"]).upper(),
                        _normalize_predicted_value(
                            str(item["entity_type"]).upper(),
                            str(item.get("normalized_value") or item["text"]),
                        ),
                    )
                    for item in gt_items
                }

                if use_custom and custom_runner is not None:
                    raw_preds = custom_runner(text)
                    valid_preds, rejected_count = _validate_external_predictions(
                        raw_preds
                    )
                    malformed_rejected_total += rejected_count
                    pred_set = set(valid_preds)
                else:
                    raw_preds, rejected_count = _run_model_on_text(
                        spec, text, settings, loaded_pipeline=loaded_pipeline
                    )
                    valid_preds, validation_rejected = _validate_external_predictions(
                        raw_preds
                    )
                    malformed_rejected_total += rejected_count + validation_rejected
                    pred_set = set(valid_preds)

                for pair in pred_set:
                    etype = pair[0]
                    if pair in gt_set:
                        counts[etype]["tp"] += 1
                    else:
                        counts[etype]["fp"] += 1
                for pair in gt_set:
                    etype = pair[0]
                    if pair not in pred_set:
                        counts[etype]["fn"] += 1
        except Exception as exc:
            row = NlpBenchmarkRun(
                model_id=spec.model_id,
                model_name=spec.model_name,
                model_version=model_version,
                model_config_json={
                    "model_identifier": spec.model_identifier,
                    "backend": spec.backend,
                },
                availability_status="error",
                processing_time_ms=None,
                supported_entity_types_json=list(spec.supported_entity_types),
                confidence_notes=CONFIDENCE_CALIBRATION_NOTE,
                is_deterministic=spec.is_deterministic,
                is_experimental_ai=spec.is_experimental_ai,
                sample_count=len(samples),
                malformed_outputs_rejected=malformed_rejected_total,
                overall_metrics_json=None,
                per_entity_metrics_json=[],
                error_message=f"Model execution failed cleanly: {exc}",
            )
            db.add(row)
            db.flush()
            results.append(_benchmark_row_to_response(row))
            continue

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

        total_tp = sum(v["tp"] for v in counts.values())
        total_fp = sum(v["fp"] for v in counts.values())
        total_fn = sum(v["fn"] for v in counts.values())
        o_p, o_r, o_f1 = _compute_prf(total_tp, total_fp, total_fn)

        per_entity_list: list[dict[str, Any]] = []
        for etype in ALL_EVALUATION_TYPES:
            c = counts[etype]
            if c["tp"] == 0 and c["fp"] == 0 and c["fn"] == 0:
                continue
            p, r, f1 = _compute_prf(c["tp"], c["fp"], c["fn"])
            per_entity_list.append(
                {
                    "entity_type": etype,
                    "tp": c["tp"],
                    "fp": c["fp"],
                    "fn": c["fn"],
                    "precision": p,
                    "recall": r,
                    "f1_score": f1,
                }
            )

        overall_dict = {
            "tp": total_tp,
            "fp": total_fp,
            "fn": total_fn,
            "precision": o_p,
            "recall": o_r,
            "f1_score": o_f1,
        }

        row = NlpBenchmarkRun(
            model_id=spec.model_id,
            model_name=spec.model_name,
            model_version=model_version,
            model_config_json={
                "model_identifier": spec.model_identifier,
                "backend": spec.backend,
                "custom_runner_injected": use_custom,
            },
            availability_status="available",
            processing_time_ms=elapsed_ms,
            supported_entity_types_json=list(spec.supported_entity_types),
            confidence_notes=CONFIDENCE_CALIBRATION_NOTE,
            is_deterministic=spec.is_deterministic,
            is_experimental_ai=spec.is_experimental_ai,
            sample_count=len(samples),
            malformed_outputs_rejected=malformed_rejected_total,
            overall_metrics_json=overall_dict,
            per_entity_metrics_json=per_entity_list,
            error_message=None,
        )
        db.add(row)
        db.flush()
        results.append(_benchmark_row_to_response(row))

    db.commit()
    return EvaluateNlpResponse(
        evaluation_dataset=dataset_name,
        data_origin=data_origin,
        benchmarks=results,
    )


def list_nlp_benchmarks(db: Session, *, limit: int = 50) -> NlpBenchmarkListResponse:
    """List recorded NLP evaluation benchmark runs in reverse chronological order."""
    rows = db.scalars(
        select(NlpBenchmarkRun)
        .order_by(NlpBenchmarkRun.created_at.desc())
        .limit(limit)
    ).all()
    items = [_benchmark_row_to_response(row) for row in rows]
    return NlpBenchmarkListResponse(items=items, total=len(items))
