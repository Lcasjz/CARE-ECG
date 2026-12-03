"""Presentation translation only. Never edits stored inference results."""
import copy
import json
import re
from pathlib import Path

TRANSLATIONS=json.loads((Path(__file__).parent/'web/translations.json').read_text(encoding='utf8'))
NAMES={
 '1AVB':('一度房室传导阻滞','First-degree AV block'), '2AVB':('二度房室传导阻滞','Second-degree AV block'), '3AVB':('三度房室传导阻滞','Third-degree AV block'),
 'CLBBB':('完全性左束支传导阻滞','Complete left bundle branch block'), 'CRBBB':('完全性右束支传导阻滞','Complete right bundle branch block'),
 'ILBBB':('不完全性左束支传导阻滞','Incomplete left bundle branch block'), 'IRBBB':('不完全性右束支传导阻滞','Incomplete right bundle branch block'),
 'IVCD':('非特异性室内传导延迟','Nonspecific intraventricular conduction delay'), 'LAFB':('左前分支传导阻滞','Left anterior fascicular block'), 'LPFB':('左后分支传导阻滞','Left posterior fascicular block'),
 'LVH':('左心室肥厚','Left ventricular hypertrophy'), 'RVH':('右心室肥厚','Right ventricular hypertrophy'), 'SEHYP':('间隔肥厚图形','Septal hypertrophy pattern'),
 'LAO/LAE':('左心房负荷 / 增大图形','Left atrial overload / enlargement pattern'), 'RAO/RAE':('右心房负荷 / 增大图形','Right atrial overload / enlargement pattern'),
 'NORM':('正常心电图标签','Normal ECG pattern'), 'LNGQT':('QT 间期延长','Prolonged QT interval'), 'WPW':('预激图形','Pre-excitation pattern'),
 'DIG':('洋地黄样改变','Digitalis-effect pattern'), 'EL':('电解质紊乱样改变','Electrolyte-disturbance pattern'), 'ANEUR':('心室室壁瘤样图形','Ventricular aneurysm pattern'),
 'NDT':('非诊断性 T 波异常','Nondiagnostic T-wave abnormality'), 'NST_':('非特异性 ST 改变','Nonspecific ST changes'), 'ISC_':('非特异性缺血样改变','Nonspecific ischaemic changes'),
}
for code,zh,en in [('AMI','前壁','Anterior'),('IMI','下壁','Inferior'),('ASMI','前间壁','Anteroseptal'),('ALMI','前侧壁','Anterolateral'),('ILMI','下侧壁','Inferolateral'),('LMI','侧壁','Lateral'),('PMI','后壁','Posterior'),('IPMI','下后壁','Inferoposterior'),('IPLMI','下后侧壁','Inferoposterolateral')]:
    NAMES[code]=(zh+'心肌梗死图形',en+' myocardial infarction pattern')
for prefix,suffix in [('INJ','损伤样 ST 改变'),('ISC','缺血样改变')]:
    sites=[('AL','前侧壁','Anterolateral'),('AS','前间壁','Anteroseptal'),('IL','下侧壁','Inferolateral'),('IN','下壁','Inferior'),('LA','侧壁','Lateral')]
    if prefix=='ISC':sites.append(('AN','前壁','Anterior'))
    for code,zh,en in sites:NAMES[prefix+code]=(zh+suffix,en+(' injury-pattern ST changes' if prefix=='INJ' else ' ischaemic changes'))
TRANSLATIONS.update({v[0]:v[1] for v in NAMES.values()})

def translate(text):
    if not isinstance(text,str):return text
    if text in TRANSLATIONS:return TRANSLATIONS[text]
    value=text
    for zh,en in sorted(TRANSLATIONS.items(),key=lambda x:-len(x[0])):
        if zh and re.search('[\u4e00-\u9fff]',zh):value=value.replace(zh,en)
    return value

