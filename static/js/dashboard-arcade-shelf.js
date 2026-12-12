// Home-page Arcade card. Reads KotiBot's own /api/shelves/arcade routes only; the
// browser never holds a RetroAssembly sign-in. KotiBot signs in to RetroAssembly as the
// signed-in person, so each person sees only their own recent games, one to a page. Game text is
// untrusted, so every node is built with textContent and the link from a checked path.
// The card comes in the HTML (window.KOTIBOT_ARCADE_BOOTSTRAP) when cached.
(function () {
  const REFRESH_MS = 30000;
  const API = "/api/shelves/arcade";
  const GAME_PATH = /^\/library\/platform\/[A-Za-z0-9_%.-]+\/rom\/[A-Za-z0-9_%.()'!~*-]+$/;

  let data = null;
  let loaded = false;
  let loadedAt = 0;
  let inFlight = null;
  let ui = null;
  let index = 0;
  let addedPage = 0;
  let per = 4;
  let search = null;

  const parts = () => window.dashboardShelfParts;

  const titled = list => Array.isArray(list)
    && list.every(game => game && typeof game === "object" && typeof game.title === "string" && game.title);

  function usable(reply) {
    return Boolean(reply && reply.available === true && titled(reply.games) && titled(reply.added || [])
      && (reply.games.length || (reply.added || []).length));
  }

  function takeBootstrap() {
    const boot = window.KOTIBOT_ARCADE_BOOTSTRAP;

    window.KOTIBOT_ARCADE_BOOTSTRAP = null;

    if (!boot || boot.ready !== true) return;

    loaded = true;
    loadedAt = Date.now();
    data = usable(boot) ? boot : null;
  }

  function load() {
    if (inFlight) return inFlight;

    if (loadedAt && Date.now() - loadedAt < REFRESH_MS) return Promise.resolve();

    inFlight = fetch(`${API}/card`, { cache: "no-store", credentials: "same-origin" })
      .then(res => (res.ok ? res.json() : null))
      .catch(() => null)
      .then(reply => {
        // A refresh that fails keeps what is showing. "Nothing played yet" and "no card for you" clear it.
        if (usable(reply)) data = reply;
        else if (reply && reply.available === true) data = null;
        else if (reply && reply.available === false && reply.reason !== "unavailable") data = null;

        loaded = true;
        loadedAt = Date.now();
        inFlight = null;
      });

    return inFlight;
  }

  const arcadeUrl = path => window.dashboardServiceUrl("arcade", path);

  function link(node, href) {
    node.href = href;
    node.target = "_blank";
    node.rel = "noopener noreferrer";

    return node;
  }

  function art(game) {
    const { el } = parts();
    const box = el("div", "dashboard-home-nowplaying-poster");
    const initial = el("span", "dashboard-home-media-initial", String(game.title || "?").charAt(0).toUpperCase());

    initial.setAttribute("aria-hidden", "true");
    box.appendChild(initial);

    if (game.cover) {
      const img = el("img", "dashboard-home-media-image");

      img.alt = "";
      img.loading = "lazy";
      img.decoding = "async";
      img.addEventListener("error", () => img.remove());
      img.src = game.cover;
      box.appendChild(img);
    }

    return box;
  }

  // The watermark's icons; the shared parts lay them out (dashboard-media-shelf.js).
  const MARKS = ["gamepad", "coins", "dice", "puzzle-piece", "trophy", "ghost", "robot", "hat-wizard"];

  function head(title) {
    const { el, icon } = parts();
    const row = el("div", "dashboard-home-nowplaying-head");
    const brand = link(el("a", "ui-icon-circle dashboard-home-mode-circle dashboard-home-nowplaying-brand"), arcadeUrl("/"));

    brand.title = "Open Arcade";
    brand.setAttribute("aria-label", "Open Arcade");
    const glyph = el("span", "koti-icon koti-icon-joystick dashboard-home-mode-icon");
    glyph.setAttribute("aria-hidden", "true");
    brand.appendChild(glyph);
    row.appendChild(brand);
    row.appendChild(el("h2", "dashboard-home-nowplaying-title", title));
    search = search || window.createDashboardShelfSearch({
      label: "Search games", hint: "Type a game name", url: `${API}/search`, result: found, redraw: refresh
    });
    window.attachDashboardCardTools("arcade", row, search.control);

    return row;
  }

  const gameUrl = game => arcadeUrl(GAME_PATH.test(String(game.path)) ? game.path : "/");

  // A game's box art that opens it in Arcade.
  function cover(game) {
    const { el } = parts();
    const anchor = link(el("a", "dashboard-home-library-cover"), gameUrl(game));

    anchor.append(...Array.from(art(game).children));
    anchor.title = [game.title, game.platform].filter(Boolean).join(" · ");
    anchor.setAttribute("aria-label", anchor.title);

    return anchor;
  }

  function found(game) {
    const { el } = parts();
    const box = el("div", "dashboard-home-library-result");

    box.append(cover(game), el("span", "dashboard-home-library-result-title", game.title));

    return box;
  }

  // Sets how many covers a row holds from the card's width, keeping the first one shown in view.
  function fit() {
    const width = ui && ui.body ? Number(ui.body.clientWidth) || 0 : 0;
    const next = width ? parts().coversFit(width) : per;

    if (next === per) return false;

    addedPage = Math.floor((addedPage * per) / next);
    per = next;

    return true;
  }

  // The title row says "Arcade" like every other card; the game sits under it: cover, name, console, Play.
  function current(game) {
    const { el, control } = parts();
    const wrap = el("div", "dashboard-home-current-row");
    const main = el("div", "dashboard-home-nowplaying-main");
    const controls = el("div", "dashboard-home-nowplaying-controls");
    const play = link(control("a", "play", "Play", "is-primary"), gameUrl(game));

    controls.appendChild(play);
    main.appendChild(el("div", "dashboard-home-arcade-name", game.title));
    main.appendChild(el("div", "dashboard-home-nowplaying-meta", String(game.platform || "")));
    main.appendChild(controls);
    wrap.append(art(game), main);

    return wrap;
  }

  function render(section) {
    if (loaded && !data) {
      section.hidden = true;
      section.replaceChildren();
      ui = null;
      return;
    }

    // Nothing is known yet: stay hidden until the first reply, then fade in.
    if (!data) return;

    if (section.hidden && window.dashboardFadeIn) window.dashboardFadeIn(section);

    section.hidden = false;

    if (!ui || ui.section !== section) {
      const { el } = parts();

      ui = { section, body: el("div", "dashboard-home-library-body"), signature: "", results: null };
      section.replaceChildren(ui.body);

      // A card that changes width changes how many covers fit; no polling.
      if (typeof ResizeObserver === "function") {
        new ResizeObserver(() => {
          if (fit()) refresh();
        }).observe(ui.body);
      }
    }

    if (search && search.isOpen()) {
      parts().clearMarks(ui);
      search.render(ui, () => head("Arcade"));
      return;
    }

    if (ui.results) {
      ui.results = null;
      ui.signature = "";
    }

    const { el, loop, paged, coverRows, addedBlock } = parts();
    const prefs = window.dashboardHomePrefs;

    fit();

    const games = prefs.now("arcade") ? data.games : [];
    const newest = prefs.added("arcade") ? data.added || [] : [];
    const rows = prefs.rows("arcade_added");
    const pages = Math.ceil(newest.length / (per * rows));

    index = loop(index, data.games.length);
    addedPage = loop(addedPage, pages);

    const signature = JSON.stringify([games, newest, data.seed, index, addedPage, per, rows]);

    if (ui.signature === signature) return;

    const content = [head("Arcade")];

    if (games.length) {
      content.push(paged(current(games[index]), games.length, ["Previous game", "Next game"], delta => {
        index = loop(index + delta, data.games.length);
        render(section);
      }));
    }

    if (newest.length) {
      const grid = coverRows({
        list: newest, page: addedPage, per, rows, rowClass: "dashboard-home-library-covers",
        itemClass: "dashboard-home-library-cover", tile: cover
      });

      content.push(addedBlock(paged(grid, pages, ["Previous new games", "Next new games"], delta => {
        addedPage = loop(addedPage + delta, pages);
        render(section);
      })));
    }

    ui.signature = signature;
    ui.body.replaceChildren(...content);

    // The watermark belongs to the "now playing" part: it ends at "Recently added", or at the card's bottom without it.
    if (games.length) parts().marks(ui, MARKS, data.seed, ".dashboard-home-recent");
    else parts().clearMarks(ui);
  }

  function refresh() {
    const live = document.querySelector("[data-home-arcade-shelf]");

    if (live) render(live);
  }

  takeBootstrap();

  window.syncDashboardHomeArcadeShelf = function (home) {
    const section = home && home.querySelector("[data-home-arcade-shelf]");

    if (!section) return;

    render(section);
    load().then(refresh);
  };
})();
