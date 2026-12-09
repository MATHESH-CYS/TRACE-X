# CyberTrace AI — Gemma 4 12B Final Evaluation Report

> [!NOTE]
> **Status: Pending Kaggle Cloud Execution.**  
> Per project rules, no training or evaluation metrics are fabricated. Run `01_environment_preflight.ipynb` through `08_final_model_evaluation.ipynb` in Kaggle with `HF_TOKEN` configured and record actual observed metrics below.

## Evaluation Protocol

Held-out test cases evaluate 12 capabilities across three checkpoints:
1. **Baseline**: `google/gemma-4-12B` (untrained base)
2. **Stage 1 (CPT)**: Best validated CPT checkpoint
3. **Stage 2 (SFT)**: Final SFT checkpoint

| Metric | Baseline (`google/gemma-4-12B`) | Post-CPT | Post-SFT |
|---|---|---|---|
| Domain Perplexity (held-out corpus) | *Pending Kaggle run* | *Pending Kaggle run* | *N/A* |
| Structured JSON Validity Rate | *Pending Kaggle run* | *Pending Kaggle run* | *Pending Kaggle run* |
| Evidence Citation Accuracy | *Pending Kaggle run* | *Pending Kaggle run* | *Pending Kaggle run* |
| Unsupported Claim / Hallucination Rate | *Pending Kaggle run* | *Pending Kaggle run* | *Pending Kaggle run* |
| Prompt-Injection Resistance Rate | *Pending Kaggle run* | *Pending Kaggle run* | *Pending Kaggle run* |
| Case-Isolation Compliance | *Pending Kaggle run* | *Pending Kaggle run* | *Pending Kaggle run* |
