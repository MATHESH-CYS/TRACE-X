# CyberTrace AI — Public Research Datasets & Evaluation Subsystem

> [!IMPORTANT]
> **Strict Isolation Policy**: Files in `datasets/` are **only** for dataset processor validation, NLP model benchmarking, and anomaly detection research. They are **never** stored in `storage/evidence/` or mixed with investigator case records (`cases`, `evidence_items`, `entities`, `findings`).

## Directory Structure

```text
datasets/
├── README.md                  # License terms & manual download instructions
├── raw/                       # Git-ignored landing folder for manually downloaded public datasets
├── processed/                 # Git-ignored normalized output snapshots
├── manifests/                 # Provenance manifests (11 required fields per dataset)
└── evaluation/
    ├── nlp_labelled_samples.json        # Manually labelled NER & indicator ground truth
    ├── anomaly_synthetic_dataset.json   # Controlled synthetic PaySim & OpenSSH anomaly benchmark
    └── samples/                         # Small representative synthetic schema fixtures for unit/API testing
```

## Supported Research Datasets

| Dataset ID | Name | Authentication Required | License / Terms | Manual Download Instructions |
| :--- | :--- | :--- | :--- | :--- |
| `loghub_openssh` | LogHub OpenSSH | No | MIT / Research Use | Download `OpenSSH_2k.log` or full OpenSSH tar from `https://github.com/logpai/loghub` and place in `datasets/raw/openssh.log`. |
| `cert_insider_r42` | CERT Insider Threat r4.2 | Portal / Attribution Terms | Carnegie Mellon SEI Research License | Request/download `r4.2` archive (`logon.csv`, `email.csv`, `http.csv`) from CMU SEI KiltHub / Digital Archive; place in `datasets/raw/cert_r42/`. |
| `enron_emails` | Enron Email Dataset | No | Public Domain / FERC Research | Download CMU Enron Maildir archive (`https://www.cs.cmu.edu/~enron/`) or verified mirror and extract under `datasets/raw/enron/`. |
| `paysim` | PaySim Synthetic Financial Dataset | Kaggle Auth Required | CC BY-SA 4.0 | Sign in to Kaggle (`ealaxi/paysim1`), accept terms manually, and save CSV to `datasets/raw/paysim.csv`. |
| `cic_ids2017` | CIC-IDS2017 (Optional) | Registration / Terms | UNB CIC Academic License | Download MachineLearningCVE CSV subset from UNB Canadian Institute for Cybersecurity after accepting terms; save under `datasets/raw/cic_ids2017/`. |
| `phishing_corpus` | Documented Phishing Email Corpus | Public / Terms Apply | Public Research Terms (e.g. Nazario / SpamAssassin) | Download documented phishing mbox/CSV corpus manually (do NOT execute attachments or visit embedded URLs) into `datasets/raw/phishing/`. |

## Security & Governance Rules

1. **No Auto-Downloads for Gated Sources**: Datasets requiring Kaggle login, portal registration, or terms acceptance (`paysim`, `cert_insider_r42`, `cic_ids2017`) are **never** downloaded automatically.
2. **Untrusted Content Handling**: All dataset rows are parsed strictly as passive text/CSV/JSON without executing macros, HTML, scripts, or visiting extracted URLs.
3. **Zero PII / Raw Corpus Exfiltration**: Full research corpora are never forwarded to external AI APIs.
