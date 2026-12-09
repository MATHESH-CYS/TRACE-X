# CyberTrace AI — Gemma 4 12B Domain Training (Kaggle Cloud)

This directory contains the reproducible **Continued Pre-Training (CPT)** and **Supervised Fine-Tuning (SFT)** pipeline for `google/gemma-4-12B`, designed exclusively for **Kaggle Cloud Notebooks** (do **not** run 12B training on a local RTX 3050).

## Notebook Execution Order

1. `notebooks/01_environment_preflight.ipynb` — GPU/VRAM/RAM/disk detection, `google/gemma-4-12B` load check, QLoRA forward/backward memory test.
2. `notebooks/02_dataset_discovery.ipynb` — Public cybersecurity & forensics dataset discovery, license verification, and manifest generation.
3. `notebooks/03_dataset_preprocessing.ipynb` — Cleaning, deduplication, PII/credential redaction, prompt-injection sanitization, sequence packing, train/val/test split by document/source.
4. `notebooks/04_cpt_training.ipynb` — Stage 1 Continued Pre-Training on `google/gemma-4-12B` base checkpoint with periodic checkpointing & resume support.
5. `notebooks/05_cpt_evaluation.ipynb` — Perplexity & forensic domain evaluation comparing base vs. CPT checkpoint.
6. `notebooks/06_sft_dataset_preparation.ipynb` — Converts curated forensic tasks (Tasks A–F) into validated instruction-response JSONL.
7. `notebooks/07_sft_training.ipynb` — Stage 2 Supervised Fine-Tuning starting from the best validated CPT checkpoint.
8. `notebooks/08_final_model_evaluation.ipynb` — Held-out evaluation across Base, CPT, and SFT (JSON validity, citation accuracy, hallucination rate, prompt-injection resistance).
9. `notebooks/09_export_and_artifact_validation.ipynb` — Exports final LoRA adapter + tokenizer, computes SHA-256 checksums, and validates inference loading.

## Authentication Note

`google/gemma-4-12B` on Hugging Face requires accepting Google's Gemma license and providing a `HF_TOKEN` via Kaggle Secrets (never commit tokens to notebooks or git).
