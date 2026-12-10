"use strict";

// The settings page for arranging any page's cards: a placeholder snapshot of the page's columns, then
// Hidden Cards. Cards are dragged (on touch: hold, then drag) or moved with the arrow keys and Delete.
// create(host, spec, {modalId, options}) returns {draw, reset}. options(id) gives the controls a tapped card opens, or null.
(() => {
  const HOLD_MS = 300;
  const SLOP = 8;
  const EDGE = 96;
  const SCROLL_STEP = 10;

  function el(tag, className, text) {
    const node = document.createElement(tag);

    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;

    return node;
  }

  // Landscape and Portrait, left of Settings in the page header, shown only on their own settings page.
  function headerSwitch(modalId, current, pick) {
    const tools = document.querySelector("#dashboardHeader .dashboard-header-tools");
    const settings = tools?.querySelector('[data-dashboard-action="aside-show-settings"]');

    if (!settings) return () => {};

    const buttons = [["landscape", "Landscape"], ["portrait", "Portrait"]].map(([view, label]) => {
      const button = el("button", "smart-home-filter-btn dashboard-layout-switch");
      const circle = el("span", "smart-home-filter-circle");

      button.type = "button";
      button.dataset.layoutView = view;
      circle.appendChild(el("span", "koti-icon koti-fa-mobile-screen"));
      circle.firstChild.setAttribute("aria-hidden", "true");
      button.append(circle, el("span", "smart-home-filter-label", label));
      button.addEventListener("click", () => pick(view));
      tools.insertBefore(button, settings);

      return button;
    });
    const sync = () => buttons.forEach(button => {
      button.hidden = document.body.dataset.settingsPage !== modalId;
      button.setAttribute("aria-pressed", String(button.dataset.layoutView === current()));
    });

    new MutationObserver(sync).observe(document.body, { attributes: true, attributeFilter: ["data-settings-page"] });
    sync();

    return sync;
  }

  // The nearest box that scrolls, so a drag can reach cards off screen.
  function scroller(node) {
    for (let at = node.parentElement; at; at = at.parentElement) {
      if (/auto|scroll/.test(getComputedStyle(at).overflowY) && at.scrollHeight > at.clientHeight) return at;
    }

    return window;
  }

  function create(host, spec, { modalId, options = () => null } = {}) {
    const layout = window.dashboardLayout;
    let view = layout.orientation();
    let open = "";
    let dragging = false;
    let count = 0;

    const syncSwitch = headerSwitch(modalId, () => view, next => {
      view = next;
      open = "";
      draw();
    });

    function card([id, name, shape]) {
      const node = el("div", "dashboard-layout-card");
      const picture = el("span", "dashboard-layout-shape");

      node.dataset.layoutId = id;
      node.tabIndex = 0;
      node.setAttribute("role", "group");
      node.setAttribute("aria-label", name);
      node.appendChild(el("span", "dashboard-layout-name", name));
      picture.setAttribute("aria-hidden", "true");
      // shape: one row per entry, [kind, how many]
      (shape || []).forEach(([kind, many]) => {
        const row = el("span", `dashboard-layout-row is-${kind}`);

        for (let at = 0; at < many; at += 1) row.appendChild(el("i"));

        picture.appendChild(row);
      });
      node.appendChild(picture);

      const controls = open === id ? options(id) : null;

      if (controls) {
        const box = el("div", "dashboard-layout-options");

        box.appendChild(controls);
        node.appendChild(box);
      }

      return node;
    }

    function draw() {
      syncSwitch();

      if (dragging) return;

      // A redraw keeps the keyboard where it was.
      const active = document.activeElement;
      const choice = active && host.contains(active) ? active.dataset.homeChoice : "";
      const focused = active && host.contains(active) ? active.closest(".dashboard-layout-card")?.dataset.layoutId : "";

      count = layout.columns(view);

      const now = layout.get(spec, view, count);
      const byId = id => {
        const info = spec.cards.find(item => item.id === id);

        return card([id, info.name, info.shape]);
      };
      const board = el("section", "modal-section dashboard-layout-board");
      const away = el("section", "modal-section dashboard-layout-hidden");
      const shelf = el("div", "dashboard-layout-grid");

      board.dataset.layoutView = view;
      board.style.setProperty("--layout-columns", String(count));
      away.style.setProperty("--layout-columns", String(count));
      now.cols.forEach((ids, at) => {
        const column = el("div", "dashboard-layout-column");

        column.dataset.layoutColumn = String(at);
        column.append(...ids.map(byId));
        board.appendChild(column);
      });
      shelf.dataset.layoutColumn = "-1";
      shelf.append(...now.hidden.map(byId));
      away.append(el("h2", "modal-section-title", "Hidden Cards"), shelf);
      host.replaceChildren(board, away);

      if (choice) host.querySelector(`[data-home-choice="${choice}"]`)?.focus();
      else if (focused) host.querySelector(`[data-layout-id="${CSS.escape(focused)}"]`)?.focus();
    }

    // What the boxes show now becomes the saved arrangement.
    function commit() {
      const ids = box => Array.from(box.querySelectorAll(".dashboard-layout-card"), node => node.dataset.layoutId);

      layout.save(spec, view, count, {
        cols: Array.from(host.querySelectorAll(".dashboard-layout-column"), ids),
        hidden: ids(host.querySelector(".dashboard-layout-hidden"))
      });
      draw();
    }

    // Moves the dragged card to where the pointer is.
    function place(node, x, y) {
      const under = document.elementFromPoint(x, y);

      if (!under || !host.contains(under)) return;

      const area = under.closest(".dashboard-layout-column")
        || under.closest(".dashboard-layout-hidden")?.querySelector(".dashboard-layout-grid");

      if (!area) return;

      const target = under.closest(".dashboard-layout-card");

      if (target === node) return;

      if (target) {
        const box = target.getBoundingClientRect();
        const after = area.dataset.layoutColumn === "-1" ? x > box.left + box.width / 2 : y > box.top + box.height / 2;

        area.insertBefore(node, after ? target.nextSibling : target);
        return;
      }

      const others = Array.from(area.children).filter(child => child !== node);
      const last = others[others.length - 1];

      if (!last || y > last.getBoundingClientRect().bottom) area.appendChild(node);
    }

    host.addEventListener("pointerdown", event => {
      const node = event.target.closest(".dashboard-layout-card");

      if (!node || event.button || event.target.closest(".dashboard-layout-options")) return;

      const start = { x: event.clientX, y: event.clientY };
      const touch = event.pointerType === "touch";
      const box = scroller(host);
      let at = start;
      let timer = 0;
      let scrolling = 0;

      const begin = () => {
        dragging = true;
        node.classList.add("is-held");
        scrolling = setInterval(() => {
          const step = at.y < EDGE ? -SCROLL_STEP : at.y > window.innerHeight - EDGE ? SCROLL_STEP : 0;

          if (!step) return;

          box.scrollBy(0, step);
          place(node, at.x, at.y);
        }, 16);
      };
      const far = () => Math.hypot(at.x - start.x, at.y - start.y);
      const move = moved => {
        at = { x: moved.clientX, y: moved.clientY };

        if (!dragging) {
          if (far() <= SLOP) return;
          // A finger that moves before the hold is up is scrolling the page.
          if (touch) {
            finish();
            return;
          }
          begin();
        }

        place(node, at.x, at.y);
      };
      const up = () => {
        const moved = dragging;

        finish();

        if (moved) {
          commit();
        } else if (far() <= SLOP && options(node.dataset.layoutId)) {
          open = open === node.dataset.layoutId ? "" : node.dataset.layoutId;
          draw();
        }
      };
      const cancel = () => {
        const moved = dragging;

        finish();
        if (moved) draw();
      };
      const still = touched => {
        if (dragging) touched.preventDefault();
      };
      const finish = () => {
        clearTimeout(timer);
        clearInterval(scrolling);
        dragging = false;
        node.classList.remove("is-held");
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", up);
        window.removeEventListener("pointercancel", cancel);
        document.removeEventListener("touchmove", still);
      };

      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", up);
      window.addEventListener("pointercancel", cancel);
      document.addEventListener("touchmove", still, { passive: false });
      if (touch) timer = setTimeout(begin, HOLD_MS);
      else event.preventDefault();
    });

    // A held card must not open the phone's own long-press menu.
    host.addEventListener("contextmenu", event => {
      if (event.target.closest(".dashboard-layout-card") && !event.target.closest(".dashboard-layout-options")) {
        event.preventDefault();
      }
    });

    host.addEventListener("keydown", event => {
      const node = event.target.closest(".dashboard-layout-card");

      if (!node || event.target !== node) return;

      const columns = Array.from(host.querySelectorAll(".dashboard-layout-column"));
      const shelf = host.querySelector(".dashboard-layout-hidden .dashboard-layout-grid");
      const holder = node.parentNode;
      const at = columns.indexOf(holder);
      let moved = false;

      if (event.key === "Enter" || event.key === " ") {
        if (!options(node.dataset.layoutId)) return;
        open = open === node.dataset.layoutId ? "" : node.dataset.layoutId;
        draw();
      } else if (event.key === "Delete" || event.key === "Backspace") {
        shelf.appendChild(node);
        moved = true;
      } else if (event.key === "ArrowUp" && node.previousElementSibling) {
        holder.insertBefore(node, node.previousElementSibling);
        moved = true;
      } else if (event.key === "ArrowDown" && node.nextElementSibling) {
        holder.insertBefore(node.nextElementSibling, node);
        moved = true;
      } else if (event.key === "ArrowUp" && holder === shelf) {
        columns[0].appendChild(node);
        moved = true;
      } else if ((event.key === "ArrowLeft" || event.key === "ArrowRight") && at >= 0) {
        const next = columns[at + (event.key === "ArrowLeft" ? -1 : 1)];

        if (next) {
          next.appendChild(node);
          moved = true;
        }
      } else {
        return;
      }

      event.preventDefault();

      if (moved) {
        const id = node.dataset.layoutId;

        commit();
        host.querySelector(`[data-layout-id="${CSS.escape(id)}"]`)?.focus();
      }
    });

    // Opening the page starts on the orientation in use, with nothing expanded.
    function reset() {
      view = layout.orientation();
      open = "";
      draw();
    }

    return { draw, reset };
  }

  window.dashboardOrganizer = { create };
})();
