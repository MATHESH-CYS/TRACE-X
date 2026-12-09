import json
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.analysis import Entity
from app.models.case import Case
from app.models.research import ResearchNormalizedRecord
from app.services.anomaly_experiment_service import run_isolation_forest_experiment
from app.services.dataset_service import process_research_dataset
from app.services.nlp_evaluation_service import evaluate_nlp_model


def test_list_research_datasets_and_manifests(client: TestClient) -> None:
    response = client.get("/api/v1/research/datasets")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == 6
    dataset_ids = {item["dataset_id"] for item in data["items"]}
    assert dataset_ids == {
        "loghub_openssh",
        "cert_insider_r42",
        "enron_emails",
        "paysim",
        "cic_ids2017",
        "phishing_corpus",
    }
    for item in data["items"]:
        assert item["sample_file_exists"] is True
        assert item["dataset_version"]
        assert item["license_or_usage_terms"]
        assert item["preprocessing_version"] == "1.0.0"
        assert item["manual_download_instructions"]


def test_process_all_six_dataset_samples_and_deduplication(
    client: TestClient,
    db_session: Session,
) -> None:
    expected_ids = [
        "loghub_openssh",
        "enron_emails",
        "cert_insider_r42",
        "paysim",
        "cic_ids2017",
        "phishing_corpus",
    ]
    for dataset_id in expected_ids:
        res = client.post(
            f"/api/v1/research/datasets/{dataset_id}/process",
            json={"source_mode": "sample", "limit": 100},
        )
        assert res.status_code == 200, f"{dataset_id} failed: {res.text}"
        body = res.json()
        assert body["dataset_id"] == dataset_id
        assert body["records_parsed"] >= 2
        assert body["records_saved"] == body["records_parsed"]
        assert body["duplicates_skipped"] == 0
        assert len(body["sha256_checksum"]) == 64
        assert body["data_origin"] == "synthetic_dataset"

        records_res = client.get(f"/api/v1/research/datasets/{dataset_id}/records")
        assert records_res.status_code == 200
        records_body = records_res.json()
        assert records_body["total"] == body["records_saved"]
        for row in records_body["items"]:
            assert row["source_record_ref"]
            assert row["data_origin"] == "synthetic_dataset"

    # Re-processing same sample must deduplicate instead of duplicating rows
    repeat_res = client.post(
        "/api/v1/research/datasets/loghub_openssh/process",
        json={"source_mode": "sample", "limit": 100},
    )
    assert repeat_res.status_code == 200
    repeat_body = repeat_res.json()
    assert repeat_body["records_saved"] == 0
    assert repeat_body["duplicates_skipped"] == repeat_body["records_parsed"]

    # Confirm strict isolation: zero rows inserted into investigator cases or entities
    assert db_session.query(Case).count() == 0
    assert db_session.query(Entity).count() == 0


def test_openssh_and_phishing_timestamp_entity_and_invalid_record_handling(
    client: TestClient,
    db_session: Session,
    tmp_path: Path,
    test_settings: Settings,
) -> None:
    client.post(
        "/api/v1/research/datasets/loghub_openssh/process",
        json={"source_mode": "sample", "limit": 100},
    )
    client.post(
        "/api/v1/research/datasets/phishing_corpus/process",
        json={"source_mode": "sample", "limit": 100},
    )

    ssh_records = db_session.scalars(
        select(ResearchNormalizedRecord).where(
            ResearchNormalizedRecord.dataset_id == "loghub_openssh"
        )
    ).all()
    assert len(ssh_records) >= 3
    assert any(r.fields_json.get("outcome") == "login_failure" for r in ssh_records)
    assert any(r.fields_json.get("outcome") == "login_success" for r in ssh_records)
    assert any(
        any(ind["entity_type"] == "IP" for ind in r.extracted_indicators_json)
        for r in ssh_records
    )

    phish_records = db_session.scalars(
        select(ResearchNormalizedRecord).where(
            ResearchNormalizedRecord.dataset_id == "phishing_corpus"
        )
    ).all()
    assert len(phish_records) >= 2
    assert any(
        any(ind["entity_type"] == "URL" for ind in r.extracted_indicators_json)
        for r in phish_records
    )
    assert any(r.observed_timestamp is not None for r in phish_records)

    # Test missing fields + corrupted JSON line handling cleanly via isolated datasets dir
    isolated_dir = tmp_path / "isolated_datasets"
    for sub in ("manifests", "raw", "processed", "evaluation/samples"):
        (isolated_dir / sub).mkdir(parents=True, exist_ok=True)
    (isolated_dir / "manifests" / "enron_emails.json").write_text(
        json.dumps(
            {
                "dataset_id": "enron_emails",
                "dataset_name": "Enron Corrupt Sample Test",
                "original_source": "synthetic",
                "dataset_version": "1.0",
                "license_or_usage_terms": "synthetic",
                "selected_subset": "corrupt-test",
                "preprocessing_version": "1.0.0",
                "requires_authentication": False,
                "data_classification": "synthetic_dataset",
                "raw_relative_path": "isolated_datasets/raw/enron.json",
                "sample_relative_path": "isolated_datasets/evaluation/samples/enron_corrupt.json",
                "manual_download_instructions": "synthetic only",
            }
        ),
        encoding="utf-8",
    )
    (isolated_dir / "evaluation" / "samples" / "enron_corrupt.json").write_text(
        json.dumps(
            [
                {"from": "sender@enron.example.test", "to": [], "body": "hello"},
                "corrupted-not-a-dict-record",
            ]
        ),
        encoding="utf-8",
    )
    custom_settings = Settings(
        DATABASE_URL=test_settings.DATABASE_URL,
        STORAGE_DIR=test_settings.STORAGE_DIR,
        DATASETS_DIR=str(isolated_dir),
    )
    proc_result = process_research_dataset(
        db_session,
        custom_settings,
        dataset_id="enron_emails",
        source_mode="sample",
        limit=50,
    )
    assert proc_result.records_parsed == 1
    assert proc_result.invalid_records == 1


