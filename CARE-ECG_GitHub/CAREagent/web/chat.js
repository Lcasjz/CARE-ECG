"use strict";
const chat = { poll: null, request: 0, pending: new Map(), drafts: new Map() };
function evidenceLabel(id) {
  if(id==='model-conclusion')return '模型初步结论';
  if (id.startsWith("interval-")) return id.slice(9) + " 测量";
  if (id.startsWith("prediction-")) return id.slice(11) + " 模型提示";
  if (id.startsWith("quality-")) return id.slice(8) + " 质量";
  const item = state.result?.review_items.find((x) => x.id === id);
  return item?.title || (id === "voltage-summary" ? "电压测量" : "相关证据");
}
function openEvidence(id) {
  view("workspace");
  if (id.startsWith("interval-")) {
    focus(id.slice(9), true);
    return;
  }
  if (id.startsWith("prediction-")) {
    $("showAll").checked = true;
    predictions();
  }
  let target = $(id);
  if(id==='model-conclusion')target=$('modelConclusion');
  if (!target && state.result?.review_items.some((x) => x.id === id))
    target = $("reviewCard");
  if (!target)
    target = id === "quality-summary" ? $("qualityCard") : $("measurementCard");
  for (let parent = target.parentElement; parent; parent = parent.parentElement)
    if (parent.tagName === "DETAILS") parent.open = true;
  target.scrollIntoView({ behavior: "smooth", block: "center" });
  target.classList.remove("flash");
  requestAnimationFrame(() => target.classList.add("flash"));
}
function renderChat(data) {
  const signature = JSON.stringify([
    state.job,
    data.state,
    data.messages,
    data.error,
    data.pending,
  ]);
  if (chat.signature === signature) return;
  chat.signature = signature;
  $("chatMessages").replaceChildren();
  const messages = data.messages || [];
  if (!messages.length && data.state !== "running") {
    const empty = el("div", "chat-empty");
    empty.append(
      el("span", "chat-glyph", "∿"),
      el("h3", null, "一起读懂这份报告"),
      el("p", null, "从你关心的结果开始提问。"),
    );
    $("chatMessages").append(empty);
  }
  for (const message of messages) {
    const box = el("article", "chat-message " + message.role);
    box.append(
      el("div", "chat-author", message.role === "user" ? "你" : "CAREagent"),
      el("div", "chat-content", message.content),
    );
    if (message.evidence_ids?.length) {
      const citations = el("div", "chat-citations");
      for (const id of message.evidence_ids) {
        const button = el("button", "evidence-link", evidenceLabel(id));
        button.onclick = () => openEvidence(id);
        citations.append(button);
      }
      box.append(citations);
    }
    if (message.role === "assistant") {
      const copy = el("button", "chat-copy", "复制");
      copy.onclick = async () => {
        try {
          await navigator.clipboard.writeText(message.content);
          copy.textContent = "已复制";
          setTimeout(() => (copy.textContent = "复制"), 1800);
        } catch (e) {
          copy.textContent = "请选中文字复制";
        }
      };
      box.append(copy);
    }
    $("chatMessages").append(box);
  }
  if (data.state === "running") {
    const pending = data.pending || chat.pending.get(state.job);
    if (pending) {
      const bubble = el("article", "chat-message user");
      bubble.append(
        el("div", "chat-author", "你"),
        el("div", "chat-content", pending),
      );
      $("chatMessages").append(bubble);
    }
    const wait = el("div", "chat-thinking");
    wait.append(el("i", "spinner"), el("span", null, "正在阅读报告…"));
    $("chatMessages").append(wait);
  }
  const running = data.state === "running";
  $("sendChat").disabled = running || !state.health.llm.enabled;
  $("clearChat").disabled = running || !messages.length;
  $("chatInput").disabled = running || !state.health.llm.enabled;
  document
    .querySelectorAll("[data-question]")
    .forEach((b) => (b.disabled = running || !state.health.llm.enabled));
  $("chatStatus").textContent =
    data.error ||
    (state.health.llm.enabled ? "" : "AI 服务未配置，请在设置完成后重试。");
  $("chatStatus").classList.toggle("error-text", !!data.error);
  $("chatMessages").scrollTop = $("chatMessages").scrollHeight;
}
async function loadChat() {
  if (!state.job) return;
  const id = state.job,
    request = ++chat.request;
  if(chat.visibleJob!==id){$('chatMessages').replaceChildren();$('chatStatus').textContent='';$('chatInput').value='';chat.signature=null;chat.visibleJob=id;}
  $('sendChat').disabled=true;
  chat.signature=null;
  clearTimeout(chat.poll);
  $("chatModel").textContent = state.health.llm.model || "AI 助手";
  $("chatInput").value = chat.drafts.get(id) || "";
  const r = state.result;
  $("chatContext").replaceChildren();
  const codes = r.predictions.filter((p) => p.triggered);
  $("chatContext").append(el("p", "tiny", "记录 " + id.slice(0, 8)));
  codes.forEach((p) => {
    const b = el("button", "context-finding");
    b.append(el("strong", null, p.code), el("span", null, predictionName(p)));
    b.onclick = () => openEvidence(p.evidence_id);
    $("chatContext").append(b);
  });
  if (!codes.length)
    $("chatContext").append(el("p", "muted", "未触发候选标签"));
  $("chatContext").append(
    el(
      "div",
      "context-count",
      r.review_items.filter((x) => x.level === "review").length + " 项待复核",
    ),
  );
  try {
    const data = await api("/api/jobs/" + id + "/chat");
    if (state.job !== id || request !== chat.request) return;
    renderChat(data);
    if (data.state === "running")
      chat.poll = setTimeout(() => pollChat(id), 800);
  } catch (e) {
    if (state.job === id) {
      $("chatStatus").textContent = "无法加载对话，请稍后重试。";
      $("sendChat").disabled = true;
    }
  }
}
async function pollChat(id) {
  try {
    const data = await api("/api/jobs/" + id + "/chat");
    if (state.job !== id) return;
    renderChat(data);
    if (data.state === "running")
      chat.poll = setTimeout(() => pollChat(id), 800);
    else {
      chat.pending.delete(id);
      if (data.state === "failed") {
        $("chatInput").value = chat.drafts.get(id) || data.pending || "";
      } else {
        chat.drafts.delete(id);
        $("chatInput").value = "";
      }
    }
  } catch (e) {
    if (state.job === id) {
      $("chatStatus").textContent = "连接中断，可重新打开对话查看结果。";
      $("sendChat").disabled = false;
      $("chatInput").disabled = false;
    }
  }
}
async function sendChat(question) {
  const id = state.job,
    text = question.trim();
  if (!id || !text || text.length > 1200 || $("sendChat").disabled) return;
  chat.drafts.set(id, text);
  $("sendChat").disabled = true;
  $("chatInput").disabled = true;
  $("chatStatus").textContent = "";
  try {
    await api("/api/jobs/" + id + "/chat", { message: text, language:locale.lang });
    chat.pending.set(id, text);
    if (state.job === id) {
      $("chatInput").value = "";
      await pollChat(id);
    }
  } catch (e) {
    if (state.job === id) {
      $("chatStatus").textContent = e.message;
      $("chatInput").disabled = false;
      $("sendChat").disabled = false;
    }
  }
}
$("chatForm").onsubmit = (e) => {
  e.preventDefault();
  sendChat($("chatInput").value);
};
$("chatInput").oninput = () => chat.drafts.set(state.job, $("chatInput").value);
$("chatInput").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    $("chatForm").requestSubmit();
  }
};
document
  .querySelectorAll("[data-question]")
  .forEach((b) => (b.onclick = () => sendChat(t(b.dataset.question))));
