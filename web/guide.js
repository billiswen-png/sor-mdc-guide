"use strict";

const menu = document.querySelector(".menu");
const nav = document.querySelector("#chapters");
const current = nav.querySelector("[aria-current]");
function revealChapter() {
  if (current && current.offsetTop + current.offsetHeight > nav.clientHeight) {
    nav.scrollTop = current.offsetTop - nav.clientHeight * .6;
  }
}
revealChapter();
function setOpen(open) {
  menu.setAttribute("aria-expanded", String(open));
  nav.classList.toggle("open", open);
  if (open) revealChapter();
}
menu.addEventListener("click", () => setOpen(!nav.classList.contains("open")));
document.addEventListener("keydown", e => {
  if (e.key === "Escape" && nav.classList.contains("open")) {
    setOpen(false);
    menu.focus();
  }
});
document.addEventListener("click", e => {
  if (!nav.contains(e.target) && !menu.contains(e.target)) setOpen(false);
});
document.addEventListener("focusin", e => {
  if (!nav.contains(e.target) && !menu.contains(e.target)) setOpen(false);
});

function replay(data) {
  const controls = [...document.querySelectorAll("[data-track]")];
  const previous = document.querySelector("#back");
  const next = document.querySelector("#forward");
  const pad = n => String(n).padStart(2, "0");
  let current = "mdc";
  let index = 0;

  function display() {
    const steps = data[current];
    const [label, note] = steps[index];
    for (const button of controls) {
      button.setAttribute("aria-pressed", String(button.dataset.track === current));
    }
    document.querySelector("#tag").textContent = current.toUpperCase();
    document.querySelector("#position").textContent = pad(index + 1) + " / " + pad(steps.length);
    document.querySelector("#event").textContent = label;
    document.querySelector("#note").textContent = note;
    document.querySelector(".meter").replaceChildren(...steps.map((_, i) => {
      const segment = document.createElement("span");
      segment.classList.toggle("on", i <= index);
      return segment;
    }));
    previous.disabled = index === 0;
    next.disabled = index === steps.length - 1;
  }

  for (const button of controls) {
    button.addEventListener("click", () => {
      if (button.dataset.track === current) return;
      current = button.dataset.track;
      index = 0;
      display();
    });
  }
  previous.addEventListener("click", () => { index -= 1; display(); });
  next.addEventListener("click", () => { index += 1; display(); });
  document.querySelector("#restart").addEventListener("click", () => { index = 0; display(); });
  display();
}

const source = document.getElementById("scenarios");
if (source) replay(JSON.parse(source.textContent));

// 每次只複製單一指令，避免一口氣貼上多種登入方式。
if (/^(mac|foreign\.|diagnose\.|history\.|candles\.|follow\.|usage\.|review\.|strategy\.|backtest\.|paper\.|performance\.|stops\.|sizing\.|daily\.|compare\.|optimize\.|split\.|walk\.|audit\.|commands\.|reference\.|sorapi\.|mdcapi\.|coverage\.)/.test(current?.getAttribute("href"))) {
  for (const block of document.querySelectorAll("article pre > code:is(.language-bash, .language-powershell)")) {
    const group = document.createElement("div");
    group.className = "commands";
    for (const line of block.textContent.trimEnd().split("\n")) {
      if (!line.trim()) continue;
      const row = document.createElement("div");
      const code = document.createElement("code");
      code.textContent = line;
      const copy = document.createElement("button");
      copy.type = "button";
      copy.textContent = "複製";
      copy.setAttribute("aria-live", "polite");
      copy.addEventListener("click", async () => {
        try {
          await navigator.clipboard.writeText(line);
          copy.textContent = "已複製";
        } catch {
          window.getSelection()?.selectAllChildren(code);
          copy.textContent = block.classList.contains("language-powershell") ? "Ctrl+C" : "按 ⌘C";
        }
        window.setTimeout(() => { copy.textContent = "複製"; }, 2000);
      });
      row.append(code, copy);
      group.append(row);
    }
    block.parentElement.replaceWith(group);
  }
}

// 小螢幕保留每一欄的標題，讀者不需要橫向捲動才能對照。
for (const table of document.querySelectorAll("article table")) {
  const labels = [...table.querySelectorAll("thead th")].map(th => th.textContent);
  for (const row of table.querySelectorAll("tbody tr")) {
    [...row.cells].forEach((cell, i) => { cell.dataset.label = labels[i]; });
  }
  table.classList.add("labeled");
}

