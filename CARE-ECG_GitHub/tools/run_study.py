"""Queue 48 CARE task/ablation/label-fraction runs without hidden checkpoint reuse."""
import argparse,subprocess,sys
from pathlib import Path

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--data',default='data/ptbxl');p.add_argument('--output',default='runs')
    p.add_argument('--seeds',nargs='+',type=int,choices=[42,43,44],default=[42,43,44])
    p.add_argument('--device',default='auto');p.add_argument('--dry-run',action='store_true')
    p.add_argument('--evaluate-test',action='store_true',help='Evaluate each selected checkpoint once; never select on test scores')
    a=p.parse_args();plan=[]
    for seed in a.seeds:
        plan += [('super',v,1.,seed) for v in ['full','backbone','no_beat','no_rhythm','no_explicit_voltage','no_interval','shared_gate','generic_capacity']]
        plan += [('super',v,f,seed) for f in [.01,.1] for v in ['full','backbone']]
        plan += [(t,v,1.,seed) for t in ['sub','diag'] for v in ['full','backbone']]
    print('Runs:',len(plan),flush=True)
    for task,variant,fraction,seed in plan:
        out=Path(a.output)/f'{task}_{variant}_{int(fraction*100)}pct_seed{seed}'
        cmd=[sys.executable,'-m','care_ecg.train','--data',a.data,'--output',str(out),'--task',task,'--variant',variant,'--fraction',str(fraction),'--seed',str(seed),'--device',a.device]
        print(subprocess.list2cmdline(cmd),flush=True)
        if not a.dry_run:
            if not (out/'model.json').exists():subprocess.run(cmd,check=True)
            if a.evaluate_test and not (out/'test/metrics.json').exists():
                device=a.device
                if device=='auto':
                    import torch
                    device='cuda' if torch.cuda.is_available() else 'cpu'
                subprocess.run([sys.executable,'-m','care_ecg.evaluate','--data',a.data,'--model-dir',str(out),'--device',device,'--output',str(out/'test')],check=True)

if __name__=='__main__':main()
