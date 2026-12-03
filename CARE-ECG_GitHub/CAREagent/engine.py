"""Frozen CARE inference + deterministic, auditable measurement tools."""
import os
os.environ.setdefault('OMP_NUM_THREADS','2')
os.environ.setdefault('MKL_NUM_THREADS','2')
from pathlib import Path
import hashlib
import importlib.util
import io
import json
import math
import re
import sys
import tempfile
import time
import warnings
import zipfile

import numpy as np
from scipy.io import loadmat
from scipy.signal import resample_poly
from policy import ZH,POLICY_VERSION,tool_plan,review,template_report,model_conclusion

ROOT=Path(__file__).resolve().parent
MODEL_DIR=Path(os.environ.get('CAREAGENT_MODEL_DIR',str(ROOT.parent/'artifacts/model'))).expanduser().resolve()
LEADS=['I','II','III','aVR','aVL','aVF','V1','V2','V3','V4','V5','V6']
MODEL_SEED=42


def digest(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def resample(x,fs,target):
    d=math.gcd(int(fs),target)
    return resample_poly(x,target//d,int(fs)//d,axis=1).astype(np.float32)


def canonical_leads(leads):
    mapping={x.upper():x for x in LEADS}
    names=[mapping.get(str(x).upper(),str(x)) for x in leads]
    if len(names)!=12 or set(names)!=set(LEADS):raise ValueError('需要明确标注的 12 个标准导联，缺失导联不会自动补齐。')
    return [names.index(x) for x in LEADS]


def decode_upload(files):
    """Never use #Dx or uploaded labels as diagnostic evidence."""
    if not files:raise ValueError('请选择 NPZ，或配对的 HEA + MAT/DAT 文件。')
    if len(files)>3:raise ValueError('每次只分析一条记录，最多上传 3 个配套文件。')
    if sum(len(v) for v in files.values())>24*1024*1024:raise ValueError('单条输入限制 24 MB。')
    npzs=[n for n in files if n.lower().endswith('.npz')]
    if npzs:
        if len(files)!=1:raise ValueError('NPZ 需单独上传。')
        with zipfile.ZipFile(io.BytesIO(files[npzs[0]])) as archive:
            if sum(info.file_size for info in archive.infolist())>64*1024*1024:raise ValueError('NPZ 解压后超过 64 MB，请仅保留单条波形。')
        with np.load(io.BytesIO(files[npzs[0]]),allow_pickle=False) as a:
            if not {'signal','fs','leads','units'}<=set(a.files):raise ValueError('NPZ 必须含 signal、fs、leads、units；signal 为 [12, samples]。')
            x=np.asarray(a['signal'],dtype=np.float64);fs=float(a['fs'].item());leads=a['leads'].tolist();units=a['units'].tolist()
        if x.ndim!=2 or x.shape[0]!=12:raise ValueError('signal 形状必须为 [12, samples]。')
        if isinstance(units,str):units=[units]*12
        scales={'mv':1.,'uv':.001,'µv':.001,'μv':.001,'v':1000.}
        if len(units)!=12 or any(str(u).lower() not in scales for u in units):raise ValueError('单位仅支持 mV、uV、V，且必须明确提供。')
        x=x*np.asarray([scales[str(u).lower()] for u in units])[:,None]
        x=x[canonical_leads(leads)]
    else:
        heads=[n for n in files if n.lower().endswith('.hea')]
        if len(heads)!=1:raise ValueError('需要一份 HEA 以及对应 MAT 或 DAT。')
        header=files[heads[0]].decode('utf8');lines=header.splitlines()
        if len(lines)<13:raise ValueError('HEA 信息不完整。')
        top=lines[0].split();fs=float(top[2]);spec=[l.split() for l in lines[1:13]]
        if int(top[1])!=12:raise ValueError('当前原型需要 12 导联。')
        mats=[n for n in files if n.lower().endswith('.mat')]
        if mats:
            if len(mats)!=1:raise ValueError('只允许一份 MAT。')
            raw=loadmat(io.BytesIO(files[mats[0]]))['val']
            if raw.ndim!=2 or raw.shape[0]!=12:raise ValueError('MAT 的 val 必须为 [12, samples]。')
            physical=[]
            for j,s in enumerate(spec):
                gain=re.fullmatch(r'([\d.]+)(?:\(([-\d.]+)\))?/([^ ]+)',s[2])
                if gain is None or gain.group(3).lower()!='mv' or float(gain.group(1))<=0:raise ValueError('MAT 需要有效的 mV 增益。')
                baseline=float(gain.group(2) or s[4]);physical.append((raw[j].astype(float)-baseline)/float(gain.group(1)))
            x=np.stack(physical)[canonical_leads([s[-1] for s in spec])]
        else:
            import wfdb
            # Only allow sibling signal files, never paths or arbitrary server files.
            record=top[0]
            if not re.fullmatch(r'[A-Za-z0-9_-]+',record):raise ValueError('记录名称需为字母、数字、下划线或连字符。')
            signal_files={s[0] for s in spec}
            for name in signal_files:
                if Path(name).name!=name or '/' in name or '\\' in name or not name.lower().endswith('.dat'):raise ValueError('仅接受同目录 DAT，不接受 HEA 中的路径。')
                if name not in files:raise ValueError('缺少 HEA 引用的 DAT 文件。')
            if int(float(top[3]))*12>12*2000*60:raise ValueError('请先裁剪至不超过 60 秒。')
            with tempfile.TemporaryDirectory(prefix='careagent_') as td:
                folder=Path(td);(folder/(record+'.hea')).write_text(header,encoding='utf8')
                for name in signal_files:(folder/name).write_bytes(files[name])
                samples,fields=wfdb.rdsamp(str(folder/record),sampto=int(fs*10))
            scales={'mv':1.,'uv':.001,'µv':.001,'μv':.001,'v':1000.}
            if any(str(u).lower() not in scales for u in fields['units']):raise ValueError('无法确定 DAT 物理单位。')
            x=(samples*np.asarray([scales[str(u).lower()] for u in fields['units']])).T
            x=x[canonical_leads(fields['sig_name'])]
    if not np.isfinite(fs) or fs!=int(fs) or not 100<=fs<=2000:raise ValueError('采样率需为 100–2000 Hz 的整数。')
    if x.shape[1]<fs*10:raise ValueError('需要至少 10 秒波形，不会用补零替代缺失时长。')
    if x.shape[1]>fs*60:raise ValueError('单条输入请裁剪至不超过 60 秒。')
    if not np.isfinite(x[:,:int(fs*10)]).all():raise ValueError('输入含 NaN/Inf，请检查缺失数据。')
    x=x[:,:int(fs*10)].astype(np.float32)
    if abs(x).max()>100:raise ValueError('振幅超过 100 mV，请核实物理单位。')
    return x,int(fs),dict(origin='uploaded_waveform',diagnostic_labels_ignored=True)


def quality_check(x,fs):
    rows=[];freq=np.fft.rfftfreq(x.shape[1],1/fs)
    for name,lead in zip(LEADS,x):
        centered=lead-lead.mean();power=abs(np.fft.rfft(centered))**2
        den=float(power[(freq>=.5)&(freq<=min(100,fs/2))].sum())+1e-12
        high=float(power[(freq>40)&(freq<=min(100,fs/2))].sum()/den)
        baseline=float(power[(freq>0)&(freq<.5)].sum()/(power.sum()+1e-12))
        std=float(np.std(lead));flat=float(np.mean(abs(np.diff(lead))<1e-6));flags=[]
        if std<.005 or flat>.98:flags.append('低幅 / 近乎平直，检查导联连接')
        if np.max(abs(lead))>10:flags.append('振幅偏大，检查单位、伪差和真实高电压')
        if fs>=200 and high>.35:flags.append('高频能量比例偏高')
        if baseline>.60:flags.append('低频漂移能量比例偏高')
        rows.append(dict(lead=name,std_mv=std,high_frequency_ratio=high,baseline_ratio=baseline,flat_fraction=flat,flags=flags,evidence_id='quality-'+name))
    return dict(leads=rows,flagged_count=sum(bool(r['flags']) for r in rows),
        method='固定启发式质量筛查；阈值未作临床验证；高频能量仅在输入采样率至少200Hz时标记。',evidence_id='quality-summary')


def measure_lead(x,lead):
    import neurokit2 as nk
    item=dict(lead=lead,heart_rate_bpm=None,pr_ms=None,qrs_ms=None,qt_ms=None,valid_qrs_beats=0,r_count=0,
        boundaries=[],error=None,orientation_inverted=False,evidence_id='interval-'+lead,
        method='NeuroKit2 prominence；500Hz；QRS/basepoint 搜索上限250ms；至少3个40–250ms有效QRS取中位数；自动单导联估计，未获专家确认。')
    signal=np.asarray(x[LEADS.index(lead)],float)
    try:
        if np.std(signal)<.005:raise ValueError('导联近乎平直，跳过自动边界')
        with warnings.catch_warnings():
            warnings.simplefilter('ignore')
            clean=nk.ecg_clean(signal,sampling_rate=500)
            if lead in ['V1','V6'] and abs(np.percentile(clean,1))>abs(np.percentile(clean,99)):
                clean=-clean;item['orientation_inverted']=True
            _,peaks=nk.ecg_peaks(clean,sampling_rate=500);r=np.asarray(peaks['ECG_R_Peaks'],int);item['r_count']=len(r)
            rr=np.diff(r)*2;rr=rr[(rr>=250)&(rr<=2500)]
            if len(rr):item['heart_rate_bpm']=float(60000/np.median(rr))
            if len(r)<3:raise ValueError('少于3个候选R峰')
            _,w=nk.ecg_delineate(clean,r,sampling_rate=500,method='prominence',max_qrs_interval=250,max_r_basepoint_interval=250)
        on=np.asarray(w['ECG_R_Onsets'],float);off=np.asarray(w['ECG_R_Offsets'],float)
        pon=np.asarray(w.get('ECG_P_Onsets',np.full(len(on),np.nan)),float);toff=np.asarray(w.get('ECG_T_Offsets',np.full(len(on),np.nan)),float)
        duration=(off-on)*2;valid=np.isfinite(duration)&(duration>=40)&(duration<=250)
        item['valid_qrs_beats']=int(valid.sum())
        if valid.sum()>=3:item['qrs_ms']=float(np.median(duration[valid]))
        for field,values,lo,hi in [('pr_ms',(on-pon)*2,60,400),('qt_ms',(toff-on)*2,180,750)]:
            good=values[np.isfinite(values)&(values>=lo)&(values<=hi)]
            if len(good)>=3:item[field]=float(np.median(good))
        item['boundaries']=[dict(onset_s=float(a/500),offset_s=float(b/500)) for a,b,v in zip(on,off,valid) if v]
        if item['qrs_ms'] is None:item['error']='少于3个有效QRS，时限不可用'
    except Exception as exc:item['error']=str(exc)[:180]
    return item


def measure_voltage(x,ii):
    voltage=[]
    for b in ii['boundaries']:
        a=int(round(b['onset_s']*500));end=int(round(b['offset_s']*500))
        if a<30 or end>=x.shape[1]:continue
        baseline=np.median(x[:,a-20:a-5],axis=1);seg=x[:,a:end+1]-baseline[:,None]
        voltage.append((np.maximum(seg.max(1),0),np.maximum(-seg.min(1),0)))
    if not voltage:return dict(sokolow_lyon_mv=None,cornell_mv=None,valid_beats=0,evidence_id='voltage-summary')
    rv=np.median([v[0] for v in voltage],axis=0);sv=np.median([v[1] for v in voltage],axis=0)
    return dict(sokolow_lyon_mv=float(sv[6]+max(rv[10],rv[11])),cornell_mv=float(rv[4]+sv[8]),valid_beats=len(voltage),evidence_id='voltage-summary',
        method='II导联自动QRS窗口内、相对QRS前基线的电压极值中位数；不单独用于肥厚确诊。')


class Engine:
    def __init__(self):
        self.model=None
        self.model_meta=dict(name='CARE-ECG',available=False,status='Configure CAREAGENT_MODEL_DIR with a trained model. / 请配置已训练的 CARE 模型目录。')
        path=MODEL_DIR/'model.json'
        if path.exists():
            info=json.loads(path.read_text(encoding='utf-8'))
            self.model_meta.update(available=True,seed=info.get('seed'),checkpoint_sha256=info.get('checkpoint_sha256'),status='Local checkpoint configured; verified on first inference')

    def load(self):
        if self.model is not None:return
        if not (MODEL_DIR/'model.json').exists():
            raise ValueError('CARE model is not configured. Train the 44-label model or attach a local checkpoint; see docs/WEB_APP.md. / 尚未配置 CARE 模型，请参阅使用说明。')
        import torch
        from care_ecg.io import load_model
        from care_ecg import peaks as detector
        torch.set_num_threads(2)
        try:torch.set_num_interop_threads(2)
        except RuntimeError:pass
        torch.backends.mha.set_fastpath_enabled(False)
        self.device='cuda' if torch.cuda.is_available() else 'cpu'
        model,info=load_model(MODEL_DIR,self.device)
        if len(info['classes'])!=44 or info.get('task')!='diag' or info.get('variant')!='full':
            raise ValueError('The current CAREagent workspace requires the full 44-label CARE model.')
        self.info=info;self.classes=info['classes'];self.thresholds=info['thresholds']
        self.norm={k:np.asarray(info['normalization'][k],dtype=np.float32) for k in ('mean','std')}
        self.detector=detector
        self.model_meta=dict(name='CARE-ECG · 44-label frozen model',available=True,seed=info.get('seed'),checkpoint_sha256=info['checkpoint_sha256'],source='PTB-XL; thresholds fitted on source validation data')
        self.model=model

    def predict(self,raw,fs):
        import torch
        self.load();raw100=resample(raw,fs,100);peaks,valid=self.detector.detect(raw100)
        x=torch.as_tensor((raw100-self.norm['mean'][:,None])/self.norm['std'][:,None],device=self.device)[None]
        pk=torch.as_tensor(peaks,device=self.device)[None];v=torch.as_tensor(valid,device=self.device)[None]
        with torch.inference_mode():
            if self.device=='cuda':
                with torch.autocast('cuda',dtype=torch.bfloat16):logits=self.model(x,pk,v)
            else:logits=self.model(x,pk,v)
            p=logits.float().sigmoid().cpu().numpy()[0]
        assert np.isfinite(p).all()
        return [dict(code=c,name=ZH.get(c,c),score=float(s),threshold=float(t),triggered=bool(s>=t),evidence_id='prediction-'+c) for c,s,t in zip(self.classes,p,self.thresholds)]

    def analyze(self,raw,fs,origin,progress=lambda *args:None):
        started=time.perf_counter();trace=[]
        def log(tool,reason,details=None):
            entry=dict(index=len(trace)+1,tool=tool,reason=reason,details=details or {},elapsed_seconds=round(time.perf_counter()-started,3))
            trace.append(entry);progress(tool,reason)
        log('input_validation','检查导联、物理单位和长度；只分析前10秒，不读取诊断标签。')
        quality=quality_check(raw,fs);log('quality_screen','检查各导联的平直、振幅及频谱筛查标记。',dict(flagged_leads=quality['flagged_count']))
        predictions=self.predict(raw,fs);log('care_inference','调用配置的CARE权重及源验证阈值，保存全部44标签输出。')
        prediction_sha=hashlib.sha256(json.dumps(predictions,sort_keys=True).encode()).hexdigest()
        plan=tool_plan(predictions,quality);measurements=dict(intervals={})
        raw500=resample(raw,fs,500)
        for task in plan:
            if task['tool']=='measure_intervals':
                for lead in task['leads']:measurements['intervals'][lead]=measure_lead(raw500,lead)
            elif task['tool']=='measure_voltage':measurements['voltage']=measure_voltage(raw500,measurements['intervals']['II'])
            log(task['tool'],task['reason'],dict(leads=task['leads']))
        review_items=review(predictions,quality,measurements);log('evidence_review','依据固定原型规则生成待复核事项；不修改模型输出。')
        result=dict(model=self.model_meta,policy_version=POLICY_VERSION,input=dict(sampling_hz=fs,duration_seconds=10,units='mV',leads=LEADS,**origin),
            predictions=predictions,prediction_sha256=prediction_sha,quality=quality,measurements=measurements,plan=plan,review_items=review_items,
            trace=trace,report_mode='deterministic_template',llm_status='尚未调用',llm_report=None,
            waveform=dict(fs=fs,signal=raw.tolist()),
            interpretation='CARE候选标签、工具自动测量、Agent复核提示分别展示。分数不是经临床校准的患病概率；规则与自动测量待验证。')
        result['conclusion']=model_conclusion(result)
        result['report']=template_report(result)
        assert hashlib.sha256(json.dumps(result['predictions'],sort_keys=True).encode()).hexdigest()==prediction_sha
        log('report_template','生成逐项引用证据ID的报告，保留所有阈值触发标签。')
        result['elapsed_seconds']=round(time.perf_counter()-started,2)
        return result
