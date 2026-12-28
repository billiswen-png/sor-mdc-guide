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
if (/^(mac|history\.|candles\.|follow\.|usage\.|review\.|strategy\.|backtest\.|paper\.|performance\.|stops\.|sizing\.|daily\.|compare\.)/.test(current?.getAttribute("href"))) {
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
