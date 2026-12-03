"""Versioned, bilingual history intake. Not a diagnostic or validated scale.

CARE thresholds select history topics only. Answers never enter model inference
or change its outputs. Stable IDs and option codes survive language changes.
"""
from datetime import datetime, timezone

VERSION = 'careagent-history-1.0'
CHOICES = {
    'yn': [('yes','是','Yes'),('no','否','No'),('unknown','不清楚','Unsure')],
    'time': [('now','目前仍有','Ongoing now'),('day','过去 24 小时内','Within 24 hours'),('month','过去一个月内','Within a month'),('older','更早以前','Earlier'),('never','没有','Never'),('unknown','不清楚','Unsure')],
}

def q(key,zh,en,kind='yn'):
    return dict(id=key,zh=zh,en=en,kind=kind)

COMMON = [
    q('history.current_symptoms','此刻是否有胸痛、明显呼吸困难、晕厥或接近晕厥？','Are you having chest pain, marked shortness of breath, fainting or near-fainting right now?'),
    q('history.onset','与本次检查相关的不适最近一次发生在什么时候？','When did symptoms related to this ECG last occur?','time'),
    q('history.exertion','不适是否在活动时出现或加重？','Do symptoms occur or worsen with physical activity?'),
    q('history.heart_disease','医生是否曾告知您有心脏疾病？','Have you previously been told by a clinician that you have heart disease?'),
    q('history.medications','目前使用哪些药物或补充剂？如方便，请填写名称及近期调整。','Which medicines or supplements do you take? Include names and recent changes if known.','text'),
    q('history.prior_ecg','是否有既往心电图或心脏检查结果可供医生对照？','Do you have earlier ECGs or cardiac test results for comparison?'),
]