const foreign = document.getElementById("foreign-picker");
if (foreign) {
  const [platform, task, currency] = foreign.querySelectorAll("select");
  const [start, end] = foreign.querySelectorAll("input[type=date]");
  const diagnose = document.getElementById("foreign-diagnose");
  const preview = foreign.querySelector("code");
  const status = foreign.querySelector("output");
  const copy = foreign.querySelector("button");
  const valid = field => /^\d{4}-\d\d-\d\d$/.test(field.value) && field.validity.valid;
  function updateForeign() {
    const balance = task.value === "QBalF";
    const history = task.value === "QHOIF";
    currency.parentElement.hidden = !balance;
    start.parentElement.hidden = end.parentElement.hidden = !history;
    const missing = history && (!valid(start) || !valid(end));
    const reverse = history && !missing && start.value > end.value;
    copy.disabled = missing || reverse;
    copy.textContent = "複製指令";
    if (copy.disabled) {
      preview.textContent = "";
      status.textContent = missing ? "請填完整的起日和迄日。" : "起日不可晚於迄日。";
      return;
    }
    const windows = platform.value === "win";
    const prefix = windows ? '& $py -m live sor --sdk $sdk' :
      'python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR"';
    const extra = balance ? " --currency " + currency.value :
      history ? " --start-date " + start.value + " --end-date " + end.value : "";
    preview.textContent = prefix + " --task " + task.value + extra + (diagnose.checked ? " --diagnose" : "");
    const vars = windows ? "$py、$sdk" : "CTX、SOR";
    status.textContent = "先依下方教學設定 " + vars + "。在終端機執行預留 2 次，預設遮蔽數值。";
  }
  copy.addEventListener("click", async () => {
    updateForeign();
    if (copy.disabled || !preview.textContent) return;
    try {
      await navigator.clipboard.writeText(preview.textContent);
      copy.textContent = "已複製";
    } catch {
      window.getSelection()?.selectAllChildren(preview);
      copy.textContent = "請手動複製";
    }
  });
  foreign.addEventListener("input", updateForeign);
  foreign.addEventListener("change", updateForeign);
  foreign.hidden = false;
  updateForeign();
}

const diagnostic = document.getElementById("diagnostic");
if (diagnostic) {
  const select = diagnostic.querySelector("select");
  function updateReply() {
    const choice = select.selectedOptions[0];
    const status = choice.value === "PARSED" ? "" : "UNKNOWN | ";
    diagnostic.querySelector("strong").textContent = status + choice.value;
    diagnostic.querySelector("code").textContent = choice.dataset.fields;
    diagnostic.querySelector("span").textContent = choice.dataset.guide;
  }
  select.addEventListener("change", updateReply);
  diagnostic.hidden = false;
  updateReply();
}

const practice = document.getElementById("usage-practice");
if (practice) {
  const fields = [...practice.querySelectorAll("input")];
  const result = practice.querySelector("output");
  const limit = Number(practice.dataset.limit);
  const fmt = n => n.toLocaleString("zh-TW");
  function recalculate() {
    if (!fields.every(f => f.validity.valid && Number.isInteger(f.valueAsNumber))) {
      result.dataset.state = "over";
      result.textContent = "請在各欄輸入範圍內的整數。";
      return;
    }
    const [used, per, seconds, minutes] = fields.map(f => f.valueAsNumber);
    const rounds = Math.ceil(minutes * 60 / seconds);
    const extra = rounds * per, total = used + extra;
    result.dataset.state = total > limit ? "over" : "ok";
    const note = total > limit ? "超出 " + fmt(total - limit) + " 次，請縮減練習。" :
      total === limit ? "已達上限，請停止新增查詢。" : "剩餘 " + fmt(limit - total) + " 次。";
    result.textContent = fmt(rounds) + " 輪，新增 " + fmt(extra) + " 次。今日合計 " +
      fmt(total) + " / " + fmt(limit) + " 次。" + note;
  }
  practice.addEventListener("input", recalculate);
  practice.querySelector("button").addEventListener("click", () => {
    for (const field of fields) field.value = field.defaultValue;
    recalculate();
  });
  recalculate();
}

const sizing = document.getElementById("sizing-practice");
if (sizing) {
  const fields = [...sizing.querySelectorAll("input")];
  const output = sizing.querySelector("output");
  const fmt = n => n.toLocaleString("zh-TW");
  function calculateSize() {
    if (!fields.every(f => f.validity.valid && Number.isFinite(f.valueAsNumber))) {
      output.dataset.state = "over";
      output.textContent = "請檢查範圍。風險百分比可填到小數兩位，其他欄位填整數。";
      return;
    }
    const [capital, percent, stop, room, margin, cap] = fields.map(f => f.valueAsNumber);
    const budget = Math.min(room, Math.floor(capital * Math.round(percent * 100) / 10000));
    const unit = (stop + 1) * 50 + 40;
    const lots = Math.min(Math.floor(budget / unit), Math.floor(capital / margin), cap);
    output.dataset.state = lots > 0 ? "ok" : "over";
    output.textContent = "可用預算 " + fmt(budget) + " 元，每口估計風險 " + fmt(unit) + " 元。" +
      "模擬 " + fmt(lots) + " 口，合計 " + fmt(lots * unit) + " 元。" +
      (lots ? "跳空可能使損失更高。" : "不足一口，跳過本次進場。");
  }
  sizing.addEventListener("input", calculateSize);
  sizing.querySelector("button").addEventListener("click", () => {
    for (const field of fields) field.value = field.defaultValue;
    calculateSize();
  });
  calculateSize();
}

