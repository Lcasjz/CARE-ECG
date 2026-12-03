"""Register an existing local checkpoint with its validation thresholds and normalization."""
import argparse,json
from pathlib import Path
import numpy as np
from care_ecg.io import dump,sha256,load_model

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--checkpoint',required=True)
    p.add_argument('--metrics',required=True,help='Existing metrics JSON with ordered classes and validation-fitted thresholds')
    p.add_argument('--normalization',required=True)
    p.add_argument('--output',default='artifacts/model')
    a=p.parse_args();checkpoint=Path(a.checkpoint).resolve()
    m=json.loads(Path(a.metrics).read_text(encoding='utf-8'))
    if 'thresholds' not in m or 'classes' not in m:raise ValueError('Classes and validation thresholds are required')
    if m.get('checkpoint_sha256') and m['checkpoint_sha256']!=sha256(checkpoint):raise ValueError('Checkpoint hash mismatch')
    norm=dict(np.load(a.normalization))
    metadata=dict(checkpoint=str(checkpoint),checkpoint_sha256=sha256(checkpoint),classes=m['classes'],thresholds=m['thresholds'],task=m.get('task','diag'),variant=m.get('variant','full'),seed=m.get('seed'),normalization={k:norm[k].tolist() for k in ('mean','std')},sampling_hz=100,samples=1000,units='mV')
    out=Path(a.output)
    if (out/'model.json').exists():raise FileExistsError('Use a fresh output directory')
    dump(out/'model.json',metadata)
    load_model(out)
    print('Registered local checkpoint; no weight file copied:',out/'model.json')

if __name__=='__main__':main()
