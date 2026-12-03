"use strict";
const $ = (id) => document.getElementById(id),
  LEADS = [
    "I",
    "II",
    "III",
    "aVR",
    "aVL",
    "aVF",
    "V1",
    "V2",
    "V3",
    "V4",
    "V5",
    "V6",
  ];
const state = {
  health: null,
  result: null,
  job: null,
  files: [],
  layout: "all",
  lead: "II",
  start: 0,
  beat: -1,
  busy: false,
  plots: [],
};
const TOOL_NAMES = {
  input_validation: "输入校验",
  quality_screen: "质量筛查",
  care_inference: "CARE 冻结模型推理",
  measure_intervals: "按需间期测量",
  measure_voltage: "电压测量",
  review_signal_quality: "定向质量复核",
  evidence_review: "证据一致性核查",
  report_template: "证据报告",
};
const DEMOS = {
  crbbb: ["传导线索", "V1 / V6 核查", "∿"],
  "1avb": ["间期核查", "PR 测量", "↔"],
  norm: ["基础判读", "完整流程", "○"],
};
function el(tag, cls, text) {
  const n = document.createElement(tag);
  if (cls) n.className = cls;
  if (text !== undefined) n.textContent = text;
  return n;
}
function fmt(v, d = 1) {
  return Number.isFinite(v) ? v.toFixed(d) : "不可用";
}
function predictionName(p){return state.result?.prediction_names?.[p.code]||p.name;}
async function api(path, body) {
  path += (path.includes('?') ? '&' : '?') + 'lang=' + locale.lang;
  const r = await fetch(
    path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-CAREagent-Token": state.health.session_token,
          },
          body: JSON.stringify(body),
        },
  );
  const d = await r.json();
  if (!r.ok) throw Error(d.error || "请求失败");
  return d;
}
function err(s) {
  $("inputError").textContent = s;
  $("inputError").hidden = false;
}
function clear() {
  $("inputError").hidden = true;
}
async function init() {
  try {
    await localeReady;
    state.health = await api("/api/health");
    $("serverStatus").textContent = "本地服务就绪";
    $("modelStatus").textContent =
      state.health.model.available ? "CARE-ECG · seed " + state.health.model.seed + " · 固定权重" : "CARE 模型未配置";
    $("modelHash").textContent = state.health.model.checkpoint_sha256 || "";
    if (!state.health.demo_cases.length) {
      $("demoCards").hidden = true;
      $("demoCards").previousElementSibling.hidden = true;
    }
    for (const x of state.health.demo_cases) {
      const o = el("option", null, x.title);
      o.value = x.id;
      $("demo").append(o);
      const m = DEMOS[x.id] || [x.title, "公开记录", "∿"],
        b = el("button", "demo-card");
      b.dataset.demo = x.id;
      b.append(
        el("span", "demo-icon", m[2]),
        (() => {
          const t = el("div");
          t.append(el("strong", null, m[0]), el("small", null, m[1]));
          return t;
        })(),
      );
      b.onclick = () => selectDemo(x.id);
      $("demoCards").append(b);
    }
    updateLLM();
    await history();
  } catch (e) {
    $("serverStatus").textContent = "服务未连接";
    err(e.message);
  }
}
function updateLLM() {
  const l = state.health.llm;
  $("llmStatus").textContent =
    (state.result?.llm_status && state.result.llm_status !== "尚未调用"
      ? state.result.llm_status
      : "") ||
    (l.enabled
      ? "已配置 " + l.model + "；点击后连接本地服务。"
      : "尚未配置服务地址与模型名。当前使用规则模板报告。");
  $("llm").disabled = !state.result || !l.enabled;
}
function selectDemo(id) {
  if (state.busy) return;
  $("demo").value = id;
  state.files = [];
  $("files").value = "";
  $("fileLabel").textContent = "拖放或选择波形文件";
  document
    .querySelectorAll(".demo-card")
    .forEach((b) => b.classList.toggle("selected", b.dataset.demo === id));
  clear();
}
function selectFiles(fs) {
  if (state.busy) return;
  state.files = [...fs];
  $("demo").value = "";
  document
    .querySelectorAll(".demo-card")
    .forEach((b) => b.classList.remove("selected"));
  $("fileLabel").textContent =
    state.files.map((f) => f.name).join(" + ") || "拖放或选择波形文件";
  clear();
}
$("files").onchange = () => selectFiles($("files").files);
$("demo").onchange = () => selectDemo($("demo").value);
["dragover", "dragenter"].forEach((x) =>
  $("dropZone").addEventListener(x, (e) => {
    e.preventDefault();
    $("dropZone").classList.add("dragging");
  }),
);
["dragleave", "drop"].forEach((x) =>
  $("dropZone").addEventListener(x, (e) => {
    e.preventDefault();
    $("dropZone").classList.remove("dragging");
    if (x === "drop") selectFiles(e.dataTransfer.files);
  }),
);
function b64(f) {
  return new Promise((ok, no) => {
    const r = new FileReader();
    r.onload = () => ok(r.result.split(",")[1]);
    r.onerror = no;
    r.readAsDataURL(f);
  });
}
function busy(v) {
  state.busy = v;
  $("analyze").disabled = v;
  $("progress").hidden = !v;
  $("files").disabled = v;
  document
    .querySelectorAll(".demo-card,.history-item")
    .forEach((b) => (b.disabled = v || b.dataset.failed === "true"));
  $("analyze").textContent = v ? "正在分析…" : "开始分析 →";
}
$("analyze").onclick = async () => {
  clear();
  try {
    let p;
    if ($("demo").value) p = { demo: $("demo").value };
    else {
      if (!state.files.length) throw Error("请先选择示例，或导入波形文件。");
      if (state.files.reduce((s, f) => s + f.size, 0) > 24 * 1024 * 1024)
        throw Error("文件合计超过 24 MB。");
      p = {
        files: await Promise.all(
          state.files.map(async (f) => ({ name: f.name, data: await b64(f) })),
        ),
      };
    }
    busy(true);
    const j = await api("/api/analyze", p);
    poll(j.id);
  } catch (e) {
    err(e.message);
    busy(false);
  }
};
async function poll(id) {
  try {
    const j = await api("/api/jobs/" + id);
    if (j.state === "failed") throw Error(j.error);
    if (j.state !== "complete") {
      $("progressText").textContent = j.stage;
      setTimeout(() => poll(id), 650);
      return;
    }
    show(j);
    busy(false);
    history();
  } catch (e) {
    err(e.message);
    busy(false);
  }
}
async function history() {
  try {
    const d = await api("/api/cases");
    $("caseCount").textContent = d.cases.length;
    if (!d.cases.length) return;
    $("history").replaceChildren();
    d.cases.forEach((x) => {
      const b = el(
        "button",
        "history-item" + (x.id === state.job ? " active" : ""),
      );
      b.append(
        el("strong", null, x.title),
        el("small", null, locale.lang === 'zh'
          ? x.triggered_count + " 个候选 · " + x.id.slice(0, 6)
          : x.triggered_count + " candidate labels · " + x.id.slice(0, 6)),
      );
      b.disabled = x.state !== "complete";
      b.dataset.failed = String(x.state !== "complete");
      b.onclick = async () => {
        try {
          const j = await api("/api/jobs/" + x.id);
          show(j);
          history();
        } catch (e) {
          err(e.message);
        }
      };
      $("history").append(b);
    });
  } catch (e) {
    /* history is convenience only */
  }
}
function show(j) {
  state.job = j.id;
  state.result = j.result;
  state.start = 0;
  state.layout = "all";
  state.lead = "II";
  state.beat = -1;
  $("welcome").hidden = true;
  $("resultArea").hidden = false;
  $("reportTab").disabled = false;
  $("chatTab").disabled = false;
  document.body.classList.add("has-result");
  document.body.classList.remove("records-open");
  $("toggleRecords").setAttribute("aria-expanded", "false");
  $("pageTitle").textContent = "心电判读";
  $("contextNote").textContent = "拖动平移 · 滚轮缩放";
  $("qualityDetail").textContent = "点击导联查看详情";
  $("copyStatus").textContent = "";
  $("caseMeta").textContent = "记录 " + j.id.slice(0, 8);
  $("inputMeta").textContent =
    j.result.input.sampling_hz + " Hz · 10 秒 · 12 导联";
  const r = state.result,
    tri = r.predictions.filter((p) => p.triggered),
    ms = Object.values(r.measurements.intervals);
  if (Object.keys(r.measurements.intervals).length >= 3) {
    state.layout = 'focus';
    state.focusList = Object.keys(r.measurements.intervals);
  }
  $("statPred").textContent = tri.length;
  $("statReview").textContent = r.review_items.filter(
    (i) => i.level === "review",
  ).length;
  $("statQuality").textContent = r.quality.flagged_count + " / 12";
  $("statMeasure").textContent =
    ms.filter((m) => Number.isFinite(m.qrs_ms)).length + " / " + ms.length;
  $("reportBadge").textContent = "";
  $("reportText").textContent = r.report;
  $("reportMode").textContent = r.llm_report ? "AI 整理" : "CARE 报告";
  $("exportHtml").disabled = false;
  $("exportJson").disabled = false;
  predictions();
  measurements();
  quality();
  reviews();
  trace();
  leads();
  $("leadPick").replaceChildren();
  Object.keys(r.measurements.intervals).forEach((l) => {
    const o = el("option", null, l);
    o.value = l;
    $("leadPick").append(o);
  });
  updateLLM();
  view("workspace");
  time(0);
  renderReportSummary();
  sync();
  if(typeof loadQuestionnaire==='function')loadQuestionnaire(j);
}
function related(c) {
  return /^(CRBBB|IRBBB|CLBBB|ILBBB|IVCD)$/.test(c)
    ? ["II", "V1", "V6"]
    : /^(LVH|RVH|SEHYP)$/.test(c)
      ? ["V1", "V3", "V5", "V6"]
      : c === "1AVB"
        ? ["II"]
        : [];
}
function predictions() {
  const r = state.result,
    rows = (
      $("showAll").checked
        ? r.predictions
        : r.predictions.filter((p) => p.triggered)
    )
      .slice()
      .sort((a, b) => b.score - a.score);
  $("triggerCount").textContent = r.predictions.filter(
    (p) => p.triggered,
  ).length;
  $("predictions").replaceChildren();
  rows.forEach((p) => {
    const b = el("button", "prediction" + (!p.triggered ? " inactive" : ""));
    b.id = p.evidence_id;
    const h = el("div", "prediction-heading");
    h.append(el("strong", null, p.code), el("span", null, (p.score*100).toFixed(2)+'%'));
    const bar = el("div", "score-bar"),
      fill = el("i"),
      mark = el("b");
    fill.style.width = p.score * 100 + "%";
    mark.style.left = p.threshold * 100 + "%";
    bar.append(fill, mark);
    const foot = el("div", "prediction-threshold");
    foot.append(
      el("span", null, "模型分数"),
      el(
        "span",
        null,
        "阈值 " +
          (p.threshold*100).toFixed(2) + '%' +
          " · " +
          (p.triggered ? "已触发" : "未触发"),
      ),
    );
    b.append(h, el("div", "prediction-name", predictionName(p)), bar, foot);
    b.onclick = () => {
      const ls = related(p.code);
      if (ls.length) {
        state.layout = ls.length === 1 ? "single" : "focus";
        state.focusList = ls;
        state.lead = ls[0];
        $("contextNote").textContent = p.code + " · 核查导联 " + ls.join(" / ");
        sync();
      } else {
        $("contextNote").textContent = p.code + " 暂无专门核查工具。";
        state.layout = "all";
        sync();
      }
    };
    $("predictions").append(b);
  });
  if (!rows.length)
    $("predictions").append(el("p", "muted small", "没有标签达到保存阈值。"));
}
$("showAll").onchange = predictions;
function measurements() {
  const r = state.result;
  $("measurements").replaceChildren();
  Object.entries(r.measurements.intervals).forEach(([l, m]) => {
    const b = el("div", "measure-row");
    b.id = m.evidence_id;
    const tr = el("div", "measure-track"),
      i = el("i");
    i.style.width =
      (Number.isFinite(m.qrs_ms) ? Math.min((m.qrs_ms / 250) * 100, 100) : 0) +
      "%";
    tr.append(i);
    b.append(
      el("strong", null, l),
      tr,
      el(
        "span",
        "measure-value",
        Number.isFinite(m.qrs_ms) ? fmt(m.qrs_ms) + " ms" : "不可用",
      ),
      el(
        "div",
        "measure-meta",
        "心率 " +
          fmt(m.heart_rate_bpm) +
          " bpm · PR " +
          fmt(m.pr_ms) +
          " ms · 有效 QRS " +
          m.valid_qrs_beats +
          " 搏" +
          (m.error ? " · " + m.error : ""),
      ),
    );
    b.onclick = () => focus(l, true);
    $("measurements").append(b);
  });
  const v = r.measurements.voltage;
  if (v)
    $("measurements").append(
      el(
        "div",
        "measure-voltage",
        "电压读数 · Sokolow–Lyon " +
          fmt(v.sokolow_lyon_mv, 3) +
          " mV · Cornell " +
          fmt(v.cornell_mv, 3) +
          " mV",
      ),
    );
}
function quality() {
  const r = state.result;
  $("qualityRows").replaceChildren();
  $("qualitySummary").textContent = r.quality.flagged_count + " 个导联有标记";
  r.quality.leads.forEach((q) => {
    const b = el(
      "button",
      "quality-lead" + (q.flags.length ? " flag" : ""),
      (q.flags.length ? "△ " : "○ ") + q.lead,
    );
    b.id = q.evidence_id;
    b.onclick = () => {
      $("qualityDetail").textContent =
        q.lead +
        " · " +
        (q.flags.join("；") || "未触发本轮筛查规则") +
        "。SD " +
        fmt(q.std_mv, 3) +
        " mV；高频比 " +
        fmt(q.high_frequency_ratio, 3) +
        "；低频比 " +
        fmt(q.baseline_ratio, 3) +
        "；平直比例 " +
        fmt(q.flat_fraction, 3) +
        "。";
      focus(q.lead, false);
    };
    $("qualityRows").append(b);
  });
}
function reviews() {
  const r = state.result;
  $("reviewItems").replaceChildren();
  if (!r.review_items.length)
    $("reviewItems").append(
      el("p", "muted small", "本轮核查未产生复核项，不代表已完成临床判读。"),
    );
  r.review_items.forEach((x) => {
    const d = el("div", "review-item " + (x.level === "info" ? "info" : ""));
    d.append(el("h4", null, x.title), el("p", null, x.detail));
    x.evidence_ids.forEach((id) => {
      const b = el(
        "button",
        "evidence-link",
        id.replace("prediction-", "").replace("interval-", "") + " 证据",
      );
      b.onclick = () => {
        view("workspace");
        if (id.startsWith("interval-")) {
          focus(id.slice(9), true);
          return;
        }
        const t = $(id);
        if (t) t.scrollIntoView({ behavior: "smooth", block: "center" });
      };
      d.append(b);
    });
    $("reviewItems").append(d);
  });
}
function trace() {
  $("trace").replaceChildren();
  $("executionLog")?.replaceChildren();
  state.result.trace.forEach((t) => {
    const li = el("li");
    li.append(
      el("b", null, TOOL_NAMES[t.tool] || t.tool),
      el("span", null, t.reason + " · " + t.elapsed_seconds.toFixed(1) + " 秒"),
    );
    $("trace").append(li);
    if ($("executionLog")) {
      const compact = el("li");
      compact.append(el("b", null, TOOL_NAMES[t.tool] || t.tool), el("span", null, t.details?.leads?.join(' / ') || '—'), el('time',null,'t + '+t.elapsed_seconds.toFixed(2)+' s'));
      compact.title=t.reason;
      $("executionLog").append(compact);
    }
  });
  $("auditText").textContent = JSON.stringify(
    {
      input: state.result.input,
      policy_version: state.result.policy_version,
      prediction_sha256: state.result.prediction_sha256,
      tool_plan: state.result.plan,
    },
    null,
    2,
  );
}
function leads() {
  $("leadSelector").replaceChildren();
  LEADS.forEach((l) => {
    const b = el("button", l === state.lead ? "selected" : "", l);
    b.onclick = () => focus(l, false);
    $("leadSelector").append(b);
  });
}
function focus(l, beat) {
  state.lead = l;
  state.layout = "single";
  state.beat = -1;
  if ([...$("leadPick").options].some((o) => o.value === l))
    $("leadPick").value = l;
  sync();
  if (beat) window.setTimeout(() => window.selectFirstBeat(), 0);
  $("waveContainer").scrollIntoView({ behavior: "smooth", block: "center" });
}
function sync() {
  ["allLeads", "focusLeads", "singleLead"].forEach((id, i) =>
    $(id).classList.toggle(
      "selected",
      state.layout === ["all", "focus", "single"][i],
    ),
  );
  document
    .querySelectorAll("#leadSelector button")
    .forEach((b) =>
      b.classList.toggle("selected", b.textContent === state.lead),
    );
  draw();
  beatInfo();
}
$("allLeads").onclick = () => {
  state.layout = "all";
  sync();
};
$("focusLeads").onclick = () => {
  state.layout = "focus";
  state.focusList = ["II", "V1", "V6"];
  sync();
};
$("singleLead").onclick = () => {
  state.layout = "single";
  sync();
};
function time(v) {
  const d = +$("seconds").value;
  state.start = Math.max(0, Math.min(10 - d, +v));
  $("timeStart").max = 10 - d;
  $("timeStart").value = state.start;
  $("timeStart").disabled = d === 10;
  $("timeLabel").textContent =
    state.start.toFixed(2) + "–" + (state.start + d).toFixed(2) + " s";
  draw();
}
$("timeStart").oninput = (e) => time(e.target.value);
$("seconds").onchange = () => time(state.start);
$("range").onchange = draw;
$("panLeft").onclick = () => time(state.start - +$("seconds").value / 2);
$("panRight").onclick = () =>
  time(state.start + Number($("seconds").value) / 2);
