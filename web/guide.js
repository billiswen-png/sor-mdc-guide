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

// Python 範例需要保留縮排與換行，讓讀者可直接貼進本機編輯器。
for (const block of document.querySelectorAll("article pre > code.language-python")) {
  const copy = document.createElement("button");
  copy.type = "button";
  copy.className = "python-copy";
  copy.setAttribute("aria-live", "polite");
  copy.textContent = "複製完整 Python 範例";
  copy.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(block.textContent);
      copy.textContent = "已複製完整範例";
    } catch {
      window.getSelection()?.selectAllChildren(block);
      copy.textContent = "已選取，請用 Ctrl+C 或 ⌘C";
    }
    window.setTimeout(() => { copy.textContent = "複製完整 Python 範例"; }, 2200);
  });
  block.parentElement.before(copy);
}

// 每次只複製單一指令，避免一口氣貼上多種登入方式。
if (current) {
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
    const installed = platform.value === "pip";
    const prefix = installed ? "sormdc sor" : windows ? '& $py -m live sor --sdk $sdk' :
      'python3 -m maclab sor --context "$CTX" --sor-sdk "$SOR"';
    const extra = balance ? " --currency " + currency.value :
      history ? " --start-date " + start.value + " --end-date " + end.value : "";
    preview.textContent = prefix + " --task " + task.value + extra + (diagnose.checked ? " --diagnose" : "");
    const vars = windows ? "$py、$sdk" : "CTX、SOR";
    status.textContent = (installed ? "先執行 sormdc doctor。" : "先依下方教學設定 " + vars + "。") + "在終端機執行預留 2 次，預設遮蔽數值。";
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
    const [capital, percent, unit, room, margin, cap] = fields.map(f => f.valueAsNumber);
    const budget = Math.min(room, Math.floor(capital * Math.round(percent * 100) / 10000));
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

// Only dates and a request count are used. No account fields, storage or requests.
const planner = document.getElementById("history-plan");
if (planner) {
  const [days, first, last, used] = planner.querySelectorAll("input");
  const platform = planner.querySelector("select");
  const list = planner.querySelector("ol");
  const status = planner.querySelector("output");
  const actions = [...planner.querySelectorAll(".foreign-action")];
  const day = 86400000;
  const iso = t => new Date(t).toISOString().slice(0, 10);
  function update() {
    first.max = last.max = iso(Date.now() + day / 3);
    list.replaceChildren();
    list.hidden = true;
    for (const action of actions) {
      action.hidden = true;
      action.firstElementChild.textContent = "";
    }
    if (![days, first, last, used].every(f => f.validity.valid)) {
      status.textContent = "請填寫台北今天以前或當日的起迄日、每段 1 至 31 天及今日已用次數。";
      return;
    }
    const size = days.valueAsNumber * day;
    const a = first.valueAsNumber, b = last.valueAsNumber;
    const n = Math.floor((b - a) / size) + 1;
    if (a > b || n > 62) {
      status.textContent = a > b ? "起日不可晚於迄日。" : "超過 62 段，請縮短期間或增加每段天數。";
      return;
    }
    for (let t = a; t <= b; t += size) {
      const item = document.createElement("li");
      item.textContent = iso(t) + " → " + iso(Math.min(b, t + size - day));
      list.append(item);
    }
    list.hidden = false;
    const left = 1000 - n - 1 - used.valueAsNumber;
    status.textContent = n + " 段 ＋ 登入 1 次，預留 " + (n + 1) + " 次。" +
      (left >= 0 ? "完成後預計剩 " + left + " 次。" : "超出 " + (-left) + " 次，停止下載。");
    const win = platform.value === "win";
    const installed = platform.value === "pip";
    const base = installed ? "sormdc reconcile " : (win ? "& $py" : "python3") + " -m reconcile ";
    const range = " --start-date " + first.value + " --end-date " + last.value + " --days " + days.valueAsNumber;
    const sdk = installed ? "" : win ? ' --sdk "$sdk"' : ' --sor-sdk "$SOR" --context "$CTX"';
    actions[0].hidden = false;
    actions[0].firstElementChild.textContent = base + "plan" + range;
    if (left >= 0) {
      actions[1].hidden = false;
      actions[1].firstElementChild.textContent = base + "download" + sdk + range + ' --out "$OUT"';
    }
  }
  for (const action of actions) {
    const [code, button] = action.children;
    const label = button.textContent;
    button.addEventListener("click", async () => {
      update();
      if (action.hidden) return;
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = "已複製";
      } catch {
        window.getSelection()?.selectAllChildren(code);
        button.textContent = "請手動複製";
      }
      window.setTimeout(() => { button.textContent = label; }, 1800);
    });
  }
  planner.hidden = false;
  planner.addEventListener("input", update);
  planner.addEventListener("change", update);
  update();
}

