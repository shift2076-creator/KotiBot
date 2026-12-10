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
  // onToggle(open) hears the field opening or closing; a card may redraw its
  // title row there, as focus is given only afterwards.
  window.createDashboardCardSearch = function ({ label, onInput, onSubmit, onToggle }) {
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
      if (onToggle) onToggle(false);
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
      if (onToggle) onToggle(true);
      if (input.focus) input.focus();
    });
    draw();

    return {
      isOpen: () => open,
      // between: buttons a card puts just before this one, after the field.
      attach(head, between = []) {
        row = head;
        head.appendChild(form);
        between.forEach(node => head.appendChild(node));
        head.appendChild(button);
        draw();

        if (open && focused && input.focus) setTimeout(() => input.focus(), 0);
      }
    };
  };

  // A card's search of its own catalogue, with the results in the card (Arcade, Jukebox, Theater). `url` is the
  // KotiBot search route, `result(item)` draws one match and `redraw()` draws the card again.
  const SEARCH_MS = 400;
  const RESULTS_MIN_PX = 240;

  window.createDashboardShelfSearch = function ({ label, hint, url, result, redraw }) {
    let query = "";
    // What the last finished search found: a list, or null before one and after a failure.
    let found = null;
    let foundFor = "";
    let busy = false;
    let timer = 0;

    const control = window.createDashboardCardSearch({ label, onInput: change, onSubmit: run, onToggle: redraw });

    function change(text) {
      query = String(text || "").trim();
      clearTimeout(timer);

      if (!query) {
        found = null;
        foundFor = "";
      } else {
        timer = setTimeout(run, SEARCH_MS);
      }

      redraw();
    }

    // One search at a time, so typing never stacks up requests on the server.
    function run() {
      const wanted = query;

      clearTimeout(timer);

      if (!wanted || busy) return;

      busy = true;
      fetch(`${url}?q=${encodeURIComponent(wanted)}`, { cache: "no-store", credentials: "same-origin" })
        .then(res => (res.ok ? res.json() : null))
        .catch(() => null)
        .then(reply => {
          busy = false;

          if (!query) return;

          found = reply && reply.available === true && Array.isArray(reply.items) ? reply.items : null;
          foundFor = wanted;
          redraw();

          if (query !== wanted) run();
        });
    }

    function message() {
      if (!query) return hint;
      if (!foundFor) return "Searching…";
      if (!found) return "Search is unavailable";

      return found.length ? "" : "No matches";
    }

    return {
      control,
      isOpen: () => control.isOpen(),
      // ui is the card's {body, results, signature}. The title row and results area are built once per search,
      // so the field keeps its focus while results come and go.
      render(ui, makeHead) {
        if (!ui.results) {
          // The results take the room the card already had, so nothing below moves.
          const height = Number(ui.body.offsetHeight) || 0;
          const results = el("div", "dashboard-home-library-results");
          const head = makeHead();

          if (height) results.style.blockSize = `${Math.max(height - 60, RESULTS_MIN_PX)}px`;

          results.setAttribute("aria-live", "polite");
          ui.results = results;
          ui.signature = "";
          ui.body.replaceChildren(head, results);
        }

        const note = message();
        const signature = JSON.stringify(["search", note, note ? [] : found]);

        if (ui.signature === signature) return;

        ui.signature = signature;

        if (note) {
          const line = el("p", "dashboard-home-news-empty");

          line.textContent = note;
          ui.results.replaceChildren(line);
        } else {
          ui.results.replaceChildren(...found.map(result));
        }
      }
    };
  };
})();