function beatInfo() {
  const l = $("leadPick").value,
    b = state.result?.measurements.intervals[l]?.boundaries || [];
  $("prevBeat").disabled = !b.length;
  $("nextBeat").disabled = !b.length;
  $("beatInfo").textContent = b[state.beat]
    ? (locale.lang === 'zh' ? "第 " : "Beat ") +
      (state.beat + 1) +
      " / " +
      b.length +
      (locale.lang === 'zh' ? " 搏 · " : " · ") +
      b[state.beat].onset_s.toFixed(3) +
      "–" +
      b[state.beat].offset_s.toFixed(3) +
      " s"
    : locale.lang === 'zh'
      ? "共 " + b.length + " 个自动边界 · 点击逐搏查看"
      : b.length + " automatic boundaries · Select a beat to inspect";
}
window.selectFirstBeat = () => {
  state.beat = -1;
  beat(1);
};
function beat(d) {
  const b =
    state.result.measurements.intervals[$("leadPick").value]?.boundaries || [];
  if (!b.length) return;
  state.beat = (state.beat + d + b.length) % b.length;
  $("seconds").value = "2";
  time((b[state.beat].onset_s + b[state.beat].offset_s) / 2 - 1);
  state.layout = "single";
  state.lead = $("leadPick").value;
  sync();
}
$("prevBeat").onclick = () => beat(-1);
$("nextBeat").onclick = () => beat(1);
$("leadPick").onchange = () => {
  state.beat = -1;
  focus($("leadPick").value, false);
};
function draw() {
  if (!state.result || $("workspaceView").hidden) return;
  const c = $("wave"),
    w = $("waveContainer").clientWidth;
  if (!w) return;
  const d = window.devicePixelRatio || 1,
    ls =
      state.layout === "all"
        ? LEADS
        : state.layout === "focus"
          ? state.focusList || ["II", "V1", "V6"]
          : [state.lead],
    cols = state.layout === "all" && w > 540 ? 2 : 1,
    rows = Math.ceil(ls.length / cols),
    ch = state.layout === "single" ? 300 : state.layout === "focus" ? 145 : 82,
    h = rows * ch + 23;
  c.style.height = h + "px";
  c.width = w * d;
  c.height = h * d;
  const x = c.getContext("2d");
  x.scale(d, d);
  x.fillStyle = "#fffcf9";
  x.fillRect(0, 0, w, h);
  const sec = +$("seconds").value,
    ran = +$("range").value,
    fs = state.result.waveform.fs;
  let clipped = 0;
  state.plots = [];
  ls.forEach((l, k) => {
    const col = k % cols,
      row = Math.floor(k / cols),
      cw = w / cols,
      px = col * cw + 39,
      py = row * ch + 8,
      pw = cw - 51,
      ph = ch - 23,
      cy = py + ph / 2,
      sc = ph / (ran * 2);
    state.plots.push({ lead: l, x: px, y: py, w: pw, h: ph });
    x.save();
    x.beginPath();
    x.rect(px, py, pw, ph);
    x.clip();
    for (
      let t = Math.ceil(state.start / 0.2) * 0.2;
      t <= state.start + sec + 0.001;
      t += 0.2
    ) {
      const xx = px + ((t - state.start) / sec) * pw;
      x.strokeStyle =
        Math.abs(t - Math.round(t)) < 0.01 ? "#eaded2" : "#f4ebe1";
      x.beginPath();
      x.moveTo(xx, py);
      x.lineTo(xx, py + ph);
      x.stroke();
    }
    for (let v = -Math.floor(ran); v <= ran; v++) {
      x.strokeStyle = v === 0 ? "#e0d7c9" : "#f1e8dc";
      x.beginPath();
      x.moveTo(px, cy - v * sc);
      x.lineTo(px + pw, cy - v * sc);
      x.stroke();
    }
    for (const [i, b] of (
      state.result.measurements.intervals[l]?.boundaries || []
    ).entries()) {
      if (b.offset_s < state.start || b.onset_s > state.start + sec) continue;
      x.fillStyle =
        i === state.beat && l === state.lead ? "#70b79c66" : "#b4d8c64d";
      x.fillRect(
        px + ((b.onset_s - state.start) / sec) * pw,
        py,
        ((b.offset_s - b.onset_s) / sec) * pw,
        ph,
      );
    }
    const s = state.result.waveform.signal[LEADS.indexOf(l)],
      a = Math.max(0, Math.floor(state.start * fs)),
      z = Math.min(s.length, Math.ceil((state.start + sec) * fs));
    x.strokeStyle = "#296c5c";
    x.lineWidth = state.layout === "all" ? 0.85 : 1.2;
    x.beginPath();
    for (let i = a; i < z; i++) {
      if (Math.abs(s[i]) > ran) clipped++;
      const xx = px + ((i / fs - state.start) / sec) * pw,
        yy = cy - s[i] * sc;
      i === a ? x.moveTo(xx, yy) : x.lineTo(xx, yy);
    }
    x.stroke();
    x.restore();
    x.fillStyle = "#668475";
    x.font = "600 11px Segoe UI";
    x.fillText(l, col * cw + 8, py + 13);
    x.font = "8px Segoe UI";
    x.fillStyle = "#929b8d";
    x.fillText("+" + ran, col * cw + 5, py + 27);
    x.fillText("−" + ran, col * cw + 5, py + ph - 2);
    if (row === rows - 1) {
      for (
        let tick = Math.ceil(state.start);
        tick <= state.start + sec;
        tick++
      ) {
        x.fillText(
          tick + " s",
          Math.min(px + pw - 14, px + ((tick - state.start) / sec) * pw),
          h - 5,
        );
      }
    }
  });
  $("clipped").textContent = clipped
    ? clipped + " 个采样点超出当前幅度范围，请调大幅度。"
    : "";
  $("timeLabel").textContent =
    state.start.toFixed(2) + "–" + (state.start + sec).toFixed(2) + " s";
}
function hit(e) {
  const r = $("wave").getBoundingClientRect(),
    x = e.clientX - r.left,
    y = e.clientY - r.top;
  return {
    x,
    y,
    p: state.plots.find(
      (p) => x >= p.x && x <= p.x + p.w && y >= p.y && y <= p.y + p.h,
    ),
  };
}
let dragging = null;
$("wave").onpointerdown = (e) => {
  const h = hit(e);
  if (!h.p) return;
  dragging = { x: e.clientX, start: state.start, p: h.p, moved: false };
  $("wave").setPointerCapture(e.pointerId);
};
$("wave").onpointermove = (e) => {
  const h = hit(e);
  if (dragging && e.buttons) {
    const dx = e.clientX - dragging.x;
    if (Math.abs(dx) > 4) dragging.moved = true;
    if (dragging.moved) {
      time(dragging.start - (dx / dragging.p.w) * Number($("seconds").value));
      $("waveTooltip").hidden = true;
      return;
    }
  }
  if (!h.p) {
    $("waveTooltip").hidden = true;
    return;
  }
  const t = state.start + ((h.x - h.p.x) / h.p.w) * Number($("seconds").value),
    s = state.result.waveform.signal[LEADS.indexOf(h.p.lead)],
    i = Math.min(s.length - 1, Math.round(t * state.result.waveform.fs));
  $("waveTooltip").textContent =
    h.p.lead +
    " · " +
    (i / state.result.waveform.fs).toFixed(3) +
    " s · " +
    s[i].toFixed(3) +
    " mV";
  $("waveTooltip").style.left =
    Math.max(3, Math.min(h.x + 10, $("waveContainer").clientWidth - 205)) +
    "px";
  $("waveTooltip").style.top = Math.max(3, h.y - 32) + "px";
  $("waveTooltip").hidden = false;
};
$("wave").onpointerup = (e) => {
  if (dragging && !dragging.moved && state.layout !== "single")
    focus(dragging.p.lead, false);
  dragging = null;
  if ($("wave").hasPointerCapture(e.pointerId))
    $("wave").releasePointerCapture(e.pointerId);
};
$("wave").onpointercancel = () => (dragging = null);
$("wave").onpointerleave = () => ($("waveTooltip").hidden = true);
$("wave").addEventListener(
  "wheel",
  (e) => {
    if (!state.result) return;
    e.preventDefault();
    const sizes = [2, 5, 10],
      current = Number($("seconds").value),
      next =
        sizes[
          Math.max(
            0,
            Math.min(2, sizes.indexOf(current) + (e.deltaY > 0 ? 1 : -1)),
          )
        ],
      h = hit(e),
      f = h.p ? (h.x - h.p.x) / h.p.w : 0.5,
      anchor = state.start + f * current;
    $("seconds").value = next;
    time(anchor - f * next);
  },
  { passive: false },
);
$("wave").onkeydown = (e) => {
  if (["ArrowLeft", "ArrowRight"].includes(e.key)) {
    e.preventDefault();
    time(
      state.start +
        ((e.key === "ArrowLeft" ? -1 : 1) * Number($("seconds").value)) / 4,
    );
  }
};
function view(v) {
  $("workspaceView").hidden = v !== "workspace";
  $("reportView").hidden = v !== "report";
  $("chatView").hidden = v !== "chat";
  document.querySelector(".summary-grid").hidden = v !== "workspace";
  $('modelConclusion').hidden=v!=='workspace';
  document
    .querySelectorAll("[data-view]")
    .forEach((b) => b.classList.toggle("selected", b.dataset.view === v));
  if (v === "workspace") requestAnimationFrame(draw);
  if (v === "chat" && state.result) loadChat();
}
function jump(id) {
  view("workspace");
  if ($(id)?.tagName === 'DETAILS') $(id).open = true;
  $(id)?.scrollIntoView({ behavior: "smooth", block: "center" });
}
$("workspaceTab").onclick = () => view("workspace");
$("reportTab").onclick = () => view("report");
$("chatTab").onclick = () => view("chat");
$("chatToReport").onclick = () => view("report");
$("chatToWave").onclick = () => view("workspace");
$("openReport").onclick = () => view("report");
$("openAudit").onclick = () => { $("advancedAudit").open = true; $("advancedAudit").scrollIntoView({behavior:"smooth",block:"center"}); };
["summaryPred", "summaryReview", "summaryQuality", "summaryMeasure"].forEach(
  (id, i) =>
    ($(id).onclick = () =>
      jump(
        ["predictionCard", "reviewCard", "qualityCard", "measurementCard"][i],
      )),
);
$("exportHtml").onclick = () =>
  (location.href = "/api/jobs/" + state.job + "/export?format=html&lang="+locale.lang);
