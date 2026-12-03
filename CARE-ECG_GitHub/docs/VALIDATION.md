# Release validation, 2026-12-03

Checks performed while preparing this source release:

- Editable package installation and command-line entry points in the existing research environment.
- Exact state-dict initialization and CPU forward agreement with the retained implementation for 5/23/44 labels across all eight model variants (24 configurations).
- Exact lead-II candidate detection and exact CPU predictions from the retained 44-label checkpoint on four records. The checkpoint was used locally and was not copied into this repository.
- Full label-array agreement with the retained PTB-XL superclass, subclass and diagnostic targets in train, validation and test partitions.
- Synthetic WFDB cohort preparation from an extracted directory and ZIP, with identical output arrays, labels and candidates.
- One CPU training epoch on a small synthetic 44-label task, validation threshold selection, selected-checkpoint test evaluation and single-record prediction. This verifies execution, not diagnostic performance or full-study retraining.
- Thirteen automated contract tests, including head widths, gate masks, padding invariance, all control backward passes, checkpoint integrity, patient subsets, zero-confidence label inclusion, missing-label metrics, upload units/lead order, evidence validation and bilingual questionnaire immutability.
- Local HTTP and real-browser checks: interface startup without weights, explicit analysis failure when weights are missing, visible upload controls and English language switching.
- Local retained-checkpoint HTTP check: 44-label inference, the selected CRBBB example, Chinese/English result switching, questionnaire storage and HTML/JSON export without changing prediction hashes. No language-model service is needed for these reports.

Core environment used: Python 3.10, PyTorch 2.7.1+cu118, NumPy 1.26.4, SciPy 1.15.3, pandas 2.3.3, scikit-learn 1.7.2, WFDB 4.3.1, NeuroKit2 0.3.0 and requests 2.32.5. These checks used existing installed dependencies; a new machine must install its appropriate PyTorch/dependency builds. Optional fresh Qwen downloads and all hardware/server combinations were not revalidated during packaging.

Run the bundled tests with:

```bash
python -m unittest discover -s tests -v
```

This source release is not a new clinical validation study and contains no pretrained parameter files or ECG records.