REVIEWS={
 'review-quality':('Signal-quality flags in some leads','Inspect the flagged leads. These heuristic flags do not establish that a signal is uninterpretable. CARE predictions are preserved.'),
 'review-peak-disagreement':('R-peak detection differs across leads','Automatic heart-rate estimates differ by at least 15 bpm. Check missed or duplicated peaks and lead quality. This exploratory threshold does not establish a true rhythm change.'),
 'review-pr-unavailable':('PR check for the AV-conduction prompt is incomplete','CARE triggered 1AVB but automatic PR measurement is unavailable. Review P-wave and QRS onset manually; preserve the model output.'),
 'review-lead-disagreement':('Automatic QRS durations differ across leads','Lead-wise median QRS durations differ by at least 40 ms. This exploratory workflow threshold prompts manual review. Single-lead durations are not the clinical global QRS and cannot overrule CARE.'),
 'review-conduction':('Directed review of conduction-related prompts','Automatic measurements were requested in II, V1 and V6. QRS duration alone cannot confirm or exclude bundle branch block. Review lead morphology; preserve CARE labels.'),
 'review-no-trigger':('No additional review rule was triggered','This only means that the defined tool rules did not trigger. It does not confirm the diagnosis or exclude other ECG abnormalities.'),
}

def localized_result(original,lang='zh'):
    result=copy.deepcopy(original)
    result['prediction_names']={p['code']:NAMES.get(p['code'],(p['name'],p['name']))[0 if lang=='zh' else 1] for p in original['predictions']}
    if lang=='zh':
        for p in result.get('conclusion',{}).get('findings',[]):p['name']=NAMES.get(p['code'],(p['name'],p['name']))[0]
        return result
    def walk(obj):
        if isinstance(obj,dict):return {k:(v if k in ('patient_history','waveform','prediction_sha256','predictions') else walk(v)) for k,v in obj.items()}
        if isinstance(obj,list):return [walk(v) for v in obj]
        return translate(obj) if isinstance(obj,str) else obj
    result=walk(result)
    c=result.get('conclusion',{})
    statuses={
        'normal_pattern':('Normal-pattern prompt','CARE triggered the normal ECG label and no abnormal label.','Discuss symptoms, cardiac history and the purpose of this test with a clinician when relevant.'),
        'abnormal':('Abnormal-pattern prompt','CARE triggered: '+', '.join(result['prediction_names'][p['code']] for p in result['predictions'] if p['triggered'] and p['code']!='NORM')+'.','Ask a clinician to review these prompts together with the complete ECG and clinical context.'),
        'conflicting':('Conflicting normal and abnormal prompts','Both normal and abnormal labels were triggered. A single normal conclusion cannot be drawn.','Ask a clinician to review the coexisting prompts.'),
        'indeterminate':('No definitive classification','No label reached its saved threshold. This does not establish a normal ECG.','Arrange manual ECG interpretation and check signal quality and below-threshold candidates.')}
    if c:
        c['title'],c['summary'],c['recommendation']=statuses[c['status']]
        c['review_notes']=[]
        if result['quality']['flagged_count']:c['review_notes'].append(f"{result['quality']['flagged_count']} leads have signal-quality flags; inspect them and consider reacquisition.")
        n=sum(x['level']=='review' for x in result['review_items'])
        if n:c['review_notes'].append(f'{n} tool review items require attention.')
        c['score_caption']='Model score (percentage display, not disease probability)'
        c['scope']='Independent multi-label scores need not sum to 100%; scores do not indicate severity or urgency.'
        for p in c['findings']:p['name']=NAMES[p['code']][1]
    for item in result.get('review_items',[]):
        if item['id'] in REVIEWS:item['title'],item['detail']=REVIEWS[item['id']]
        elif item['id'].startswith('review-measure-'):
            lead=item['id'][15:];item['title']=f'{lead} automatic QRS measurement unavailable';item['detail']='Fewer than 3 beats passed boundary checks. Review the original waveform. Measurement failure does not exclude a diagnosis.'
    return result