const statement = document.getElementById("statement-picker");
if (statement) {
  const field = key => statement.querySelector("#audit-" + key);
  const buttons = [...statement.querySelectorAll(".foreign-action")];
  const notice = statement.querySelector("output");
  function editStatement() {
    const head = field("head"), tail = field("tail");
    const prefix = (field("os").value === "win" ? "& $py" : "python3") + " -m reconcile ";
    const basis = field("basis").value;
    for (const action of buttons) {
      action.firstElementChild.textContent = "";
      action.hidden = true;
    }
    if (!head.validity.valid || !tail.validity.valid ||
        (head.value && tail.value && head.valueAsNumber >= tail.valueAsNumber)) {
      notice.textContent = "請輸入有效的列號，末筆明細須在表頭之後。";
      return;
    }
    const src = ' --statement "$BILL"' +
      (head.value ? " --header-row " + head.valueAsNumber : "") +
      (tail.value ? " --last-row " + tail.valueAsNumber : "") +
      (field("sheet").checked ? ' --sheet "$SHEET"' : "") +
      (field("map").checked ? ' --mapping "$MAP"' : "");
    buttons[0].hidden = false;
    buttons[0].firstElementChild.textContent = prefix + "inspect" + src;
    if (!field("check").checked) {
      notice.textContent = "可先檢查欄位。請在本機核對帳戶與子帳後，再產生對帳指令。";
      return;
    }
    buttons[1].hidden = false;
    buttons[1].firstElementChild.textContent = prefix + 'audit --out "$OUT"' +
      (field("also").checked ? ' --also "$OTHER"' : "") + src + " --basis " + basis +
      ' --start-date "$FIRST" --end-date "$LAST" --confirm-account' +
      (field("range").checked ? " --confirm-coverage" : "");
    notice.textContent = "在終端機先設定變數。按" + (basis === "close" ? "平倉" : "成交") +
      "日選取。" + (field("range").checked ? "程式仍會檢查每一筆差異。" : "範圍未確認時，報告會保留待查狀態。");
  }
  for (const action of buttons) {
    const [code, button] = action.children;
    const label = button.textContent;
    button.addEventListener("click", async () => {
      editStatement();
      if (action.hidden) return;
      try {
        await navigator.clipboard.writeText(code.textContent);
        button.textContent = "已複製";
      } catch {
        window.getSelection()?.selectAllChildren(code);
        button.textContent = "請手動複製";
      }
      window.setTimeout(() => { button.textContent = label; }, 1800);
    });
  }
  statement.hidden = false;
  statement.addEventListener("input", editStatement);
  statement.addEventListener("change", editStatement);
  editStatement();
}

const installer = document.getElementById("setup-picker");
if (installer) {
  const os = installer.querySelector("#setup-platform");
  const service = installer.querySelector("#setup-service");
  const local = installer.querySelector("#setup-local");
  const code = installer.querySelector("code");
  const button = installer.querySelector("button");
  const refresh = () => {
    const mac = os.value !== "windows";
    service.disabled = !mac;
    if (!mac) service.value = "both";
    local.parentElement.hidden = !mac;
    const files = {both: "MDC報價1151109 與 SorAPI-20231208", mdc: "MDC報價1151109", sor: "SorAPI-20231208"};
    installer.querySelector("output").textContent = os.value === "rosetta" ?
      "準備 " + files[service.value] + "，使用 Apple Silicon wheel 和系統 Rosetta。" : mac ?
      "準備 " + files[service.value] + "，先啟動本機 Docker。" : "準備 PySor 原始 ZIP，內含行情和帳務元件。";
    code.textContent = "sormdc setup" + (service.value === "both" ? "" : " --" + service.value + "-only") +
      (mac && local.checked ? " --offline" : "");
    button.textContent = "複製設定指令";
  };
  installer.addEventListener("change", refresh);
  button.addEventListener("click", async () => {
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.textContent = "已複製";
    } catch {
      window.getSelection()?.selectAllChildren(code);
      button.textContent = os.value !== "windows" ? "按 ⌘C" : "按 Ctrl+C";
    }
    window.setTimeout(() => { button.textContent = "複製設定指令"; }, 1800);
  });
  refresh();
  installer.hidden = false;
}
