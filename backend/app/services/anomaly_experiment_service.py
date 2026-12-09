from dataclasses import dataclass
import importlib.util
import json
import math
import random
import statistics
import time
from typing import Any, Optional

from fastapi import status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import AppError
from app.models.research import AnomalyExperimentRun
from app.schemas.research import (
    AnomalyExperimentListResponse,
    AnomalyExperimentResponse,
    AnomalyScoredRow,
)
from app.services.dataset_service import resolve_datasets_root

EXPERIMENT_FEATURES: dict[str, list[str]] = {
    "paysim_transactions": [
        "transaction_amount",
        "transaction_frequency",
        "orig_balance_delta",
        "dest_balance_delta",
    ],
    "openssh_logins": [
        "login_failure_frequency",
        "unique_ip_count",
        "account_activity_frequency",
        "avg_activity_interval_sec",
    ],
}

BASELINE_ASSUMPTIONS: dict[str, str] = {
    "paysim_transactions": (
        "Assumes typical legitimate transfers cluster around modest transaction amounts "
        "and balanced origin/destination deltas; high-magnitude transfers accompanied by "
        "elevated transaction velocity appear sparse in feature space."
    ),
    "openssh_logins": (
        "Assumes normal SSH users experience low authentication failures, connect from "
        "few unique IPs, and exhibit longer inter-event intervals; high failure counts "
        "with short intervals occupy isolated regions."
    ),
}

PREPROCESSING_NOTES = (
    "Numeric feature extraction -> deterministic column median imputation for missing values "
    "-> standard z-score normalization ((x - mean) / std with zero-variance guard)."
)
MISSING_VALUE_STRATEGY = "column_median_imputation"
ANOMALY_DISCLAIMER = (
    "Research-only experimental Isolation Forest output. Anomaly scores reflect structural "
    "feature-space isolation depth relative to the sample baseline and MUST NOT be treated "
    "as fraud probabilities, proof of attack, or evidentiary findings."
)


@dataclass
class _IsolationNode:
    split_feature: Optional[int] = None
    split_value: Optional[float] = None
    left: Optional["_IsolationNode"] = None
    right: Optional["_IsolationNode"] = None
    size: int = 0


def _average_path_length(n: int) -> float:
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    euler_gamma = 0.5772156649
    return 2.0 * (math.log(n - 1) + euler_gamma) - (2.0 * (n - 1) / n)


def _build_isolation_tree(
    rows: list[list[float]],
    depth: int,
    max_depth: int,
    rng: random.Random,
) -> _IsolationNode:
    n = len(rows)
    if depth >= max_depth or n <= 1:
        return _IsolationNode(size=n)

    num_features = len(rows[0])
    feature_indices = list(range(num_features))
    rng.shuffle(feature_indices)

    for feat in feature_indices:
        col_vals = [row[feat] for row in rows]
        lo = min(col_vals)
        hi = max(col_vals)
        if lo < hi:
            split_val = rng.uniform(lo, hi)
            left_rows = [row for row in rows if row[feat] < split_val]
            right_rows = [row for row in rows if row[feat] >= split_val]
            if left_rows and right_rows:
                return _IsolationNode(
                    split_feature=feat,
                    split_value=split_val,
                    left=_build_isolation_tree(left_rows, depth + 1, max_depth, rng),
                    right=_build_isolation_tree(right_rows, depth + 1, max_depth, rng),
                    size=n,
                )

    return _IsolationNode(size=n)


def _path_length(row: list[float], node: _IsolationNode, depth: int) -> float:
    if node.split_feature is None or node.split_value is None:
        return float(depth) + _average_path_length(node.size)
    if row[node.split_feature] < node.split_value:
        assert node.left is not None
        return _path_length(row, node.left, depth + 1)
    assert node.right is not None
    return _path_length(row, node.right, depth + 1)


def _run_pure_python_isolation_forest(
    matrix: list[list[float]],
    *,
    contamination: float,
    random_state: int,
    n_estimators: int = 100,
) -> list[float]:
    """Pure-Python Liu-Ting-Zhou Isolation Forest returning anomaly severity scores in [0, 1]."""
    n_samples = len(matrix)
    subsample_size = min(256, n_samples)
    max_depth = max(1, math.ceil(math.log2(max(2, subsample_size))))
    rng = random.Random(random_state)

    forest: list[_IsolationNode] = []
    for _ in range(n_estimators):
        if n_samples > subsample_size:
            sample = rng.sample(matrix, subsample_size)
        else:
            sample = list(matrix)
        forest.append(_build_isolation_tree(sample, 0, max_depth, rng))

    c_norm = _average_path_length(subsample_size) or 1.0
    # Higher score = more anomalous (shorter path length)
    scores: list[float] = []
    for row in matrix:
        avg_depth = sum(_path_length(row, tree, 0) for tree in forest) / len(forest)
        anomaly_score = math.pow(2.0, -(avg_depth / c_norm))
        scores.append(round(anomaly_score, 6))
    return scores


