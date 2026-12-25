"use strict";

// What this person shows on Home: the two parts of the five media cards, and how many rows each Recently added
// section and the Documents card have, whether the Weather card reads in words, and which rooms it shows. The choices come with the page (window.KOTIBOT_HOME_PREFS) and are stored on the person's
// account by /api/security/my-dashboard. Where the cards sit and which are hidden is dashboard-layout.js; this
// file describes Home to it, and draws the cards' title menus.
(function () {
  const API = "/api/security/my-dashboard";
  // id, name, the function that fills it, rough height, placeholder rows for Settings, Dashboard
  const CARDS = [
    ["smarthome", "Smart Home", "syncDashboardHomeSmartCard", 4, [["circle", 2], ["tile", 2]]],
    ["documents", "Documents", "syncDashboardHomeDocumentsShelf", 3, [["tile", 5], ["tile", 5]]],
    ["weather", "Weather", "", 3, [["tile", 2], ["circle", 5]]],
    ["feed", "Feed", "syncDashboardHomeNewsShelf", 4, [["line", 1], ["line", 1], ["line", 1], ["line", 1]]],
    ["arcade", "Arcade", "syncDashboardHomeArcadeShelf", 3, [["tile", 3]]],
    ["jukebox", "Jukebox", "syncDashboardHomeJukeboxShelf", 3, [["tile", 4]]],
    ["library", "Library", "syncDashboardHomeLibraryShelf", 3, [["cover", 5]]],
    ["photos", "Photo Album", "syncDashboardHomePhotosShelf", 4, [["tile", 3], ["tile", 4]]],
    ["steam", "Steam", "syncDashboardHomeSteamShelf", 3, [["cover", 1]]],
    ["theater", "Theater", "syncDashboardHomeMediaShelf", 3, [["line", 1], ["cover", 1]]]
  ];
  const MEDIA = ["arcade", "jukebox", "library", "photos", "steam", "theater"];
  const ROWS = ["arcade_added", "jukebox_added", "library_added", "photos_added", "theater_added"];
  const MAX_ROWS = 5;
  // Cards that have a "now" part and no "Recently added" one.
  const NOW_ONLY = ["steam"];
  // The Feed card shows one of these many rows to a page; six until one is picked.
  const FEED_ROWS = [3, 6, 9, 12];
  const FEED_DEFAULT = 6;
  const OFF = { card: "hidden", now: "now_off", added: "added_off" };
  // What each media card can list under its presentation, as [id, icon, name]; "now" is what the card showed
  // first. The server holds the same ids (subsystems/security/dashboard_home.py).
  const ADDED = ["added", "clock", "Recently added"];
  const NOW = ["now", "circle-play", "Now playing"];
  const CATEGORIES = {
    arcade: [NOW, ADDED],
    jukebox: [NOW, ADDED],
    library: [NOW, ADDED],
    photos: [["now", "calendar-days", "On this day"], ADDED],
    steam: [["now", "circle-play", "Recently played"]],
    theater: [NOW, ADDED]
  };
  // Unset, a list is off, shows one row of covers and no names.
  const LIST = { on: false, view: "rows", rows: 1, labels: false };
  const VIEWS = ["rows", "beehive"];

  const has = (card, category) => (CATEGORIES[card] || []).some(entry => entry[0] === category);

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
    // Documents has no default count: unset, the card picks its own by width.
    const documents = Number(from.rows && from.rows.documents);

    if (documents >= 1 && documents <= MAX_ROWS) prefs.rows.documents = Math.floor(documents);
    const feed = Number(from.rows && from.rows.feed);

    if (FEED_ROWS.includes(feed)) prefs.rows.feed = feed;
    prefs.pres = {};
    prefs.lists = {};
    Object.keys(CATEGORIES).forEach(card => {
      const chosen = from.pres && from.pres[card];

      if (has(card, chosen) && chosen !== "now") prefs.pres[card] = chosen;

      CATEGORIES[card].forEach(([category]) => {
        const saved = from.lists && from.lists[card] && from.lists[card][category];

        if (!saved || typeof saved !== "object") return;

        const kept = {};

        if (saved.on === true) kept.on = true;
        if (VIEWS.includes(saved.view) && saved.view !== LIST.view) kept.view = saved.view;
        if (Number.isInteger(saved.rows) && saved.rows > LIST.rows && saved.rows <= MAX_ROWS) kept.rows = saved.rows;
        if (saved.labels === true) kept.labels = true;
        if (Object.keys(kept).length) (prefs.lists[card] = prefs.lists[card] || {})[category] = kept;
      });
    });
    prefs.fuzzy = from.fuzzy === true;
    prefs.zones_off = Array.isArray(from.zones_off) ? from.zones_off.filter(name => typeof name === "string") : [];
    prefs.pins = Array.isArray(from.pins) ? from.pins.filter(key => typeof key === "string") : [];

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
    if (part === "fuzzy") {
      prefs.fuzzy = value;
      return;
    }

    if (part === "zones_off") {
      prefs.zones_off = Array.isArray(value) ? value.slice() : [];
      return;
    }

    if (part === "pins") {
      prefs.pins = Array.isArray(value) ? value.slice() : [];
      return;
    }

    if (part === "pres") {
      delete prefs.pres[card];
      if (value !== "now") prefs.pres[card] = value;
      return;
    }

    if (part.startsWith("list.")) {
      const [, category, field] = part.split(".");

      // Recently added's on and rows are the older "added" settings.
      if (category === "added" && (field === "on" || field === "rows")) {
        apply(card, field === "on" ? "added" : "added_rows", value);
        return;
      }

      const all = prefs.lists[card] = prefs.lists[card] || {};
      const kept = all[category] = { ...all[category], [field]: value };

      if (kept[field] === LIST[field]) delete kept[field];
      if (!Object.keys(kept).length) delete all[category];
      if (!Object.keys(all).length) delete prefs.lists[card];
      return;
    }

    if (part === "rows") {
      prefs.rows[card] = value;
      return;
    }

    if (part.endsWith("_rows")) {
      if (value) prefs.rows[`${card}_${part.slice(0, -5)}`] = value;
      apply(card, part.slice(0, -5), value > 0);
      return;
    }

    const list = prefs[OFF[part]].filter(name => name !== card);

    if (!value) list.push(card);

    prefs[OFF[part]] = list;
  }

  const pres = card => prefs.pres[card] || "now";

  // One list's settings, with its defaults filled in.
  function list(card, category) {
    const saved = (prefs.lists[card] && prefs.lists[card][category]) || {};
    const settings = { ...LIST, ...saved };

    if (category === "added") {
      settings.on = on(card, "added");
      settings.rows = rows(`${card}_added`);
    }

    return settings;
  }

  // Home, as the shared layout and organizer see it. `hidden` is the choice made before Home had a layout.
  const HOME = {
    page: "home",
    cards: CARDS.map(([id, name, , size, shape]) => ({ id, name, size, shape })),
    defaults: [["smarthome", "documents"], ["weather", "feed"], ["arcade", "jukebox", "library", "photos", "steam", "theater"]],
    columnSelector: ":scope > .dashboard-home-column",
    // Scenes and Security are now one card, which takes the place either had.
    renamed: { scenes: "smarthome", security: "smarthome" },
    get hidden() { return prefs.hidden; }
  };
  const hiddenNow = () => (window.dashboardLayout ? window.dashboardLayout.hidden(HOME) : prefs.hidden);
  const shows = card => !hiddenNow().includes(card);

  // Hides the cards this person put away.
  function applyCards(home) {
    if (!home || typeof home.querySelector !== "function") return;

    CARDS.forEach(([id]) => {
      home.querySelector(`[data-layout-card="${id}"]`)?.toggleAttribute("data-home-off", !shows(id));
    });
  }

  function columns(home) {
    const wrap = home?.querySelector(":scope > .dashboard-home-control-wrap");

    if (wrap) window.dashboardLayout?.watch(wrap, HOME, () => JSON.stringify(prefs));
  }

  // Draws everything that depends on a choice again. With no card named, any card may have come back.
  function changed(card) {
    const home = document.querySelector(".dashboard-home");

    if (home) {
      applyCards(home);
      CARDS.forEach(([id, , sync]) => {
        if (sync && shows(id) && (!card || id === card || MEDIA.includes(id))) window[sync]?.(home);
      });
      columns(home);
      if (card === "weather") {
        window.renderDashboardHome?.();
        window.renderMatterEnvironmentSettingsModal?.();
      }
    }

    document.querySelectorAll?.("[data-home-tool]").forEach(button => {
      const [id, part] = button.dataset.homeTool.split(":");

      button.setAttribute("aria-pressed", String(on(id, part)));
    });
    document.querySelectorAll?.("[data-dashboard-pin]").forEach(box => {
      box.checked = prefs.pins.includes(box.dataset.dashboardPin);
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
    const node = el("button", "ui-icon-circle card-tool dashboard-home-card-tool");
    const glyph = el("span", `koti-icon koti-fa-${name}`);

    node.type = "button";
    node.title = label;
    node.setAttribute("aria-label", label);
    glyph.setAttribute("aria-hidden", "true");
    node.appendChild(glyph);

    return node;
  }

  // What each media card's "now" part is called and drawn with.
  const nowPart = card => (card === "photos" ? ["calendar-days", "On this day"]
    : ["circle-play", card === "steam" ? "Recently played" : "Now playing"]);

  // Room the menu needs under its button before it opens above instead, in pixels.
  const MENU_PX = 220;

  // The menu is a popover, so the card's clipped edges do not cut it and Escape or a click elsewhere closes it.
  // It is placed from its button as it opens, and closes when anything scrolls.
  function placeMenu(menu, from) {
    const close = () => {
      window.removeEventListener("scroll", close, true);
      if (menu.isConnected) menu.hidePopover();
    };

    menu.addEventListener("beforetoggle", event => {
      if (event.newState !== "open") {
        window.removeEventListener("scroll", close, true);
        return;
      }

      const at = from.getBoundingClientRect();
      const above = at.bottom + MENU_PX > window.innerHeight;

      menu.style.insetBlockStart = above ? "auto" : `${at.bottom}px`;
      menu.style.insetBlockEnd = above ? `${window.innerHeight - at.top}px` : "auto";
      menu.style.insetInlineEnd = `${document.documentElement.clientWidth - at.right}px`;
      window.addEventListener("scroll", close, true);
    });
  }

  function menuItem(menu, name, words) {
    const node = el("button", "dashboard-home-card-menu-item");
    const glyph = el("span", `koti-icon koti-fa-${name}`);

    node.type = "button";
    glyph.setAttribute("aria-hidden", "true");
    node.append(glyph, el("span", "", words));
    node.addEventListener("click", () => menu.hidePopover?.());
    menu.appendChild(node);

    return node;
  }

  // A menu row that is a dropdown: icon, name and the choice. The icon is teal while something shows, and both
  // are read again each time the menu opens.
  function menuPick(menu, icon, words, select, read) {
    const row = el("label", "dashboard-home-card-menu-pick");
    const glyph = el("span", `koti-icon koti-fa-${icon}`);
    const show = () => {
      const value = read();

      select.value = String(value);
      row.dataset.on = String(value > 0);
    };

    glyph.setAttribute("aria-hidden", "true");
    row.append(glyph, el("span", "", words), select);
    select.addEventListener("change", () => menu.hidePopover?.());
    menu.addEventListener("beforetoggle", event => {
      if (event.newState === "open") show();
    });
    menu.appendChild(row);
    show();
  }

  const rowWords = count => (count === 1 ? "1 row" : `${count} rows`);

  function documentRows(current) {
    const select = el("select", "form-input settings-input dashboard-home-cards-select");

    for (let count = 1; count <= MAX_ROWS; count += 1) {
      const option = el("option", "", rowWords(count));

      option.value = String(count);
      select.appendChild(option);
    }
    select.setAttribute("aria-label", "Documents rows");
    select.addEventListener("change", () => set("documents", "rows", Number(select.value)));

    return [select, () => prefs.rows.documents || current()];
  }

  function feedRows() {
    const select = el("select", "form-input settings-input dashboard-home-cards-select");

    FEED_ROWS.forEach(count => {
      const option = el("option", "", rowWords(count));

      option.value = String(count);
      select.appendChild(option);
    });
    select.setAttribute("aria-label", "Feed rows");
    select.addEventListener("change", () => set("feed", "rows", Number(select.value)));

    return [select, () => prefs.rows.feed || FEED_DEFAULT];
  }

  // The title buttons of a card: search, then the three dots. A media card's menu holds Now playing (on or off)
  // and, under it, how many rows Recently added has. The Documents menu holds its rows; `current` says how many
  // it shows now. The Feed menu holds its rows.
  function attachTools(card, head, search, current) {
    const more = button("ellipsis-vertical", `${CARDS.find(row => row[0] === card)[1]} menu`);
    const menu = el("div", "dashboard-home-card-menu");

    menu.setAttribute("popover", "auto");
    if (card === "documents") {
      menuPick(menu, "file-lines", "Rows", ...documentRows(current));
    } else if (card === "feed") {
      menuPick(menu, "rss", "Rows", ...feedRows());
    } else {
      const [icon, words] = nowPart(card);
      const now = menuItem(menu, icon, words);

      now.dataset.homeTool = `${card}:now`;
      now.setAttribute("aria-pressed", String(on(card, "now")));
      now.addEventListener("click", () => set(card, "now", !on(card, "now")));
      if (!NOW_ONLY.includes(card)) {
        menuPick(menu, "clock", "Recently added", choice(card, "added", `${CARDS.find(row => row[0] === card)[1]} recently added`, true),
          () => (on(card, "added") ? rows(`${card}_added`) : 0));
      }
    }
    more.popoverTargetElement = menu;
    placeMenu(menu, more);
    if (search) search.attach(head);
    head.append(more, menu);
  }

  function choice(card, part, label, count) {
    const select = el("select", "form-input settings-input dashboard-home-cards-select");
    const names = count
      ? ["Hide", ...Array.from({ length: MAX_ROWS }, (unused, at) => rowWords(at + 1))]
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

    if (!shown) select.classList.add("is-off");

    select.addEventListener("change", () => {
      const value = Number(select.value);

      if (count) set(card, `${part}_rows`, value);
      else set(card, part, value === 1);
    });

    return select;
  }

  // What a tapped media card offers on Settings, Dashboard.
  function options(id) {
    if (!MEDIA.includes(id)) return null;

    const name = CARDS.find(card => card[0] === id)[1];
    const box = el("div", "dashboard-home-cards-options");

    [["added", "Recently added"], ["now", nowPart(id)[1]]].filter(([part]) => part === "now" || !NOW_ONLY.includes(id)).forEach(([part, words]) => {
      const row = el("label", "dashboard-home-cards-option");

      row.append(el("span", "", words), choice(id, part, `${name} ${words.toLowerCase()}`, ROWS.includes(`${id}_${part}`)));
      box.appendChild(row);
    });

    return box;
  }

  let organizer = null;

  function drawPage() {
    const host = document.getElementById?.("dashboardHomeCardsList");

    if (!host || !window.dashboardOrganizer) return;

    organizer = organizer || window.dashboardOrganizer.create(host, HOME, { modalId: "dashboardHomeCardsModal", options });
    organizer.draw();
  }

  function openPage() {
    drawPage();
    organizer?.reset();
  }

  window.dashboardLayout?.onChange(() => changed());

  window.dashboardHomePrefs = {
    shows,
    now: card => on(card, "now"),
    added: card => on(card, "added"),
    rows,
    categories: card => CATEGORIES[card] || [],
    pres,
    list,
    documentRows: () => prefs.rows.documents || 0,
    feedRows: () => prefs.rows.feed || FEED_DEFAULT,
    fuzzy: () => prefs.fuzzy,
    zoneShown: name => !prefs.zones_off.includes(String(name)),
    zonesOff: () => prefs.zones_off.slice(),
    pins: () => prefs.pins.slice(),
    set,
    key: () => JSON.stringify(prefs)
  };
  window.drawDashboardHomeCardsPage = openPage;
  window.syncDashboardHomeColumns = columns;
  window.applyDashboardHomeCards = applyCards;
  window.attachDashboardCardTools = attachTools;
  window.placeDashboardCardMenu = placeMenu;
})();
