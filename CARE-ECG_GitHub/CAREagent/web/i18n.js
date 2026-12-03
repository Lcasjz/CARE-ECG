"use strict";
const locale = { lang: localStorage.getItem('careagent.language') === 'en' ? 'en' : 'zh', words: {}, nodes: new WeakMap(), attrs: new WeakMap() };
const localeReady = fetch('/translations.json').then(r => r.json()).then(words => {locale.words=words; translatePage();});
function t(value) {
  if (value == null || locale.lang==='zh') return value;
  const s=String(value), trimmed=s.trim();
  if (Object.hasOwn(locale.words,trimmed)) return s.replace(trimmed,locale.words[trimmed]);
  const compact=trimmed.replace(/\s+/g,' ');
  if (Object.hasOwn(locale.words,compact)) return s.replace(trimmed,locale.words[compact]);
  let out=s;
  for(const [zh,en] of Object.entries(locale.words).sort((a,b)=>b[0].length-a[0].length)){
    if(zh.length>1 && /[\u4e00-\u9fff]/.test(zh))out=out.split(zh).join(en);
  }
  // Short labels and trace phrases are generated after the initial render.
  // These conservative replacements keep dynamic evidence readable in English.
  const terms=[['导联','lead'],['记录','record'],['标签','label'],['触发','triggered'],['未触发','not triggered'],['测量','measurement'],['检查','review'],['质量','quality'],['模型分数','model score'],['阈值','threshold'],['已完成','complete'],['本地','local'],['秒','s'],['搏','beats'],['候选','candidates'],['条待复核','items for review'],['项待复核','items for review']];
  for(const [zh,en] of terms)out=out.split(zh).join(en);
  return out.replace(/；/g,'; ').replace(/。/g,'. ').replace(/：/g,': ').replace(/、/g,', ');
}
function translatePage() {
  document.documentElement.lang=locale.lang==='zh'?'zh-CN':'en';
  document.title=locale.lang==='zh'?'CAREagent · 心电判读工作台':'CAREagent · ECG review workspace';
  const walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  while(walker.nextNode()){
    const node=walker.currentNode, parent=node.parentElement;
    if(!parent || parent.closest('script,style,textarea,.chat-content,#languageToggle,#questionnaireLanguage,[data-verbatim]'))continue;
    let entry=locale.nodes.get(node);
    if(!entry || (node.nodeValue!==entry.original && node.nodeValue!==entry.translated))entry={original:node.nodeValue};
    entry.translated=t(entry.original);locale.nodes.set(node,entry);
    const target=locale.lang==='zh'?entry.original:entry.translated;
    if(node.nodeValue!==target)node.nodeValue=target;
  }
  document.querySelectorAll('[title],[placeholder],[aria-label]').forEach(node=>{
    const entries=locale.attrs.get(node)||{};
    for(const attr of ['title','placeholder','aria-label']){
      if(!node.hasAttribute(attr))continue;
      const value=node.getAttribute(attr);let entry=entries[attr];
      if(!entry || (value!==entry.original && value!==entry.translated))entry={original:value};
      entry.translated=t(entry.original);entries[attr]=entry;
      const target=locale.lang==='zh'?entry.original:entry.translated;
      if(value!==target)node.setAttribute(attr,target);
    }
    locale.attrs.set(node,entries);
  });
  const button=document.getElementById('languageToggle');
  if(button){const label=locale.lang==='zh'?'EN':'中文';if(button.textContent!==label)button.textContent=label;button.setAttribute('aria-label',locale.lang==='zh'?'Switch to English':'切换到中文');}
}
let translationFrame;
new MutationObserver(()=>{cancelAnimationFrame(translationFrame);translationFrame=requestAnimationFrame(translatePage);}).observe(document.body,{childList:true,subtree:true,characterData:true});
document.getElementById('languageToggle').onclick=async()=>{
  const button=document.getElementById('languageToggle');button.disabled=true;
  const previous=locale.lang;locale.lang=previous==='zh'?'en':'zh';localStorage.setItem('careagent.language',locale.lang);
  try{
    if(state.job && state.result){
      const currentView=document.querySelector('[data-view].selected')?.dataset.view||'workspace';
      const saved={start:state.start,layout:state.layout,lead:state.lead,beat:state.beat,focusList:state.focusList};
      const job=await api('/api/jobs/'+state.job);show(job);Object.assign(state,saved);sync();time(saved.start);view(currentView);
    }
    translatePage();
    if(typeof renderQuestionnaire==='function')renderQuestionnaire();
  }catch(e){locale.lang=previous;localStorage.setItem('careagent.language',previous);err(e.message);translatePage();}
  finally{button.disabled=false;}
};