FAMILIES = {
 'av': ('房室传导相关病史','Atrioventricular conduction history',['1AVB','2AVB','3AVB'],[
    ('dizziness','近期是否出现头晕或眼前发黑？','Have you recently had dizziness or vision going dark?'),
    ('syncope','以前是否发生过晕厥或不明原因跌倒？','Have you ever fainted or had an unexplained fall?'),
    ('slow','是否曾测到心率明显偏慢，或被医生告知心动过缓？','Have you recorded a slow pulse or been told you have bradycardia?'),
    ('fatigue','近期是否出现明显乏力或活动耐量下降？','Have you recently had unusual fatigue or reduced exercise tolerance?'),
    ('procedure','是否植入起搏器，或做过心脏手术、消融？','Do you have a pacemaker, or a history of cardiac surgery or ablation?'),
    ('infection','近期是否有发热、感染或被诊断心肌炎？','Have you recently had fever, infection or a diagnosis of myocarditis?')]),
 'conduction': ('室内传导相关病史','Ventricular conduction history',['CLBBB','CRBBB','ILBBB','IRBBB','IVCD','LAFB','LPFB'],[
    ('known','过去是否被告知有束支或分支传导阻滞？','Have you previously been told you have bundle branch or fascicular block?'),
    ('syncope','是否有晕厥或接近晕厥的经历？','Have you experienced fainting or near-fainting?'),
    ('palpitations','是否有心悸、心跳不规则的感觉？','Have you felt palpitations or an irregular heartbeat?'),
    ('breathing','近期是否有活动后气短或平卧时呼吸困难？','Have you recently had breathlessness on activity or when lying flat?'),
    ('procedure','是否做过心脏手术、消融或植入心脏器械？','Have you had cardiac surgery, ablation or an implanted cardiac device?'),
    ('lung','是否有肺部疾病、肺动脉高压或肺栓塞病史？','Do you have a history of lung disease, pulmonary hypertension or pulmonary embolism?')]),
 'infarct': ('梗死样图形相关病史','Infarction-pattern history',['ALMI','AMI','ANEUR','ASMI','ILMI','IMI','IPLMI','IPMI','LMI','PMI'],[
    ('pain','近期是否有胸部压迫、紧缩或疼痛？','Have you recently had chest pressure, tightness or pain?'),
    ('radiation','不适是否波及手臂、下颌、背部或上腹部？','Has discomfort spread to an arm, jaw, back or upper abdomen?'),
    ('associated','不适时是否伴冷汗、恶心或呼吸困难？','Has discomfort been accompanied by cold sweating, nausea or breathlessness?'),
    ('known','以前是否被医生诊断过心肌梗死或冠心病？','Have you previously been diagnosed with myocardial infarction or coronary artery disease?'),
    ('procedure','是否接受过冠脉支架、搭桥或其他冠脉治疗？','Have you had a coronary stent, bypass surgery or another coronary intervention?'),
    ('risk','是否有高血压、糖尿病、高血脂或吸烟史？','Do you have hypertension, diabetes, high cholesterol or a smoking history?')]),
 'ischemia': ('缺血样图形相关病史','Ischaemia-pattern history',['ISCAL','ISCAN','ISCAS','ISCIL','ISCIN','ISCLA','ISC_'],[
    ('discomfort','近期是否有胸痛、胸闷或胸部压迫感？','Have you recently had chest pain, tightness or pressure?'),
    ('rest','不适是否也在休息时发生？','Does discomfort also occur at rest?'),
    ('relief','停止活动或休息后，不适是否缓解？','Does discomfort improve after stopping activity or resting?'),
    ('change','与以前相比，不适是否更频繁、更持久或更容易出现？','Compared with before, is discomfort more frequent, longer lasting or easier to provoke?'),
    ('known','是否有冠心病、冠脉支架或搭桥史？','Do you have coronary artery disease or a history of coronary stenting or bypass surgery?'),
    ('risk','是否有高血压、糖尿病、高血脂或吸烟史？','Do you have hypertension, diabetes, high cholesterol or a smoking history?')]),
 'injury': ('损伤样 ST 图形相关病史','Injury-pattern ST history',['INJAL','INJAS','INJIL','INJIN','INJLA'],[
    ('pain','近期是否有新出现或与平时不同的胸痛？','Have you recently had new chest pain or pain different from your usual symptoms?'),
    ('persistent','胸部不适是否持续不缓解？','Has chest discomfort persisted without relief?'),
    ('associated','不适是否伴冷汗、恶心、气短或明显虚弱？','Is discomfort accompanied by cold sweating, nausea, breathlessness or marked weakness?'),
    ('positional','胸痛是否随深呼吸或体位改变而变化？','Does chest pain change with deep breathing or body position?'),
    ('infection','近期是否有发热、病毒感染或心肌炎、心包炎诊断？','Have you recently had fever, a viral illness or a diagnosis of myocarditis or pericarditis?'),
    ('known','是否有冠心病、心肌梗死或冠脉介入史？','Do you have a history of coronary disease, myocardial infarction or coronary intervention?')]),
 'hypertrophy': ('心室肥厚相关病史','Ventricular hypertrophy history',['LVH','RVH','SEHYP'],[
    ('pressure','是否有高血压史或近期血压偏高？','Do you have a history of hypertension or recently elevated blood pressure?'),
    ('echo','超声检查是否曾提示心肌肥厚或心室增大？','Has an echocardiogram shown thickened heart muscle or ventricular enlargement?'),
    ('valve','是否有心脏瓣膜病或先天性心脏病？','Do you have valvular or congenital heart disease?'),
    ('breathing','是否有活动后气短、夜间憋醒或下肢水肿？','Do you have breathlessness on activity, waking short of breath or leg swelling?'),
    ('family','家族中是否有心肌病或年轻时不明原因猝死？','Is there a family history of cardiomyopathy or unexplained sudden death at a young age?'),
    ('training','是否长期进行高强度运动训练？','Do you regularly undertake intensive athletic training?')]),
 'atrial': ('心房负荷相关病史','Atrial load history',['LAO/LAE','RAO/RAE'],[
    ('pressure','是否有长期高血压？','Do you have longstanding hypertension?'),
    ('valve','是否被诊断过瓣膜病或先天性心脏病？','Have you been diagnosed with valvular or congenital heart disease?'),
    ('rhythm','是否有房颤、房扑或其他心律失常病史？','Do you have a history of atrial fibrillation, atrial flutter or another arrhythmia?'),
    ('palpitations','近期是否出现心悸或心跳不规则？','Have you recently noticed palpitations or an irregular heartbeat?'),
    ('breathing','是否有气短、平卧困难或下肢水肿？','Do you have breathlessness, difficulty lying flat or leg swelling?'),
    ('lung','是否有慢性肺病、睡眠呼吸暂停或肺动脉高压？','Do you have chronic lung disease, sleep apnoea or pulmonary hypertension?')]),
 'qt': ('QT 延长相关病史','Prolonged-QT history',['LNGQT'],[
    ('syncope','是否曾有不明原因晕厥或被误认为癫痫的发作？','Have you had unexplained fainting or episodes considered possible seizures?'),
    ('palpitations','是否有突然发作的快速心跳或心悸？','Have you had sudden episodes of a racing heart or palpitations?'),
    ('family','家族中是否有长 QT 综合征或不明原因猝死？','Is there a family history of long-QT syndrome or unexplained sudden death?'),
    ('loss','近期是否有持续呕吐、腹泻或明显进食不足？','Have you recently had prolonged vomiting, diarrhoea or poor food intake?'),
    ('electrolytes','是否曾被告知钾、镁、钙异常或肾功能异常？','Have you been told you have abnormal potassium, magnesium, calcium or kidney function?'),
    ('newdrug','近期是否新增或调整抗心律失常药、抗生素、精神科药物等？','Have antiarrhythmics, antibiotics, psychiatric medicines or other medicines recently been started or changed?')]),
 'preexcitation': ('预激图形相关病史','Pre-excitation history',['WPW'],[
    ('racing','是否有突然开始、突然停止的快速心跳？','Have you had a racing heartbeat that starts and stops suddenly?'),
    ('syncope','心跳加快时是否出现晕厥或接近晕厥？','Have you fainted or nearly fainted during a racing heartbeat?'),
    ('symptoms','发作时是否伴胸部不适或呼吸困难？','Do episodes cause chest discomfort or breathlessness?'),
    ('known','以前是否被告知预激、WPW 或室上性心动过速？','Have you previously been told you have pre-excitation, WPW or supraventricular tachycardia?'),
    ('ablation','是否接受过电生理检查或导管消融？','Have you undergone an electrophysiology study or catheter ablation?'),
    ('family','家族中是否有类似心律失常或不明原因猝死？','Is there a family history of similar arrhythmias or unexplained sudden death?')]),
 'repolarization': ('复极与药物相关病史','Repolarisation and medication history',['DIG','EL','NDT','NST_'],[
    ('pain','近期是否有胸部不适、气短或心悸？','Have you recently had chest discomfort, breathlessness or palpitations?'),
    ('digoxin','是否正在使用地高辛或其他洋地黄类药物？','Are you taking digoxin or another digitalis medicine?'),
    ('newdrug','近期是否新增药物、改变剂量或使用利尿剂？','Have you recently started a medicine, changed a dose or used diuretics?'),
    ('loss','近期是否有呕吐、腹泻或进食明显减少？','Have you recently had vomiting, diarrhoea or markedly reduced food intake?'),
    ('kidney','是否有肾病或已知电解质异常？','Do you have kidney disease or known electrolyte abnormalities?'),
    ('previous','既往心电图是否也有类似 ST / T 波改变？','Have similar ST / T-wave changes been reported on earlier ECGs?')]),
}

