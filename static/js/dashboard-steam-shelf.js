// Home-page Steam card. Reads KotiBot's own /api/shelves/steam routes only; the browser never holds a
// Steam key or sign-in. KotiBot asks Steam for the signed-in person's linked account, so each person sees only
// their own game: the one being played now, then what they played in the last two weeks, one to a page.
// Game text is untrusted, so every node is built with textContent, and the Open and Store links are built here
// from a checked numeric app id, never from anything the server sent as an address.
// The games themselves are on the person's own PC, so there is nothing to play from here: Open asks the Steam
// app on this device to start the game (steam://), and Store opens its page.
(function () {
  const REFRESH_MS = 20000;
  const API = "/api/shelves/steam";
  const APP_ID = /^[0-9]{1,10}$/;
  const MARKS = ["gamepad", "trophy", "dice", "puzzle-piece", "ghost", "robot", "hat-wizard", "coins"];

  let data = null;
  let loaded = false;
  let loadedAt = 0;
  let inFlight = null;
  let ui = null;
  let index = 0;

  const parts = () => window.dashboardShelfParts;

  const listed = reply => Array.isArray(reply && reply.games)
    && reply.games.every(game => game && typeof game === "object" && typeof game.title === "string" && game.title
      && APP_ID.test(String(game.appid)));

  const usable = reply => Boolean(reply && reply.available === true && listed(reply) && reply.games.length);

  function load() {
    if (inFlight) return inFlight;

    if (loadedAt && Date.now() - loadedAt < REFRESH_MS) return Promise.resolve();

    inFlight = fetch(`${API}/card`, { cache: "no-store", credentials: "same-origin" })
      .then(res => (res.ok ? res.json() : null))
      .catch(() => null)
      .then(reply => {
        // A refresh that fails keeps what is showing. "No card for you" clears it.
        if (usable(reply)) data = reply;
        else if (reply && reply.available === false && reply.reason !== "unavailable") data = null;
        else if (reply && reply.available === true) data = null;

        loaded = true;
        loadedAt = Date.now();
        inFlight = null;
      });

    return inFlight;
  }

  function link(node, href) {
    node.href = href;
    node.target = "_blank";
    node.rel = "noopener noreferrer";

    return node;
  }

  // Hours as a person says them: "40 min", "1.5 h", "12 h".
  function playtime(minutes) {
    const count = Number(minutes);

    if (!Number.isFinite(count) || count < 1) return "";
    if (count < 60) return `${Math.round(count)} min`;

    const hours = count / 60;

    return `${hours < 10 ? Math.round(hours * 10) / 10 : Math.round(hours)} h`;
  }

  function words(game) {
    if (game.playing) return "Playing now";

    const time = playtime(game.minutes);

    return time ? `${time} in the last 2 weeks` : "Played in the last 2 weeks";
  }

  function art(game) {
    const { el } = parts();
    const box = el("div", "dashboard-home-nowplaying-poster");
    const initial = el("span", "dashboard-home-media-initial", String(game.title || "?").charAt(0).toUpperCase());

    initial.setAttribute("aria-hidden", "true");
    box.appendChild(initial);

    // The cover comes from KotiBot, and only for this person's own games.
    if (typeof game.cover === "string" && game.cover.startsWith(`${API}/cover/`)) {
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

  function head() {
    const { el } = parts();
    const row = el("div", "dashboard-home-nowplaying-head");
    const brand = el("div", "dashboard-home-nowplaying-brand");
    const glyph = el("span", "koti-icon koti-fa-steam dashboard-home-mode-icon");

    glyph.setAttribute("aria-hidden", "true");
    brand.append(glyph, el("h2", "dashboard-home-nowplaying-title", "Steam"));
    row.appendChild(brand);
    window.attachDashboardCardTools?.("steam", row, null);

    return row;
  }

  // The title row says "Steam" like every other card; the game sits under it: cover, name, what you did, Open, Store.
  function current(game) {
    const { el, control } = parts();
    const wrap = el("div", "dashboard-home-current-row");
    const main = el("div", "dashboard-home-nowplaying-main");
    const controls = el("div", "dashboard-home-nowplaying-controls");
    const id = String(game.appid);
    const meta = el("div", "dashboard-home-nowplaying-meta", words(game));

    meta.dataset.steamState = game.playing ? "playing" : "recent";

    // Open starts the game in the Steam app on this device; Store opens its page.
    const open = control("a", "arrow-up-right-from-square", "Open", "is-primary");

    open.href = `steam://rungameid/${id}`;
    open.title = "Open in Steam on this device";

    const store = link(control("a", "bag-shopping", "Store"), `https://store.steampowered.com/app/${id}/`);

    controls.append(open, store);
    main.append(el("div", "dashboard-home-arcade-name", game.title), meta, controls);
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
    const prefs = window.dashboardHomePrefs;
    const games = prefs.now("steam") ? data.games : [];

    index = loop(index, games.length);

    const signature = JSON.stringify([games, index]);

    if (ui.signature === signature) return;

    const content = [head()];

    if (games.length) {
      content.push(paged(current(games[index]), games.length, ["Previous game", "Next game"], delta => {
        index = loop(index + delta, games.length);
        render(section);
      }));
    }

    ui.signature = signature;
    ui.body.replaceChildren(...content);

    if (games.length) parts().marks(ui, MARKS, String(data.name || "steam"), null);
    else parts().clearMarks(ui);
  }

  function refresh() {
    const live = document.querySelector("[data-home-steam-shelf]");

    if (live) render(live);
  }

  window.syncDashboardHomeSteamShelf = function (home) {
    const section = home && home.querySelector("[data-home-steam-shelf]");

    if (!section) return;

    render(section);
    load().then(refresh);
  };
})();
