# Model Card — CyberTrace AI Gemma 4 12B Forensics

## Model Details
- **Base Model**: `google/gemma-4-12B` (pretrained base checkpoint)
- **Training Stages**: Stage 1 Continued Pre-Training (CPT) -> Stage 2 Supervised Fine-Tuning (SFT) via QLoRA (4-bit NF4) in Kaggle Cloud Notebooks
- **Status**: Training pipeline prepared; awaiting Kaggle Cloud execution with Hugging Face license acceptance (`HF_TOKEN`)

## Intended Use
- Assisting digital forensics investigators with log interpretation, evidence-grounded summarization, entity relationship explanation, timeline reasoning, and structured JSON drafting.

## Prohibited & Unsupported Uses
- **Must NOT** replace deterministic forensic parsing, hashing, or rule-based detection.
- **Must NOT** be used to independently declare guilt, fabricate evidence IDs, or make automated legal/disciplinary decisions.
- **Must NOT** be trained on private user case evidence without explicit authorization.

## Limitations
- Outputs are advisory only and must be validated against case-scoped `evidence_id` records by the Rust backend (`validate_and_ground_output`).