CODE_FAMILY = {code:key for key,(_,_,codes,_) in FAMILIES.items() for code in codes}
ALL_QUESTIONS = {x['id']:x for x in COMMON}
for key,(_,_,_,questions) in FAMILIES.items():
    for suffix,zh,en in questions:
        item=q(key+'.'+suffix,zh,en);ALL_QUESTIONS[item['id']]=item

def language(value):
    if value not in ('zh','en'): raise ValueError('Unsupported language / 不支持的语言')
    return value

def schema(result,lang='zh'):
    language(lang)
    triggered=[p['code'] for p in result['predictions'] if p['triggered'] and p['code']!='NORM']
    keys=list(dict.fromkeys(CODE_FAMILY[c] for c in triggered if c in CODE_FAMILY))
    groups=[]
    if keys:
        groups.append(dict(id='history',title='共同病史' if lang=='zh' else 'General history',codes=[],questions=COMMON))
    for key in keys:
        zh,en,codes,_=FAMILIES[key]
        groups.append(dict(id=key,title=zh if lang=='zh' else en,codes=[c for c in triggered if c in codes],questions=[v for k,v in ALL_QUESTIONS.items() if k.startswith(key+'.')]))
    for group in groups:
        group['questions']=[dict(id=v['id'],text=v[lang],kind=v['kind'],options=[dict(value=c[0],label=c[1 if lang=='zh' else 2]) for c in CHOICES.get(v['kind'],[])]) for v in group['questions']]
    saved=result.get('patient_history',{})
    return dict(version=VERSION,language=lang,groups=groups,answers=saved.get('answers',{}),status=saved.get('status','not_started'),updated_utc=saved.get('updated_utc'),total=sum(len(g['questions']) for g in groups))

