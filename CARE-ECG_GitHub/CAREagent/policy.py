"""Deterministic review policy. No tool can modify the frozen CARE prediction."""
POLICY_VERSION='careagent-review-prototype-0.1'
CONCLUSION_VERSION='careagent-model-conclusion-0.4'

ZH={
 '1AVB':'一度房室传导阻滞','2AVB':'二度房室传导阻滞','3AVB':'三度房室传导阻滞',
 'CLBBB':'完全性左束支传导阻滞','CRBBB':'完全性右束支传导阻滞','ILBBB':'不完全性左束支传导阻滞','IRBBB':'不完全性右束支传导阻滞',
 'IVCD':'非特异性室内传导延迟','LAFB':'左前分支传导阻滞','LPFB':'左后分支传导阻滞',
 'LVH':'左心室肥厚','RVH':'右心室肥厚','NORM':'正常心电图标签','LNGQT':'QT 间期延长',
 'AMI':'前壁心肌梗死图形','IMI':'下壁心肌梗死图形','ASMI':'前间壁心肌梗死图形',
 'ALMI':'前侧壁心肌梗死图形','ILMI':'下侧壁心肌梗死图形','NDT':'非诊断性 T 波异常',
 'NST_':'非特异性 ST 改变','ISC_':'非特异性缺血样改变','WPW':'预激图形',
 'LAO/LAE':'左心房负荷 / 增大图形','RAO/RAE':'右心房负荷 / 增大图形','DIG':'洋地黄样改变',
 'SEHYP':'间隔肥厚图形','PMI':'后壁心肌梗死图形'
}


def tool_plan(predictions,quality):
    triggered={p['code'] for p in predictions if p['triggered']}
    plan=[dict(tool='measure_intervals',leads=['II'],reason='测量心率及 II 导联的自动间期，提供报告基础证据。')]
    if triggered&{'CRBBB','IRBBB','CLBBB','ILBBB','IVCD'}:
        plan.append(dict(tool='measure_intervals',leads=['V1','V6'],reason='CARE 触发室内传导相关标签，增加 V1/V6 独立测量，检查测量是否可用及跨导联差异。'))
    if triggered&{'LVH','RVH','SEHYP'}:
        plan.append(dict(tool='measure_voltage',leads=['aVL','V1','V3','V5','V6'],reason='CARE 触发肥厚相关标签，补充电压读数，不把电压单项作为诊断结论。'))
    if any(x['flags'] for x in quality['leads']):
        plan.append(dict(tool='review_signal_quality',leads=[x['lead'] for x in quality['leads'] if x['flags']],reason='发现输入质量筛查标记，报告保留预测并提示检查相应导联。'))
    return plan


def review(predictions,quality,measurements):
    """Exploratory thresholds are workflow triggers, never diagnostic vetoes."""
    items=[]
    flagged=[x for x in quality['leads'] if x['flags']]
    if flagged:
        items.append(dict(id='review-quality',level='review',title='部分导联存在质量筛查标记',
            detail='请检查 '+ '、'.join(x['lead'] for x in flagged)+'。质量标记为原型启发式筛查，不能单独认定信号不可判读。CARE 输出保持不变。',
            evidence_ids=['quality-'+x['lead'] for x in flagged]))
    for lead,item in measurements.get('intervals',{}).items():
        if item['qrs_ms'] is None:
            items.append(dict(id='review-measure-'+lead,level='review',title=f'{lead} 导联自动 QRS 测量不可用',
                detail='没有获得至少 3 个通过范围检查的心搏边界；请在原始波形复核。测量失败不表示该诊断不存在。',evidence_ids=['interval-'+lead]))
    selected=[p for p in predictions if p['triggered'] and p['code'] in {'CRBBB','IRBBB','CLBBB','ILBBB','IVCD'}]
    rates={lead:v['heart_rate_bpm'] for lead,v in measurements.get('intervals',{}).items() if v.get('heart_rate_bpm') is not None}
    if len(rates)>=2 and max(rates.values())-min(rates.values())>=15:
        items.append(dict(id='review-peak-disagreement',level='review',title='跨导联 R 峰检测结果存在差异',
            detail='同一时段的自动心率读数相差至少 15 bpm，需核查漏检、重复检测或导联质量。该值是待验证的工具复核阈值，不能直接认定真实心律发生变化。',
            evidence_ids=['interval-'+lead for lead in rates]))
    if any(p['triggered'] and p['code']=='1AVB' for p in predictions):
        ii=measurements.get('intervals',{}).get('II',{})
        if ii.get('pr_ms') is None:
            items.append(dict(id='review-pr-unavailable',level='review',title='房室传导标签的 PR 核查未完成',
                detail='CARE 触发 1AVB，但自动 PR 测量不可用；请人工核查 P 波与 QRS 起始位置，保留原始模型输出。',evidence_ids=['prediction-1AVB','interval-II']))
    if selected:
        qrs={k:v['qrs_ms'] for k,v in measurements.get('intervals',{}).items() if v['qrs_ms'] is not None}
        evidence=['prediction-'+p['code'] for p in selected]+['interval-'+k for k in measurements.get('intervals',{})]
        if len(qrs)>=2 and max(qrs.values())-min(qrs.values())>=40:
            items.append(dict(id='review-lead-disagreement',level='review',title='跨导联自动 QRS 测量存在差异',
                detail='可用导联的 QRS 中位数相差至少 40 ms，触发人工核查。40 ms 是待验证的工作流阈值；单导联自动时限不等同于临床全局 QRS，也不能否定 CARE 的传导标签。',evidence_ids=evidence))
        else:
            items.append(dict(id='review-conduction',level='review',title='传导相关标签进入定向复核',
                detail='已按需调用 II、V1、V6 的自动测量。QRS 时限不能单独确认或排除束支阻滞；请结合对应导联形态核查。CARE 标签保留。',evidence_ids=evidence))
    if not items:
        items.append(dict(id='review-no-trigger',level='info',title='当前规则未触发额外复核项',
            detail='这只表示本轮工具没有触发所定义的复核规则，不代表诊断已获确认或波形不存在其他异常。',evidence_ids=['quality-summary']))
    return items


