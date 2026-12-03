"""Train one CARE task/control using validation-only model selection."""
import argparse, contextlib, math, random, time
from pathlib import Path
import numpy as np
import pandas as pd
import torch
from .model import StudyCARE, VARIANTS, objective
from .io import dump, sha256
from .metrics import metrics, thresholds

TASK_WIDTH={'super':5,'sub':23,'diag':44}

def amp(device):
    return torch.autocast('cuda',dtype=torch.bfloat16) if device.type=='cuda' and torch.cuda.is_bf16_supported() else contextlib.nullcontext()

def arrays(data,split):
    data=Path(data)
    labels=np.load(data/f'{split}_labels.npz');beats=np.load(data/f'{split}_beats.npz')
    ids=np.load(data/f'{split}_ids.npy')
    np.testing.assert_array_equal(ids,labels['ecg_id']);np.testing.assert_array_equal(ids,beats['ecg_id'])
    return np.load(data/f'{split}_x.npy',mmap_mode='r'),dict(labels),dict(beats)

def batch_tensors(raw,beats,idx,norm,device):
    x=(np.asarray(raw[idx])-norm['mean'][None,:,None])/norm['std'][None,:,None]
    return (torch.as_tensor(x,device=device),torch.as_tensor(beats['peaks'][idx],device=device),torch.as_tensor(beats['valid'][idx],device=device))

@torch.inference_mode()
def predict(model,raw,beats,norm,device,batch_size=128):
    model.eval();out=[]
    for start in range(0,len(raw),batch_size):
        with amp(device):z=model(*batch_tensors(raw,beats,slice(start,start+batch_size),norm,device))
        out.append(z.float().sigmoid().cpu().numpy())
    return np.concatenate(out)

def main():
    import json
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',default='data/ptbxl');p.add_argument('--output',required=True)
    p.add_argument('--task',choices=TASK_WIDTH,default='super');p.add_argument('--variant',choices=VARIANTS,default='full')
    p.add_argument('--fraction',type=float,choices=[.01,.1,1.],default=1.);p.add_argument('--seed',type=int,choices=[42,43,44],default=42)
    p.add_argument('--device',default='auto');p.add_argument('--epochs',type=int);p.add_argument('--patience',type=int);p.add_argument('--batch-size',type=int,default=128)
    a=p.parse_args()
    if a.batch_size<2:raise ValueError('Batch size must be >=2 for batch normalization')
    out=Path(a.output);out.mkdir(parents=True,exist_ok=True)
    if (out/'config.json').exists() or (out/'best.pt').exists():raise FileExistsError('Use a fresh run directory; existing runs are never overwritten')
    device=torch.device(('cuda' if torch.cuda.is_available() else 'cpu') if a.device=='auto' else a.device)
    torch.set_num_threads(2);torch.backends.mha.set_fastpath_enabled(False);torch.backends.cudnn.benchmark=False
    if device.type=='cuda':torch.backends.cuda.matmul.allow_tf32=True
    random.seed(a.seed);np.random.seed(a.seed);torch.manual_seed(a.seed)
    if device.type=='cuda':torch.cuda.manual_seed_all(a.seed)
    data=Path(a.data);protocol=json.loads((data/'protocol.json').read_text(encoding='utf-8'))
    classes=protocol['task_classes'][a.task]
    if len(classes)!=TASK_WIDTH[a.task]:raise ValueError('Unexpected PTB-XL task width')
    norm=dict(np.load(data/'normalization.npz'))
    tx,ty,tb=arrays(data,'train');vx,vy,vb=arrays(data,'val')
    subset_path=data/f'subset_seed{a.seed}_{int(a.fraction*100)}pct.npz';subset=np.load(subset_path);indices=subset['indices']
    np.testing.assert_array_equal(ty['ecg_id'][indices],subset['ecg_id'])
    if len(indices)<2:raise ValueError('Not enough training records')
    epochs=a.epochs if a.epochs is not None else (100 if a.fraction<1 else 20)
    patience=a.patience if a.patience is not None else (20 if a.fraction<1 else 6)
    if epochs<1 or patience<1:raise ValueError('Epochs and patience must be positive')
    config=vars(a)|dict(epochs=epochs,patience=patience,device=str(device),classes=classes,train_records=len(indices),train_patients=len(subset['patient_id']),subset_sha256=sha256(subset_path),selection='Validation macro AUROC; thresholds fitted only on validation',lr=.001,weight_decay=.0001,normalization='All training waveforms',augmentation='none')
    dump(out/'config.json',config)
    model=StudyCARE(a.variant,len(classes),norm['mean'],norm['std']).to(device)
    optimizer=torch.optim.AdamW(model.parameters(),lr=.001,weight_decay=.0001)
    scheduler=torch.optim.lr_scheduler.CosineAnnealingLR(optimizer,T_max=epochs,eta_min=1e-5)
    best=-math.inf;stale=0;history=[];best_epoch=0
    for epoch in range(1,epochs+1):
        if stale>=patience:break
        started=time.perf_counter();model.train();loss_sum=0
        order=torch.randperm(len(indices),device=device).cpu().numpy();batches=list(np.array_split(order,range(a.batch_size,len(order),a.batch_size)))
        if len(batches)>1 and len(batches[-1])==1:batches[-2]=np.concatenate([batches[-2],batches[-1]]);batches.pop()
        for chosen in batches:
            idx=indices[chosen];optimizer.zero_grad(set_to_none=True)
            y=torch.as_tensor(ty[a.task][idx],device=device)
            with amp(device):
                logits,aux=model(*batch_tensors(tx,tb,idx,norm,device),return_aux=True)
                loss=objective(logits,y,aux,a.variant)
            if not torch.isfinite(loss):raise FloatingPointError('Nonfinite training loss')
            loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.,error_if_nonfinite=True);optimizer.step()
            loss_sum+=float(loss.detach())*len(idx)
        vp=predict(model,vx,vb,norm,device,a.batch_size);vm=metrics(vy[a.task],vp,classes);scheduler.step()
        if vm['macro_auroc']>best:
            best=vm['macro_auroc'];best_epoch=epoch;stale=0
            torch.save({k:v.detach().cpu() for k,v in model.state_dict().items()},out/'best.pt')
        else:stale+=1
        history.append(dict(epoch=epoch,train_loss=loss_sum/len(indices),val_auroc=vm['macro_auroc'],val_auprc=vm['macro_auprc'],seconds=time.perf_counter()-started))
        pd.DataFrame(history).to_csv(out/'history.csv',index=False)
        print(f'epoch={epoch}/{epochs} val_AUROC={vm["macro_auroc"]:.6f}',flush=True)
    model.load_state_dict(torch.load(out/'best.pt',map_location=device,weights_only=True))
    vp=predict(model,vx,vb,norm,device,a.batch_size);threshold=thresholds(vy[a.task],vp)
    info=dict(checkpoint='best.pt',checkpoint_sha256=sha256(out/'best.pt'),task=a.task,variant=a.variant,classes=classes,thresholds=threshold,
              seed=a.seed,fraction=a.fraction,best_epoch=best_epoch,normalization={k:norm[k].tolist() for k in ('mean','std')},sampling_hz=100,samples=1000,units='mV')
    dump(out/'model.json',info);dump(out/'validation_metrics.json',metrics(vy[a.task],vp,classes,threshold))
    np.savez_compressed(out/'validation_predictions.npz',p=vp,y=vy[a.task],ecg_id=vy['ecg_id'])
    print('Saved local checkpoint and deployment metadata:',out,flush=True)
if __name__=='__main__':main()