const walk = document.getElementById("walk-practice");
if (walk) {
  const fields = [...walk.querySelectorAll('input[type="number"]')];
  const wheel = walk.querySelector('input[type="range"]');
  const output = walk.querySelector("output");
  const segments = [...walk.querySelectorAll(".windows span")];
  function showWindow() {
    const [n,t,g,v,h] = fields.map(f => f.valueAsNumber);
    const need = t + 2*v + 2*g + h;
    const invalid = fields.some(f => !f.validity.valid || !Number.isInteger(f.valueAsNumber));
    wheel.disabled = invalid || n < need;
    if (wheel.disabled) {
      output.dataset.state = "over";
      output.textContent = invalid ? "請輸入範圍內的整數。僅隔離可填 0。" :
        "至少需要 " + need + " 個單位才夠兩輪。還差 " + (need - n) + " 個。";
      for (const segment of segments) segment.style.width = "0";
      return;
    }
    const boundary = n - h - g;
    const offset = (boundary - g - t) % v;
    const rounds = Math.floor((boundary - g - t) / v);
    wheel.max = rounds + 1;
    const i = wheel.valueAsNumber;
    const last = i > rounds;
    const a = last ? boundary - t : offset + (i-1)*v;
    const b = a+t, c = b+g, d = last ? n : c+v;
    const pct = x => (100*x/n) + "%";
    segments[0].style.marginLeft = pct(a);
    [t,g,last ? 0 : v,h].forEach((x,j) => { segments[j].style.width = pct(x); });
    const title = last ? "最終預選" : "W" + String(i).padStart(2,"0") + " / " + rounds;
    wheel.setAttribute("aria-valuetext", title);
    output.dataset.state = "ok";
    output.textContent = title + "　訓練 [" + a + ", " + b + ")，隔離 [" + b + ", " + c +
      ")，" + (last ? "最終保留" : "測試") + " [" + c + ", " + d + ")。" +
      "開頭略過 " + offset + " 個單位。";
  }
  walk.addEventListener("input", showWindow);
  walk.querySelector("button").addEventListener("click", () => {
    for (const f of [...fields, wheel]) f.value = f.defaultValue;
    showWindow();
  });
  showWindow();
}

const apiIndex = document.getElementById("api-index");
if (apiIndex) {
  const term = document.getElementById("api-term");
  const [vendor, kind, level] = apiIndex.querySelectorAll("select");
  const found = document.getElementById("api-count");
  const more = document.getElementById("api-more");
  const rows = [...apiIndex.querySelectorAll("details")];
  const searches = new Map(rows.map(row => [row, row.textContent.toLowerCase()]));
  let limit = 12;
  function filter(reset = true) {
    if (reset) limit = 12;
    const key = term.value.trim().toLowerCase().replace(/^[−－]/, "-");
    const words = key.split(/\s+/);
    const scope = rows.filter(({dataset: d}) => (!vendor.value || vendor.value === d.api) &&
      (!kind.value || kind.value === d.kind) && (!level.value || level.value === d.level));
    const exact = scope.filter(row => row.dataset.name.toLowerCase() === key);
    const matches = exact.length ? exact : scope.filter(row => /^-?\d+$/.test(key) ?
      (["state", "code"].includes(row.dataset.kind) && row.dataset.value === key) :
      words.every(w => searches.get(row).includes(w)));
    const visible = new Set(matches.slice(0, limit));
    for (const row of rows) {
      row.hidden = !visible.has(row);
      if (reset) row.open = !row.hidden && matches.length === 1;
    }
    more.hidden = visible.size >= matches.length;
    found.textContent = !matches.length ? "沒有符合的項目。請清除篩選或改用部分名稱。" :
      "符合 " + matches.length + " 筆　·　顯示 " + visible.size + " 筆　·　點選名稱展開說明";
  }
  function pick(value) {
    term.value = value;
    vendor.value = kind.value = level.value = "";
    filter();
  }
  function fragment() {
    const row = rows.find(d => "#" + d.id === location.hash);
    if (!row) return;
    pick(row.dataset.name);
    row.scrollIntoView({block:"start"});
  }
  apiIndex.querySelector(".api-filter").hidden = false;
  term.addEventListener("input", () => filter());
  for (const select of [vendor,kind,level]) select.addEventListener("change", () => filter());
  document.getElementById("api-reset").addEventListener("click", () => {
    pick("");
    term.focus();
  });
  for (const shortcut of apiIndex.querySelectorAll("[data-term]")) {
    shortcut.addEventListener("click", () => pick(shortcut.dataset.term));
  }
  more.addEventListener("click", () => {
    limit += 12;
    filter(false);
    rows.filter(row => !row.hidden)[limit-12]?.querySelector("summary").focus();
  });
  for (const button of apiIndex.querySelectorAll("[data-copy-name]")) {
    button.hidden = false;
    button.addEventListener("click", async () => {
      const code = button.closest("details").querySelector("code");
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = "已複製";
      } catch {
        window.getSelection()?.selectAllChildren(code);
        button.textContent = "請手動複製";
      }
      window.setTimeout(() => { button.textContent = "複製名稱"; }, 2000);
    });
  }
  window.addEventListener("hashchange", fragment);
  filter();
  fragment();
}
