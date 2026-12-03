"""Evaluate a selected checkpoint without refitting its validation thresholds."""
import argparse
from pathlib import Path
import numpy as np
import torch
from .io import load_model,dump
from .train import arrays,predict
from .metrics import metrics

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--data',default='data/ptbxl');p.add_argument('--model-dir',required=True)
    p.add_argument('--split',choices=['val','test'],default='test');p.add_argument('--device',default='cpu');p.add_argument('--output',required=True)
    a=p.parse_args();torch.set_num_threads(2);model,info=load_model(a.model_dir,a.device)
    raw,labels,beats=arrays(a.data,a.split)
    norm={k:np.asarray(v,dtype=np.float32) for k,v in info['normalization'].items()}
    prediction=predict(model,raw,beats,norm,torch.device(a.device))
    out=Path(a.output);out.mkdir(exist_ok=True,parents=True)
    scores=metrics(labels[info['task']],prediction,info['classes'],info['thresholds'])
    dump(out/'metrics.json',dict(split=a.split,task=info['task'],seed=info.get('seed'),variant=info['variant'],checkpoint_sha256=info['checkpoint_sha256'],scores=scores))
    np.savez_compressed(out/'predictions.npz',p=prediction,y=labels[info['task']],ecg_id=labels['ecg_id'],patient_id=labels['patient_id'])
    print({k:v for k,v in scores.items() if k!='per_class'})
if __name__=='__main__':main()