def test_raw_missing_dataset_returns_validation_error_with_instructions(
    client: TestClient,
) -> None:
    res = client.post(
        "/api/v1/research/datasets/cert_insider_r42/process",
        json={"source_mode": "raw", "limit": 100},
    )
    assert res.status_code == 422
    payload = res.json()
    assert "cert" in json.dumps(payload).lower()


def test_nlp_model_registry_and_evaluation_with_malformed_rejection(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    models_res = client.get("/api/v1/research/models")
    assert models_res.status_code == 200
    registry = models_res.json()
    assert registry["default_model_id"] == "spacy_en_core_web_sm"
    model_ids = {m["model_id"] for m in registry["models"]}
    assert {
        "spacy_en_core_web_sm",
        "spacy_en_core_web_trf",
        "hf_dslim_bert_base_ner",
        "deterministic_baseline",
    }.issubset(model_ids)

    # Evaluate deterministic baseline via API (always available, never fabricated)
    eval_res = client.post(
        "/api/v1/research/evaluate-nlp",
        json={"model_id": "spacy_en_core_web_sm", "include_deterministic": True},
    )
    assert eval_res.status_code == 200
    eval_body = eval_res.json()
    assert len(eval_body["benchmarks"]) == 2
    det_run = next(
        b for b in eval_body["benchmarks"] if b["model_id"] == "deterministic_baseline"
    )
    assert det_run["availability_status"] == "available"
    assert det_run["is_deterministic"] is True
    assert det_run["is_experimental_ai"] is False
    assert det_run["overall_metrics"]["precision"] == 1.0
    assert det_run["overall_metrics"]["tp"] == 7
    assert det_run["overall_metrics"]["fp"] == 0
    # Deterministic extractor covers pattern-based indicators accurately (7 TP, 0 FP);
    # PERSON/ORGANIZATION/LOCATION require probabilistic NLP models.
    per_type = {m["entity_type"]: m for m in det_run["per_entity_metrics"]}
    for indicator_type in ("EMAIL", "IP", "URL", "TRANSACTION_ID"):
        assert per_type[indicator_type]["recall"] == 1.0
        assert per_type[indicator_type]["precision"] == 1.0
    assert per_type["PHONE"]["precision"] == 1.0
    assert per_type["PHONE"]["recall"] >= 0.5
    assert "error_message" in eval_body["benchmarks"][0]

    # Test malformed / incorrect external NLP output handling via custom_runner
    def faulty_model_runner(_text: str):
        return [
            {"entity_type": "PERSON", "text": "Alice Mercer", "confidence": 0.92},
            {"entity_type": "PERSON", "text": "", "confidence": 0.5},  # blank text
            {"entity_type": "UNKNOWN_TAG", "text": "Austin"},  # invalid tag
            {"entity_type": "LOCATION", "text": "Austin", "confidence": 1.8},  # bad conf
            "not-a-dict",
        ]

    custom_eval = evaluate_nlp_model(
        db_session,
        test_settings,
        model_id="spacy_en_core_web_sm",
        include_deterministic=False,
        custom_runner=faulty_model_runner,
    )
    run = custom_eval.benchmarks[0]
    assert run.availability_status == "available"
    assert run.malformed_outputs_rejected == 12  # 4 invalid items x 3 samples
    assert run.overall_metrics is not None
    assert run.overall_metrics.tp == 1


def test_isolation_forest_anomaly_experiments_and_insufficient_labels(
    client: TestClient,
    db_session: Session,
    test_settings: Settings,
) -> None:
    paysim_res = client.post(
        "/api/v1/research/experiments/isolation-forest",
        json={"experiment_type": "paysim_transactions", "contamination": 0.22},
    )
    assert paysim_res.status_code == 200
    paysim = paysim_res.json()
    assert paysim["is_research_only"] is True
    assert "must not" in paysim["disclaimer"].lower()
    assert paysim["sample_count"] == 14
    assert paysim["evaluation_metrics"]["missing_values_imputed"] == 1
    assert paysim["evaluation_metrics"]["recall"] == 1.0

    ssh_res = client.post(
        "/api/v1/research/experiments/isolation-forest",
        json={"experiment_type": "openssh_logins", "contamination": 0.23},
    )
    assert ssh_res.status_code == 200
    ssh = ssh_res.json()
    assert ssh["sample_count"] == 13
    assert ssh["evaluation_metrics"]["recall"] == 1.0

    # Verify insufficient / unlabelled dataset marks experiment research_only cleanly
    unlabelled_rows = [
        {"id": f"r-{i}", "transaction_amount": 50.0 + i, "transaction_frequency": 1, "orig_balance_delta": -50.0, "dest_balance_delta": 50.0}
        for i in range(6)
    ]
    unlabelled_exp = run_isolation_forest_experiment(
        db_session,
        test_settings,
        experiment_type="paysim_transactions",
        custom_rows=unlabelled_rows,
    )
    assert unlabelled_exp.is_research_only is True
    assert unlabelled_exp.evaluation_metrics["status"] == "research_only_insufficient_labels"

    list_res = client.get("/api/v1/research/experiments")
    assert list_res.status_code == 200
    assert list_res.json()["total"] >= 3
