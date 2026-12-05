"use strict";

// The search control of a Home card: a magnifying glass at the right end of the
// title row. Clicking it puts the field where the title is; the same button (now
// an X) or Esc closes the field and clears it.
//
// Each card keeps one control for the life of the page and attaches it to every
// title row it draws, so what was typed survives the card being rebuilt.
(function () {
  const ROW = "dashboard-home-nowplaying-head dashboard-home-card-head";

  function el(tag, className) {
    const node = document.createElement(tag);

    if (className) node.className = className;

    return node;
  }

  // onInput(text) hears every change, including the clearing on close.
  // onSubmit(text) hears Enter on a field that is not empty.
  window.createDashboardCardSearch = function ({ label, onInput, onSubmit }) {
    const form = el("form", "dashboard-home-card-search");
    const input = el("input", "dashboard-home-card-search-input");
    const button = el("button", "ui-icon-circle dashboard-home-mode-circle dashboard-home-nowplaying-brand dashboard-home-card-search-btn");
    const glyph = el("span");
    let row = null;
    let open = false;
    let focused = false;

    function draw() {
      const name = open ? "Close search" : label;

      form.hidden = !open;
      glyph.className = `koti-icon koti-fa-${open ? "xmark" : "magnifying-glass"}`;
      button.title = name;
      button.setAttribute("aria-label", name);
      button.setAttribute("aria-expanded", String(open));

      if (row) row.className = open ? `${ROW} is-searching` : ROW;
    }

    function close() {
      const had = Boolean(input.value);

      open = false;
      focused = false;
      input.value = "";
      draw();

      if (had && onInput) onInput("");
    }

    input.type = "search";
    input.placeholder = label;
    input.autocomplete = "off";
    input.setAttribute("aria-label", label);
    input.addEventListener("input", () => {
      if (onInput) onInput(input.value);
    });
    input.addEventListener("keydown", event => {
      if (event.key !== "Escape") return;

      event.preventDefault();
      close();
      if (button.focus) button.focus();
    });
    input.addEventListener("focus", () => {
      focused = true;
    });
    input.addEventListener("blur", () => {
      // A removed input also blurs; only a real blur clears the flag.
      if (input.isConnected !== false) focused = false;
    });

    form.setAttribute("role", "search");
    form.addEventListener("submit", event => {
      event.preventDefault();

      const text = String(input.value || "").trim();

      if (text && onSubmit) onSubmit(text);
    });
    form.appendChild(input);

    button.type = "button";
    glyph.setAttribute("aria-hidden", "true");
    button.appendChild(glyph);
    button.addEventListener("click", () => {
      if (open) {
        close();
        return;
      }

      open = true;
      draw();
      if (input.focus) input.focus();
    });
    draw();

    return {
      attach(head) {
        row = head;
        head.appendChild(form);
        head.appendChild(button);
        draw();

        if (open && focused && input.focus) setTimeout(() => input.focus(), 0);
      }
    };
  };
})();
