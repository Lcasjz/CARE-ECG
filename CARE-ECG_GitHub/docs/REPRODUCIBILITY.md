# Reproduction protocol and scope

## Included scope

This release contains CARE-ECG, the Inception backbone control, seven model/control variants in addition to the full model, PTB-XL processing and evaluation, and the existing CAREagent application. It does not package all historical foundation-model baselines, restricted external cohorts, physiological association analyses, trained parameters or stored patient-level predictions. Do not describe this repository as reproducing every manuscript table by itself.

## Data and labels

Obtain PTB-XL version 1.0.3 through its official [PhysioNet release](https://physionet.org/content/ptb-xl/1.0.3/). The downloader and dataset are not bundled. The preprocessing accepts the extracted dataset root or its original ZIP, reads the 100-Hz physical-mV records and requires the standard twelve-lead order.

For the manuscript data release, the superclass-positive cohort has 21,388 records: 17,084 training (folds 1–8), 2,146 validation (fold 9), and 2,158 test (fold 10). Partitions have no patient overlap. The same cohort supports all three multilabel tasks:

| Task | Classes | Mapping |
|---|---:|---|
| `super` | 5 | NORM, MI, STTC, CD, HYP, in that order |
| `sub` | 23 | Sorted unique diagnostic subclasses in `scp_statements.csv` |
| `diag` | 44 | Sorted diagnostic SCP codes in `scp_statements.csv` |

Targets use diagnostic code presence, including likelihood-zero entries; they do not apply a maximum-confidence filter. The prepared protocol records actual cohort counts, mapping order and metadata hashes. Check that the observed counts match the intended dataset version. Derived manifests, patient IDs, labels and waveform caches remain local and are excluded from Git.

For seeds 42, 43 and 44, uniformly permute unique training patients and take nested prefixes of size `ceil(N*fraction)` for 1%, 10% and 100%. Every method uses the same subset for a given seed and fraction. Per-lead normalization is estimated on all training waveforms, including for low-label experiments; full validation labels remain available for selection. This is reduced training-label availability, not strict low-label access across every stage.

## Training and selection

| Setting | Full labels | 1% / 10% labels |
|---|---|---|
| Optimizer | AdamW | AdamW |
| Learning rate / weight decay | 0.001 / 0.0001 | same |
| Batch size | 128 | 128 |
| Epoch cap / early-stop patience | 20 / 6 | 100 / 20 |
| Scheduler | Cosine, minimum LR 0.00001 | same |
| Gradient norm clipping | 1.0 | 1.0 |
| Selection | Maximum fold-9 macro AUROC | same |
| Augmentation / pretraining | none / none | none / none |

CUDA uses bfloat16 autocast when supported; CPU and other CUDA hardware use float32. TF32 is enabled on CUDA. Hardware, PyTorch kernels and device-specific RNG behavior can change numerical results. The portable model's state-dict keys, initialization and forward computation were checked against the retained implementation; portability does not imply bitwise identical full retraining on every platform.

The full-model loss is final-logit BCE + 0.1 base-logit BCE + 0.05 active-expert BCE. The backbone control uses BCE only. Gate order in code is beat, rhythm, voltage, zero-correction. The beat expert is unavailable with fewer than two valid QRS candidates. Clinical intervals measured by CAREagent are downstream and are not classifier inputs.

`--epochs`, `--patience`, `--batch-size` and `--device` can be changed for debugging; such runs differ from the stated manuscript protocol. Training uses a fresh output directory and does not overwrite prior runs. The portable trainer does not resume interrupted optimizer states. The study queue skips completed runs; incomplete directories must be reviewed and given a fresh output location.

## Ablations and study queue

Variants are `full`, `backbone`, `no_beat`, `no_rhythm`, `no_explicit_voltage`, `no_interval`, `shared_gate`, and `generic_capacity`. No-explicit-voltage removes statistic inputs, not amplitude information already present in ECG waveforms. The generic control matches active capacity approximately and retains the original unused parameters for checkpoint compatibility.

Preview the queue before running:

```bash
python tools/run_study.py --data data/ptbxl --output runs --dry-run
```

Run training and evaluate each selected checkpoint once:

```bash
python tools/run_study.py --data data/ptbxl --output runs --device cuda --evaluate-test
```

This schedules 48 trainings: eight five-superclass variants at 100% labels, two methods at 1%/10%, and two methods at full labels on each of the 23- and 44-label tasks, for three seeds. Historical experiments reused six prior checkpoints; this portable queue retrains all 48 configurations because no weights are released. Reproduction cost and exact numbers may therefore differ from the historical study.

## Evaluation

Per-label F1 thresholds maximize validation F1 over 0.05–0.95 in 0.01 increments; first maximum wins. Labels absent from validation positives receive threshold 0.95. Thresholds stay fixed for test evaluation. The training command does not open test waveforms; the explicit evaluation command handles the selected checkpoint.

AUROC is defined only where both classes occur. Macro AUPRC uses that same eligible label set; F1 averages over all task labels. Per-label supports and Brier scores are also recorded. Model scores are uncalibrated. Test metric JSON and per-record prediction NPZ files are generated locally, not distributed. Across-seed sample standard deviation is a training-repeat statistic, not a patient-level confidence interval.

The manuscript's test evaluation is exploratory because test results were inspected during earlier research. The portable validation-only selection code does not turn the historical test set into a new untouched confirmation cohort.

## Source attribution

The waveform backbone is the retained PTB-XL benchmark Inception implementation, with relative imports and local compatibility helpers replacing fastai-v1 imports. It is not an original CARE architecture contribution. See `THIRD_PARTY_NOTICES.md` for citations and GPL license details.
