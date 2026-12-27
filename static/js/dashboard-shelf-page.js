"use strict";

// Library page template: a large view of one title, then every title in a row of covers that the filters narrow
// (dashboard-shelf-filters.js). Theater and Music declare only what differs (dashboard-theater-page.js,
// dashboard-music-page.js). Everything the routes return is untrusted text: nodes are built with textContent, and the
// shared parts check every address and picture.
(function () {
  const MIN_PER = 4;
  const MAX_PER = 12;
  const FLOW_MS = 27000;
  const FADE_MS = 350;
  // Enough copies of a 16:9 picture to cross a very wide screen; odd, so one sits in the middle.
  const TILES = 9;
  // The backdrop's drift, in CSS pixels a second.
  const DRIFT = 6;
  // The backdrop shows only with this much room, in rem, on each side of the hero's text and cover.
  const SIDE_ROOM = 18;
  // Every library page made here, by name, so that opening any other page can close them.
  const pages = new Map();
  const parts = () => window.dashboardShelfParts;

  // The hero's detail lines, the same on every library page.
  const group = () => window.dashboardShelfParts.el("div", "shelf-group");

  function line(...nodes) {
    const { el } = window.dashboardShelfParts;
    const row = el("div", "dashboard-home-nowplaying-line");

    nodes.filter(Boolean).forEach(node => row.appendChild(typeof node === "string" ? el("span", "", node) : node));

    return row;
  }

  // One line that keeps its place whether or not it has anything to say; a long list is cut with an ellipsis.
  function credit(iconName, label, names, extra) {
    const { el, icon } = window.dashboardShelfParts;
    const name = el("span", "dashboard-home-nowplaying-year");

    name.append(icon(iconName), ` ${label}`);

    const list = el("span", "shelf-credit-text");

    // A name is plain words, or a button the page made for it.
    names.forEach((one, at) => list.append(...(at ? [", ", one] : [one])));

    return line(name, list, extra);
  }

  function runtime(minutes) {
    if (!Number.isFinite(minutes) || minutes < 1) return "";

    return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`;
  }

  window.dashboardShelfLines = { group, line, credit, runtime };

  window.hideShelfPages = () => pages.forEach(page => page.hide());
  window.showShelfPage = name => pages.get(name)?.show();

  window.createDashboardShelfPage = function (config) {
  let filtering = null;
  let root = null;
  let token = 0;
  let data = null;
  let ui = null;
  let barView = null;
  let focusNext = "";
  let index = 0;
  let picked = null;
  let spot = null;
  let timer = 0;
  let heroBox = null;
  // The last hero drawn: it holds its height under the filter panel.
  let sizer = null;
  let rowSlot = null;
  let bars = [];
  let glassBox = null;
  let glassKey = "";
  let bandBox = null;
  const swaps = new WeakMap();
  const details = new Map();
  let per = MIN_PER;

  const filters = () => (filtering = filtering || window.createDashboardShelfFilters(config.filters));
  const matching = () => filters().matching(data);
  const watching = () => filters().visible(data.watching);
  const isOpen = () => document.body.dataset.shelfPage === config.name;
  // The address keeps the page open across a refresh; the path and query are left as they are.
  const HASH = `#${config.name}`;
  const setHash = on => {
    const where = window.location;

    if (!where || (where.hash === HASH) === on) return;
    window.history?.replaceState(null, "", where.pathname + where.search + (on ? HASH : ""));
  };

  function get(url) {
    return fetch(url, { cache: "no-store", credentials: "same-origin" })
      .then(res => (res.ok ? res.json() : null))
      .catch(() => null);
  }

  // How many covers a row holds: as many as fit at the cover size the page's CSS sets, so a cover never shrinks
  // to make room, and never more than MAX_PER. The gap is measured from the same token the rows use.
  function fitCount() {
    const width = ui && ui.body ? Number(ui.body.clientWidth) || 0 : 0;

    if (!width) return per;

    const { el } = parts();
    const probe = el("span");

    probe.style.cssText = "position:absolute;visibility:hidden;pointer-events:none;"
      + "inline-size:var(--inner-space);block-size:var(--dashboard-home-cover-height)";
    ui.body.appendChild(probe);

    const gap = probe.offsetWidth;
    const high = probe.offsetHeight;

    probe.remove();

    return Math.min(MAX_PER, Math.max(MIN_PER, Math.floor((width + gap) / (high * config.coverRatio + gap)) || 0));
  }

  // A cover on this page picks the film for the hero instead of opening it; the film's details are fetched once.
  function tile(item) {
    const { el } = parts();
    const node = config.cover(item);

    // The flow's progress sits above the cover the hero is showing, and nowhere else.
    const flow = el("span", "shelf-cover-flow");
    const bar = el("span");

    flow.hidden = true;
    flow.dataset.film = item.id;
    flow.appendChild(bar);
    node.appendChild(flow);
    bars.push({ node: flow, bar });
    mark(node, item);

    node.addEventListener("click", event => {
      event.preventDefault();
      select(item);
    });

    return node;
  }

  // Inside the cover: a heart for a favourite, else a tick once it has been watched or played, and along the foot
  // how far a part-watched one has got.
  function mark(node, item) {
    const { el, icon } = parts();
    const name = item.favorite ? "heart" : item.unwatched === false ? "check" : "";
    const percent = Math.round(Number(item.percent) || 0);
    const said = [];

    if (name) {
      const badge = el("span", "shelf-cover-badge");

      badge.appendChild(icon(name));
      node.appendChild(badge);
      said.push(item.favorite ? "favorite" : "watched or played");
    }

    if (percent > 0 && percent < 100) {
      const track = el("span", "shelf-cover-progress");
      const fill = el("span");

      fill.style.width = `${percent}%`;
      track.appendChild(fill);
      node.appendChild(track);
      said.push(`${percent}% watched`);
    }

    if (said.length) node.setAttribute("aria-label", [node.title, ...said].filter(Boolean).join(", "));
  }

  // The hero flows through the films that pass the filters, from a random one each time the page opens.
  function chooseSpot(random = false, stay = "") {
    const list = matching();

    if (!list.length) return null;

    const at = list.findIndex(film => film.id === stay);

    return { list, at: random ? Math.floor(Math.random() * list.length) : Math.max(0, at) };
  }

  function stopFlow() {
    if (timer) clearInterval(timer);

    timer = 0;
  }

  function startFlow() {
    stopFlow();

    if (!spot || picked || filters().isOpen() || spot.list.length < 2) return;

    timer = setInterval(() => {
      if (!isOpen() || !spot || picked) return stopFlow();

      goTo(spot.at + 1);
    }, FLOW_MS);
    timer.unref?.();
    runTimeline();
  }

  // The hero and the row move together: the hero shows the film at spot.at, and the row shows the page it is on.
  function goTo(at) {
    const before = Math.floor(spot.at / per);

    spot.at = parts().loop(at, spot.list.length);
    fillHero(true);

    if (Math.floor(spot.at / per) !== before) fillRow(true);
    else runTimeline();
  }

  // While the flow runs, the cover the hero shows fills the bar above it over the film's time; the others show nothing.
  function runTimeline() {
    const current = spot && spot.list[spot.at];

    bars.forEach(({ node, bar }) => {
      const on = !!timer && !!current && node.dataset.film === current.id;

      bar.style.transition = "none";
      bar.style.width = "0%";
      node.hidden = !on;

      if (!on) return;

      void bar.offsetWidth;
      bar.style.transition = `width ${FLOW_MS}ms linear`;
      bar.style.width = "100%";
    });
  }

  // A fade out, the change, then a fade in. A newer change to the same box takes over one still waiting, and every
  // box counts for itself, so the hero's fade is not cancelled by the row's when both change at once (a new page).
  function fade(box, change, animate) {
    const mine = box ? (swaps.get(box) || 0) + 1 : 0;

    if (box) swaps.set(box, mine);

    if (!animate || !box || typeof setTimeout !== "function") {
      change();
      // A change that took over a fade must not leave the box faded out.
      if (box) box.classList.remove("is-leaving");
      return;
    }

    box.classList.add("is-leaving");
    setTimeout(() => {
      if (mine !== swaps.get(box) || !isOpen()) return;

      change();
      setTimeout(() => box.classList.remove("is-leaving"), 40);
    }, FADE_MS);
  }

  // A film's details, once fetched; until then what the list has.
  function detail(film) {
    if (details.has(film.id)) return details.get(film.id);

    details.set(film.id, { percent: 0, overview: "", ...film, loaded: false });

    const mine = token;

    get(config.detailUrl(film.id)).then(found => {
      if (mine !== token || !isOpen()) return;

      // Without details the film still plays; only its progress is unknown.
      const ok = found && found.available && found.item;

      details.set(film.id, ok ? { ...found.item, loaded: true } : { ...details.get(film.id), loaded: true });

      // The filter panel stands in the hero's place while it is open.
      if (filters().isOpen()) return;
      if (picked ? picked.id === film.id : spot && spot.list[spot.at].id === film.id) fillHero();
    });

    return details.get(film.id);
  }

  // The hero may name people; each name filters, and the hero stays on the film it was pressed on.
  const heroFor = film => config.hero(film, reload, (group, name) => filters().person(context(), group, name, film.id));

  function fillHero(animate = false) {
    if (!heroBox) return;

    // While the filters are open they stand where the hero was; the covers below show what passes them.
    if (filters().isOpen()) {
      heroBox.replaceChildren(...[sizer, filters().panel(context())].filter(Boolean));
      placeGlass();
      return;
    }

    const { loop, paged } = parts();
    let shown = null;
    let film = null;

    if (picked) {
      film = detail(picked);
      shown = heroFor(film);
    } else if (spot) {
      film = detail(spot.list[spot.at]);

      detail(spot.list[loop(spot.at + 1, spot.list.length)]);
      shown = heroFor(film);
    } else if (watching().length) {
      index = loop(index, watching().length);
      film = watching()[index];
      shown = paged(heroFor(film), watching().length, ["Previous title", "Next title"], delta => {
        index = loop(index + delta, watching().length);
        fillHero();
      });
    }

    // A film whose details are still on the way keeps the picture that is up.
    if (!film || film.loaded !== false) glass(film && config.backdrops(film));

    const box = heroBox;

    sizer = shown;
    shown?.classList.add("shelf-sizer");

    fade(box, () => {
      if (shown) box.replaceChildren(shown);
      else box.replaceChildren();
      placeGlass();
    }, animate);
  }

  // The film's backdrops run side by side between the page header and the media panel, in turn (1 2 3, 1 2 3),
  // drifting left, tinted to the page colour and faded into it (style.css .shelf-glass).
  function glass(urls) {
    const list = (Array.isArray(urls) ? urls : []).filter(url => config.backdrop.test(url));
    const key = list.join(" ");

    if (!list.length) return clearGlass();
    if (key === glassKey) return;

    glassKey = key;

    if (!glassBox) {
      glassBox = parts().el("div", "shelf-glass");
      glassBox.setAttribute("aria-hidden", "true");
      document.body.appendChild(glassBox);
    }

    const box = glassBox;
    const strip = parts().el("div", "shelf-glass-strip");
    // Two identical halves, each wider than the screen and a whole number of turns through the pictures, so the
    // drift comes back to where it started without a seam.
    const half = Math.ceil(TILES / list.length) * list.length;
    let waiting = half * 2;
    let loaded = 0;

    // The new strip fades in over the old once all its pictures are in.
    const settle = () => {
      waiting -= 1;

      if (box !== glassBox || key !== glassKey) return strip.remove();
      if (waiting > 0) return;
      if (!loaded) return clearGlass();

      drift(strip, half);
      void strip.offsetWidth;
      strip.classList.add("is-on");

      const older = [...box.children].filter(other => other !== strip);

      if (typeof setTimeout === "function") setTimeout(() => older.forEach(other => other.remove()), FADE_MS);
    };

    for (let n = 0; n < half * 2; n += 1) {
      const img = parts().el("img");

      img.alt = "";
      img.addEventListener("load", () => {
        loaded += 1;
        settle();
      });
      img.addEventListener("error", () => {
        img.remove();
        settle();
      });
      img.src = list[n % list.length];
      strip.appendChild(img);
    }

    box.appendChild(strip);
    placeGlass();
  }

  // Sets the strip drifting left, very slowly, from a random place along it (style.css .shelf-glass-strip).
  function drift(strip, half) {
    const wide = strip.getBoundingClientRect?.().width / 2;
    const seconds = Math.round(wide > 0 ? wide / DRIFT : half * 100);

    strip.style.animationDuration = `${seconds}s`;
    strip.style.animationDelay = `-${Math.round(Math.random() * seconds)}s`;
  }

  // The strip's box runs from the foot of the page header to the top of the media panel.
  function placeGlass() {
    const header = document.getElementById("dashboardHeader");

    if (!glassBox) return;
    // The filter panel stands where the hero was, and has no backdrop behind it.
    if (filters().isOpen()) {
      glassBox.hidden = true;
      return;
    }
    if (!bandBox?.getBoundingClientRect || !header?.getBoundingClientRect) return;

    const scrolled = window.scrollY || 0;
    const top = header.getBoundingClientRect().bottom + scrolled;
    const height = bandBox.getBoundingClientRect().top + scrolled - top;

    glassBox.style.top = `${top}px`;
    glassBox.style.height = `${Math.max(0, height)}px`;
    clearBehindHero();
  }

  // Where the hero's text and cover are: the backdrop is clear between them, and hidden when the sides are too narrow.
  function clearBehindHero() {
    const hero = heroBox?.querySelector?.(".dashboard-home-nowplaying");
    const boxes = [...(hero?.children || [])].map(node => node.getBoundingClientRect()).filter(box => box.width);

    if (!boxes.length) return;

    const whole = glassBox.getBoundingClientRect();
    const start = Math.min(...boxes.map(box => box.left)) - whole.left;
    const end = Math.max(...boxes.map(box => box.right)) - whole.left;
    const rem = parseFloat(window.getComputedStyle(document.documentElement).fontSize) || 16;

    glassBox.hidden = false;

    const width = glassBox.getBoundingClientRect().width;

    glassBox.hidden = Math.min(start, width - end) < SIDE_ROOM * rem;
    glassBox.style.setProperty("--wrap-start", `${start}px`);
    glassBox.style.setProperty("--wrap-end", `${end}px`);
  }

  function clearGlass() {
    glassKey = "";
    glassBox?.remove();
    glassBox = null;
  }

  function select(film) {
    filters().close();
    picked = film;
    stopFlow();
    draw();
  }

  // The row under the hero: the films of the hero's list, the page the hero is on, chevrons to turn the page, and
  // the running timeline under the covers.
  function row() {
    const { el, loop, paged, coverRows } = parts();
    const count = Math.max(1, Math.ceil(spot.list.length / per));
    const page = Math.floor(spot.at / per);
    const box = el("div", "dashboard-home-rows");
    const covers = coverRows({
      list: spot.list, page, per, rows: 1, rowClass: "dashboard-home-library-covers", itemClass: "dashboard-home-library-cover", tile
    });

    // With more than one page, the row keeps a full page's width, so the panel does not narrow on the last one.
    if (count > 1) covers.classList.add("is-paged");

    box.appendChild(paged(covers, count, config.rowLabels, delta => {
      startFlow();
      goTo(loop(page + delta, count) * per);
    }));

    return box;
  }

  function fillRow(animate = false) {
    if (!rowSlot) return;

    const slot = rowSlot;

    fade(slot, () => {
      bars = [];
      slot.replaceChildren(spot ? row() : parts().el("p", "dashboard-home-nowplaying-overview shelf-none", filters().note()));
      runTimeline();
    }, animate);
  }

  // A change to any filter sends the hero and the row through the films that pass them all. While something is being
  // typed in the bar, the bar itself stays.
  function refilter(keepBar, stay) {
    picked = null;
    spot = chooseSpot(false, stay);

    if (!keepBar) return draw();

    barView?.update();
    fillHero();
    fillRow();
    startFlow();
  }

  // What the filters need from the page.
  function context() {
    return { data, changed: refilter, redraw: () => draw(), focus: key => { focusNext = key; } };
  }

  function band() {
    const { el } = parts();
    const box = el("div", "dashboard-home-library-added dashboard-home-recent");
    const rows = el("div", "dashboard-home-rows");

    bandBox = box;
    barView = filters().bar(context());
    rows.appendChild(barView.node);

    // One row at a time, the films the hero is flowing through; the timeline in it runs with the hero.
    rowSlot = el("div", "shelf-row");
    rows.appendChild(rowSlot);
    fillRow();

    box.appendChild(rows);

    return box;
  }

  function draw() {
    if (!ui || !data) return;

    const { loop } = parts();
    // What had the focus gets it back, and the panel stays where it was scrolled.
    const focused = focusNext || document.activeElement?.dataset?.key || "";
    const scrolled = heroBox?.querySelector?.(".shelf-panel")?.scrollTop || 0;

    focusNext = "";
    // The row is rebuilt below; its timeline starts again only if the flow does.
    stopFlow();
    // The open panel needs the room, so the covers are smaller while it is up (style.css).
    if (ui.column) {
      if (filters().isOpen()) ui.column.dataset.filtering = "1";
      else delete ui.column.dataset.filtering;
    }

    const next = fitCount();

    if (next !== per) {
      per = next;
    }

    index = loop(index, watching().length);

    const content = [];

    // The hero stays put while the rows scroll under it (CSS pins it from tablet width up).
    if (!spot && !picked) spot = chooseSpot(true);

    heroBox = parts().el("div", "shelf-hero");
    fillHero();

    if (heroBox.children.length) content.push(heroBox);

    content.push(band());
    ui.body.replaceChildren(...content);
    placeGlass();
    startFlow();

    const panel = heroBox.querySelector?.(".shelf-panel");

    if (panel) panel.scrollTop = scrolled;
    if (focused) ui.body.querySelector?.(`[data-key="${focused.replace(/["\\]/g, "\\$&")}"]`)?.focus();
  }

  function frame() {
    const { el } = parts();
    const home = el("div", "dashboard-home");
    const wrap = el("div", "dashboard-home-control-wrap dashboard-home-columns");
    const column = el("div", "dashboard-home-column dashboard-home-shelf");
    const block = el("div", "dashboard-home-block");
    const section = el("section", "dashboard-home-card dashboard-home-media-section");
    const body = el("div", "dashboard-home-library-body");

    section.setAttribute("aria-label", config.title);
    section.appendChild(body);
    block.appendChild(section);
    column.appendChild(block);
    wrap.appendChild(column);
    home.appendChild(wrap);
    root.replaceChildren(home);

    // A page that changes width changes how many covers fit; no polling.
    if (typeof ResizeObserver === "function") {
      new ResizeObserver(() => {
        if (ui && data && fitCount() !== per) draw();
        else placeGlass();
      }).observe(body);
    }

    return { body, column };
  }

  function message(words) {
    const { el } = parts();

    ui.body.replaceChildren(el("p", "dashboard-home-nowplaying-overview", words));
  }

  function reload() {
    const mine = token;

    return config.load(get).then(found => {
      if (mine !== token || !isOpen()) return;

      data = found;

      if (!data) {
        clearGlass();
        message(`${config.title} is not available right now.`);
        return;
      }

      draw();
    });
  }

  function show() {
    root = document.getElementById(config.section);

    if (!root || !parts()) return Promise.resolve();

    if (!isOpen()) {
      pages.forEach(page => page.hide());
      window.hideVideosPage?.();
      window.hideSearchPage?.();
      window.showDashboardHome?.();
      document.body.dataset.shelfPage = config.name;
      setHash(true);
      root.hidden = false;
      document.getElementById("asideHomeLogoToggle")?.classList.remove("active");
      index = 0;
      picked = null;
      spot = null;
      filters().reset();
      sizer = null;
      details.clear();
      ui = frame();
      window.dashboardFadeIn?.(root);
    }

    const header = document.getElementById("dashboardHeader");

    if (header) {
      header.dataset.dashboardPage = config.name;
      header.querySelector(".dashboard-home-title").innerHTML = window.dashboardHeaderCrumbs(["KotiBot", config.title]);
    }

    document.querySelector(`[data-aside="${config.aside}"]`)?.classList.add("active");
    window.scrollTo(0, 0);

    return reload();
  }

  function hide() {
    if (!isOpen()) return;

    token += 1;
    stopFlow();
    clearGlass();
    delete document.body.dataset.shelfPage;
    setHash(false);
    root.hidden = true;
    root.replaceChildren();
    ui = null;
    data = null;
    picked = null;
    spot = null;
    heroBox = null;
    sizer = null;
    rowSlot = null;
    bandBox = null;
    barView = null;
    bars = [];
    document.querySelector(`[data-aside="${config.aside}"]`)?.classList.remove("active");

    const header = document.getElementById("dashboardHeader");
    if (header) header.dataset.dashboardPage = "";
    const aside = document.getElementById("dashboardAside");
    if (aside) aside.dataset.asideSignature = "";
  }

  // A refresh on this page comes back to it once the dashboard has drawn.
  const restore = () => {
    if (window.location?.hash === HASH) show();
  };

  if (window.dashboardInitialPaintDone) restore();
  else window.addEventListener?.("dashboard:initial-paint", restore, { once: true });

  // Runs before the dashboard's own click handling, so the page it opens renders normally.
  document.addEventListener("click", event => {
    const action = event.target.closest?.("[data-dashboard-action]")?.dataset.dashboardAction || "";

    if (action.startsWith("aside-") || action === "settings-crumb" || action === "show-videos") hide();
  }, true);

  const page = { show, hide };

  pages.set(config.name, page);

  return page;
  };
})();