def _preprocess_feature_matrix(
    raw_rows: list[dict[str, Any]],
    feature_names: list[str],
) -> tuple[list[list[float]], int]:
    """Apply median imputation and z-score scaling over numeric feature columns."""
    missing_imputed = 0
    columns: list[list[Optional[float]]] = [[] for _ in feature_names]

    for row in raw_rows:
        for idx, feat in enumerate(feature_names):
            val = row.get(feat)
            if val is None or isinstance(val, bool):
                columns[idx].append(None)
                missing_imputed += 1
            else:
                try:
                    num = float(val)
                except (TypeError, ValueError):
                    columns[idx].append(None)
                    missing_imputed += 1
                else:
                    if math.isnan(num) or math.isinf(num):
                        columns[idx].append(None)
                        missing_imputed += 1
                    else:
                        columns[idx].append(num)

    medians: list[float] = []
    for col in columns:
        valid_vals = [v for v in col if v is not None]
        medians.append(statistics.median(valid_vals) if valid_vals else 0.0)

    imputed_cols: list[list[float]] = []
    for idx, col in enumerate(columns):
        med = medians[idx]
        imputed_cols.append([med if v is None else v for v in col])

    means: list[float] = []
    stds: list[float] = []
    for col in imputed_cols:
        mean_val = statistics.mean(col) if col else 0.0
        std_val = statistics.pstdev(col) if len(col) > 1 else 1.0
        means.append(mean_val)
        stds.append(std_val if std_val > 1e-9 else 1.0)

    scaled_matrix: list[list[float]] = []
    for row_idx in range(len(raw_rows)):
        scaled_matrix.append(
            [
                (imputed_cols[feat_idx][row_idx] - means[feat_idx]) / stds[feat_idx]
                for feat_idx in range(len(feature_names))
            ]
        )

    return scaled_matrix, missing_imputed


def _compute_classification_metrics(
    truths: list[int],
    preds: list[bool],
    scores: list[float],
) -> dict[str, Any]:
    tp = sum(1 for y, p in zip(truths, preds) if y == 1 and p)
    fp = sum(1 for y, p in zip(truths, preds) if y == 0 and p)
    fn = sum(1 for y, p in zip(truths, preds) if y == 1 and not p)
    tn = sum(1 for y, p in zip(truths, preds) if y == 0 and not p)

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0.0
    f1 = (
        (2.0 * precision * recall) / (precision + recall)
        if (precision + recall) > 0.0
        else 0.0
    )
    accuracy = (tp + tn) / len(truths) if truths else 0.0

    positives = [s for y, s in zip(truths, scores) if y == 1]
    negatives = [s for y, s in zip(truths, scores) if y == 0]
    roc_auc: Optional[float] = None
    if positives and negatives:
        wins = 0.0
        total_pairs = len(positives) * len(negatives)
        for p_score in positives:
            for n_score in negatives:
                if p_score > n_score:
                    wins += 1.0
                elif p_score == n_score:
                    wins += 0.5
        roc_auc = round(wins / total_pairs, 4)

    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1_score": round(f1, 4),
        "accuracy": round(accuracy, 4),
        "roc_auc": roc_auc,
    }


def _to_experiment_response(row: AnomalyExperimentRun) -> AnomalyExperimentResponse:
    return AnomalyExperimentResponse(
        id=row.id,
        experiment_type=row.experiment_type,
        data_origin=row.data_origin,
        model_name=row.model_name,
        model_version=row.model_version,
        feature_names=list(row.feature_names_json),
        preprocessing_notes=row.preprocessing_notes,
        missing_value_strategy=row.missing_value_strategy,
        baseline_assumptions=row.baseline_assumptions,
        sample_count=row.sample_count,
        anomaly_count=row.anomaly_count,
        contamination=row.contamination,
        processing_time_ms=row.processing_time_ms,
        evaluation_metrics=row.evaluation_metrics_json,
        scored_samples=[AnomalyScoredRow(**item) for item in row.scored_samples_json],
        is_research_only=row.is_research_only,
        disclaimer=row.disclaimer,
        created_at=row.created_at,
    )


