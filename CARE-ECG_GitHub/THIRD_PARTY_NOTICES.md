# Third-party source notices

The Inception backbone and convolution helpers under `src/care_ecg/backbones/`
are derived from `code/models/inception1d.py` and `basic_conv1d.py` in:
https://github.com/helme/ecg_ptbxl_benchmarking

The upstream snapshot is licensed under GNU GPL version 3; its license is
preserved in `LICENSE` and `src/care_ecg/backbones/LICENSE`. The combined source
distribution uses GPL-3.0. Adaptations on 2026-12-03 replace fastai-v1 imports
with relative imports and a minimal PyTorch compatibility layer. The backbone
architecture is retained; it is not an original CARE contribution.

Please cite Strodthoff et al., *Deep Learning for ECG Analysis: Benchmarks and
Insights from PTB-XL*, IEEE JBHI, 2021, DOI: 10.1109/JBHI.2020.3022989, and
Fawaz et al., *InceptionTime: Finding AlexNet for Time Series Classification*,
Data Mining and Knowledge Discovery, 2020, DOI: 10.1007/s10618-020-00710-y.

PTB-XL data, pretrained CARE parameters and Qwen model files are not included.
Obtain datasets and optional language models separately and follow their terms.
Python dependencies retain their own licenses.