$("exportJson").onclick = () =>
  (location.href = "/api/jobs/" + state.job + "/export?format=json&lang="+locale.lang);
$("copyReport").onclick = async () => {
  try {
    await navigator.clipboard.writeText($("reportText").textContent);
    $("copyStatus").textContent = "报告正文已复制";
  } catch (e) {
    $("copyStatus").textContent = "请手动选择正文复制";
  }
};
$("llm").onclick = async () => {
  const id = state.job;
  try {
    $("llm").disabled = true;
    $("llmStatus").textContent = "正在调用本地模型…";
    await api("/api/jobs/" + id + "/llm", {});
    const w = async () => {
      try {
        const j = await api("/api/jobs/" + id);
        if (j.llm_state === "running") {
          setTimeout(w, 1000);
          return;
        }
        if (state.job !== id) return;
        state.result = j.result;
        $("reportText").textContent =
          j.result.report;
        $("reportMode").textContent = j.result.llm_report
          ? "AI 整理"
          : "CARE 报告";
        updateLLM();
      } catch (e) {
        if (state.job === id) {
          $("llmStatus").textContent = e.message;
          $("llm").disabled = false;
        }
      }
    };
    await w();
  } catch (e) {
    $("llmStatus").textContent = e.message;
    $("llm").disabled = false;
  }
};
$("aboutButton").onclick = () => $("aboutDialog").showModal();
$("closeAbout").onclick = () => $("aboutDialog").close();
window.onresize = () => requestAnimationFrame(draw);
init();
