"""Predict one physical-mV, 100-Hz, ten-second ECG using a local checkpoint."""
import argparse
import numpy as np
import torch
from .io import load_model,dump
from .peaks import detect

LEADS=['I','II','III','aVR','aVL','aVF','V1','V2','V3','V4','V5','V6']
def read_ecg(path):
    with np.load(path,allow_pickle=False) as f:
        signal=np.asarray(f['signal'],np.float32)
        if float(f['fs'])!=100 or str(f['units'].item())!='mV' or f['leads'].tolist()!=LEADS:raise ValueError('Expected 100 Hz, mV and standard ordered leads; use CAREagent for WFDB/resampling')
    if signal.shape!=(12,1000) or not np.isfinite(signal).all():raise ValueError('Expected finite [12,1000] waveform')
    return signal

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',required=True);p.add_argument('--model-dir',required=True);p.add_argument('--device',default='cpu');p.add_argument('--output',default='outputs/prediction.json')
    a=p.parse_args();torch.set_num_threads(2);model,info=load_model(a.model_dir,a.device);raw=read_ecg(a.input)
    mean=np.asarray(info['normalization']['mean'],np.float32);std=np.asarray(info['normalization']['std'],np.float32)
    peaks,valid=detect(raw)
    x=torch.as_tensor((raw-mean[:,None])/std[:,None],device=a.device)[None]
    with torch.inference_mode():scores=model(x,torch.as_tensor(peaks,device=a.device)[None],torch.as_tensor(valid,device=a.device)[None]).sigmoid().cpu().numpy()[0]
    rows=[dict(code=c,score=float(s),threshold=float(t),triggered=bool(s>=t)) for c,s,t in zip(info['classes'],scores,info['thresholds'])]
    dump(a.output,dict(predictions=rows,calibrated_disease_probabilities=False))
    print('Saved:',a.output)
if __name__=='__main__':main()
