"use strict";
const questionnaire={schema:null,answers:{},job:null,drafts:new Map(),request:0};
function qtext(zh,en){return locale.lang==='zh'?zh:en;}
async function loadQuestionnaire(job){
  if(!job?.result)return;
  if(questionnaire.job)questionnaire.drafts.set(questionnaire.job,{...questionnaire.answers});
  questionnaire.job=job.id;
  const request=++questionnaire.request;
  try{const data=await api('/api/jobs/'+job.id+'/questionnaire');if(state.job!==job.id||request!==questionnaire.request)return;questionnaire.schema=data;questionnaire.answers={...(questionnaire.drafts.get(job.id)||data.answers||{})};renderQuestionnaire();
    const hasAbnormal=job.result.predictions.some(p=>p.triggered&&p.code!=='NORM');
    if(hasAbnormal && !sessionStorage.getItem('careagent.questionnaire.'+job.id)){
      sessionStorage.setItem('careagent.questionnaire.'+job.id,'offered');setTimeout(()=>document.getElementById('questionnaireDialog').show(),450);
    }
  }catch(e){console.warn('questionnaire unavailable',e);}
}
function renderQuestionnaire(){
  const root=document.getElementById('questionnaireForm'),appendix=document.getElementById('questionnaireAppendix');if(!root||!questionnaire.schema)return;
  const data=questionnaire.schema;root.replaceChildren();
  const statusCard=document.getElementById('historyStatusCard');
  if(statusCard){
    statusCard.hidden=!data.groups.length;
    document.getElementById('historyStatusLabel').textContent=statusLabel(data.status);
    document.getElementById('historyStatusDescription').textContent=locale.lang==='zh'?'可选病史补充，供后续医生问诊参考。':'Optional history intake for subsequent clinician review.';
    document.getElementById('openHistory').textContent=data.status==='not_started'?(locale.lang==='zh'?'填写问卷':'Add history'):(locale.lang==='zh'?'修改问卷':'Edit history');
  }
  const title=locale.lang==='zh'?'相关病史补充':'Related history';
  document.getElementById('questionnaireTitle').textContent=title;
  document.getElementById('questionnaireLanguage').textContent=locale.lang==='zh'?'EN':'中文';
  document.getElementById('questionnaireIntro').textContent=locale.lang==='zh'?'根据模型提示选择性补充，所有问题均可跳过。':'Add history relevant to the model findings. Every question is optional.';
  data.groups.forEach(group=>{
    const section=el('section','questionnaire-group');section.append(el('h3',null,group.title));
    if(group.codes?.length)section.append(el('span','questionnaire-codes',group.codes.join(' · ')));
    group.questions.forEach(item=>{
      const wrap=el('label','questionnaire-item');wrap.append(el('span','question-text',item.text));let control;
      if(item.kind==='text'){control=document.createElement('textarea');control.rows=2;control.maxLength=800;control.placeholder=locale.lang==='zh'?'可选，最多 800 字':'Optional, up to 800 characters';}
      else {control=document.createElement('select');control.append(el('option',null,locale.lang==='zh'?'未回答':'Unanswered'));control.options[0].value='';item.options.forEach(o=>{const op=el('option',null,o.label);op.value=o.value;control.append(op);});}
      control.dataset.question=item.id;control.value=questionnaire.answers[item.id]||'';control.oninput=()=>questionnaire.answers[item.id]=control.value;wrap.append(control);section.append(wrap);
    });root.append(section);
  });
  const disclaimer=el('p','questionnaire-disclaimer',locale.lang==='zh'?'供医生问诊参考，不用于确诊或修改模型预测。若目前有胸痛、明显呼吸困难或晕厥，请及时联系当地急救或就医，不要等待本问卷。':'For clinician history-taking; this does not diagnose or modify model predictions. If you currently have chest pain, marked breathlessness or fainting, seek prompt local medical care; do not wait for this questionnaire.');root.append(disclaimer);
  if(appendix){appendix.hidden=!data.groups.length;appendix.replaceChildren();if(data.groups.length){const h=el('div','questionnaire-appendix-head');h.append(el('h3',null,locale.lang==='zh'?'患者自述 · 相关病史补充':'Patient-reported history'),el('span','pill subtle',statusLabel(data.status)));appendix.append(h);const p=el('p','muted small',locale.lang==='zh'?'可选病史问卷；答案供后续医生问诊参考。':'Optional history intake for subsequent clinician review.');appendix.append(p);data.groups.forEach(g=>{const sec=el('div','appendix-group');sec.append(el('strong',null,g.title));g.questions.forEach(item=>{const value=data.answers?.[item.id];let answer=value?item.options?.find(o=>o.value===value)?.label||value:(locale.lang==='zh'?'未回答':'Unanswered');sec.append(el('p',null,item.text+' · '+answer));});appendix.append(sec);});const edit=el('button','secondary',locale.lang==='zh'?'修改问卷':'Edit history');edit.onclick=()=>document.getElementById('questionnaireDialog').show();appendix.append(edit);}}
  document.querySelectorAll('.appendix-group p').forEach(node=>node.setAttribute('data-verbatim',''));
  if(typeof translatePage==='function')translatePage();
}
function statusLabel(s){return ({not_started:locale.lang==='zh'?'未填写':'Not started',draft:locale.lang==='zh'?'已保存草稿':'Draft saved',submitted:locale.lang==='zh'?'已提交':'Submitted',skipped:locale.lang==='zh'?'已跳过':'Skipped'})[s]||s;}
async function saveQuestionnaire(status='submitted'){
  const statusNode=document.getElementById('questionnaireStatus');statusNode.textContent=locale.lang==='zh'?'保存中…':'Saving…';
  const id=questionnaire.job;
  try{const data=await api('/api/jobs/'+id+'/questionnaire',{status,answers:questionnaire.answers});if(state.job!==id)return;questionnaire.schema={...questionnaire.schema,...data.questionnaire};questionnaire.drafts.set(id,{...questionnaire.answers});statusNode.textContent=locale.lang==='zh'?'已保存':'Saved';renderQuestionnaire();
    const job=await api('/api/jobs/'+id);if(state.job===id){state.result=job.result;document.getElementById('reportText').textContent=job.result.report;}
    setTimeout(()=>document.getElementById('questionnaireDialog').close(),350);}
  catch(e){statusNode.textContent=locale.lang==='zh'?'问卷保存失败，请重试。':'Unable to save history. Please try again.';}
}
document.getElementById('saveQuestionnaire').onclick=()=>saveQuestionnaire('submitted');
document.getElementById('skipQuestionnaire').onclick=()=>saveQuestionnaire(Object.values(questionnaire.answers).some(Boolean)?'draft':'skipped');
document.getElementById('closeQuestionnaire').onclick=()=>{
  if(JSON.stringify(questionnaire.answers)!==JSON.stringify(questionnaire.schema?.answers||{}))saveQuestionnaire('draft');
  else document.getElementById('questionnaireDialog').close();
};
document.getElementById('questionnaireLanguage').onclick=()=>document.getElementById('languageToggle').click();
document.getElementById('openHistory').onclick=()=>document.getElementById('questionnaireDialog').show();
