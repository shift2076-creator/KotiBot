"use strict";

// The Theater page: the film being watched with its details, then the films of a genre or an era, the newest, or the
// favourites. It is built from the Home Theater card's parts (dashboard-media-shelf.js) and KotiBot's own routes;
// the browser never talks to Jellyfin. Everything the routes return is untrusted text: nodes are built with
// textContent, and the shared parts check every address and picture.
(function () {
  // New and Favorites are switches; Genre and Era each hold a choice ("" is All). Every one narrows the same list.
  const FILTERS = [["recent", "New"], ["genre", "Genre"], ["decade", "Era"], ["favorites", "Favorites"]];
  const FILTER_ICONS = { recent: "calendar-plus", genre: "masks-theater", decade: "calendar-days", favorites: "star" };
  const ALL = "All";
  // Eras by release year, oldest first; a film is in the first era whose last year it does not pass.
  const ERAS = [["Silent", 1929], ["Golden Age", 1959], ["New Hollywood", 1979], ["Modern", Infinity]];
  const MODE_KEY = "kotibot.theater.filters";
  const MIN_PER = 4;
  const MAX_PER = 12;
  const OTHER = "Other";
  const FLOW_MS = 12000;
  const FADE_MS = 350;
  const NO_YEAR = "No year";
  const BACKDROP = /^\/api\/shelves\/jellyfin\/backdrop\/[0-9a-f]{32}\?tag=[0-9A-Za-z_-]{1,64}&index=[0-4]$/;
  // Enough copies of a 16:9 picture to cross a very wide screen; odd, so one sits in the middle.
  const TILES = 9;
  // The backdrop shows only with this much room, in rem, on each side of the hero's text and cover.
  const SIDE_ROOM = 18;

  const NO_FILTERS = { recent: false, genre: "", decade: "", favorites: false };

  function savedFilters() {
    try {
      const saved = JSON.parse(window.localStorage.getItem(MODE_KEY) || "null");

      if (!saved || typeof saved !== "object") return { ...NO_FILTERS };

      return {
        recent: saved.recent === true,
        genre: typeof saved.genre === "string" ? saved.genre : "",
        decade: typeof saved.decade === "string" ? saved.decade : "",
        favorites: saved.favorites === true
      };
    } catch (_) {
      return { ...NO_FILTERS };
    }
  }

  function saveFilters() {
    try {
      window.localStorage.setItem(MODE_KEY, JSON.stringify(filter));
    } catch (_) {}
  }

  let root = null;
  let token = 0;
  let data = null;
  let ui = null;
  let filter = savedFilters();
  let index = 0;
  let picked = null;
  let spot = null;
  let timer = 0;
  let heroBox = null;
  let rowSlot = null;
  let bars = [];
  let glassBox = null;
  let glassKey = "";
  let bandBox = null;
  const swaps = new WeakMap();
  const details = new Map();
  let per = MIN_PER;

  const parts = () => window.dashboardShelfParts;
  const isOpen = () => document.body.dataset.theaterOpen === "1";
  // The address keeps the page open across a refresh; the path and query are left as they are.
  const HASH = "#theater";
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

  function load() {
    return Promise.all([get("/api/shelves/jellyfin/continue"), get("/api/shelves/jellyfin/movies")]).then(([shelf, movies]) => {
      if (!shelf || !shelf.available) return null;

      return {
        watching: Array.isArray(shelf.items) ? shelf.items : [],
        added: Array.isArray(shelf.added) ? shelf.added : [],
        films: movies && movies.available && Array.isArray(movies.items) ? movies.items : []
      };
    });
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

    // On a wide screen the media panel has airy sides (--theater-air), which the covers must leave free.
    probe.style.inlineSize = "max(0px, calc(var(--theater-air, 0px) - var(--cover-inset, 0px)))";
    const extra = probe.offsetWidth;

    probe.remove();

    return Math.min(MAX_PER, Math.max(MIN_PER, Math.floor((width - 2 * extra + gap) / ((high * 2) / 3 + gap)) || 0));
  }

  const group = () => parts().el("div", "theater-group");

  function line(...nodes) {
    const { el } = parts();
    const row = el("div", "dashboard-home-nowplaying-line");

    nodes.filter(Boolean).forEach(node => row.appendChild(typeof node === "string" ? el("span", "", node) : node));

    return row;
  }

  // One line that keeps its place whether or not it has anything to say; a long list is cut with an ellipsis.
  function credit(iconName, label, names, extra) {
    const { el, icon } = parts();
    const name = el("span", "dashboard-home-nowplaying-year");

    name.append(icon(iconName), ` ${label}`);

    return line(name, el("span", "theater-credit-text", names.join(", ")), extra);
  }

  function runtime(minutes) {
    if (!Number.isFinite(minutes) || minutes < 1) return "";

    return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`;
  }

  // The film being watched: title and year, genres, the overview, rating and score and how it looks and sounds, who made
  // it, who is in it, how long it runs and how far along they are, and the buttons; its cover sits on the right.
  // Every line keeps its place whether or not it has anything to say, so the hero never moves from film to film.
  function hero(item) {
    const { el, icon, control, poster, detailsUrl, postReset, percentOf } = parts();
    const href = detailsUrl(item.id);
    const body = [el("p", "dashboard-home-nowplaying-overview", item.overview || "")];

    // Under the overview, one row of capsules: the rating, the score, then how it looks and sounds; a sound label
    // carries a speaker.
    const capsules = group();
    const tags = line(item.rating ? el("span", "videos-tag", item.rating) : null);
    const sound = new Set(item.sound || []);

    tags.classList.add("theater-tags");

    if (item.score) {
      const score = el("span");

      score.append(icon("star"), ` ${item.score.toFixed(1)}`);
      tags.appendChild(score);
    }

    (item.quality || []).forEach(label => {
      const tag = el("span", "videos-tag");

      if (sound.has(label)) tag.appendChild(icon("volume-high"));
      tag.append(label);
      tags.appendChild(tag);
    });

    capsules.appendChild(tags);
    body.push(capsules);

    // The progress bar follows the length on its line, and only a film that has been watched has one.
    const length = runtime(item.runtime_minutes);
    const percent = percentOf(item);
    let track = null;

    if (percent > 0) {
      track = el("span", "dashboard-home-nowplaying-track");

      const fill = el("span");

      fill.style.width = `${percent}%`;
      track.setAttribute("role", "progressbar");
      track.setAttribute("aria-valuemin", "0");
      track.setAttribute("aria-valuemax", "100");
      track.setAttribute("aria-valuenow", String(percent));
      track.setAttribute("aria-label", `${item.title} progress`);
      track.appendChild(fill);
    }

    const people = group();

    people.append(
      credit("clapperboard", "Director", item.directors || []),
      credit("user-group", "Cast", item.cast || []),
      credit("clock", "Runtime", length ? [length] : [], track)
    );
    body.push(people);

    // Until the film's details arrive its progress is not known, so the buttons wait (their room is kept).
    const ready = item.loaded !== false;
    const started = percent > 0;
    const resume = control(href ? "a" : "button", "play", started ? "Resume" : "Play", "is-primary");

    if (href) {
      resume.href = href;
      resume.target = "_blank";
      resume.rel = "noopener noreferrer";
    } else {
      resume.disabled = true;
    }

    const restart = control("button", "rotate", "Restart");
    const remove = control("button", "xmark", "Remove");

    restart.addEventListener("click", () => {
      restart.disabled = true;
      postReset(item.id).then(ok => {
        if (ok && href) window.open(href, "_blank", "noopener,noreferrer");
        return reload();
      });
    });
    remove.addEventListener("click", () => {
      remove.disabled = true;
      postReset(item.id).then(reload);
    });

    if (!ready) {
      resume.setAttribute("aria-hidden", "true");
      resume.tabIndex = -1;
      resume.classList.add("is-pending");
    }

    // The genres sit tight under the name, as one group with it.
    const genres = line(el("span", "dashboard-home-nowplaying-year", (item.genres || []).join(", ")));
    const { root, name } = window.dashboardNowPlaying({
      art: poster(item), title: item.title, after: item.year || item.subtitle ? String(item.year || item.subtitle) : "",
      body, controls: ready && started ? [resume, restart, remove] : [resume],
      group: title => {
        const head = group();

        head.append(title, genres);

        return head;
      }
    });

    name.classList.add("theater-title");
    name.title = item.title;

    return root;
  }

  const eraOf = year => ERAS.find(([, last]) => year <= last)[0];

  const genresOf = film => (film.genres && film.genres.length ? film.genres : [OTHER]);

  function eraOfFilm(film) {
    const year = Number(film.year);

    return Number.isFinite(year) && year > 0 ? eraOf(year) : NO_YEAR;
  }

  // The films that pass every filter that is on: New narrows to the recently added, Favorites to the favourites, and
  // Genre and Era to the chosen one ("" is All). `skip` leaves one filter out, to see what its choices would hold.
  function matching(skip = "") {
    const byId = new Map(data.films.map(film => [film.id, film]));
    const base = filter.recent && skip !== "recent" ? data.added.map(item => byId.get(item.id) || item) : data.films;

    return base.filter(film => {
      if (filter.favorites && skip !== "favorites" && !film.favorite) return false;
      if (filter.genre && skip !== "genre" && !genresOf(film).includes(filter.genre)) return false;
      if (filter.decade && skip !== "decade" && eraOfFilm(film) !== filter.decade) return false;

      return true;
    });
  }

  // The names a filter can take, in order: genres A to Z with Other last, eras oldest first with No year last.
  function choices(by) {
    const names = new Set();

    data.films.forEach(film => (by === "genre" ? genresOf(film) : [eraOfFilm(film)]).forEach(name => names.add(name)));

    const last = by === "genre" ? OTHER : NO_YEAR;

    return [...names].sort((a, b) => {
      if (a === last || b === last) return a === last ? 1 : -1;

      if (by !== "genre") return ERAS.findIndex(([name]) => name === a) - ERAS.findIndex(([name]) => name === b);

      return a.localeCompare(b, undefined, { numeric: true });
    });
  }

  // A cover on this page picks the film for the hero instead of opening it; the film's details are fetched once.
  function tile(item) {
    const { el } = parts();
    const node = parts().cover(item);

    // The flow's progress runs along the foot of the cover the hero is showing, and nowhere else.
    const flow = el("span", "theater-cover-flow");
    const bar = el("span");

    flow.hidden = true;
    flow.dataset.film = item.id;
    flow.appendChild(bar);
    node.appendChild(flow);
    bars.push({ node: flow, bar });

    node.addEventListener("click", event => {
      event.preventDefault();
      select(item);
    });

    return node;
  }

  // The hero flows through the films that pass the filters, from a random one each time the page opens.
  function chooseSpot(random = false) {
    const list = matching();

    if (!list.length) return null;

    return { list, at: random ? Math.floor(Math.random() * list.length) : 0 };
  }

  function stopFlow() {
    if (timer) clearInterval(timer);

    timer = 0;
  }

  function startFlow() {
    stopFlow();

    if (!spot || picked || spot.list.length < 2) return;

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

  // While the flow runs, the cover the hero shows fills along its foot over the film's time; the others show nothing.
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

    get(`/api/shelves/jellyfin/movie/${encodeURIComponent(film.id)}`).then(found => {
      if (mine !== token || !isOpen()) return;

      // Without details the film still plays; only its progress is unknown.
      const ok = found && found.available && found.item;

      details.set(film.id, ok ? { ...found.item, loaded: true } : { ...details.get(film.id), loaded: true });

      if (picked ? picked.id === film.id : spot && spot.list[spot.at].id === film.id) fillHero();
    });

    return details.get(film.id);
  }

  function fillHero(animate = false) {
    if (!heroBox) return;

    const { loop, paged } = parts();
    let shown = null;
    let film = null;

    if (picked) {
      film = detail(picked);
      shown = hero(film);
    } else if (spot) {
      film = detail(spot.list[spot.at]);

      detail(spot.list[loop(spot.at + 1, spot.list.length)]);
      shown = hero(film);
    } else if (data.watching.length) {
      film = data.watching[index];
      shown = paged(hero(data.watching[index]), data.watching.length, ["Previous title", "Next title"], delta => {
        index = loop(index + delta, data.watching.length);
        fillHero();
      });
    }

    // A film whose details are still on the way keeps the picture that is up.
    if (!film || film.loaded !== false) glass(film && film.backdrops);

    const box = heroBox;

    fade(box, () => {
      if (shown) box.replaceChildren(shown);
      else box.replaceChildren();
      placeGlass();
    }, animate);
  }

  // The film's backdrops run side by side between the page header and the media panel, the first in the middle and
  // the rest in turn (1 2 3, 1 2 3), tinted to the page colour and faded into it (style.css .theater-glass).
  function glass(urls) {
    const list = (Array.isArray(urls) ? urls : []).filter(url => BACKDROP.test(url));
    const key = list.join(" ");

    if (!list.length) return clearGlass();
    if (key === glassKey) return;

    glassKey = key;

    if (!glassBox) {
      glassBox = parts().el("div", "theater-glass");
      glassBox.setAttribute("aria-hidden", "true");
      document.body.appendChild(glassBox);
    }

    const box = glassBox;
    const strip = parts().el("div", "theater-glass-strip");
    let waiting = TILES;
    let loaded = 0;

    // The new strip fades in over the old once all its pictures are in.
    const settle = () => {
      waiting -= 1;

      if (box !== glassBox || key !== glassKey) return strip.remove();
      if (waiting > 0) return;
      if (!loaded) return clearGlass();

      void strip.offsetWidth;
      strip.classList.add("is-on");

      const older = [...box.children].filter(other => other !== strip);

      if (typeof setTimeout === "function") setTimeout(() => older.forEach(other => other.remove()), FADE_MS);
    };

    for (let n = 0; n < TILES; n += 1) {
      const img = parts().el("img");
      const at = n - (TILES - 1) / 2;

      img.alt = "";
      img.addEventListener("load", () => {
        loaded += 1;
        settle();
      });
      img.addEventListener("error", () => {
        img.remove();
        settle();
      });
      img.src = list[((at % list.length) + list.length) % list.length];
      strip.appendChild(img);
    }

    box.appendChild(strip);
    placeGlass();
  }

  // The strip's box runs from the foot of the page header to the top of the media panel.
  function placeGlass() {
    const header = document.getElementById("dashboardHeader");

    if (!glassBox || !bandBox?.getBoundingClientRect || !header?.getBoundingClientRect) return;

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

    box.appendChild(paged(covers, count, ["Previous films", "Next films"], delta => {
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
      slot.replaceChildren(...(spot ? [row()] : []));
      runTimeline();
    }, animate);
  }

  // A change to any filter sends the hero and the row through the films that pass them all, and is kept per browser.
  function refilter(change) {
    Object.assign(filter, change);
    saveFilters();
    picked = null;
    spot = chooseSpot();
    draw();
  }

  // The filters are the title row: an icon, then the name or, for Genre and Era, the chosen value ("All" when none)
  // with an arrow. New and Favorites are switches; a filter that narrows the list is a teal chip.
  function filters() {
    const { el, icon } = parts();
    const bar = el("div", "dashboard-activity-filters movies-filters");

    FILTERS.forEach(([key, label]) => {
      const menu = key === "genre" || key === "decade";
      const on = menu ? !!filter[key] : filter[key];
      const choice = el("span", "movies-filter-choice");
      const button = el("button", `dashboard-activity-filter dashboard-home-nowplaying-title${on ? " active" : ""}`);

      button.type = "button";
      button.append(icon(FILTER_ICONS[key]), el("span", "", menu ? filter[key] || ALL : label));
      if (menu) button.appendChild(icon("chevron-down"));
      choice.appendChild(button);

      if (menu) {
        // The list is the browser's own and covers the whole button, so a press anywhere on it opens the list.
        const select = el("select", "movies-filter-select");
        const reach = new Set(matching(key).flatMap(film => (key === "genre" ? genresOf(film) : [eraOfFilm(film)])));

        button.tabIndex = -1;
        button.setAttribute("aria-hidden", "true");
        select.setAttribute("aria-label", label);

        [ALL, ...choices(key)].forEach(name => {
          const option = el("option", "", name);

          option.value = name === ALL ? "" : name;
          option.selected = option.value === filter[key];
          // A choice that no film passes together with the other filters is shown but cannot be picked.
          option.disabled = name !== ALL && !reach.has(name) && option.value !== filter[key];
          select.appendChild(option);
        });
        select.addEventListener("change", () => refilter({ [key]: select.value }));
        choice.appendChild(select);
      } else {
        button.setAttribute("aria-pressed", String(on));
        button.addEventListener("click", () => refilter({ [key]: !filter[key] }));
      }

      bar.appendChild(choice);
    });

    return bar;
  }

  function band() {
    const { el, coverRows } = parts();
    const box = el("div", "dashboard-home-library-added dashboard-home-recent");
    const rows = el("div", "dashboard-home-rows");

    bandBox = box;
    rows.appendChild(filters());

    // One row at a time, the films the hero is flowing through; the timeline in it runs with the hero.
    rowSlot = el("div", "theater-row");
    rows.appendChild(rowSlot);
    fillRow();

    box.appendChild(rows);

    return box;
  }

  function draw() {
    if (!ui || !data) return;

    const { loop } = parts();
    const next = fitCount();

    if (next !== per) {
      per = next;
    }

    index = loop(index, data.watching.length);

    const content = [];

    // The hero stays put while the rows scroll under it (CSS pins it from tablet width up).
    if (!spot && !picked) spot = chooseSpot(true);

    heroBox = parts().el("div", "theater-hero");
    fillHero();

    if (heroBox.children.length) content.push(heroBox);

    content.push(band());
    ui.body.replaceChildren(...content);
    placeGlass();
    startFlow();
  }

  function frame() {
    const { el } = parts();
    const home = el("div", "dashboard-home");
    const wrap = el("div", "dashboard-home-control-wrap dashboard-home-columns");
    const column = el("div", "dashboard-home-column dashboard-home-movies");
    const block = el("div", "dashboard-home-block");
    const section = el("section", "dashboard-home-card dashboard-home-media-section");
    const body = el("div", "dashboard-home-library-body");

    section.setAttribute("aria-label", "Theater");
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

    return { body };
  }

  function message(words) {
    const { el } = parts();

    ui.body.replaceChildren(el("p", "dashboard-home-nowplaying-overview", words));
  }

  function reload() {
    const mine = token;

    return load().then(found => {
      if (mine !== token || !isOpen()) return;

      data = found;

      if (!data) {
        clearGlass();
        message("Theater is not available right now.");
        return;
      }

      draw();
    });
  }

  window.showTheaterPage = function () {
    root = document.getElementById("sectionTheater");

    if (!root || !parts()) return Promise.resolve();

    if (!isOpen()) {
      window.hideVideosPage?.();
      window.hideSearchPage?.();
      window.showDashboardHome?.();
      document.body.dataset.theaterOpen = "1";
      setHash(true);
      root.hidden = false;
      document.getElementById("asideHomeLogoToggle")?.classList.remove("active");
      index = 0;
      picked = null;
      spot = null;
      details.clear();
      ui = frame();
      window.dashboardFadeIn?.(root);
    }

    const header = document.getElementById("dashboardHeader");

    if (header) {
      header.dataset.dashboardPage = "theater";
      header.querySelector(".dashboard-home-title").innerHTML = window.dashboardHeaderCrumbs(["KotiBot", "Theater"]);
    }

    document.querySelector('[data-aside="theater"]')?.classList.add("active");
    window.scrollTo(0, 0);

    return reload();
  };

  window.hideTheaterPage = function () {
    if (!isOpen()) return;

    token += 1;
    stopFlow();
    clearGlass();
    delete document.body.dataset.theaterOpen;
    setHash(false);
    root.hidden = true;
    root.replaceChildren();
    ui = null;
    data = null;
    picked = null;
    spot = null;
    heroBox = null;
    rowSlot = null;
    bandBox = null;
    bars = [];
    document.querySelector('[data-aside="theater"]')?.classList.remove("active");

    const header = document.getElementById("dashboardHeader");
    if (header) header.dataset.dashboardPage = "";
    const aside = document.getElementById("dashboardAside");
    if (aside) aside.dataset.asideSignature = "";
  };

  // A refresh on this page comes back to it once the dashboard has drawn.
  const restore = () => {
    if (window.location?.hash === HASH) window.showTheaterPage();
  };

  if (window.dashboardInitialPaintDone) restore();
  else window.addEventListener?.("dashboard:initial-paint", restore, { once: true });

  // Runs before the dashboard's own click handling, so the page it opens renders normally.
  document.addEventListener("click", event => {
    const action = event.target.closest?.("[data-dashboard-action]")?.dataset.dashboardAction || "";

    if (action.startsWith("aside-") || action === "settings-crumb" || action === "show-videos") window.hideTheaterPage();
  }, true);
})();
