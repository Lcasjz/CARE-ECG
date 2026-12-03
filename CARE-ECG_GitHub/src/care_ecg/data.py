"""Prepare the official PTB-XL cohort and nested patient-level label subsets."""
import argparse, ast, io, math, tempfile, zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import wfdb
from .io import dump, sha256
from .peaks import detect

SUPER=['NORM','MI','STTC','CD','HYP']
LEADS=['I','II','III','AVR','AVL','AVF','V1','V2','V3','V4','V5','V6']

def make_targets(db,scp):
    diag=scp.loc[scp.diagnostic.eq(1)]
    classes={'super':SUPER,'sub':sorted(diag.diagnostic_subclass.unique().tolist()),'diag':sorted(diag.index.tolist())}
    codes=[ast.literal_eval(s) if isinstance(s,str) else s for s in db.scp_codes]
    targets={task:np.zeros((len(db),len(labels)),np.float32) for task,labels in classes.items()}
    lookups={task:{c:i for i,c in enumerate(labels)} for task,labels in classes.items()}
    for i,record in enumerate(codes):
        for code in record:  # Presence, including codes whose confidence is zero.
            if code not in diag.index:continue
            for task,label in [('super',diag.loc[code,'diagnostic_class']),('sub',diag.loc[code,'diagnostic_subclass']),('diag',code)]:
                targets[task][i,lookups[task][label]]=1
    return classes,targets

def patient_subsets(patient_ids,seed):
    order=np.random.default_rng(seed).permutation(np.unique(patient_ids))
    for fraction in (.01,.1,1.):
        chosen=order[:math.ceil(len(order)*fraction)]
        yield fraction,chosen,np.flatnonzero(np.isin(patient_ids,chosen))

