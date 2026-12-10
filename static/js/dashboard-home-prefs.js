"use strict";

// What this person shows on Home: which cards, the two parts of the four media cards, and how many cover rows
// each of five sections has. The choices come with the page (window.KOTIBOT_HOME_PREFS) and are stored on the
// person's account by /api/security/my-dashboard. This file also draws the media cards' title buttons and the
// Settings, Dashboard page.
(function () {
  const API = "/api/security/my-dashboard";
  // id, name, icon, the card on Home, the function that fills it
  const CARDS = [
    ["scenes", "Scenes", "lightbulb", ".dashboard-home-light-section", ""],
    ["security", "Security", "", ".dashboard-home-arm-section", ""],
    ["documents", "Documents", "file-lines", "[data-home-docs-shelf]", "syncDashboardHomeDocumentsShelf"],
    ["search", "Search", "magnifying-glass", "[data-home-search]", "syncDashboardHomeSearch"],
    ["feed", "Feed", "rss", "[data-home-news-shelf]", "syncDashboardHomeNewsShelf"],
    ["arcade", "Arcade", "gamepad", "[data-home-arcade-shelf]", "syncDashboardHomeArcadeShelf"],
    ["jukebox", "Jukebox", "music", "[data-home-jukebox-shelf]", "syncDashboardHomeJukeboxShelf"],
    ["library", "Library", "book", "[data-home-library-shelf]", "syncDashboardHomeLibraryShelf"],
    ["theater", "Theater", "clapperboard", "[data-home-media-shelf]", "syncDashboardHomeMediaShelf"]
  ];
  const MEDIA = ["arcade", "jukebox", "library", "theater"];
  const ROWS = ["arcade_added", "jukebox_now", "jukebox_added", "library_added", "theater_added"];
  const MAX_ROWS = 5;
  const OFF = { card: "hidden", now: "now_off", added: "added_off" };

  function read(saved) {
    const from = saved && typeof saved === "object" ? saved : {};
    const prefs = { rows: {} };

    Object.values(OFF).forEach(key => {
      prefs[key] = Array.isArray(from[key]) ? from[key].slice() : [];
    });
    ROWS.forEach(name => {
      const count = Number(from.rows && from.rows[name]);

      prefs.rows[name] = count >= 1 && count <= MAX_ROWS ? Math.floor(count) : 1;
    });

    return prefs;
  }

  let confirmed = read(window.KOTIBOT_HOME_PREFS);
  let prefs = read(confirmed);
  let sending = Promise.resolve();
  let waiting = 0;

  const on = (card, part) => !prefs[OFF[part]].includes(card);
  const rows = name => prefs.rows[name] || 1;

  // The same change the server makes, applied here at once.
  function apply(card, part, value) {
    if (part.endsWith("_rows")) {
      if (value) prefs.rows[`${card}_${part.slice(0, -5)}`] = value;
      apply(card, part.slice(0, -5), value > 0);
      return;
    }

    const list = prefs[OFF[part]].filter(name => name !== card);

    if (!value) list.push(card);

    prefs[OFF[part]] = list;
  }

  // Hides the cards this person turned off. The Scenes and Security pair goes when both are off.
  function applyCards(home) {
    if (!home || typeof home.querySelector !== "function") return;

    CARDS.forEach(([id, , , selector]) => {
      const section = home.querySelector(selector);
      const block = section && section.parentNode;

      if (block) block.toggleAttribute("data-home-off", !on(id, "card"));
    });

    const pair = home.querySelector(".dashboard-home-pair");

    if (pair) pair.toggleAttribute("data-home-off", !on("scenes", "card") && !on("security", "card"));
  }

  // Draws everything that depends on a choice again.
  function changed(card) {
    const home = document.querySelector(".dashboard-home");

    if (home) {
      applyCards(home);
      CARDS.forEach(([id, , , , sync]) => {
        if (sync && MEDIA.includes(id) && on(id, "card")) window[sync]?.(home);
        else if (sync && id === card && on(id, "card")) window[sync]?.(home);
      });
      window.syncDashboardHomeColumns?.(home);
    }

    document.querySelectorAll?.("[data-home-tool]").forEach(button => {
      const [id, part] = button.dataset.homeTool.split(":");

      button.setAttribute("aria-pressed", String(on(id, part)));
    });
    drawPage();
  }

  function set(card, part, value) {
    apply(card, part, value);
    changed(card);
    waiting += 1;

    const send = typeof window.dashboardFetch === "function"
      ? window.dashboardFetch
      : (url, options) => fetch(url, { credentials: "same-origin", ...options });

    // One at a time and in order, so a quick second change cannot be overtaken by the first.
    sending = sending
      .then(() => send(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ card, part, value })
      }))
      .then(res => (res && res.ok ? res.json() : null))
      .catch(() => null)
      .then(reply => {
        waiting -= 1;

        if (reply && reply.prefs) confirmed = read(reply.prefs);

        // A change that was not saved is taken back, so the page shows what the server holds.
        if (!waiting && JSON.stringify(read(confirmed)) !== JSON.stringify(read(prefs))) {
          prefs = read(confirmed);
          changed(card);
        }
      });

    return sending;
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);

    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;

    return node;
  }

  function button(name, label) {
    const node = el("button", "ui-icon-circle dashboard-home-mode-circle dashboard-home-nowplaying-brand dashboard-home-card-search-btn dashboard-home-card-tool");
    const glyph = el("span", `koti-icon koti-fa-${name}`);

    node.type = "button";
    node.title = label;
    node.setAttribute("aria-label", label);
    glyph.setAttribute("aria-hidden", "true");
    node.appendChild(glyph);

    return node;
  }

  // The title buttons of a media card, left to right: Recently added, Now playing, search, settings.
  function attachTools(card, head, search) {
    const toggles = [["added", "clock", "Recently added"], ["now", "circle-play", "Now playing"]]
      .map(([part, name, label]) => {
        const node = button(name, label);

        node.dataset.homeTool = `${card}:${part}`;
        node.setAttribute("aria-pressed", String(on(card, part)));
        node.addEventListener("click", () => set(card, part, !on(card, part)));

        return node;
      });
    const more = button("ellipsis-vertical", "Dashboard settings");

    more.dataset.dashboardAction = "show-dashboard-home-cards";
    search.attach(head, toggles);
    head.appendChild(more);
  }

  function choice(card, part, label, count) {
    const select = el("select", "form-input settings-input dashboard-home-cards-select");
    const names = count
      ? ["Hide", ...Array.from({ length: MAX_ROWS }, (unused, at) => (at ? `${at + 1} rows` : "1 row"))]
      : ["Hide", "Show"];
    const shown = on(card, part);

    names.forEach((name, value) => {
      const option = el("option", "", name);

      option.value = String(value);
      select.appendChild(option);
    });
    select.value = String(shown ? (count ? rows(`${card}_${part}`) : 1) : 0);
    select.setAttribute("aria-label", label);
    select.dataset.homeChoice = `${card}:${part}`;

    if (!shown || !on(card, "card")) select.classList.add("is-off");

    select.addEventListener("change", () => {
      const value = Number(select.value);

      if (count) set(card, `${part}_rows`, value);
      else set(card, part, value === 1);
    });

    return select;
  }

  function pageRow([id, name, glyph]) {
    const row = el("div", "dashboard-home-cards-row");
    const title = el("span", "dashboard-home-cards-name");
    const box = el("span", "dashboard-home-cards-glyph");

    if (glyph) box.appendChild(el("span", `koti-icon koti-fa-${glyph}`));
    else box.innerHTML = window.dashboardIconHtml?.("security") || "";

    box.setAttribute("aria-hidden", "true");
    title.append(box, el("span", "", name));
    row.appendChild(title);

    [["added", "recently added"], ["now", "now playing"]].forEach(([part, words]) => {
      const cell = el("span", "dashboard-home-cards-cell");

      if (MEDIA.includes(id)) cell.appendChild(choice(id, part, `${name} ${words}`, ROWS.includes(`${id}_${part}`)));

      row.appendChild(cell);
    });

    const shown = on(id, "card");
    const eye = button(shown ? "eye" : "eye-slash", `Show ${name}`);
    const cell = el("span", "dashboard-home-cards-cell");

    eye.className = "ui-icon-circle dashboard-home-mode-circle dashboard-home-cards-eye";
    eye.dataset.homeShow = id;
    eye.setAttribute("aria-pressed", String(shown));
    eye.addEventListener("click", () => set(id, "card", !on(id, "card")));
    cell.appendChild(eye);
    row.appendChild(cell);

    return row;
  }

  function drawPage() {
    const list = document.getElementById?.("dashboardHomeCardsList");

    if (!list) return;

    // A redraw keeps the keyboard where it was.
    const active = document.activeElement;
    const keep = active && list.contains?.(active) ? active.dataset : null;
    const heads = el("div", "dashboard-home-cards-row dashboard-home-cards-heads");

    ["", "Recently added", "Now playing", "Show"].forEach(text => {
      heads.appendChild(el("span", "dashboard-home-cards-cell", text));
    });
    list.replaceChildren(heads, ...CARDS.map(pageRow));

    if (keep) {
      const key = keep.homeChoice ? "home-choice" : "home-show";

      list.querySelector(`[data-${key}="${keep.homeChoice || keep.homeShow}"]`)?.focus();
    }
  }

  window.dashboardHomePrefs = {
    shows: card => on(card, "card"),
    now: card => on(card, "now"),
    added: card => on(card, "added"),
    rows,
    set,
    key: () => JSON.stringify(prefs)
  };
  window.drawDashboardHomeCardsPage = drawPage;
  window.applyDashboardHomeCards = applyCards;
  window.attachDashboardCardTools = attachTools;
})();
