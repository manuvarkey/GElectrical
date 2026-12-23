// SPDX-License-Identifier: GPL-3.0-or-later
// Zoom, pan and tooltips of a network graph page (ADR 0067, 0069). The page
// holds this script as it is, so it must work without any other file.
//
// Zoom about the pointer, pan by dragging. The tooltip opens on hover and on
// keyboard focus, with the rows that fit. A click or Enter pins it as a panel
// with every row, which scrolls. Texts are set with textContent, never as HTML.
(function () {
  "use strict";

  const OPEN_SCALE = 1.15; // drawing units per px when a large graph opens
  const CLICK_SLACK = 4; // px that the pointer may move in a click
  const TIP_SHARE = 0.7; // part of the window height that a tooltip may take

  const data = JSON.parse(document.getElementById("details").textContent);
  const svg = document.querySelector(".view>svg");
  const tip = document.querySelector(".tip");
  const [width, height] = svg.dataset.size.split(" ").map(Number);

  // View --------------------------------------------------------------------

  let box = [0, 0, width, height]; // the visible part: x, y, width, height

  function show() {
    svg.setAttribute("viewBox", box.join(" "));
  }

  function fit() {
    const r = svg.getBoundingClientRect();
    const scale = Math.max(Math.max(width, r.width) / r.width, height / r.height);
    box = [Math.min(0, (width - r.width * scale) / 2), 0, r.width * scale, r.height * scale];
    show();
  }

  // Opens at a readable size, on the first supply; Show all fits the whole graph
  function start() {
    fit();
    const r = svg.getBoundingClientRect();
    if (box[2] / r.width <= OPEN_SCALE) return;
    const w = r.width * OPEN_SCALE;
    const left = Number(svg.dataset.root) - w / 2;
    box = [Math.max(0, Math.min(left, width - w)), 0, w, r.height * OPEN_SCALE];
    if (width < w) box[0] = (width - w) / 2;
    show();
  }

  // px, py: the point that stays in place, as a share of the view
  function zoom(factor, px, py) {
    const w = Math.min(Math.max(box[2] * factor, 120), width * 8 + 2000);
    const f = w / box[2];
    box = [box[0] + box[2] * px * (1 - f), box[1] + box[3] * py * (1 - f), w, box[3] * f];
    show();
  }

  document.querySelectorAll("[data-zoom]").forEach((button) => {
    button.onclick = () => {
      if (button.dataset.zoom === "fit") fit();
      else zoom(button.dataset.zoom === "in" ? 0.8 : 1.25, 0.5, 0.5);
    };
  });
  svg.addEventListener(
    "wheel",
    (e) => {
      e.preventDefault();
      const r = svg.getBoundingClientRect();
      zoom(e.deltaY < 0 ? 0.87 : 1.15, (e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height);
    },
    { passive: false },
  );

  // Tooltip -----------------------------------------------------------------

  let current = null; // the item that the tooltip shows
  let pinned = false;

  // Lights up an item and the conductors that end at it
  function mark(item, on) {
    item.classList.toggle("on", on);
    svg.querySelectorAll(".join").forEach((join) => {
      if (join.dataset.ends.split(" ").includes(item.dataset.item)) join.classList.toggle("on", on);
    });
  }

  function hide() {
    if (current) mark(current, false);
    current = null;
    pinned = false;
    tip.hidden = true;
    tip.classList.remove("pinned");
    tip.setAttribute("role", "status");
    tip.removeAttribute("aria-label");
  }

  function element(name, text) {
    const node = document.createElement(name);
    node.textContent = text;
    return node;
  }

  function fill([title, groups]) {
    tip.replaceChildren(element("b", title));
    for (const [heading, rows] of groups) {
      if (heading) tip.append(element("h3", heading));
      const table = document.createElement("table");
      for (const row of rows) {
        const line = table.insertRow();
        for (const text of row) line.insertCell().textContent = text;
      }
      tip.append(table);
    }
  }

  // Takes rows away from the end until the tooltip fits, and says how many
  function shorten() {
    const limit = innerHeight * TIP_SHARE;
    if (tip.offsetHeight <= limit) return;
    const more = element("p", "");
    tip.append(more);
    const rows = [...tip.querySelectorAll("tr")];
    let hidden = 0;
    while (rows.length > 1 && tip.offsetHeight > limit) {
      const row = rows.pop();
      const table = row.closest("table");
      row.remove();
      hidden += 1;
      more.textContent = hidden + " more, click to show all";
      if (!table.rows.length) {
        if (table.previousElementSibling.tagName === "H3") table.previousElementSibling.remove();
        table.remove();
      }
    }
  }

  function open(item, x, y, pin) {
    hide();
    current = item;
    pinned = pin;
    mark(item, true);
    fill(data[item.dataset.item]);
    tip.hidden = false;
    if (pin) {
      tip.classList.add("pinned");
      tip.setAttribute("role", "dialog");
      tip.setAttribute("aria-label", data[item.dataset.item][0]);
      tip.scrollTop = 0;
    } else {
      shorten();
    }
    const r = tip.getBoundingClientRect();
    tip.style.left = Math.max(4, Math.min(x + 16, innerWidth - r.width - 8)) + "px";
    tip.style.top = Math.max(4, Math.min(y + 16, innerHeight - r.height - 8)) + "px";
    // So that the arrow keys scroll it
    if (pin) tip.focus({ preventScroll: true });
  }

  // Beside the item, for the keyboard
  function openAt(item, pin) {
    const r = item.getBoundingClientRect();
    open(item, r.left + 30, r.top + 20, pin);
  }

  // Moves the view so that an item can be seen
  function reveal(item) {
    const r = item.getBoundingClientRect();
    const view = svg.getBoundingClientRect();
    if (r.left >= view.left && r.right <= view.right && r.top >= view.top && r.bottom <= view.bottom) return;
    const scale = box[2] / view.width;
    box[0] += (r.left - view.left - view.width / 3) * scale;
    box[1] += (r.top - view.top - view.height / 3) * scale;
    show();
  }

  // Pointer: a drag pans, a click pins ----------------------------------------

  let drag = null;

  svg.addEventListener("pointerdown", (e) => {
    drag = { x: e.clientX, y: e.clientY, box0: box[0], box1: box[1], item: e.target.closest(".item"), moved: false };
    svg.setPointerCapture(e.pointerId);
    svg.classList.add("panning");
    hide();
  });
  svg.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x;
    const dy = e.clientY - drag.y;
    drag.moved ||= Math.hypot(dx, dy) > CLICK_SLACK;
    const scale = box[2] / svg.getBoundingClientRect().width;
    box[0] = drag.box0 - dx * scale;
    box[1] = drag.box1 - dy * scale;
    show();
  });
  for (const name of ["pointerup", "pointercancel"]) {
    svg.addEventListener(name, (e) => {
      const done = drag;
      drag = null;
      svg.classList.remove("panning");
      if (name === "pointerup" && done && done.item && !done.moved) open(done.item, e.clientX, e.clientY, true);
    });
  }
  document.addEventListener("pointerdown", (e) => {
    if (pinned && !tip.contains(e.target)) hide();
  });

  svg.querySelectorAll(".item").forEach((item) => {
    item.addEventListener("pointerenter", (e) => {
      if (!drag && !pinned) open(item, e.clientX, e.clientY, false);
    });
    item.addEventListener("pointerleave", () => {
      if (!pinned) hide();
    });
    item.addEventListener("focus", () => {
      if (!item.matches(":focus-visible")) return;
      reveal(item);
      openAt(item, false);
    });
    item.addEventListener("blur", () => {
      if (!pinned) hide();
    });
    item.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" && e.key !== " ") return;
      e.preventDefault();
      openAt(item, true);
    });
  });
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const item = pinned ? current : null;
    hide();
    if (item) {
      item.focus({ preventScroll: true });
      hide(); // the focus opened it again
    }
  });

  start();
})();