$("clearChat").onclick = async () => {
  const id = state.job;
  try {
    await api("/api/jobs/" + id + "/chat/clear", {});
    chat.pending.delete(id);
    chat.drafts.delete(id);
    if (state.job === id) loadChat();
  } catch (e) {
    $("chatStatus").textContent = e.message;
  }
};
$("reportToChat").onclick = () => view("chat");
$("toggleRecords").onclick = () => {
  const open = document.body.classList.toggle("records-open");
  $("toggleRecords").setAttribute("aria-expanded", String(open));
};

function renderReportSummary() {
  const r = state.result;
  if (!r) return;
  renderConclusion();
  const root = $("reportSummary");
  root.replaceChildren();
  const c=r.conclusion;
  if(c){
    const conclusion=el('section','report-conclusion '+c.status);
    conclusion.append(el('span','conclusion-caption','模型初步结论'),el('h3',null,c.title),el('p',null,c.summary));
    if(c.findings.length){const line=el('div','report-conclusion-scores');c.findings.forEach(p=>{const b=el('button',null,p.code+' '+p.score_percent.toFixed(2)+'%');b.onclick=()=>openEvidence(p.evidence_id);line.append(b);});conclusion.append(line);}
    conclusion.append(el('p','report-conclusion-recommendation',c.recommendation),el('small',null,'百分比为模型分数，非患病概率或病情严重程度。'));
    root.append(conclusion);
  }
  const headings = ["模型提示", "自动测量", "复核事项"];
  const sections = headings.map((title) => {
    const section = el("section", "report-section");
    section.append(el("h3", null, title));
    root.append(section);
    return section;
  });
  const triggered = r.predictions
    .filter((p) => p.triggered)
    .slice()
    .sort((a, b) => b.score - a.score);
  if (!triggered.length)
    sections[0].append(el("p", "muted", "没有标签达到保存阈值。"));
  for (const p of triggered) {
    const row = el("button", "report-finding");
    const title = el("div");
    title.append(el("strong", null, predictionName(p)), el("span", "tiny", p.code));
    const score = el("span", "report-score", '模型分数 '+(p.score*100).toFixed(2)+'%');
    row.append(title, score);
    row.onclick = () => openEvidence(p.evidence_id);
    sections[0].append(row);
  }
  const table = el("table", "report-measures"),
    thead = el("thead"),
    tr = el("tr");
  ["导联", "心率 / bpm", "PR / ms", "QRS / ms"].forEach((s) =>
    tr.append(el("th", null, s)),
  );
  thead.append(tr);
  table.append(thead);
  const body = el("tbody");
  for (const [lead, m] of Object.entries(r.measurements.intervals)) {
    const row = el("tr");
    [lead, fmt(m.heart_rate_bpm), fmt(m.pr_ms), fmt(m.qrs_ms)].forEach((s) =>
      row.append(el("td", null, s)),
    );
    body.append(row);
  }
  table.append(body);
  sections[1].append(table);
  if (r.measurements.voltage) {
    const v = r.measurements.voltage;
    sections[1].append(
      el(
        "p",
        "report-voltage",
        "Sokolow–Lyon " +
          fmt(v.sokolow_lyon_mv, 3) +
          " mV · Cornell " +
          fmt(v.cornell_mv, 3) +
          " mV",
      ),
    );
  }
  for (const item of r.review_items) {
    const detail = el("details", "report-review"),
      summary = el("summary", null, item.title);
    detail.append(summary, el("p", null, item.detail));
    const links = el("div", "chat-citations");
    item.evidence_ids.forEach((id) => {
      const b = el("button", "evidence-link", evidenceLabel(id));
      b.onclick = () => openEvidence(id);
      links.append(b);
    });
    detail.append(links);
    sections[2].append(detail);
  }
  const question = el("button", "report-ask");
  question.append(
    el("span", null, "想进一步了解这些结果？"),
    el("strong", null, "向 AI 提问 →"),
  );
  question.onclick = () => view("chat");
  root.append(question);
}

function renderConclusion(){
  const c=state.result?.conclusion,root=$('modelConclusion');root.replaceChildren();
  if(!c)return;
  root.className='model-conclusion '+c.status;
  const header=el('div','conclusion-heading');header.append(el('span','conclusion-caption','模型初步结论'),el('strong',null,c.title));root.append(header);
  if(!c.findings.length)root.append(el('p','conclusion-summary',c.summary));
  if(c.findings.length){const findings=el('div','conclusion-findings');for(const p of c.findings){const button=el('button','conclusion-finding');button.append(el('span',null,p.name),el('strong',null,p.score_percent.toFixed(2)+'%'),el('small',null,'模型分数'));button.title='标签阈值 '+p.threshold_percent.toFixed(2)+'%';button.onclick=()=>openEvidence(p.evidence_id);findings.append(button);}root.append(findings);}
  root.append(el('p','conclusion-recommendation',c.recommendation));
  for(const note of c.review_notes)root.append(el('p','conclusion-review',note));
  root.append(el('span','conclusion-scope','百分比为模型分数，非患病概率或病情严重程度。'));
}
