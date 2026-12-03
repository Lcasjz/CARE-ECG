# CARE-ECG and CAREagent

**Class-Adaptive Residual Evidence for Fine-Grained Electrocardiographic Diagnosis**

[中文说明](README_zh.md) · [Reproduction](docs/REPRODUCIBILITY.md) · [Web application](docs/WEB_APP.md) · [Qwen setup](docs/QWEN.md)

CARE-ECG combines an Inception waveform prediction with diagnosis-conditioned residual contributions from beat morphology/timing, rhythm context and voltage summaries. CAREagent is the existing bilingual ECG review workspace: interactive waveforms, model findings, lead-specific measurements, evidence-linked reports, related-history questionnaires, execution traces and optional report discussion.

**This is a source-code release. CARE and Qwen weights, ECG datasets, patient records, API keys and local runtime configurations are not distributed.** The interface can start without a checkpoint; actual ECG analysis requires a locally trained or supplied 44-label CARE checkpoint. Qwen is optional. Scores are model outputs, not calibrated disease probabilities. This research software has not been clinically validated for patient-care decisions.

## Install

Python 3.10–3.12 is recommended. In the repository directory:

```bash
python -m venv .venv
# Windows PowerShell: .\.venv\Scripts\Activate.ps1
# Linux/macOS: source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -e .
```

Install the appropriate [PyTorch build](https://pytorch.org/get-started/locally/) for your CPU/CUDA system if needed. CUDA with bfloat16 support is recommended for the manuscript training configuration; CPU training and inference are supported.

## Start the web workspace

```bash
python start_app.py
```

Open **http://127.0.0.1:8765**. Use the language button to switch between Chinese and English. Stop with `Ctrl+C`. The existing waveform, report, chat, questionnaire and export interfaces are retained. See [web setup](docs/WEB_APP.md) for checkpoint configuration, supported inputs and optional public-data examples. No diagnostic output is generated from random parameters when weights are absent.

## Prepare PTB-XL and train

Obtain [PTB-XL 1.0.3](https://physionet.org/content/ptb-xl/1.0.3/) separately. Use the extracted dataset root or original dataset ZIP as `--source`:

```bash
care-prepare --source /path/to/ptb-xl --output data/ptbxl
care-train --data data/ptbxl --output runs/diag_full_100pct_seed42 --task diag --variant full --seed 42
care-evaluate --data data/ptbxl --model-dir runs/diag_full_100pct_seed42 --split test --output outputs/diag_seed42_test
```

Tasks: `super` (5), `sub` (23), `diag` (44). Training uses official folds 1–8; validation uses fold 9; test uses fold 10. Checkpoints and label thresholds are selected on validation data. Patient-level 1%/10%/100% subsets are shared across methods within each seed. Preprocessing requires several GB of disk space.

Connect your resulting 44-label checkpoint to CAREagent:

```powershell
# Windows PowerShell, from the repository directory:
$env:CAREAGENT_MODEL_DIR = (Resolve-Path 'runs/diag_full_100pct_seed42').Path
python start_app.py
```

```bash
# Linux/macOS, from the repository directory:
CAREAGENT_MODEL_DIR="$PWD/runs/diag_full_100pct_seed42" python start_app.py
```

Use `tools/register_model.py` to register an existing compatible checkpoint with its original validation thresholds and training normalization. [Qwen setup](docs/QWEN.md) describes Ollama and local OpenAI-compatible services.

## Repository contents

| Path | Contents |
|---|---|
| `src/care_ecg/model.py` | CARE model, 5/23/44 heads and structural ablations |
| `src/care_ecg/data.py` | Preprocessing, official splits, label mapping and patient subsets |
| `src/care_ecg/peaks.py` | Label-free lead-II candidate detector |
| `src/care_ecg/train.py` | Training and validation-only selection |
| `src/care_ecg/evaluate.py`, `predict.py` | Evaluation and single-record inference |
| `CAREagent/` | Existing bilingual frontend, report tools, questionnaires and LLM connectors |
| `tools/` | Study queue, checkpoint registration and example preparation |
| `tests/` | Synthetic-input tests; no datasets or pretrained weights required |
| `docs/` | Reproduction, deployment and language-model instructions |

Run tests with `python -m unittest discover -s tests -v`.

Single-record prediction:

```bash
care-predict --input ecg.npz --model-dir runs/diag_full_100pct_seed42 --output outputs/prediction.json
```

The CLI expects 100 Hz, ten seconds, mV and standard lead order. The web uploader also decodes supported WFDB/MAT pairs, converts physical units and resamples.

## License and citation

This distribution uses **GPL-3.0**, consistent with the retained PTB-XL benchmark backbone. See [third-party notices](THIRD_PARTY_NOTICES.md). Data and optional model files have separate terms. The CARE manuscript is not represented as published; see [citation guidance](CITATION.md) and update it with the publication record when available.
