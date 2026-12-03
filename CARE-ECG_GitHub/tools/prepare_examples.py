"""Create existing CAREagent example cases from separately obtained PTB-XL."""
import argparse,json
from pathlib import Path
import numpy as np,pandas as pd,wfdb
from care_ecg.io import dump
ROOT=Path(__file__).resolve().parents[1]

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--source',required=True,help='Extracted PTB-XL root with records500/')
    a=p.parse_args();source=Path(a.source)
    db=pd.read_csv(source/'ptbxl_database.csv').set_index('ecg_id')
    entries=json.loads((ROOT/'configs/example_cases.json').read_text(encoding='utf-8'))
    target=ROOT/'CAREagent/demo_inputs';target.mkdir(exist_ok=True,parents=True)
    for e in entries:
        row=db.loc[e['ecg_id']];signal,fields=wfdb.rdsamp(str(source/row.filename_hr))
        if fields['fs']!=500 or signal.shape!=(5000,12) or set(fields['units'])!={'mV'}:raise ValueError('Unexpected format')
        np.savez_compressed(target/(e['id']+'.npz'),signal=signal.T.astype(np.float32),fs=np.asarray(500),leads=np.asarray(['I','II','III','aVR','aVL','aVF','V1','V2','V3','V4','V5','V6']),units=np.asarray('mV'))
        print('Created local case:',e['id'],e['ecg_id'])
    dump(ROOT/'CAREagent/demo_catalog.json',entries)

if __name__=='__main__':main()
