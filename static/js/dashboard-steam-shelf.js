// Home-page Steam card. Reads KotiBot's own /api/shelves/steam routes only; the browser never holds a
// Steam key or sign-in. KotiBot asks Steam for the signed-in person's linked account, so each person sees only
// their own games: what they played in the last two weeks, one to a page.
// Game text is untrusted, so every node is built with textContent, and the Play link is built here from a
// checked numeric app id, never from anything the server sent as an address.
// The games themselves are on the person's own PC: Play asks the Steam app on this device to start the game
// (steam://).
(function () {
  const REFRESH_MS = 20000;
  const API = "/api/shelves/steam";
  const APP_ID = /^[0-9]{1,10}$/;
  const MARKS = ["gamepad", "trophy", "dice", "puzzle-piece", "ghost", "robot", "hat-wizard", "coins"];

  let data = null;
  let loaded = false;
  let loadedAt = 0;
  let inFlight = null;
  let loadedFor = "";
  let ui = null;

  const parts = () => window.dashboardShelfParts;

  const listed = reply => Array.isArray(reply && reply.games)
    && reply.games.every(game => game && typeof game === "object" && typeof game.title === "string" && game.title
      && APP_ID.test(String(game.appid)));

  const usable = reply => Boolean(reply && reply.available === true && listed(reply)
    && (reply.games.length || window.dashboardCardSections.hasMore(reply)));

  function load() {
    const asked = window.dashboardCardSections.query("steam");

    // A category just turned on is read now, after any read already on its way.
    if (inFlight) return asked === loadedFor ? inFlight : inFlight.then(load);

    if (loadedAt && asked === loadedFor && Date.now() - loadedAt < REFRESH_MS) return Promise.resolve();

    loadedFor = asked;
    inFlight = fetch(`${API}/card${asked}`, { cache: "no-store", credentials: "same-origin" })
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

  // Hours as a person says them: "40 min", "1.5 h", "12 h".
  function playtime(minutes) {
    const count = Number(minutes);

    if (!Number.isFinite(count) || count < 1) return "";
    if (count < 60) return `${Math.round(count)} min`;

    const hours = count / 60;

    return `${hours < 10 ? Math.round(hours * 10) / 10 : Math.round(hours)} h`;
  }

  function words(game) {
    const time = playtime(game.minutes);

    if (game.total) return `${time} played in all`;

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

  // A game's cover; pressing it starts the game, as Play does.
  function cover(game) {
    const { el } = parts();
    const anchor = el("a", "dashboard-home-library-cover");

    anchor.append(...Array.from(art(game).children));
    anchor.href = `steam://rungameid/${String(game.appid)}`;
    anchor.title = [game.title, words(game)].join(" · ");
    anchor.setAttribute("aria-label", anchor.title);

    return anchor;
  }

  function head() {
    const { row } = window.dashboardCardHeader({ title: "Steam", icon: "koti-fa-steam" });
    window.attachDashboardCardTools?.("steam", row, null);

    return row;
  }

  // The title row says "Steam" like every other card; the game sits under it: cover, name, what you did, Play.
  function current(game) {
    const { el, control } = parts();
    const id = String(game.appid);
    const meta = el("div", "dashboard-home-nowplaying-meta", words(game));

    // Play starts the game in the Steam app on this device.
    const play = control("a", "play", "Play", "is-primary");

    play.href = `steam://rungameid/${id}`;
    play.title = "Play in Steam on this device";

    return window.dashboardNowPlaying({
      art: art(game), thumb: "left", title: game.title, body: [meta], controls: [play]
    }).root;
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

    const one = items => ({
      items, present: current, cover, words: game => [game.title, playtime(game.minutes)],
      labels: ["Previous game", "Next game"]
    });
    const drawn = window.dashboardCardSections.draw("steam", ui, {
      head,
      redraw: () => render(section),
      lists: {
        now: one(data.games),
        ...window.dashboardCardSections.more("steam", data,
          games => one(games.filter(game => APP_ID.test(String(game.appid)))))
      }
    });

    if (!drawn) return;

    // The watermark belongs to the presentation, as on the Arcade card.
    if (window.dashboardHomePrefs.now("steam")) parts().marks(ui, MARKS, String(data.name || "steam"), ".dashboard-home-recent");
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
