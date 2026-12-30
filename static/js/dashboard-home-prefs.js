"use strict";

// What this person shows on Home: the sections of the six media cards, how many rows the Documents and Feed
// cards have, whether the Weather card reads in words, and which rooms it shows. The choices come with the page (window.KOTIBOT_HOME_PREFS) and are stored on the person's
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
  // Cards that have no "Recently added" list.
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
    arcade: [NOW, ADDED, ["fav", "star", "Favorites"]],
    jukebox: [NOW, ADDED, ["fav", "star", "Favorites"], ["most", "fire", "Most played"],
      ["top", "trophy", "Top rated"], ["random", "dice", "Random"], ["playlists", "bars-staggered", "Playlists"]],
    library: [NOW, ADDED, ["shelves", "folder", "Shelves"], ["read", "check", "Read"], ["top", "trophy", "Top rated"],
      ["hot", "fire", "Hot"], ["discover", "dice", "Discover"]],
    photos: [["now", "calendar-days", "On this day"], ADDED,
      ["highlighted", "star", "Highlighted"], ["albums", "folder", "Albums"]],
    steam: [["now", "circle-play", "Recently played"], ["most", "fire", "Most played"]],
    theater: [NOW, ["next", "arrow-right", "Next up"], ADDED, ["fav", "star", "Favorites"],
      ["collections", "folder", "Collections"], ["playlists", "bars-staggered", "Playlists"]]
  };
  // Unset, a list is off, shows one row of covers and no names.
  const LIST = { on: false, view: "rows", rows: 1, labels: false };
  const VIEWS = ["rows", "beehive"];

  const has = (card, category) => (CATEGORIES[card] || []).some(entry => entry[0] === category);
  // A card has one rows section. Its on, view, rows and names are kept under this category, whichever it shows.
  const base = card => (has(card, "added") ? "added" : CATEGORIES[card][CATEGORIES[card].length - 1][0]);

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
    prefs.docs_view = VIEWS.includes(from.docs_view) ? from.docs_view : LIST.view;
    const feed = Number(from.rows && from.rows.feed);

    if (FEED_ROWS.includes(feed)) prefs.rows.feed = feed;
    prefs.pres = {};
    prefs.shelf = {};
    prefs.lists = {};
    Object.keys(CATEGORIES).forEach(card => {
      const chosen = from.pres && from.pres[card];

      if (has(card, chosen) && chosen !== "now") prefs.pres[card] = chosen;

      const shelved = from.shelf && from.shelf[card];

      if (has(card, shelved) && shelved !== base(card)) prefs.shelf[card] = shelved;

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

    if (part === "shelf") {
      delete prefs.shelf[card];
      if (value !== base(card)) prefs.shelf[card] = value;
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

    if (card === "documents" && part === "view") {
      prefs.docs_view = value;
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

  // The rows section: the category it shows and how it is drawn.
  const shelf = card => ({ ...list(card, base(card)), base: base(card), category: prefs.shelf[card] || base(card) });

  // Which of a card's sections are on but empty on "now", so are not drawn and have no drop-down.
  const blanks = {};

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

  // What each media card's first category is called and drawn with.
  const nowPart = card => CATEGORIES[card][0].slice(1);

  // Room a short menu needs under its button before it opens above instead, and each row's height, in pixels.
  const MENU_PX = 220;
  const MENU_ROW_PX = 56;

  // The menu is a popover, so the card's clipped edges do not cut it and Escape or a click elsewhere closes it.
  // It is placed from its button as it opens, and closes when anything scrolls.
  function placeMenu(menu, from, side) {
    const close = event => {
      // A tall menu scrolls inside itself, which leaves its button where it was.
      if (event && event.target === menu) return;

      window.removeEventListener("scroll", close, true);
      if (menu.isConnected) menu.hidePopover();
    };

    menu.addEventListener("beforetoggle", event => {
      if (event.newState !== "open") {
        window.removeEventListener("scroll", close, true);
        return;
      }

      const at = from.getBoundingClientRect();
      const below = window.innerHeight - at.bottom;
      const needs = Math.max(MENU_PX, (menu.children.length || 0) * MENU_ROW_PX);
      const above = below < needs && at.top > below;

      menu.style.maxBlockSize = `${Math.max(MENU_PX, (above ? at.top : below) - 8)}px`;

      menu.style.insetBlockStart = above ? "auto" : `${at.bottom}px`;
      menu.style.insetBlockEnd = above ? `${window.innerHeight - at.top}px` : "auto";
      menu.style.insetInlineStart = side === "start" ? `${at.left}px` : "auto";
      menu.style.insetInlineEnd = side === "start" ? "auto" : `${document.documentElement.clientWidth - at.right}px`;
      window.addEventListener("scroll", close, true);
    });
  }

  // A menu row that is a dropdown: icon, name and the choice. The icon is teal while something shows, and both
  // are read again each time the menu opens.
  // `lead`, a second [select, read], sits before the first; a label names one control, so two take a plain row.
  function menuPick(menu, icon, words, select, read, lead) {
    const row = el(lead ? "div" : "label", "dashboard-home-card-menu-pick");
    const glyph = el("span", `koti-icon koti-fa-${icon}`);
    const show = () => {
      const value = read();

      if (lead) lead[0].value = String(lead[1]());
      select.value = String(value);
      row.dataset.on = String(value > 0);
    };

    glyph.setAttribute("aria-hidden", "true");
    row.append(glyph, el("span", "", words), ...(lead ? [lead[0]] : []), select);
    select.addEventListener("change", () => menu.hidePopover?.());
    lead?.[0].addEventListener("change", () => menu.hidePopover?.());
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

    // A beehive has two rows or more.
    return [select, () => Math.max(prefs.docs_view === "beehive" ? 2 : 1, prefs.rows.documents || current())];
  }

  function documentView() {
    const select = picker("Documents view");

    fill(select, VIEW_NAMES);
    select.addEventListener("change", () => set("documents", "view", select.value));

    return [select, () => prefs.docs_view];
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

  const VIEW_NAMES = [["beehive", "Beehive"], ["rows", "Rows"]];

  function fill(select, choices) {
    select.replaceChildren(...choices.map(([value, words]) => {
      const option = el("option", "", words);

      option.value = String(value);

      return option;
    }));
  }

  function picker(label) {
    const select = el("select", "form-input settings-input dashboard-home-cards-select");

    select.setAttribute("aria-label", label);

    return select;
  }

  // One row of a media card's menu. A click anywhere but on its own controls turns the row on or off; its name
  // does the same from the keyboard. `read` says whether it is on and sets the controls to what is stored.
  function switchRow(menu, icon, words, controls, { toggle, read }) {
    const row = el("div", "dashboard-home-card-menu-pick is-media");
    const glyph = el("span", `koti-icon koti-fa-${icon}`);
    const name = el("span", "dashboard-home-card-menu-name", words);
    const show = () => {
      const lit = read();

      row.dataset.on = String(lit);
      name.setAttribute("aria-checked", String(lit));
    };

    glyph.setAttribute("aria-hidden", "true");
    name.setAttribute("role", "switch");
    name.tabIndex = 0;
    name.addEventListener("keydown", event => {
      if (event.key !== "Enter" && event.key !== " ") return;

      event.preventDefault();
      toggle();
    });
    row.addEventListener("click", event => {
      if (!event.target.closest("select, button")) toggle();
    });
    row.append(glyph, name, ...controls);
    menu.appendChild(row);

    return show;
  }

  // A media card's menu: the presentation, then its rows section with its view, how many rows, and the button for
  // names under the covers. What each shows is picked at its subheader; a section with nothing to draw has no
  // subheader, so its pick is here then. The menu stays open while things are picked.
  function mediaMenu(menu, card) {
    const title = CARDS.find(row => row[0] === card)[1];
    const shows = [];
    const showAll = () => shows.forEach(show => show());
    const change = (part, value) => {
      set(card, part, value);
      showAll();
    };
    const categoryPick = (label, part) => {
      const chosen = picker(`${title} ${label}`);

      chosen.classList.add("is-wide");
      fill(chosen, CATEGORIES[card].map(([id, , words]) => [id, words]));
      chosen.addEventListener("change", () => change(part, chosen.value));

      return chosen;
    };

    const top = categoryPick("presentation", "pres");

    shows.push(switchRow(menu, "circle-play", "Presentation", [top], {
      toggle: () => change("now", !on(card, "now")),
      read: () => {
        top.value = pres(card);
        top.hidden = !blanks[card]?.pres;

        return on(card, "now");
      }
    }));

    const what = categoryPick("section", "shelf");
    const view = picker(`${title} section view`);
    const count = picker(`${title} section rows`);
    const labels = el("button", "dashboard-home-card-menu-labels", "A");
    const key = field => `list.${base(card)}.${field}`;
    // Picking a view or a count for a section that is off turns it on.
    const pick = (field, value) => {
      if (!shelf(card).on) set(card, key("on"), true);
      change(key(field), value);
    };
    let row = null;

    fill(view, VIEW_NAMES);
    view.addEventListener("change", () => pick("view", view.value));
    count.addEventListener("change", () => pick("rows", Number(count.value)));
    labels.type = "button";
    labels.title = "Names under the covers";
    labels.setAttribute("aria-label", `${title} section names`);
    labels.addEventListener("click", () => change(key("labels"), !shelf(card).labels));
    shows.push(switchRow(menu, "clock", "", [what, view, count, labels], {
      toggle: () => change(key("on"), !shelf(card).on),
      read: () => {
        const settings = shelf(card);
        const [, icon, words] = CATEGORIES[card].find(entry => entry[0] === settings.category);
        const fewest = settings.view === "beehive" ? 2 : 1;

        row = row || menu.children[menu.children.length - 1];
        row.children[0].className = `koti-icon koti-fa-${icon}`;
        row.children[1].textContent = words;
        what.value = settings.category;
        what.hidden = !blanks[card]?.shelf;
        view.value = settings.view;
        fill(count, Array.from({ length: MAX_ROWS - fewest + 1 }, (unused, at) => [fewest + at, rowWords(fewest + at)]));
        count.value = String(Math.max(fewest, settings.rows));
        labels.setAttribute("aria-pressed", String(settings.labels));

        return settings.on;
      }
    }));

    menu.classList.add("is-media");
    menu.addEventListener("beforetoggle", event => {
      if (event.newState === "open") showAll();
    });
    showAll();
  }

  // The title buttons of a card: search, then the three dots. A media card's menu chooses its sections. The
  // Documents menu holds its rows; `current` says how many it shows now. The Feed menu holds its rows.
  function attachTools(card, head, search, current) {
    const more = button("ellipsis-vertical", `${CARDS.find(row => row[0] === card)[1]} menu`);
    const menu = el("div", "dashboard-home-card-menu");

    menu.setAttribute("popover", "auto");
    if (card === "documents") {
      menuPick(menu, "file-lines", "Rows", ...documentRows(current), documentView());
    } else if (card === "feed") {
      menuPick(menu, "rss", "Rows", ...feedRows());
    } else {
      mediaMenu(menu, card);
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

    [["added", "Rows section"], ["now", "Presentation"]].filter(([part]) => part === "now" || !NOW_ONLY.includes(id)).forEach(([part, words]) => {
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
    // The card corner button and its popover placing, for menus outside this file.
    menuButton: button,
    placeMenu,
    shows,
    now: card => on(card, "now"),
    added: card => on(card, "added"),
    rows,
    categories: card => CATEGORIES[card] || [],
    pres,
    list,
    shelf,
    blank: (card, sections) => { blanks[card] = sections; },
    documentRows: () => prefs.rows.documents || 0,
    documentView: () => prefs.docs_view,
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
