"use strict";

// Filters template for a library page (dashboard-shelf-page.js): what is chosen, which titles pass, the filter bar
// over the row of covers, and the panel that takes the hero's place. Choices in one group widen it (Drama or Comedy);
// every group and switch narrows the rest. A page declares only what differs:
//   key        where this browser keeps the choices
//   searchUrl  KotiBot's own search of that library
//   unit       what one item is called, and what a search result is called
//   flags      the switches: favorites, recent, unwatched
//   eras       [name, short name, first year, last year] under the decades, or none; a "Silent" one can be hidden
//   findLabel  what the portraits' search says
//   people     [choice, tab name, item field] for the portraits
//   portraits  which of those have pictures, and the only address a picture may come from
// Names come from the libraries, so nodes are built with textContent only.
(function () {
  const TABS = [["years", "Years"], ["genres", "Genres"], ["people", "People"]];
  const OTHER = "Other";
  const NARROW_PER = 3;
  const PER = 5;
  const SEARCH_MS = 400;

  const parts = () => window.dashboardShelfParts;
  const strings = value => (Array.isArray(value) ? value.filter(name => typeof name === "string" && name) : []);

  window.createDashboardShelfFilters = function (config) {
  const { key: KEY, searchUrl: SEARCH_URL, flags: FLAGS, eras: ERAS = [], people: PEOPLE, portraits: PORTRAITS } = config;
  const SILENT = ERAS.find(([name]) => name === "Silent");
  const SETS = ["genre", ...PEOPLE.map(([key]) => key)];
  const FIELDS = Object.fromEntries(PEOPLE.map(([key, , field]) => [key, field]));

  function blank() {
    return {
      favorites: false, recent: false, unwatched: false, years: null,
      ...Object.fromEntries(SETS.map(key => [key, []])), search: "",
      // Silent films hidden from everything but a typed search. A standing choice, not a filter: Clear leaves it.
      hideSilent: false
    };
  }

  // What this browser last chose. A choice saved by the earlier filters (one genre, one era) carries over.
  function load() {
    const state = blank();

    try {
      const saved = JSON.parse(window.localStorage.getItem(KEY) || "null");

      if (!saved || typeof saved !== "object") return state;

      FLAGS.forEach(([key]) => { state[key] = saved[key] === true; });
      SETS.forEach(key => { state[key] = strings(saved[key]); });
      state.hideSilent = saved.hideSilent === true;
      if (typeof saved.genre === "string" && saved.genre) state.genre = [saved.genre];

      const era = ERAS.find(([name]) => name === saved.decade);

      if (era) state.years = [era[2], era[3]];
      else if (Array.isArray(saved.years) && saved.years.length === 2 && saved.years.every(Number.isFinite)) {
        state.years = saved.years.slice();
      }
    } catch (_) {
      return blank();
    }

    return state;
  }

  let state = load();
  // How the panel is being looked at; none of it narrows the films, and none is saved.
  const view = { open: false, searching: false, tab: "genres", group: "director", page: 0, find: "" };

  // What the last search for the typed words found (null before one), and how it is going.
  const search = { found: null, failed: false, foundFor: "", busy: false, timer: 0 };

  function forget() {
    Object.assign(search, { found: null, failed: false, foundFor: "" });
  }

  // One search at a time, so typing never stacks up requests on the server.
  function run(ctx) {
    const wanted = state.search.trim();

    if (typeof clearTimeout === "function") clearTimeout(search.timer);
    if (!wanted || search.busy || wanted === search.foundFor) return;

    search.busy = true;
    fetch(`${SEARCH_URL}?q=${encodeURIComponent(wanted)}`, { cache: "no-store", credentials: "same-origin" })
      .then(res => (res.ok ? res.json() : null))
      .catch(() => null)
      .then(reply => {
        search.busy = false;

        if (!state.search.trim()) return;

        const ok = !!reply && reply.available === true && Array.isArray(reply.items);

        search.found = ok ? reply.items : [];
        search.failed = !ok;
        search.foundFor = wanted;
        ctx.changed(true);

        if (state.search.trim() !== wanted) run(ctx);
      });
  }

  function typed(ctx, text) {
    state.search = text;
    view.page = 0;

    if (typeof clearTimeout === "function") clearTimeout(search.timer);
    if (!text.trim()) forget();
    else if (typeof setTimeout === "function") search.timer = setTimeout(() => run(ctx), SEARCH_MS);
    else run(ctx);

    ctx.changed(true);
  }

  // What the row says when it has no films.
  function note() {
    if (state.search.trim() && !search.found) return "Searching\u2026";
    if (state.search.trim() && search.failed) return "Search is unavailable";

    return `No ${config.unit[0]}s match`;
  }

  function save() {
    try {
      const { search, ...kept } = state;

      window.localStorage.setItem(KEY, JSON.stringify(kept));
    } catch (_) {}
  }

  const yearOf = film => {
    const year = Number(film.year);

    return Number.isFinite(year) && year > 0 ? year : 0;
  };

  function values(film, key) {
    if (key === "genre") return strings(film.genres).length ? strings(film.genres) : [OTHER];

    return strings(film[FIELDS[key]]);
  }

  // Without the silent films, while they are hidden.
  function visible(list, chosen = state) {
    if (!SILENT || !chosen.hideSilent) return list;

    return list.filter(film => !yearOf(film) || yearOf(film) > SILENT[3]);
  }

  // The films that pass everything chosen. `skip` leaves one group out, to count what its choices would hold.
  function matching(data, skip = "", chosen = state) {
    const byId = new Map(data.items.map(film => [film.id, film]));
    let base = chosen.recent ? data.added.map(item => byId.get(item.id) || item) : data.items;

    // While something is typed the list is what the search found, series too; before the first answer it is as it was.
    if (chosen.search.trim() && search.found) {
      const added = new Set(data.added.map(item => item.id));

      base = search.found.filter(item => !chosen.recent || added.has(item.id));
    } else {
      base = visible(base, chosen);
    }

    return base.filter(film => {
      if (chosen.favorites && !film.favorite) return false;
      if (chosen.unwatched && !film.unwatched) return false;
      if (skip !== "years" && chosen.years) {
        const year = yearOf(film);

        if (!year || year < chosen.years[0] || year > chosen.years[1]) return false;
      }
      if (SETS.some(key => key !== skip && chosen[key].length && !values(film, key).some(name => chosen[key].includes(name)))) return false;

      return true;
    });
  }

  function counts(films, key) {
    const tally = new Map();

    films.forEach(film => values(film, key).forEach(name => tally.set(name, (tally.get(name) || 0) + 1)));

    return tally;
  }

  function button(className, words, key, press) {
    const node = parts().el("button", className, words);

    node.type = "button";
    node.dataset.key = key;
    node.addEventListener("click", press);

    return node;
  }

  function toggle(node, on) {
    if (on) node.classList.add("active");
    node.setAttribute("aria-pressed", String(!!on));
  }

  const flip = (list, name) => (list.includes(name) ? list.filter(other => other !== name) : [...list, name]);

  function apply(ctx, change, keepBar, stay) {
    Object.assign(state, change);
    save();
    view.page = 0;
    ctx.changed(keepBar, stay);
  }

  const yearsLabel = ([from, to]) => {
    if (from === to) return String(from);
    if (from === 0) return `Up to ${to}`;

    return to === 9999 ? `${from} on` : `${from}\u2013${to}`;
  };

  // The bar over the covers: the Filter button, the three switches, what is chosen, the count unless the page leaves it
  // off (`hideCount`), and the library search at the far end.
  function bar(ctx) {
    const { el, icon } = parts();
    const box = el("div", "dashboard-activity-filters shelf-bar");
    const count = config.hideCount ? null : el("span", "shelf-count");
    const tool = (name, label, key, on, press) => {
      const node = button("dashboard-activity-filter shelf-tool", undefined, key, press);

      node.setAttribute("aria-label", label);
      node.title = label;
      node.appendChild(icon(name));
      toggle(node, on);

      return node;
    };

    const panel = tool("filter", "Filter", "panel", view.open, () => {
      view.open = !view.open;
      ctx.redraw();
    });

    panel.appendChild(el("span", "", "Filter"));
    box.appendChild(panel);

    // The switches and what is chosen scroll between the two fixed buttons when the bar is narrow.
    const strip = el("div", "shelf-strip");

    box.appendChild(strip);

    const switches = FLAGS.map(([key, label]) => {
      const node = button("dashboard-activity-filter shelf-flag", label, `flag-${key}`, () => apply(ctx, { [key]: !state[key] }));

      toggle(node, state[key]);
      strip.appendChild(node);

      return [key, node];
    });

    const chips = [];

    if (state.years) chips.push([yearsLabel(state.years), { years: null }]);
    SETS.forEach(key => state[key].forEach(name => chips.push([name, { [key]: state[key].filter(other => other !== name) }])));

    if (chips.length) strip.appendChild(el("span", "shelf-sep"));

    chips.forEach(([name, change]) => {
      const node = button("dashboard-activity-filter active shelf-chip", undefined, `chip-${name}`, () => apply(ctx, change));

      node.setAttribute("aria-label", `Remove ${name}`);
      node.append(el("span", "", name), icon("xmark"));
      strip.appendChild(node);
    });

    if (chips.length || state.search) {
      strip.appendChild(button("dashboard-activity-filter shelf-clear", "Clear", "clear", () => {
        state = { ...blank(), hideSilent: state.hideSilent };
        view.searching = false;
        forget();
        apply(ctx, {});
      }));
    }

    if (count) box.appendChild(count);

    // The library search: every card's corner button, at the far end, its field opening beside it.
    if (view.searching) {
      const field = el("input", "shelf-search");

      field.type = "search";
      field.value = state.search;
      field.placeholder = config.placeholder;
      field.dataset.key = "search-field";
      field.setAttribute("aria-label", "Search the library");
      // The bar stays in place while typing, so the keyboard and the cursor are never lost.
      field.addEventListener("input", () => typed(ctx, String(field.value).slice(0, 80)));
      field.addEventListener("keydown", event => { if (event.key === "Enter") run(ctx); });
      box.appendChild(field);
    }

    const seek = button("ui-icon-circle card-tool shelf-seek", undefined, "search", () => {
      view.searching = !view.searching;
      if (view.searching) ctx.focus("search-field");
      if (!view.searching && state.search) {
        forget();
        apply(ctx, { search: "" });
      } else ctx.redraw();
    });
    const seekName = view.searching ? "Close search" : "Search the library";

    seek.setAttribute("aria-label", seekName);
    seek.setAttribute("aria-expanded", String(view.searching));
    seek.title = seekName;
    seek.appendChild(icon(view.searching ? "xmark" : "magnifying-glass"));
    box.appendChild(seek);

    // A switch that would leave no films is faded and cannot be turned on.
    const update = () => {
      if (count) {
        const total = matching(ctx.data).length;
        const unit = config.unit[state.search.trim() ? 1 : 0];

        count.textContent = `${total} ${unit}${total === 1 ? "" : "s"}`;
      }
      switches.forEach(([key, node]) => {
        node.disabled = !state[key] && !matching(ctx.data, "", { ...state, [key]: true }).length;
      });
    };

    update();

    return { node: box, update };
  }

  function eras(first, last) {
    return ERAS.filter(([, , from, to]) => from <= last && to >= first);
  }

  // The timeline's own menu: the card's corner button, with the one entry that hides or shows the silent years.
  function silentMenu(ctx, block) {
    const { el, icon } = parts();
    const home = window.dashboardHomePrefs;

    if (!home?.menuButton) return;

    const more = home.menuButton("ellipsis-vertical", "Timeline menu");
    const menu = el("div", "dashboard-home-card-menu");
    const words = state.hideSilent ? "Show silent films" : "Hide silent films";
    const item = button("dashboard-home-card-menu-item", undefined, "silent", () => {
      const hide = !state.hideSilent;
      const only = state.years && state.years[1] <= SILENT[3];

      menu.hidePopover?.();
      // A choice of silent years alone would be left with nothing on the timeline to show it.
      apply(ctx, hide && only ? { hideSilent: hide, years: null } : { hideSilent: hide });
    });

    item.append(icon(state.hideSilent ? "eye" : "eye-slash"), el("span", "", words));
    menu.setAttribute("popover", "auto");
    menu.appendChild(item);
    more.popoverTargetElement = menu;
    home.placeMenu(menu, more);
    block.classList.add("has-menu");
    block.append(more, menu);
  }

  // A column for each year, the chosen films filled in; drag across it, or press a decade or an era.
  function yearBlock(ctx) {
    const { el } = parts();
    const block = el("div", "shelf-block is-years");
    const all = visible(ctx.data.items).map(yearOf).filter(Boolean);

    // The menu stays when nothing is left to draw, so the silent films can be shown again.
    if (SILENT && ctx.data.items.some(film => yearOf(film))) silentMenu(ctx, block);
    if (!all.length) return block;

    const first = Math.min(...all);
    const last = Math.max(...all);
    const total = new Map();
    const pass = new Map();

    all.forEach(year => total.set(year, (total.get(year) || 0) + 1));
    matching(ctx.data, "years").map(yearOf).forEach(year => pass.set(year, (pass.get(year) || 0) + 1));

    const most = Math.max(...total.values());
    const chart = el("div", "shelf-chart");
    const columns = [];

    chart.setAttribute("aria-hidden", "true");

    for (let year = first; year <= last; year += 1) {
      const column = el("span", "shelf-year");
      const whole = el("span");
      const part = el("span");

      whole.style.height = `${(100 * (total.get(year) || 0)) / most}%`;
      part.style.height = `${(100 * (pass.get(year) || 0)) / most}%`;
      column.append(whole, part);
      column.title = String(year);
      chart.appendChild(column);
      columns.push([year, column]);
    }

    // A line marks where each decade starts; the first column needs none.
    const paint = range => columns.forEach(([year, column]) => {
      const mark = year % 10 === 0 && year > first ? " is-decade" : "";
      const out = range && (year < range[0] || year > range[1]) ? " is-out" : "";

      column.className = `shelf-year${mark}${out}`;
    });

    paint(state.years);

    chart.addEventListener("pointerdown", event => {
      const at = x => {
        const edge = chart.getBoundingClientRect();

        return Math.max(first, Math.min(last, first + Math.floor(((x - edge.left) / edge.width) * (last - first + 1))));
      };
      const from = at(event.clientX);
      let range = [from, from];
      const move = next => {
        const to = at(next.clientX);

        range = [Math.min(from, to), Math.max(from, to)];
        paint(range);
      };
      const stop = done => {
        window.removeEventListener("pointermove", move);
        window.removeEventListener("pointerup", stop);
        window.removeEventListener("pointercancel", stop);
        if (done.type === "pointerup") apply(ctx, { years: range });
        else paint(state.years);
      };

      paint(range);
      window.addEventListener("pointermove", move);
      window.addEventListener("pointerup", stop);
      window.addEventListener("pointercancel", stop);
    });

    const is = (from, to) => !!state.years && state.years[0] === from && state.years[1] === to;
    const span = (className, words, from, to, size, key) => {
      const node = button(className, words, key, () => apply(ctx, { years: is(from, to) ? null : [from, to] }));

      node.style.flexGrow = String(size);
      toggle(node, is(from, to));

      return node;
    };
    const decades = el("div", "shelf-decades");
    const periods = el("div", "shelf-eras");

    for (let decade = Math.floor(first / 10) * 10; decade <= last; decade += 10) {
      const node = span("shelf-decade", undefined, decade, decade + 9,
        Math.min(last, decade + 9) - Math.max(first, decade) + 1, `decade-${decade}`);

      node.setAttribute("aria-label", `${decade}s`);
      node.append(el("span", "is-long", `${decade}s`), el("span", "is-short", `'${String(decade).slice(2)}`));
      decades.appendChild(node);
    }

    eras(first, last).forEach(([name, short, from, to]) => {
      const node = span("shelf-era", undefined, from, to, Math.min(last, to) - Math.max(first, from) + 1, `era-${name}`);

      node.setAttribute("aria-label", name);
      node.append(el("span", "is-long", name), el("span", "is-short", short));
      periods.appendChild(node);
    });

    block.append(chart, decades);
    if (periods.children.length) block.appendChild(periods);

    return block;
  }

  // Genres as tiles, the biggest first; a choice with no films behind it fades.
  function genreBlock(ctx) {
    const { el } = parts();
    const block = el("div", "shelf-block is-genres");
    const size = counts(visible(ctx.data.items), "genre");
    const now = counts(matching(ctx.data, "genre"), "genre");
    const names = [...size.keys()].sort((a, b) => (a === OTHER) - (b === OTHER) || size.get(b) - size.get(a) || a.localeCompare(b));

    names.forEach(name => {
      const on = state.genre.includes(name);
      const node = button("shelf-genre", undefined, `genre-${name}`,
        () => apply(ctx, { genre: flip(state.genre, name) }));

      node.append(el("span", "", name), el("span", "shelf-number", String(now.get(name) || 0)));
      toggle(node, on);
      node.disabled = !on && !now.get(name);
      block.appendChild(node);
    });

    return block;
  }

  // Whole words, without case, accents or apostrophes, as the server's search reads them: "Al" is not "Alabama".
  function words(text) {
    const plain = String(text).normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().replace(/['’]/g, "");
    return plain.split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  }

  function face(ctx, group, name, count) {
    const { el } = parts();
    const on = state[group].includes(name);
    const node = button("shelf-face", undefined, `${group}-${name}`, () => apply(ctx, { [group]: flip(state[group], name) }));
    const url = PORTRAITS.groups.includes(group) ? (ctx.data.people || {})[name] : "";
    const art = el("span", "shelf-face-art", name.split(/\s+/).map(word => word[0]).join("").slice(0, 2));

    if (typeof url === "string" && PORTRAITS.pattern.test(url)) {
      const img = el("img");

      img.alt = "";
      img.loading = "lazy";
      img.addEventListener("error", () => img.remove());
      img.src = url;
      art.appendChild(img);
    }

    const label = el("span", "shelf-face-name", `${name} `);

    label.appendChild(el("span", "shelf-number", String(count)));
    node.title = name;
    node.append(art, label);
    toggle(node, on);
    node.disabled = !on && !count;

    return node;
  }

  // A name in the hero: the same choice as its portrait in the panel.
  function person(ctx, group, name, stay) {
    const node = button("shelf-credit-name", name, `credit-${group}-${name}`,
      () => apply(ctx, { [group]: flip(state[group], name) }, false, stay));

    toggle(node, state[group].includes(name));
    node.title = state[group].includes(name) ? `Stop filtering by ${name}` : `Filter by ${name}`;

    return node;
  }

  let finder = null;
  let refill = () => {};

  function nameSearch() {
    finder = finder || window.createDashboardCardSearch({
      label: config.findLabel,
      onInput: text => {
        view.find = String(text).slice(0, 80);
        view.page = 0;
        refill();
      }
    });

    return finder;
  }

  // Directors, cast and the like: a page of portraits at a time, with the card's search for a name.
  function peopleBlock(ctx) {
    const { el, loop, paged, coverRows } = parts();
    const block = el("div", "shelf-block is-people");
    const films = visible(ctx.data.items);
    const groups = PEOPLE.filter(([key]) => films.some(film => values(film, key).length));

    if (!groups.length) return block;
    if (!groups.some(([key]) => key === view.group)) view.group = groups[0][0];

    const group = view.group;
    const head = el("div", "dashboard-home-nowplaying-head");
    // The tabs stand where a card's title does, so the open search takes their place.
    const tabRow = el("div", "shelf-groups dashboard-home-nowplaying-brand");
    const slot = el("div", "shelf-faces-slot");
    const size = counts(films, group);
    const now = counts(matching(ctx.data, group), group);
    const per = window.matchMedia?.("(max-width: 63.999rem)").matches ? NARROW_PER : PER;

    groups.forEach(([key, label]) => {
      const node = button("shelf-group-tab", label, `group-${key}`, () => {
        view.group = key;
        view.page = 0;
        view.find = "";
        ctx.redraw();
      });

      toggle(node, key === group);
      tabRow.appendChild(node);
    });

    const fill = () => {
      const wanted = words(view.find);
      const chosen = name => Number(state[group].includes(name));
      // Chosen names first, then those with the most films left.
      const names = [...size.keys()].filter(name => {
        const own = new Set(words(name));
        return wanted.every(word => own.has(word));
      }).sort((a, b) =>
        chosen(b) - chosen(a) || (now.get(b) || 0) - (now.get(a) || 0) || size.get(b) - size.get(a) || a.localeCompare(b));
      const pages = Math.max(1, Math.ceil(names.length / per));

      view.page = loop(view.page, pages);

      // The row template, as for every row of covers: the standard gap, and what is left over goes round the row.
      const faces = names.length
        ? coverRows({
          list: names, page: view.page, per, rows: 1, rowClass: "shelf-faces", itemClass: "shelf-face",
          tile: name => face(ctx, group, name, now.get(name) || 0)
        })
        : el("p", "dashboard-home-nowplaying-overview", "No names match");

      slot.replaceChildren(paged(faces, pages, ["Previous names", "Next names"], delta => {
        view.page += delta;
        fill();
      }));
    };

    head.appendChild(tabRow);
    refill = fill;
    nameSearch().attach(head);
    fill();
    block.append(head, slot);

    return block;
  }

  // The panel that stands where the hero was. A phone shows one of its three parts at a time.
  function panel(ctx) {
    const { el } = parts();
    const box = el("div", "shelf-panel");
    const tabs = el("div", "shelf-tabs");

    box.dataset.tab = view.tab;
    TABS.forEach(([key, label]) => {
      const node = button("shelf-tab", label, `tab-${key}`, () => {
        view.tab = key;
        ctx.redraw();
      });

      toggle(node, key === view.tab);
      tabs.appendChild(node);
    });
    box.append(tabs, yearBlock(ctx), genreBlock(ctx), peopleBlock(ctx));

    return box;
  }

  return {
    matching,
    visible,
    bar,
    panel,
    person,
    note,
    isOpen: () => view.open,
    close() { view.open = false; },
    // A new visit starts with the panel and the search closed; the choices are kept.
    reset() {
      Object.assign(view, { open: false, searching: false, page: 0, find: "" });
      finder = null;
      state.search = "";
      forget();
    }
  };
  };
})();