def save_answers(result,answers,status='draft'):
    if status not in ('draft','submitted','skipped'):raise ValueError('Invalid questionnaire status / 问卷状态无效')
    if not isinstance(answers,dict):raise ValueError('Answers must be an object / 回答格式无效')
    allowed={q['id']:q for g in schema(result)['groups'] for q in g['questions']}
    clean={}
    for key,value in answers.items():
        if key not in allowed:raise ValueError('Question does not belong to this record / 问题不属于当前记录')
        item=allowed[key]
        if not isinstance(value,str):raise ValueError('Invalid answer / 回答格式无效')
        if not value.strip():continue
        if item['kind']=='text':
            if len(value)>800:raise ValueError('Text exceeds 800 characters / 文本超过 800 字符')
            clean[key]=value.strip()
        elif value not in [o['value'] for o in item['options']]:raise ValueError('Invalid answer option / 回答选项无效')
        else:clean[key]=value
    # Partial submissions are allowed; missing answers remain explicitly unanswered.
    return dict(version=VERSION,status=status,answers=clean,updated_utc=datetime.now(timezone.utc).isoformat())

def appendix(result,lang='zh'):
    data=schema(result,lang)
    if not data['groups']:return ''
    zh=lang=='zh'
    states={'not_started':('未填写','Not started'),'draft':('已保存草稿','Draft saved'),'submitted':('已提交','Submitted'),'skipped':('已跳过','Skipped')}
    lines=['患者自述 · 相关病史补充' if zh else 'Patient-reported history appendix',
           '状态：'+states[data['status']][0] if zh else 'Status: '+states[data['status']][1],
           '仅供医生问诊参考；未经临床验证，不用于确诊或修改 CARE 预测。' if zh else 'History intake for clinician review; not a validated scale and does not diagnose or modify CARE predictions.']
    if data['updated_utc']:lines.append(('更新时间：' if zh else 'Updated: ')+data['updated_utc'])
    for g in data['groups']:
        lines+=['',g['title']+(' ('+', '.join(g['codes'])+')' if g['codes'] else '')]
        for item in g['questions']:
            value=data['answers'].get(item['id'])
            answer=next((o['label'] for o in item['options'] if o['value']==value),value) if value else ('未回答' if zh else 'Unanswered')
            lines.append(item['text']+' '+answer)
    lines+=['','自由文本保留患者原文，切换语言不会自动翻译。' if zh else 'Free text is retained in the patient’s original language and is not automatically translated.']
    return '\n'.join(lines)
