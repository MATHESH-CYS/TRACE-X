from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.db.session import get_db
from app.schemas.research import (
    AnomalyExperimentListResponse,
    AnomalyExperimentResponse,
    DatasetListResponse,
    DatasetProcessRequest,
    DatasetProcessResponse,
    DatasetRecordsListResponse,
    EvaluateNlpRequest,
    EvaluateNlpResponse,
    NlpBenchmarkListResponse,
    NlpModelRegistryResponse,
    RunAnomalyExperimentRequest,
)
from app.services.anomaly_experiment_service import (
    list_anomaly_experiments,
    run_isolation_forest_experiment,
)
from app.services.dataset_service import (
    list_dataset_records,
    process_research_dataset,
    sync_and_list_datasets,
)
from app.services.nlp_evaluation_service import (
    evaluate_nlp_model,
    list_nlp_benchmarks,
    list_nlp_models,
)

router = APIRouter(prefix="/research", tags=["research"])


@router.get(
    "/datasets",
    response_model=DatasetListResponse,
    summary="List isolated public research dataset manifests",
)
def get_research_datasets(
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DatasetListResponse:
    return sync_and_list_datasets(db, settings)


@router.post(
    "/datasets/{dataset_id}/process",
    response_model=DatasetProcessResponse,
    status_code=status.HTTP_200_OK,
    summary="Run isolated dataset-specific processor on sample or downloaded raw dataset",
)
def process_dataset_endpoint(
    dataset_id: str,
    payload: DatasetProcessRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> DatasetProcessResponse:
    return process_research_dataset(
        db,
        settings,
        dataset_id=dataset_id,
        source_mode=payload.source_mode,
        limit=payload.limit,
    )


@router.get(
    "/datasets/{dataset_id}/records",
    response_model=DatasetRecordsListResponse,
    summary="List normalized research dataset records (strictly isolated from cases)",
)
def get_dataset_records_endpoint(
    dataset_id: str,
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> DatasetRecordsListResponse:
    return list_dataset_records(db, dataset_id=dataset_id, limit=limit, offset=offset)


@router.get(
    "/models",
    response_model=NlpModelRegistryResponse,
    summary="List registered NLP and deterministic extraction models with availability",
)
def get_nlp_models_endpoint(
    settings: Settings = Depends(get_settings),
) -> NlpModelRegistryResponse:
    return list_nlp_models(settings)


@router.post(
    "/evaluate-nlp",
    response_model=EvaluateNlpResponse,
    summary="Evaluate selected NLP model and deterministic extractor on labelled benchmark",
)
def evaluate_nlp_endpoint(
    payload: EvaluateNlpRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> EvaluateNlpResponse:
    return evaluate_nlp_model(
        db,
        settings,
        model_id=payload.model_id,
        include_deterministic=payload.include_deterministic,
    )


@router.get(
    "/benchmarks",
    response_model=NlpBenchmarkListResponse,
    summary="List recorded NLP entity evaluation benchmark runs",
)
def get_nlp_benchmarks_endpoint(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> NlpBenchmarkListResponse:
    return list_nlp_benchmarks(db, limit=limit)


@router.post(
    "/experiments/isolation-forest",
    response_model=AnomalyExperimentResponse,
    summary="Run experimental Isolation Forest anomaly detection benchmark",
)
def run_isolation_forest_endpoint(
    payload: RunAnomalyExperimentRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> AnomalyExperimentResponse:
    return run_isolation_forest_experiment(
        db,
        settings,
        experiment_type=payload.experiment_type,
        contamination=payload.contamination,
    )


@router.get(
    "/experiments",
    response_model=AnomalyExperimentListResponse,
    summary="List recorded experimental Isolation Forest anomaly runs",
)
def get_anomaly_experiments_endpoint(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
) -> AnomalyExperimentListResponse:
    return list_anomaly_experiments(db, limit=limit)