def model_conclusion(result):
    """Describe existing label decisions, independently of review tool success.

    Scores remain independent sigmoid outputs; no probability, severity or
    urgency estimate is constructed from them.
    """
    triggered=sorted((p for p in result['predictions'] if p['triggered']),key=lambda p:p['score'],reverse=True)
    abnormal=[p for p in triggered if p['code']!='NORM']
    normal=next((p for p in triggered if p['code']=='NORM'),None)
    if abnormal and normal:
        status='conflicting';title='正常与异常图形提示并存'
        summary='模型同时触发正常标签与'+ '、'.join(p['name'] for p in abnormal)+'，需要人工确认。'
        recommendation='建议由医生结合完整心电图复核这些并存提示，当前不能给出单一正常结论。'
    elif abnormal:
        status='abnormal';title='发现异常图形提示'
        summary='模型提示：'+'、'.join(p['name'] for p in abnormal)+'。'
        recommendation='建议由医生结合完整心电图和临床情况复核上述异常提示。'
    elif normal:
        status='normal_pattern';title='正常图形提示'
        summary='模型倾向正常心电图图形，本次未触发其他诊断标签。'
        recommendation='如有不适、既往心脏病史或本次检查目的需要，仍应请医生结合临床情况评估。'
    else:
        status='indeterminate';title='未形成明确分类'
        summary='本次没有诊断标签达到各自保存阈值，不能据此判定正常。'
        recommendation='建议人工判读原始心电图，确认输入质量及未达阈值的候选结果。'
    flagged=result.get('quality',{}).get('flagged_count',0)
    reviews=[x for x in result.get('review_items',[]) if x['level']=='review']
    notes=[]
    if flagged:notes.append(f'{flagged} 个导联有质量筛查标记，请先核查相应导联，必要时重新采集。')
    if reviews:notes.append(f'有 {len(reviews)} 项工具核查待完成，请查看复核事项。')
    return dict(version=CONCLUSION_VERSION,status=status,title=title,summary=summary,recommendation=recommendation,
        findings=[dict(code=p['code'],name=p['name'],score=p['score'],score_percent=round(p['score']*100,2),threshold=p['threshold'],threshold_percent=round(p['threshold']*100,2),evidence_id=p['evidence_id']) for p in triggered],
        review_notes=notes,score_caption='模型分数（百分比显示，非患病概率）',
        evidence_ids=[p['evidence_id'] for p in triggered],
        scope='多标签分数彼此独立，不要求合计 100%；分数高低不代表病情轻重或就医紧急程度。')


def conclusion_text(result):
    c=model_conclusion(result)
    lines=['模型初步结论：'+c['title'],c['summary']]
    for p in c['findings']:
        lines.append(f"- {p['code']} {p['name']}：模型分数 {p['score_percent']:.2f}%，该标签阈值 {p['threshold_percent']:.2f}%。[{p['evidence_id']}]")
    lines.extend(['建议：'+c['recommendation']]+c['review_notes'])
    lines.append(c['score_caption']+'。'+c['scope'])
    return '\n'.join(lines)


def template_report(result):
    triggered=[p for p in result['predictions'] if p['triggered']]
    lines=['CAREagent 辅助判读报告','',conclusion_text(result),'',
        '一、CARE 模型输出']
    if triggered:
        for p in triggered:lines.append(f"- {p['code']} {p['name']}：模型分数 {p['score']*100:.2f}%，标签阈值 {p['threshold']*100:.2f}%。[prediction-{p['code']}]")
    else:lines.append('- 没有标签达到该模型保存的源验证阈值；这不等于排除所有异常。')
    lines+=['','二、工具测量']
    for lead,item in result['measurements'].get('intervals',{}).items():
        display=lambda v,unit:'不可用' if v is None else f'{v:.1f} {unit}'
        lines.append(f"- {lead}：心率 {display(item['heart_rate_bpm'],'bpm')}；PR {display(item['pr_ms'],'ms')}；QRS {display(item['qrs_ms'],'ms')}；有效 QRS 心搏 {item['valid_qrs_beats']}。[interval-{lead}]")
    for key,v in result['measurements'].get('voltage',{}).items():
        if key in ['sokolow_lyon_mv','cornell_mv']:
            lines.append(f"- {key}：{'不可用' if v is None else format(v,'.3f')+' mV'}。[voltage-summary]")
    lines+=['','三、需复核事项']
    for item in result['review_items']:lines.append('- '+item['title']+'：'+item['detail']+' ['+', '.join(item['evidence_ids'])+']')
    lines+=['','四、结果解释范围','模型分数未经本系统临床校准，不等同于患者患病概率。自动边界及复核规则尚未通过专家验证；报告不新增临床确诊，也不修改 CARE 原始输出。']
    return '\n'.join(lines)
