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

  const parts = () => window.dashboardShelfParts;

  function usable(reply) {
    return Boolean(reply && reply.available === true && Array.isArray(reply.games) && reply.games.length
      && reply.games.every(game => game && typeof game === "object" && typeof game.title === "string" && game.title));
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

  // "Played 2 h ago". Empty when the time is missing or in the future.
  function ago(iso) {
    const then = Date.parse(iso);

    if (!Number.isFinite(then)) return "";

    const minutes = Math.floor((Date.now() - then) / 60000);

    if (minutes < 0) return "";
    if (minutes < 1) return "Played just now";
    if (minutes < 60) return `Played ${minutes} min ago`;
    if (minutes < 1440) return `Played ${Math.floor(minutes / 60)} h ago`;

    const days = Math.floor(minutes / 1440);

    return days < 14 ? `Played ${days} d ago` : `Played ${Math.floor(days / 7)} wk ago`;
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
    brand.appendChild(icon("gamepad", "dashboard-home-mode-icon"));
    row.appendChild(brand);
    row.appendChild(el("h2", "dashboard-home-nowplaying-title", title));

    return row;
  }

  // The title row says "Arcade" like every other card; the game sits under it: cover, name, console and time, Play.
  function current(game) {
    const { el, control } = parts();
    const wrap = el("div", "dashboard-home-arcade-game");
    const main = el("div", "dashboard-home-nowplaying-main");
    const controls = el("div", "dashboard-home-nowplaying-controls");
    const play = link(control("a", "play", "Play", "is-primary"),
      arcadeUrl(GAME_PATH.test(String(game.path)) ? game.path : "/"));

    controls.appendChild(play);
    main.appendChild(el("div", "dashboard-home-arcade-name", game.title));
    main.appendChild(el("div", "dashboard-home-nowplaying-meta",
      [game.platform, ago(game.playedAt)].filter(Boolean).join(" · ")));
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

      ui = { section, body: el("div", "dashboard-home-library-body"), signature: "" };
      section.replaceChildren(ui.body);
    }

    const { loop, paged } = parts();
    const count = data.games.length;

    index = loop(index, count);

    const game = data.games[index];
    // The time is part of the signature, so "2 h ago" moves on without rebuilding the card each refresh.
    const signature = JSON.stringify([data.games, data.seed, index, ago(game.playedAt)]);

    if (ui.signature === signature) return;

    const turn = delta => {
      index = loop(index + delta, count);
      render(section);
    };

    ui.signature = signature;
    ui.body.replaceChildren(head("Arcade"), paged(current(game), count, ["Previous game", "Next game"], turn));

    parts().scatter(ui, MARKS, data.seed);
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
