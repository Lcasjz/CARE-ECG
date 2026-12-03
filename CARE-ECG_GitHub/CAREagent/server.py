"""Local-only CAREagent server. Standard library HTTP, no external web assets."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime,timezone
import base64
import html
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import secrets
import threading
import traceback
import urllib.parse
import uuid

import numpy as np
from engine import Engine,ROOT,LEADS,decode_upload
from report_model import public_status,create_report,create_chat
from questionnaires import schema as questionnaire_schema, save_answers as save_questionnaire, appendix as questionnaire_appendix
from localization import localized_result

ENGINE=Engine();JOBS={};LOCK=threading.Lock();INFERENCE_LOCK=threading.Lock();MODEL_LOCK=threading.Lock();POOL=ThreadPoolExecutor(max_workers=2)
PORT=int(os.environ.get('CAREAGENT_PORT','8765'))
SESSION_TOKEN=secrets.token_urlsafe(32)


def save_job(jobid,**values):
    with LOCK:JOBS[jobid].update(values)


def execute(jobid,request):
    try:
        with INFERENCE_LOCK:
            save_job(jobid,state='running',stage='正在读取波形')
            if request.get('demo'):
                x,fs,origin=demo_record(request['demo'])
            else:
                files={}
                items=request.get('files',[])
                if not isinstance(items,list) or not 1<=len(items)<=3:raise ValueError('请选择配套波形文件。')
                for item in items:
                    name=item['name']
                    if name!=Path(name).name or '/' in name or '\\' in name or name in files:raise ValueError('文件名无效或重复。')
                    files[name]=base64.b64decode(item['data'],validate=True)
                x,fs,origin=decode_upload(files)
            result=ENGINE.analyze(x,fs,origin,lambda tool,reason:save_job(jobid,stage=reason,current_tool=tool))
            result['case_id']=jobid;result['created_utc']=datetime.now(timezone.utc).isoformat()
            save_job(jobid,state='complete',stage='分析完成',result=result)
    except Exception as exc:
        traceback.print_exc();save_job(jobid,state='failed',stage='分析未完成',error=str(exc)[:300])


def execute_llm(jobid):
    try:
        with LOCK:result=JOBS[jobid]['result']
        old=result['prediction_sha256']
        with MODEL_LOCK:report=create_report(result)
        assert result['prediction_sha256']==old
        with LOCK:
            result['llm_report']=report;result['report_mode']=report['mode'];result['llm_status']='已完成本地模型证据编排'
            JOBS[jobid]['llm_state']='complete'
    except Exception as exc:
        with LOCK:
            JOBS[jobid]['result']['llm_status']='本地模型未完成：'+str(exc)[:180]
            JOBS[jobid]['llm_state']='failed'


def execute_chat(jobid,question,lang='zh'):
    try:
        with LOCK:
            job=JOBS[jobid];result=job['result'];history=list(job.get('chat_messages',[]))
        before=json.dumps(result['predictions'],sort_keys=True)
        with MODEL_LOCK:reply=create_chat(result,history,question,lang=lang)
        assert json.dumps(result['predictions'],sort_keys=True)==before
        with LOCK:
            job=JOBS[jobid]
            job.setdefault('chat_messages',[]).extend([
                dict(role='user',content=question,language=lang),
                dict(role='assistant',content=reply['answer'],language=lang,evidence_ids=reply['evidence_ids'],model=reply['model'])])
            job['chat_messages']=job['chat_messages'][-40:]
            job['chat_state']='complete';job.pop('chat_error',None);job.pop('chat_pending',None)
    except Exception as exc:
        with LOCK:
            if jobid in JOBS:
                JOBS[jobid]['chat_state']='failed';JOBS[jobid]['chat_error']='暂时无法回答，请重试。'
        # Do not log question, answer or evidence.


def demos():
    config=ROOT/'demo_catalog.json'
    entries=json.loads(config.read_text(encoding='utf8')) if config.exists() else []
    return [e for e in entries if (ROOT/'demo_inputs'/(e['id']+'.npz')).is_file()]


def demo_record(key):
    entry=next((x for x in demos() if x['id']==key),None)
    if entry is None:raise ValueError('未知示例')
    path=ROOT/'demo_inputs'/(entry['id']+'.npz')
    raw,fs,_=decode_upload({path.name:path.read_bytes()})
    return raw,fs,dict(origin='local_example',diagnostic_labels_ignored=True)



def report_text(result,lang='zh'):
    if lang=='zh':
        base=result.get('llm_report',{}).get('text') if result.get('llm_report') else result['report']
        extra=questionnaire_appendix(result,'zh')
        return base+('\n\n'+extra if extra else '')
    result=localized_result(result,'en')
    c=result.get('conclusion',{})
    names=result['prediction_names']
    title={'normal_pattern':'Normal-pattern prompt','abnormal':'Abnormal-pattern prompt','conflicting':'Conflicting normal and abnormal prompts','indeterminate':'No definitive classification'} .get(c.get('status'),'No definitive classification')
    lines=['CAREagent ECG assisted interpretation report','',title,c.get('summary',''),
           'Recommendation: Review the complete ECG and clinical context with a clinician.',
           'Model scores are displayed percentages, not calibrated disease probabilities.']
    for p in c.get('findings',[]): lines.append(f"- {p['code']} {names.get(p['code'],p['code'])}: model score {p['score_percent']:.2f}%; source threshold {p['threshold_percent']:.2f}%. [{p['evidence_id']}]")
    lines += ['', 'Automatic measurements']
    for lead,item in result['measurements'].get('intervals',{}).items():
        def v(x,u): return 'unavailable' if x is None else f'{x:.1f} {u}'
        lines.append(f"- {lead}: heart rate {v(item.get('heart_rate_bpm'),'bpm')}; PR {v(item.get('pr_ms'),'ms')}; QRS {v(item.get('qrs_ms'),'ms')}; valid beats {item.get('valid_qrs_beats',0)}. [interval-{lead}]")
    lines += ['', 'Review items']
    for item in result.get('review_items',[]): lines.append(f"- {item['title']}: {item['detail']} [{', '.join(item['evidence_ids'])}]")
    lines += ['', 'Scope', 'This report preserves the frozen CARE output. Automatic measurements and review rules are exploratory and do not establish or exclude a diagnosis.']
    extra=questionnaire_appendix(result,'en')
    return '\n'.join(lines)+ ('\n\n'+extra if extra else '')

def report_html(result,lang='zh'):
    report=report_text(result,lang)
    result=localized_result(result,lang)
    rows=''.join('<tr><td>'+html.escape(p['code']+' '+result['prediction_names'][p['code']])+'</td><td>'+f"{p['score']*100:.2f}%"+'</td><td>'+f"{p['threshold']*100:.2f}%"+'</td><td>'+ (('触发' if p['triggered'] else '未触发') if lang=='zh' else ('Triggered' if p['triggered'] else 'Not triggered'))+'</td></tr>' for p in result['predictions'])
    # Standalone visual report: actual waveform, no external resources or inferred saliency.
    paths=[];wave=result['waveform'];fs=wave['fs']
    for k,lead in enumerate(result['input']['leads']):
        y=28+k*70
        values=np.asarray(wave['signal'][k],dtype=float)
        stride=max(1,len(values)//2500)
        points=' '.join(f'{55+i/fs/10*910:.2f},{y+32-values[i]*12:.2f}' for i in range(0,len(values),stride))
        paths.append(f'<defs><clipPath id="lead{k}"><rect x="55" y="{y}" width="910" height="65"/></clipPath></defs><text x="8" y="{y+30}">{html.escape(lead)}</text><path d="M55 {y+32}H965" stroke="#e0e8de"/><polyline points="{points}" clip-path="url(#lead{k})" fill="none" stroke="#286e5c" stroke-width="0.7"/>')
    svg='<svg role="img" aria-label="真实12导联10秒波形，横轴秒，纵轴毫伏" viewBox="0 0 1000 900"><defs><clipPath id="waveclip"><rect x="55" y="0" width="910" height="880"/></clipPath></defs><text x="55" y="15">0–10 s · 12 SVG units / mV · actual waveform</text>'+''.join(paths)+'<text x="55" y="895">0 s</text><text x="930" y="895">10 s</text></svg>'
    if lang=='en':svg=svg.replace('真实12导联10秒波形，横轴秒，纵轴毫伏','Actual 12-lead 10-second waveform; seconds and millivolts')
    unavailable='不可用' if lang=='zh' else 'Unavailable'
    measurements=''.join('<tr><td>'+html.escape(l)+'</td><td>'+ (unavailable if m['qrs_ms'] is None else f"{m['qrs_ms']:.1f} ms")+'</td><td>'+str(m['valid_qrs_beats'])+'</td></tr>' for l,m in result['measurements']['intervals'].items())
    zh=lang=='zh'; title='CAREagent · 心电辅助判读报告' if zh else 'CAREagent · ECG assisted interpretation report'; langtag='zh-CN' if zh else 'en'
    return '<!doctype html><html lang="'+langtag+'"><meta charset="utf-8"><title>'+title+'</title><style>body{font:14px Arial,"Microsoft YaHei";max-width:1000px;margin:35px auto;line-height:1.8;color:#254239;padding:20px}pre{white-space:pre-wrap;font:inherit}table{border-collapse:collapse;width:100%}td,th{text-align:left;border-bottom:1px solid #ddd;padding:6px}svg{width:100%;background:#fcfcf6;font:11px Arial}h2{margin-top:30px}@media print{button{display:none}tr{break-inside:avoid}svg{max-height:90vh}}</style><button onclick="print()">'+('打印 / 保存 PDF' if zh else 'Print / save PDF')+'</button><h1>'+html.escape(title)+'</h1><p>'+('记录 ' if zh else 'Record ')+html.escape(result['case_id'])+'</p><pre>'+html.escape(report)+'</pre><h2>'+('原始波形' if zh else 'Original waveform')+'</h2>'+svg+'<h2>'+('单导联自动测量' if zh else 'Automatic measurements')+'</h2><table><tr><th>'+('导联' if zh else 'Lead')+'</th><th>QRS</th><th>'+('有效心搏' if zh else 'Valid beats')+'</th></tr>'+measurements+'</table><h2>'+('完整 CARE 原始输出' if zh else 'Complete CARE output')+'</h2><p>'+('分数不是临床校准患病概率；阈值来自源验证集。' if zh else 'Scores are not calibrated disease probabilities; thresholds come from the source validation protocol.')+'</p><table><tr><th>'+('标签' if zh else 'Label')+'</th><th>'+('模型分数' if zh else 'Model score')+'</th><th>'+('源阈值' if zh else 'Source threshold')+'</th><th>'+('状态' if zh else 'Status')+'</th></tr>'+rows+'</table><p>SHA256: '+html.escape(result['model']['checkpoint_sha256'])+'</p></html>'


class Handler(BaseHTTPRequestHandler):
    server_version='CAREagent/0.5'
    def send_bytes(self,payload,mime='application/json; charset=utf-8',code=200,extra=None):
        self.send_response(code);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(payload)))
        self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer');self.send_header('X-Frame-Options','DENY')
        if extra:
            for k,v in extra.items():self.send_header(k,v)
        self.end_headers();self.wfile.write(payload)
    def send_json(self,payload,code=200):self.send_bytes(json.dumps(payload,ensure_ascii=False,allow_nan=False).encode('utf8'),code=code)
    def valid_host(self):
        return self.headers.get('Host') in [f'127.0.0.1:{PORT}',f'localhost:{PORT}']
    def do_GET(self):
        if not self.valid_host():self.send_json(dict(error='Host not allowed'),403);return
        path=urllib.parse.urlparse(self.path).path
        query=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        lang=query.get('lang',['zh'])[0]
        if lang not in ('zh','en'): self.send_json(dict(error='Unsupported language'),400);return
        if path=='/api/health':
            self.send_json(dict(name='CAREagent',state='ready',model=ENGINE.model_meta,llm=public_status(),demo_cases=demos(),session_token=SESSION_TOKEN));return
        if path=='/api/cases':
            with LOCK:
                cases=[]
                for key,job in reversed(list(JOBS.items())):
                    result=job.get('result')
                    labels=[p['code'] for p in result['predictions'] if p['triggered']] if result else []
                    cases.append(dict(id=key,state=job['state'],stage=job['stage'],title=(' / '.join(labels[:3]) or ('无触发标签' if result else '分析记录')),triggered_count=len(labels)))
            self.send_json(dict(cases=cases));return
        if path.startswith('/api/jobs/'):
            parts=path.split('/');jobid=parts[3]
            with LOCK:job=JOBS.get(jobid)
            if not job:self.send_json(dict(error='记录不存在或服务已重启'),404);return
            if len(parts)>4 and parts[4]=='chat':
                self.send_json(dict(state=job.get('chat_state','idle'),messages=job.get('chat_messages',[]),pending=job.get('chat_pending'),error=job.get('chat_error')));return
            if len(parts)>4 and parts[4]=='questionnaire':
                if not job.get('result'):self.send_json(dict(error='Complete ECG analysis first'),409);return
                query=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                lang=query.get('lang',['zh'])[0]
                try: self.send_json(questionnaire_schema(job['result'],lang))
                except ValueError as exc: self.send_json(dict(error=str(exc)),400)
                return
            if len(parts)>4 and parts[4]=='export':
                result=job.get('result')
                if result is None:self.send_json(dict(error='结果尚未完成'),409);return
                query=urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                fmt=query.get('format',['json'])[0]
                lang=query.get('lang',['zh'])[0]
                if lang not in ('zh','en'): lang='zh'
                if fmt=='html':self.send_bytes(report_html(result,lang).encode('utf8'),'text/html; charset=utf-8',extra={'Content-Disposition':f'attachment; filename="CAREagent_{jobid}_{lang}.html"'})
                else:
                    value={k:v for k,v in localized_result(result,lang).items() if k!='waveform'}
                    value.update(language=lang,report=report_text(result,lang),questionnaire=questionnaire_schema(result,lang),raw_predictions=result['predictions'])
                    self.send_bytes(json.dumps(value,ensure_ascii=False,allow_nan=False,indent=2).encode('utf8'),extra={'Content-Disposition':f'attachment; filename="CAREagent_{jobid}.json"'})
                return
            value={**job}
            if job.get('result'):
                value['result']=localized_result(job['result'],lang)
                value['result']['report']=report_text(job['result'],lang)
                value['result']['questionnaire']=questionnaire_schema(job['result'],lang)
                if lang=='en' and value['result'].get('llm_report'):value['result']['llm_report']['text']=value['result']['report']
            self.send_json(value);return
        static={'/':('index.html','text/html; charset=utf-8'),'/app.js':('app.js','text/javascript; charset=utf-8'),'/chat.js':('chat.js','text/javascript; charset=utf-8'),'/style.css':('style.css','text/css; charset=utf-8'),'/workspace.css':('workspace.css','text/css; charset=utf-8')}
        static.update({f'/{name}':(name,'application/json; charset=utf-8' if name.endswith('.json') else 'text/javascript; charset=utf-8') for name in ['i18n.js','questionnaire.js','translations.json']})
        if path not in static:self.send_json(dict(error='Not found'),404);return
        filename,mime=static[path];self.send_bytes((ROOT/'web'/filename).read_bytes(),mime)
    def do_POST(self):
        if not self.valid_host():self.send_json(dict(error='Host not allowed'),403);return
        origin=self.headers.get('Origin')
        if origin and origin not in [f'http://127.0.0.1:{PORT}',f'http://localhost:{PORT}']:
            self.send_json(dict(error='Cross-origin requests rejected'),403);return
        if self.headers.get('X-CAREagent-Token')!=SESSION_TOKEN:self.send_json(dict(error='Session token required'),403);return
        try:
            length=int(self.headers.get('Content-Length','0'))
            if not 0<length<=34*1024*1024:raise ValueError('请求为空或超过大小限制')
            request=json.loads(self.rfile.read(length).decode('utf8'));path=urllib.parse.urlparse(self.path).path
            if path=='/api/analyze':
                with LOCK:
                    if sum(j['state'] in ['queued','running'] for j in JOBS.values())>=3:self.send_json(dict(error='已有分析任务，请等待完成'),429);return
                    if len(JOBS)>=20:
                        oldest=next((key for key,j in JOBS.items() if j['state'] not in ['queued','running'] and j.get('chat_state')!='running' and j.get('llm_state')!='running'),None)
                        if oldest:JOBS.pop(oldest)
                        else:self.send_json(dict(error='当前记录均在处理中，请稍后再试'),429);return
                    jobid=uuid.uuid4().hex[:16];JOBS[jobid]=dict(id=jobid,state='queued',stage='等待执行',result=None)
                POOL.submit(execute,jobid,request);self.send_json(dict(id=jobid),202);return
            if path.startswith('/api/jobs/') and path.endswith('/chat'):
                jobid=path.split('/')[3];question=request.get('message')
                lang=request.get('language','zh')
                if lang not in ('zh','en'):raise ValueError('Unsupported language')
                if not isinstance(question,str) or not question.strip() or len(question)>1200:raise ValueError('请输入 1–1200 个字符的问题')
                with LOCK:
                    job=JOBS.get(jobid)
                    if not job or job['state']!='complete':raise ValueError('请先完成波形分析')
                    if job.get('chat_state')=='running' or job.get('llm_state')=='running':
                        self.send_json(dict(error='正在处理上一条请求，请稍候'),409);return
                    if sum(j.get('chat_state')=='running' or j.get('llm_state')=='running' for j in JOBS.values())>=3:
                        self.send_json(dict(error='AI 正在处理其他请求，请稍后重试'),429);return
                    job['chat_state']='running';job['chat_pending']=question.strip();job.pop('chat_error',None)
                POOL.submit(execute_chat,jobid,question.strip(),lang);self.send_json(dict(state='running'),202);return
            if path.startswith('/api/jobs/') and path.endswith('/chat/clear'):
                jobid=path.split('/')[3]
                with LOCK:
                    job=JOBS.get(jobid)
                    if not job:raise ValueError('记录不存在')
                    if job.get('chat_state')=='running':raise ValueError('请等待当前回答完成')
                    job['chat_messages']=[];job['chat_state']='idle';job.pop('chat_error',None);job.pop('chat_pending',None)
                self.send_json(dict(state='idle'));return
            if path.startswith('/api/jobs/') and path.endswith('/questionnaire'):
                jobid=path.split('/')[3]
                with LOCK:
                    job=JOBS.get(jobid)
                    if not job or job['state']!='complete':raise ValueError('请先完成波形分析 / Complete ECG analysis first')
                    result=job['result']
                    saved=save_questionnaire(result,request.get('answers',{}),request.get('status','draft'))
                    result['patient_history']=saved
                    # Patient history is an appendix only; CARE predictions and hash remain untouched.
                self.send_json(dict(state='saved',questionnaire=saved));return
            if path.startswith('/api/jobs/') and path.endswith('/llm'):
                jobid=path.split('/')[3]
                with LOCK:
                    job=JOBS.get(jobid)
                    if not job or job['state']!='complete':raise ValueError('请先完成波形分析')
                    if job.get('llm_state')=='running' or job.get('chat_state')=='running':raise ValueError('正在处理上一条请求，请稍候')
                    if sum(j.get('chat_state')=='running' or j.get('llm_state')=='running' for j in JOBS.values())>=3:raise ValueError('AI 正在处理其他请求，请稍后重试')
                    job['llm_state']='running'
                POOL.submit(execute_llm,jobid);self.send_json(dict(state='running'),202);return
            self.send_json(dict(error='Not found'),404)
        except Exception as exc:self.send_json(dict(error=str(exc)[:300]),400)
    def log_message(self,fmt,*args):
        # No waveform, uploaded diagnosis, key or request body is logged.
        print(self.log_date_time_string(),fmt%args,flush=True)


if __name__=='__main__':
    print(f'CAREagent ready: http://127.0.0.1:{PORT}',flush=True)
    ThreadingHTTPServer(('127.0.0.1',PORT),Handler).serve_forever()
