"use strict";

// The Theater page: the film being watched with its details, then every film in rows by genre or decade, or the
// newest first. It is built from the Home Theater card's parts (dashboard-media-shelf.js) and KotiBot's own routes;
// the browser never talks to Jellyfin. Everything the routes return is untrusted text: nodes are built with
// textContent, and the shared parts check every address and picture.
(function () {
  const MODES = [["recent", "Recently added"], ["genre", "Genre"], ["decade", "Decade"], ["favorites", "Favorites"]];
  const MODE_KEY = "kotibot.theater.filter";
  const MIN_PER = 4;
  const OTHER = "Other";
  const FLOW_MS = 12000;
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
  const details = new Map();
  let per = MIN_PER;
  const pages = new Map();

  const parts = () => window.dashboardShelfParts;
  const isOpen = () => document.body.dataset.theaterOpen === "1";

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

  function credit(iconName, label, names) {
    const { el, icon } = parts();

    if (!names.length) return null;

    const name = el("span", "dashboard-home-nowplaying-year");

    name.append(icon(iconName), ` ${label}`);

    return line(name, names.join(", "));
  }

  function runtime(minutes) {
    if (!Number.isFinite(minutes) || minutes < 1) return "";

    return minutes >= 60 ? `${Math.floor(minutes / 60)}h ${minutes % 60}m` : `${minutes}m`;
  }

  // The film being watched: title and year, rating and genres, how it looks and sounds, the overview, who made it, who
  // is in it and how long it runs, how far along they are, and the buttons; its cover sits on the right.
  function hero(item) {
    const { el, icon, control, poster, detailsUrl, postReset, percentOf } = parts();
    const href = detailsUrl(item.id);
    const main = el("div", "dashboard-home-nowplaying-main");

    const head = group();
    const title = line(el("div", "dashboard-home-nowplaying-title", item.title));

    if (item.year || item.subtitle) title.appendChild(el("span", "dashboard-home-nowplaying-year", String(item.year || item.subtitle)));

    const facts = line(item.rating ? el("span", "videos-tag", item.rating) : null);

    if (item.score) {
      const score = el("span");

      score.append(icon("star"), ` ${item.score.toFixed(1)}`);
      facts.appendChild(score);
    }

    const genres = item.genres && item.genres.length
      ? line(el("span", "dashboard-home-nowplaying-year", item.genres.join(", ")))
      : null;

    head.append(...[title, genres, facts].filter(Boolean));
    main.appendChild(head);

    if (item.quality && item.quality.length) {
      const quality = group();

      quality.appendChild(line(...item.quality.map(label => el("span", "videos-tag", label))));
      main.appendChild(quality);
    }

    if (item.overview) main.appendChild(el("p", "dashboard-home-nowplaying-overview", item.overview));

    const length = runtime(item.runtime_minutes);
    const credits = [
      credit("clapperboard", "Director", item.directors || []),
      credit("user-group", "Cast", item.cast || []),
      credit("clock", "Runtime", length ? [length] : [])
    ].filter(Boolean);

    const people = group();

    people.append(...credits);

    const meta = el("div", "dashboard-home-nowplaying-meta");
    const track = el("span", "dashboard-home-nowplaying-track");
    const fill = el("span");

    fill.style.width = `${percentOf(item)}%`;
    track.setAttribute("role", "progressbar");
    track.setAttribute("aria-valuemin", "0");
    track.setAttribute("aria-valuemax", "100");
    track.setAttribute("aria-valuenow", String(percentOf(item)));
    track.setAttribute("aria-label", `${item.title} progress`);
    track.appendChild(fill);
    meta.appendChild(track);
    people.appendChild(meta);
    main.appendChild(people);

    const controls = el("div", "dashboard-home-nowplaying-controls");
    const started = Number(item.percent) > 0;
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
    controls.append(...(started ? [resume, restart, remove] : [resume]));
    main.appendChild(controls);

    const wrap = el("div", "dashboard-home-nowplaying");

    wrap.append(main, poster(item));

    return wrap;
  }

  // Films grouped for the rows: a film is listed under each of its genres, or under its decade.
  function grouped(films) {
    const rows = new Map();
    const put = (name, film) => {
      if (!rows.has(name)) rows.set(name, []);
      rows.get(name).push(film);
    };

    films.forEach(film => {
      if (mode === "genre") {
        (film.genres && film.genres.length ? film.genres : [OTHER]).forEach(name => put(name, film));
      } else {
        const year = Number(film.year);

        put(Number.isFinite(year) && year > 0 ? `${Math.floor(year / 10) * 10}s` : NO_YEAR, film);
      }
    });

    const last = mode === "genre" ? OTHER : NO_YEAR;

    return [...rows.entries()].sort(([a], [b]) => {
      if (a === last || b === last) return a === last ? 1 : -1;

      return a.localeCompare(b, undefined, { numeric: true });
    });
  }

  // A cover on this page picks the film for the hero instead of opening it; the film's details are fetched once.
  function tile(item) {
    const node = parts().cover(item);

    node.addEventListener("click", event => {
      event.preventDefault();
      select(item);
    });

    return node;
  }

  // A random genre for the hero, picked once each time the page opens: its films flow through the hero slowly.
  function chooseSpot() {
    if (mode === "recent") return data.added.length ? { genre: "Recently added", list: data.added, at: 0 } : null;

    if (mode === "favorites") {
      const list = favorites();

      return list.length ? { genre: "Favorites", list, at: 0 } : null;
    }

    const groups = grouped(data.films).filter(([name]) => name !== OTHER && name !== NO_YEAR);

    if (!groups.length) return null;

    const [genre, list] = groups[Math.floor(Math.random() * groups.length)];

    return { genre, list, at: 0 };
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

      spot.at = parts().loop(spot.at + 1, spot.list.length);
      fillHero();
    }, FLOW_MS);
    timer.unref?.();
  }

  // A film's details, once fetched; until then what the list has.
  function detail(film) {
    if (details.has(film.id)) return details.get(film.id);

    details.set(film.id, { percent: 0, overview: "", ...film });

    const mine = token;

    get(`/api/shelves/jellyfin/movie/${encodeURIComponent(film.id)}`).then(found => {
      if (mine !== token || !isOpen() || !found || !found.available || !found.item) return;

      details.set(film.id, found.item);

      if (picked ? picked.id === film.id : spot && spot.list[spot.at].id === film.id) fillHero();
    });

    return details.get(film.id);
  }

  function fillHero() {
    if (!heroBox) return;

    const { loop, paged } = parts();
    let shown = null;

    if (picked) {
      shown = hero(detail(picked));
    } else if (spot) {
      const film = detail(spot.list[spot.at]);

      detail(spot.list[loop(spot.at + 1, spot.list.length)]);
      shown = paged(hero(film), spot.list.length, ["Previous title", "Next title"], delta => {
        spot.at = loop(spot.at + delta, spot.list.length);
        startFlow();
        fillHero();
      });
    } else if (data.watching.length) {
      shown = paged(hero(data.watching[index]), data.watching.length, ["Previous title", "Next title"], delta => {
        index = loop(index + delta, data.watching.length);
        fillHero();
      });
    }

    if (shown) heroBox.replaceChildren(shown);
    else heroBox.replaceChildren();
  }

  function select(film) {
    picked = film;
    stopFlow();
    draw();
  }

  function row(name, list) {
    const { el, loop, paged, coverRows } = parts();
    const count = Math.max(1, Math.ceil(list.length / per));
    const page = loop(pages.get(`${mode}:${name}`) || 0, count);
    const box = el("div", "dashboard-home-rows");
    const covers = coverRows({
      list, page, per, rows: 1, rowClass: "dashboard-home-library-covers", itemClass: "dashboard-home-library-cover", tile
    });

    // The heading is a button: it sends the hero through this row's films, as a random genre does on opening.
    const heading = el("h2", "dashboard-home-nowplaying-title", name);
    const flow = () => {
      picked = null;
      spot = { genre: name, list, at: 0 };
      draw();
    };

    heading.setAttribute("role", "button");
    heading.setAttribute("tabindex", "0");
    heading.addEventListener("click", flow);
    heading.addEventListener("keydown", event => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        flow();
      }
    });
    box.appendChild(heading);
    box.appendChild(paged(covers, count, [`Previous ${name}`, `Next ${name}`], delta => {
      pages.set(`${mode}:${name}`, loop(page + delta, count));
      draw();
    }));

    return box;
  }

  function filters() {
    const { el } = parts();
    const bar = el("div", "dashboard-activity-filters movies-filters");

    MODES.forEach(([key, label]) => {
      const button = el("button", `dashboard-activity-filter dashboard-home-nowplaying-title${mode === key ? " active" : ""}`, label);

      button.type = "button";
      button.setAttribute("aria-pressed", String(mode === key));
      button.addEventListener("click", () => {
        if (mode === key) return;

        mode = key;
        saveMode(key);
        picked = null;
        spot = null;
        draw();
      });
      bar.appendChild(button);
    });

    return bar;
  }

  function band() {
    const { el, coverRows } = parts();
    const box = el("div", "dashboard-home-library-added dashboard-home-recent");
    const rows = el("div", "dashboard-home-rows");

    rows.appendChild(filters());

    if (mode === "recent" || mode === "favorites") {
      const list = mode === "recent" ? data.added : favorites();

      if (list.length) {
        rows.appendChild(coverRows({
          list, page: 0, per, rows: Math.ceil(list.length / per),
          rowClass: "dashboard-home-library-covers", itemClass: "dashboard-home-library-cover", tile
        }));
      }
    } else {
      grouped(data.films).forEach(([name, list]) => rows.appendChild(row(name, list)));
    }

    box.appendChild(rows);

    return box;
  }

  function draw() {
    if (!ui || !data) return;

    const { loop } = parts();
    const next = fitCount();

    if (next !== per) {
      per = next;
      pages.clear();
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
      root.hidden = false;
      document.getElementById("asideHomeLogoToggle")?.classList.remove("active");
      pages.clear();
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
    root.hidden = true;
    root.replaceChildren();
    ui = null;
    data = null;
    picked = null;
    spot = null;
    heroBox = null;
    document.querySelector('[data-aside="theater"]')?.classList.remove("active");

    const header = document.getElementById("dashboardHeader");
    if (header) header.dataset.dashboardPage = "";
    const aside = document.getElementById("dashboardAside");
    if (aside) aside.dataset.asideSignature = "";
  };

  // Runs before the dashboard's own click handling, so the page it opens renders normally.
  document.addEventListener("click", event => {
    const action = event.target.closest?.("[data-dashboard-action]")?.dataset.dashboardAction || "";

    if (action.startsWith("aside-") || action === "settings-crumb" || action === "show-videos") window.hideTheaterPage();
  }, true);
})();
