"""Validation-fitted per-label thresholds and multilabel evaluation."""
import numpy as np
from sklearn.metrics import average_precision_score, f1_score, roc_auc_score

def thresholds(y, p):
    grid = np.linspace(.05, .95, 91)
    return [float(grid[np.argmax([f1_score(y[:, k], p[:, k] >= t, zero_division=0)
                                  for t in grid])]) if y[:, k].any() else .95
            for k in range(y.shape[1])]


def metrics(y, p, classes, threshold=None):
    assert y.shape == p.shape and np.isfinite(p).all()
    threshold = np.full(y.shape[1], .5) if threshold is None else np.asarray(threshold)
    per = {}
    for k, c in enumerate(classes):
        pos = int(y[:, k].sum())
        eligible = 0 < pos < len(y)
        per[c] = dict(positives=pos, negatives=len(y)-pos,
                      auroc=float(roc_auc_score(y[:, k], p[:, k])) if eligible else None,
                      auprc=float(average_precision_score(y[:, k], p[:, k])) if pos else None,
                      f1=float(f1_score(y[:, k], p[:, k] >= threshold[k], zero_division=0)),
                      brier=float(np.mean((p[:, k] - y[:, k])**2)))
    # AUROC/AUPRC use identical eligible labels within a task, across all models.
    eligible = [v for v in per.values() if v['auroc'] is not None]
    return dict(macro_auroc=float(np.mean([v['auroc'] for v in eligible])),
                macro_auprc=float(np.mean([v['auprc'] for v in eligible])),
                macro_f1=float(np.mean([v['f1'] for v in per.values()])),
                auroc_eligible_labels=len(eligible), total_labels=len(classes), per_class=per)

