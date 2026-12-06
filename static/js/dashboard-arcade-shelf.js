// Home-page Arcade card. Reads KotiBot's own /api/shelves/arcade routes only; the
// browser never holds a RetroAssembly sign-in. KotiBot signs in to RetroAssembly as the
// signed-in person, so each person sees only the game they played last. Game text is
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

  const parts = () => window.dashboardShelfParts;

  function usable(reply) {
    return Boolean(reply && reply.available === true && reply.game && typeof reply.game === "object"
      && typeof reply.game.title === "string" && reply.game.title);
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

  // The watermark: one of each Font Awesome Free icon below, in a fixed spot per person (the server sends a
  // seed made from their Arcade user name), scattered over the right of the card with none overlapping.
  const MARKS = ["gamepad", "coins", "dice", "puzzle-piece", "trophy", "ghost", "robot", "hat-wizard"];
  const MARK_BOX = { width: 450, height: 345 };

  function random(seed) {
    let state = (parseInt(String(seed || ""), 16) || 1) >>> 0;

    return function () {
      state = (state + 0x6D2B79F5) >>> 0;

      let mixed = Math.imul(state ^ (state >>> 15), 1 | state);

      mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;

      return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
    };
  }

  function layout(seed) {
    const next = random(seed);
    const sizes = MARKS.map(name => ({ name, size: Math.round(45 + next() * 51) })).sort((a, b) => b.size - a.size);
    const placed = [];

    for (const mark of sizes) {
      const radius = mark.size / 2 + 5;

      for (let tries = 0; tries < 400; tries += 1) {
        const x = radius * 0.4 + next() * (MARK_BOX.width - radius * 0.4);
        const y = radius * 0.3 + next() * (MARK_BOX.height - radius * 0.6);

        if (placed.every(other => Math.hypot(other.x - x, other.y - y) > other.radius + radius)) {
          placed.push({ name: mark.name, size: mark.size, radius, x, y, turn: Math.round((next() - 0.5) * 50) });
          break;
        }
      }
    }

    return placed;
  }

  function watermark(seed) {
    const { el } = parts();
    const box = el("div", "dashboard-home-arcade-watermark");

    box.setAttribute("aria-hidden", "true");

    for (const mark of layout(seed)) {
      const node = el("span", `koti-icon koti-fa-${mark.name}`);

      node.style.setProperty("--icon-size", `${mark.size}px`);
      node.style.left = `${Math.round(mark.x - mark.size / 2)}px`;
      node.style.top = `${Math.round(mark.y - mark.size / 2)}px`;
      node.style.transform = `rotate(${mark.turn}deg)`;
      box.appendChild(node);
    }

    return box;
  }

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

      ui = { section, body: el("div", "dashboard-home-library-body"), mark: null, signature: "" };
      section.replaceChildren(ui.body);
    }

    // The time is part of the signature, so "2 h ago" moves on without rebuilding the card each refresh.
    const signature = JSON.stringify([data.game, data.seed, ago(data.game.playedAt)]);

    if (ui.signature === signature) return;

    ui.signature = signature;
    ui.body.replaceChildren(head("Arcade"), current(data.game));

    if (ui.mark) ui.mark.remove();

    ui.mark = watermark(data.seed);
    section.insertBefore(ui.mark, ui.body);
  }

  function refresh() {
    const live = document.querySelector("[data-home-arcade-shelf]");

    if (live) render(live);
  }

  takeBootstrap();

  window.dashboardArcadeLayout = layout;
  window.syncDashboardHomeArcadeShelf = function (home) {
    const section = home && home.querySelector("[data-home-arcade-shelf]");

    if (!section) return;

    render(section);
    load().then(refresh);
  };
})();
