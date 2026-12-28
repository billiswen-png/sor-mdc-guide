"use strict";

const menu = document.querySelector(".menu");
const nav = document.querySelector("#chapters");
function setOpen(open) {
  menu.setAttribute("aria-expanded", String(open));
  nav.classList.toggle("open", open);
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

// 小螢幕保留每一欄的標題，讀者不需要橫向捲動才能對照。
for (const table of document.querySelectorAll("article table")) {
  const labels = [...table.querySelectorAll("thead th")].map(th => th.textContent);
  for (const row of table.querySelectorAll("tbody tr")) {
    [...row.cells].forEach((cell, i) => { cell.dataset.label = labels[i]; });
  }
  table.classList.add("labeled");
}