def run_isolation_forest_experiment(
    db: Session,
    settings: Settings,
    *,
    experiment_type: str = "paysim_transactions",
    contamination: Optional[float] = None,
    custom_rows: Optional[list[dict[str, Any]]] = None,
) -> AnomalyExperimentResponse:
    """Execute a reproducible Isolation Forest experiment on synthetic or supplied features."""
    if experiment_type not in EXPERIMENT_FEATURES:
        raise AppError(
            f"Unsupported anomaly experiment_type '{experiment_type}'.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
            details={"supported_types": sorted(EXPERIMENT_FEATURES.keys())},
        )

    effective_contamination = (
        contamination
        if contamination is not None
        else settings.ISOLATION_FOREST_CONTAMINATION
    )

    if custom_rows is not None:
        raw_rows = custom_rows
        data_origin = "synthetic_dataset"
    else:
        datasets_root = resolve_datasets_root(settings)
        bench_path = datasets_root / "evaluation" / "anomaly_synthetic_dataset.json"
        if not bench_path.is_file():
            raise AppError(
                f"Synthetic anomaly benchmark file missing at '{bench_path}'.",
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                code="VALIDATION_ERROR",
            )
        payload = json.loads(bench_path.read_text(encoding="utf-8"))
        raw_rows = payload.get(experiment_type, [])
        data_origin = payload.get("data_origin", "synthetic_dataset")

    if len(raw_rows) < 5:
        raise AppError(
            "Insufficient records to run Isolation Forest anomaly experiment (minimum 5).",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            code="VALIDATION_ERROR",
        )

    feature_names = EXPERIMENT_FEATURES[experiment_type]
    started = time.perf_counter()

    matrix, missing_imputed = _preprocess_feature_matrix(raw_rows, feature_names)

    has_sklearn = importlib.util.find_spec("sklearn") is not None
    if has_sklearn:
        import sklearn  # type: ignore
        from sklearn.ensemble import IsolationForest  # type: ignore

        model = IsolationForest(
            contamination=effective_contamination,
            random_state=settings.ISOLATION_FOREST_RANDOM_STATE,
        )
        raw_labels = model.fit_predict(matrix)
        decision_scores = model.decision_function(matrix)
        model_name = "sklearn.ensemble.IsolationForest"
        model_version = getattr(sklearn, "__version__", "unknown")
        # Convert sklearn decision_function (lower = more anomalous) to higher = more anomalous
        norm_scores = [round(float(0.5 - s), 6) for s in decision_scores]
        predicted_flags = [int(lbl) == -1 for lbl in raw_labels]
    else:
        model_name = "cybertrace.IsolationForestPurePython"
        model_version = "1.0.0"
        norm_scores = _run_pure_python_isolation_forest(
            matrix,
            contamination=effective_contamination,
            random_state=settings.ISOLATION_FOREST_RANDOM_STATE,
        )
        # Flag top contamination fraction
        target_anomalies = max(1, round(len(norm_scores) * effective_contamination))
        sorted_thresholds = sorted(norm_scores, reverse=True)
        cutoff = sorted_thresholds[min(target_anomalies - 1, len(sorted_thresholds) - 1)]
        predicted_flags = [score >= cutoff for score in norm_scores]

    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 3)

    min_score = min(norm_scores) if norm_scores else 0.0
    max_score = max(norm_scores) if norm_scores else 1.0
    span = max(max_score - min_score, 1e-9)

    scored_rows: list[dict[str, Any]] = []
    truth_labels: list[int] = []
    all_labelled = True

    for row, raw_score, is_anom in zip(raw_rows, norm_scores, predicted_flags):
        label_val = row.get("label")
        if label_val is None or label_val not in (0, 1):
            all_labelled = False
            parsed_label: Optional[int] = None
        else:
            parsed_label = int(label_val)
            truth_labels.append(parsed_label)

        rank_score = round(((raw_score - min_score) / span) * 100.0, 2)
        scored_rows.append(
            {
                "record_id": str(row.get("id", f"row-{len(scored_rows) + 1}")),
                "true_label": parsed_label,
                "predicted_anomaly": bool(is_anom),
                "raw_decision_score": float(raw_score),
                "relative_anomaly_rank_score": rank_score,
                "features": {feat: row.get(feat) for feat in feature_names},
            }
        )

    evaluation_metrics: Optional[dict[str, Any]] = None
    if all_labelled and len(set(truth_labels)) == 2 and len(truth_labels) >= 10:
        evaluation_metrics = _compute_classification_metrics(
            truth_labels, predicted_flags, norm_scores
        )
        evaluation_metrics["missing_values_imputed"] = missing_imputed
    else:
        evaluation_metrics = {
            "status": "research_only_insufficient_labels",
            "missing_values_imputed": missing_imputed,
        }

    row_model = AnomalyExperimentRun(
        experiment_type=experiment_type,
        data_origin=data_origin,
        model_name=model_name,
        model_version=model_version,
        feature_names_json=feature_names,
        preprocessing_notes=PREPROCESSING_NOTES,
        missing_value_strategy=MISSING_VALUE_STRATEGY,
        baseline_assumptions=BASELINE_ASSUMPTIONS[experiment_type],
        sample_count=len(scored_rows),
        anomaly_count=sum(1 for flag in predicted_flags if flag),
        contamination=effective_contamination,
        processing_time_ms=elapsed_ms,
        evaluation_metrics_json=evaluation_metrics,
        scored_samples_json=scored_rows,
        is_research_only=True,
        disclaimer=ANOMALY_DISCLAIMER,
    )
    db.add(row_model)
    db.commit()
    db.refresh(row_model)

    return _to_experiment_response(row_model)


def list_anomaly_experiments(
    db: Session,
    *,
    limit: int = 50,
) -> AnomalyExperimentListResponse:
    """List recorded Isolation Forest experiment runs in reverse chronological order."""
    rows = db.scalars(
        select(AnomalyExperimentRun)
        .order_by(AnomalyExperimentRun.created_at.desc())
        .limit(limit)
    ).all()
    items = [_to_experiment_response(row) for row in rows]
    return AnomalyExperimentListResponse(items=items, total=len(items))
