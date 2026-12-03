"""Portable checkpoint metadata. No pretrained parameters are distributed."""
from pathlib import Path
import hashlib, json
import numpy as np
import torch
from .model import StudyCARE

def sha256(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for block in iter(lambda:f.read(4*1024*1024),b''): h.update(block)
    return h.hexdigest()

def dump(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf-8')

def load_model(folder,device='cpu'):
    folder=Path(folder);info=json.loads((folder/'model.json').read_text(encoding='utf-8'))
    checkpoint=Path(info['checkpoint'])
    if not checkpoint.is_absolute(): checkpoint=folder/checkpoint
    if sha256(checkpoint)!=info['checkpoint_sha256']: raise ValueError('Checkpoint SHA256 mismatch')
    classes=info['classes'];th=np.asarray(info['thresholds'],dtype=float)
    mean=np.asarray(info['normalization']['mean'],dtype=np.float32)
    std=np.asarray(info['normalization']['std'],dtype=np.float32)
    if th.shape!=(len(classes),) or not np.isfinite(th).all() or ((th<0)|(th>1)).any(): raise ValueError('Invalid thresholds')
    if mean.shape!=(12,) or std.shape!=(12,) or not np.isfinite(mean).all() or not np.isfinite(std).all() or (std<=0).any(): raise ValueError('Invalid training normalization')
    model=StudyCARE(info.get('variant','full'),len(classes),mean,std).to(device)
    model.load_state_dict(torch.load(checkpoint,map_location=device,weights_only=True),strict=True)
    if info.get('variant','full')!='backbone':
        np.testing.assert_array_equal(model.mean.cpu().numpy().reshape(12),mean)
        np.testing.assert_array_equal(model.std.cpu().numpy().reshape(12),std)
    model.eval()
    return model,info
