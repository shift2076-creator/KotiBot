"use strict";

// The Theater page: the film being watched with its details, then the films of a genre or an era, the newest, or the
// favourites. It is built from the Home Theater card's parts (dashboard-media-shelf.js) and KotiBot's own routes;
// the browser never talks to Jellyfin. Everything the routes return is untrusted text: nodes are built with
// textContent, and the shared parts check every address and picture.
(function () {
  const MODES = [["recent", "New"], ["genre", "Genre"], ["decade", "Era"], ["favorites", "Favorites"]];
  const MODE_ICONS = { recent: "wand-magic-sparkles", genre: "masks-theater", decade: "calendar-days", favorites: "star" };
  // Eras by release year, oldest first; a film is in the first era whose last year it does not pass.
  const ERAS = [["Silent", 1929], ["Golden Age", 1959], ["New Hollywood", 1979], ["Modern", Infinity]];
  const MODE_KEY = "kotibot.theater.filter";
  const MIN_PER = 4;
  const OTHER = "Other";
  const FLOW_MS = 12000;
  const FADE_MS = 350;
  const NO_YEAR = "No year";

  function savedMode() {
    try {
      const saved = window.localStorage.getItem(MODE_KEY);

      return MODES.some(([key]) => key === saved) ? saved : "genre";
    } catch (_) {
      return "genre";
    }
  }

  function saveMode(key) {
    try {
      window.localStorage.setItem(MODE_KEY, key);
    } catch (_) {}
  }

  let root = null;
  let token = 0;
  let data = null;
  let ui = null;
  let mode = savedMode();
  let index = 0;
  let picked = null;
  let spot = null;
  let timer = 0;
  let heroBox = null;
  let rowSlot = null;
  let bars = [];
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
  // to make room. The gap is measured from the same token the rows use.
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

    return Math.max(MIN_PER, Math.floor((width + gap) / ((high * 2) / 3 + gap)) || 0);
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

  // The film being watched: title and year, genres, rating and score, how it looks and sounds, the overview, who made
  // it, who is in it, how long it runs and how far along they are, and the buttons; its cover sits on the right.
  // Every line keeps its place whether or not it has anything to say, so the hero never moves from film to film.
  function hero(item) {
    const { el, icon, control, poster, detailsUrl, postReset, percentOf } = parts();
    const href = detailsUrl(item.id);
    const main = el("div", "dashboard-home-nowplaying-main");

    const head = group();
    const name = el("div", "dashboard-home-nowplaying-title theater-title", item.title);
    const title = line(name);

    name.title = item.title;

    if (item.year || item.subtitle) title.appendChild(el("span", "dashboard-home-nowplaying-year", String(item.year || item.subtitle)));

    const facts = line(item.rating ? el("span", "videos-tag", item.rating) : null);

    facts.classList.add("theater-tags");

    if (item.score) {
      const score = el("span");

      score.append(icon("star"), ` ${item.score.toFixed(1)}`);
      facts.appendChild(score);
    }

    const genres = line(el("span", "dashboard-home-nowplaying-year", (item.genres || []).join(", ")));

    head.append(title, genres, facts);
    main.appendChild(head);

    const quality = group();

    const tags = line(...(item.quality || []).map(label => el("span", "videos-tag", label)));

    tags.classList.add("theater-tags");
    quality.appendChild(tags);
    main.appendChild(quality);

    main.appendChild(el("p", "dashboard-home-nowplaying-overview", item.overview || ""));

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
    main.appendChild(people);

    // Until the film's details arrive its progress is not known, so the buttons wait (their room is kept).
    const controls = el("div", "dashboard-home-nowplaying-controls");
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

    controls.append(...(ready && started ? [resume, restart, remove] : [resume]));
    main.appendChild(controls);

    const wrap = el("div", "dashboard-home-nowplaying");

    wrap.append(main, poster(item));

    return wrap;
  }

  const eraOf = year => ERAS.find(([, last]) => year <= last)[0];

  // Films grouped by category: a film is listed under each of its genres, or under its era.
  function grouped(films, by = mode) {
    const rows = new Map();
    const put = (name, film) => {
      if (!rows.has(name)) rows.set(name, []);
      rows.get(name).push(film);
    };

    films.forEach(film => {
      if (by === "genre") {
        (film.genres && film.genres.length ? film.genres : [OTHER]).forEach(name => put(name, film));
      } else {
        const year = Number(film.year);

        put(Number.isFinite(year) && year > 0 ? eraOf(year) : NO_YEAR, film);
      }
    });

    const last = by === "genre" ? OTHER : NO_YEAR;

    return [...rows.entries()].sort(([a], [b]) => {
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

  // A random genre for the hero, picked once each time the page opens: its films flow through the hero slowly.
  function chooseSpot() {
    if (mode === "recent") return data.added.length ? { kind: "recent", genre: "Recently added", list: data.added, at: 0 } : null;

    if (mode === "favorites") {
      const list = favorites();

      return list.length ? { kind: "favorites", genre: "Favorites", list, at: 0 } : null;
    }

    const groups = grouped(data.films).filter(([name]) => name !== OTHER && name !== NO_YEAR);

    if (!groups.length) return null;

    const [genre, list] = groups[Math.floor(Math.random() * groups.length)];

    return { kind: mode, genre, list, at: 0 };
  }

  function favorites() {
    return data.films.filter(film => film.favorite);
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

    if (picked) {
      shown = hero(detail(picked));
    } else if (spot) {
      const film = detail(spot.list[spot.at]);

      detail(spot.list[loop(spot.at + 1, spot.list.length)]);
      shown = hero(film);
    } else if (data.watching.length) {
      shown = paged(hero(data.watching[index]), data.watching.length, ["Previous title", "Next title"], delta => {
        index = loop(index + delta, data.watching.length);
        fillHero();
      });
    }

    const box = heroBox;

    fade(box, () => {
      if (shown) box.replaceChildren(shown);
      else box.replaceChildren();
    }, animate);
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

  // The hero and the row both follow the category: a genre or decade picked from a filter's arrow.
  function choose(by, name) {
    const found = grouped(data.films, by).find(([label]) => label === name);

    if (!found) return;

    mode = by;
    saveMode(by);
    picked = null;
    spot = { kind: by, genre: name, list: found[1], at: 0 };
    draw();
  }

  // The filters are the title row: an icon at the left of each name. Genre and Era carry the chosen category after
  // their name, in the secondary colour.
  function filters() {
    const { el, icon } = parts();
    const bar = el("div", "dashboard-activity-filters movies-filters");

    MODES.forEach(([key, label]) => {
      const choice = el("span", "movies-filter-choice");
      const chosen = (key === "genre" || key === "decade") && mode === key && spot && spot.kind === key ? spot.genre : "";
      const button = el("button", `dashboard-activity-filter dashboard-home-nowplaying-title${mode === key ? " active" : ""}${chosen ? " has-value" : ""}`);

      button.append(icon(MODE_ICONS[key]), el("span", "", label));

      if (chosen) button.appendChild(el("span", "theater-filter-value", chosen));

      button.type = "button";
      button.setAttribute("aria-pressed", String(mode === key));
      button.addEventListener("click", () => {
        // The filter already showing, with the flow running, has nothing to change; after a cover was picked it
        // sends the hero through the films again.
        if (mode === key && !picked) return;

        mode = key;
        saveMode(key);
        picked = null;
        spot = null;
        draw();
      });
      choice.appendChild(button);

      // Genre and Era have an arrow at their right that lists the categories.
      if (key === "genre" || key === "decade") {
        const arrow = el("span", "movies-filter-arrow");
        const select = el("select", "movies-filter-select");

        arrow.appendChild(icon("chevron-down"));
        select.setAttribute("aria-label", `Choose a ${label.toLowerCase()}`);
        grouped(data.films, key).forEach(([name]) => {
          const option = el("option", "", name);

          option.value = name;
          option.selected = mode === key && !!spot && spot.kind === key && spot.genre === name;
          select.appendChild(option);
        });
        select.addEventListener("change", () => choose(key, select.value));
        arrow.appendChild(select);
        choice.appendChild(arrow);
      }

      bar.appendChild(choice);
    });

    return bar;
  }

  function band() {
    const { el, coverRows } = parts();
    const box = el("div", "dashboard-home-library-added dashboard-home-recent");
    const rows = el("div", "dashboard-home-rows");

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
    if (!spot && !picked) spot = chooseSpot();

    heroBox = parts().el("div", "theater-hero");
    fillHero();

    if (heroBox.children.length) content.push(heroBox);

    content.push(band());
    ui.body.replaceChildren(...content);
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
