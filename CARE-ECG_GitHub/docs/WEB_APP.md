# CAREagent web application

The repository contains the existing application, including the bilingual waveform workspace, per-lead quality and measurement panels, model findings, report export, condition-linked history questionnaire and AI discussion. The release changes filesystem integration so the product can run outside the original research computer.

## Start and checkpoint requirements

Install from the repository root with `python -m pip install -e .`, then run `python start_app.py`. Visit http://127.0.0.1:8765 . The server listens on loopback only and is a local single-user application, without user accounts or public hosting configuration.

The UI starts without model files, but ECG analysis fails with an explicit configuration message until CARE is configured. It never substitutes random model parameters or prerecorded diagnostic outputs. Qwen is a separate, optional dependency.

If port 8765 is occupied, set `CAREAGENT_PORT` to another local port before starting. The startup message shows the actual address.

The current workspace requires a **full 44-label CARE model**. Set `CAREAGENT_MODEL_DIR` to the run directory containing `model.json` and the corresponding checkpoint. `care-train --task diag --variant full` creates this metadata automatically. Set the environment variable in the same terminal before launching the application. `.env.example` is a reference; it is not loaded automatically.

`model.json` records ordered diagnostic classes, validation-fitted thresholds, the training lead mean/std, model variant, seed and checkpoint SHA256. The state dict is loaded strictly. Metadata and checkpoint normalization must match.

## Attach an existing compatible checkpoint

If you already have a CARE checkpoint, its metrics JSON and training normalization:

```bash
python tools/register_model.py --checkpoint /path/to/best.pt --metrics /path/to/metrics.json --normalization /path/to/normalization.npz --output artifacts/model
```

The metrics JSON must contain `classes`, `thresholds`, `task` and `variant`, with optional `seed` and `checkpoint_sha256`. Thresholds must be those fitted on the corresponding source validation predictions. Normalization is an NPZ with twelve-element `mean` and `std` arrays from training signals. The registration tool writes metadata referencing the local checkpoint; it does not upload or copy weights. Without these original items, retrain and regenerate them; do not substitute a generic 0.5 threshold or normalization from another dataset.

The default model directory is `artifacts/model`. Alternatively:

```powershell
$env:CAREAGENT_MODEL_DIR = 'D:/my-local-model'
python start_app.py
```

## Input formats

Upload one NPZ or the matching HEA+DAT / HEA+MAT files for one record. Twelve standard leads and at least ten seconds are required. Input limits: 24 MB total, integer sampling rate 100–2000 Hz, maximum sixty seconds; the first ten seconds are analyzed. No missing leads are invented. Uploaded diagnosis labels are ignored. Images/PDFs are not waveform inputs.

```python
import numpy as np
np.savez_compressed('ecg.npz',
    signal=signal,  # shape [12, samples], physical units
    fs=np.asarray(500),
    leads=np.asarray(['I','II','III','aVR','aVL','aVF','V1','V2','V3','V4','V5','V6']),
    units=np.asarray('mV'))
```

NPZ supports explicit mV/uV/V units; the uploader can reorder labeled leads. The CLI `care-predict` has a narrower contract: standard ordered leads, mV, 100 Hz and exactly ten seconds.

## Optional normal and abnormal input cases

Raw cases are not redistributed. After downloading and extracting PTB-XL with its `records500` files, run:

```bash
python tools/prepare_examples.py --source /path/to/ptb-xl
```

This generates the original public-record examples locally and enables their cards on restart. `configs/example_cases.json` identifies the selected records. These were examined during prior development and are not a new external validation set. Local waveforms are excluded from Git by `.gitignore`.

## Reports and optional AI

Without an LLM, the application generates deterministic evidence-linked reports. A configured local language model adds report organization and report discussion. It receives derived evidence rather than raw ECG waveforms. Its replies are checked against evidence identifiers and numeric claims; it cannot modify CARE predictions. See [Qwen setup](QWEN.md).

Questionnaire answers remain a patient-reported appendix and do not enter the CARE classifier. Stable answer codes survive language switching. Browser/API sessions and waveforms are kept in server memory and are lost on restart. Exports are created only when requested. The application is a research implementation, without demonstrated clinical calibration, expert agreement or clinician benefit.