def prepare(source,out):
    source=Path(source);out=Path(out)
    if (out/'protocol.json').exists():raise FileExistsError('Output already contains a prepared protocol; use a fresh directory.')
    out.mkdir(parents=True,exist_ok=True)
    archive=zipfile.ZipFile(source) if source.is_file() and zipfile.is_zipfile(source) else None
    if archive:
        names=[n for n in archive.namelist() if n=='ptbxl_database.csv' or n.endswith('/ptbxl_database.csv')]
        if len(names)!=1:raise ValueError('Expected one ptbxl_database.csv in archive')
        prefix=names[0][:-len('ptbxl_database.csv')]
        db_bytes=archive.read(names[0]);scp_bytes=archive.read(prefix+'scp_statements.csv')
    else:
        db_bytes=(source/'ptbxl_database.csv').read_bytes();scp_bytes=(source/'scp_statements.csv').read_bytes()
    db=pd.read_csv(io.BytesIO(db_bytes));scp=pd.read_csv(io.BytesIO(scp_bytes),index_col=0)
    classes,targets=make_targets(db,scp)
    keep=targets['super'].sum(1)>0
    db=db.loc[keep].reset_index(drop=True);targets={k:v[keep] for k,v in targets.items()}
    if not db.ecg_id.is_unique or db.patient_id.isna().any():raise ValueError('Invalid record/patient IDs')
    db['split']=np.where(db.strat_fold<=8,'train',np.where(db.strat_fold==9,'val','test'))
    if not db.strat_fold.between(1,10).all():raise ValueError('Expected official folds 1–10')
    patients={s:set(db.loc[db.split.eq(s),'patient_id']) for s in ('train','val','test')}
    for a,b in [('train','val'),('train','test'),('val','test')]:
        if patients[a]&patients[b]:raise ValueError('Patient overlap between official partitions')
    for k,c in enumerate(SUPER):db['label_'+c]=targets['super'][:,k].astype(int)
    db.to_csv(out/'manifest.csv',index=False);scp.to_csv(out/'scp_statements.csv')
    protocol=dict(dataset='PTB-XL',requested_version='1.0.3',task_classes=classes,frequency_hz=100,samples=1000,units='mV',
                  label_rule='Diagnostic SCP code presence, including confidence zero; same superclass-positive cohort for all tasks',
                  normalization='Lead mean/std from all training waveforms, including low-label experiments',
                  splits={},patient_overlap=0,seeds=[42,43,44],fractions=[.01,.1,1.])
    from hashlib import sha256 as digest
    protocol['metadata_sha256']=digest(db_bytes).hexdigest();protocol['scp_sha256']=digest(scp_bytes).hexdigest()
    total=np.zeros(12,np.float64);square=np.zeros(12,np.float64);train_samples=0
    with tempfile.TemporaryDirectory(prefix='care_ptbxl_') as td:
        for split in ('train','val','test'):
            idx=np.flatnonzero(db.split.eq(split).to_numpy());part=db.iloc[idx]
            if not len(part):raise ValueError('Each official partition must contain records')
            raw=np.lib.format.open_memmap(out/f'{split}_x.npy',mode='w+',dtype=np.float32,shape=(len(idx),12,1000))
            peaks=np.zeros((len(idx),24),np.int64);valid=np.zeros((len(idx),24),bool)
            for i,row in enumerate(part.itertuples()):
                rel=Path(row.filename_lr)
                if rel.is_absolute() or '..' in rel.parts:raise ValueError('Invalid waveform relative path')
                if archive:
                    record=Path(td)/rel.name
                    for ext in ('.dat','.hea'):record.with_suffix(ext).write_bytes(archive.read(prefix+row.filename_lr+ext))
                else:record=source/rel
                signal,fields=wfdb.rdsamp(str(record))
                if signal.shape!=(1000,12) or fields['fs']!=100 or [s.upper() for s in fields['sig_name']]!=LEADS or set(fields['units'])!={'mV'}:raise ValueError(f'Unexpected waveform format: {row.ecg_id}')
                if not np.isfinite(signal).all():raise ValueError(f'Nonfinite signal: {row.ecg_id}')
                raw[i]=signal.T;peaks[i],valid[i]=detect(raw[i])
                if split=='train':total+=signal.sum(0);square+=np.square(signal).sum(0);train_samples+=len(signal)
                if i%2000==0:print(f'{split}: {i}/{len(part)}',flush=True)
            raw.flush();del raw
            ids=part.ecg_id.to_numpy();np.save(out/f'{split}_ids.npy',ids)
            np.savez_compressed(out/f'{split}_beats.npz',peaks=peaks,valid=valid,ecg_id=ids)
            np.savez_compressed(out/f'{split}_labels.npz',ecg_id=ids,patient_id=part.patient_id.to_numpy(dtype=np.int64),**{k:v[idx] for k,v in targets.items()})
            protocol['splits'][split]=dict(records=len(part),patients=len(patients[split]))
    if archive:archive.close()
    mean=total/train_samples;std=np.sqrt(square/train_samples-mean**2)
    if not (std>0).all():raise ValueError('Invalid training standard deviation')
    np.savez(out/'normalization.npz',mean=mean.astype(np.float32),std=std.astype(np.float32))
    train=np.load(out/'train_labels.npz');protocol['subsets']=[]
    for seed in protocol['seeds']:
        for fraction,chosen,idx in patient_subsets(train['patient_id'],seed):
            name=f'subset_seed{seed}_{int(fraction*100)}pct.npz'
            np.savez_compressed(out/name,indices=idx,patient_id=chosen,ecg_id=train['ecg_id'][idx])
            protocol['subsets'].append(dict(seed=seed,fraction=fraction,patients=len(chosen),records=len(idx),file=name,sha256=sha256(out/name)))
    dump(out/'protocol.json',protocol)
    print('Prepared:',out,protocol['splits'],flush=True)

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True,help='Extracted PTB-XL root or original ZIP');p.add_argument('--output',default='data/ptbxl')
    a=p.parse_args();prepare(a.source,a.output)
if __name__=='__main__':main()
