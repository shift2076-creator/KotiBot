// Home-page Jukebox card. Reads KotiBot's own /api/shelves/jukebox routes only; the
// browser never holds a Navidrome sign-in. KotiBot signs in to Navidrome as the
// signed-in person, so each person sees only what they played. The card shows the
// last few things played, newest first (an album when the latest songs in a row
// came from it, otherwise the song), then the newest albums. Music text is untrusted, so every node is built
// with textContent and the link from a checked path.
// The card comes in the HTML (window.KOTIBOT_JUKEBOX_BOOTSTRAP) when cached.
(function () {
  const REFRESH_MS = 30000;
  const API = "/api/shelves/jukebox";
  const ALBUM_PATH = /^\/music\/(?:app\/#\/(?:album|playlist)\/[A-Za-z0-9_-]+\/show)?$/;
  const COVER = /^\/api\/shelves\/jukebox\/cover\/[A-Za-z0-9_-]+$/;

  let data = null;
  let loaded = false;
  let loadedAt = 0;
  let inFlight = null;
  let loadedFor = "";
  let ui = null;
  let search = null;

  const parts = () => window.dashboardShelfParts;

  const entries = list => Array.isArray(list)
    && list.every(item => item && typeof item === "object" && typeof item.title === "string" && item.title);

  function usable(reply) {
    return Boolean(reply && reply.available === true && entries(reply.items) && entries(reply.added || [])
      && (reply.items.length || (reply.added || []).length || window.dashboardCardSections.hasMore(reply)));
  }

  function takeBootstrap() {
    const boot = window.KOTIBOT_JUKEBOX_BOOTSTRAP;

    window.KOTIBOT_JUKEBOX_BOOTSTRAP = null;

    if (!boot || boot.ready !== true) return;

    loaded = true;
    loadedAt = Date.now();
    data = usable(boot) ? boot : null;
  }

  function load() {
    const asked = window.dashboardCardSections.query("jukebox");

    // A category just turned on is read now, after any read already on its way.
    if (inFlight) return asked === loadedFor ? inFlight : inFlight.then(load);

    if (loadedAt && asked === loadedFor && Date.now() - loadedAt < REFRESH_MS) return Promise.resolve();

    loadedFor = asked;
    inFlight = fetch(`${API}/card${asked}`, { cache: "no-store", credentials: "same-origin" })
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

  const musicUrl = path => window.dashboardServiceUrl("jukebox", path);

  function link(node, href) {
    node.href = href;
    node.target = "_blank";
    node.rel = "noopener noreferrer";

    return node;
  }

  function head() {
    const { row, brand } = window.dashboardCardHeader({ title: "Jukebox", linked: true });

    // The title opens KotiBot's own Music page (dashboard-music-page.js); its covers open Navidrome.
    brand.href = "#jukebox";
    brand.title = "Open Jukebox";
    brand.setAttribute("aria-label", "Open Jukebox");
    brand.addEventListener("click", event => {
      event.preventDefault();
      window.showJukeboxPage?.();
    });
    search = search || window.createDashboardShelfSearch({
      label: "Search music", hint: "Type an album, song or artist", url: `${API}/search`,
      result: item => tile(item, true), redraw: refresh
    });
    window.attachDashboardCardTools("jukebox", row, search.control);

    return row;
  }

  // One album or song: its square cover, then (for what was played) its name and who it is by.
  function tile(item, named) {
    const { el } = parts();
    const anchor = link(el("a", "dashboard-home-jukebox-item"),
      musicUrl(ALBUM_PATH.test(String(item.path)) ? item.path : "/music/"));
    const box = el("div", "dashboard-home-jukebox-cover");
    const initial = el("span", "dashboard-home-media-initial", String(item.title || "?").charAt(0).toUpperCase());

    initial.setAttribute("aria-hidden", "true");
    box.appendChild(initial);

    if (typeof item.cover === "string" && COVER.test(item.cover)) {
      const img = el("img", "dashboard-home-media-image");

      img.alt = "";
      img.loading = "lazy";
      img.decoding = "async";
      img.addEventListener("error", () => img.remove());
      img.src = item.cover;
      box.appendChild(img);
    }

    anchor.appendChild(box);

    if (!named) {
      anchor.title = [item.title, item.subtitle].filter(Boolean).join(" · ");
      anchor.setAttribute("aria-label", anchor.title);

      return anchor;
    }

    anchor.appendChild(el("span", "dashboard-home-jukebox-name", item.title));

    if (item.subtitle) anchor.appendChild(el("span", "dashboard-home-jukebox-by", String(item.subtitle)));

    return anchor;
  }

  const albumUrl = item => musicUrl(ALBUM_PATH.test(String(item.path)) ? item.path : "/music/");

  // One album or song large: cover, name, who it is by, and a button that opens it.
  function current(item) {
    const { el, control } = parts();
    const art = el("div", "dashboard-home-nowplaying-poster is-square");
    const play = link(control("a", "play", "Play", "is-primary"), albumUrl(item));

    art.appendChild(tile(item, false).children[0]);

    return window.dashboardNowPlaying({
      art, thumb: "left", title: item.title,
      body: [el("div", "dashboard-home-nowplaying-meta", String(item.subtitle || ""))], controls: [play]
    }).root;
  }

  // What one category holds and how one of its albums or songs is drawn.
  const listOf = (items, labels) => ({
    items, present: current, cover: item => tile(item, false), words: item => [item.title, item.subtitle],
    rowClass: "dashboard-home-jukebox-row", labels
  });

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
      if (typeof ResizeObserver === "function") new ResizeObserver(refresh).observe(ui.body);
    }

    if (search && search.isOpen()) {
      ui.head = null;
      search.render(ui, head);
      return;
    }

    if (ui.results) {
      ui.results = null;
      ui.signature = "";
    }

    window.dashboardCardSections.draw("jukebox", ui, {
      head,
      redraw: () => render(section),
      lists: {
        now: listOf(data.items, ["Previous page", "Next page"]),
        added: listOf(data.added || [], ["Previous new albums", "Next new albums"]),
        ...window.dashboardCardSections.more("jukebox", data, items => listOf(items, ["Previous page", "Next page"]))
      }
    });
  }

  function refresh() {
    const live = document.querySelector("[data-home-jukebox-shelf]");

    if (live) render(live);
  }

  takeBootstrap();

  window.syncDashboardHomeJukeboxShelf = function (home) {
    const section = home && home.querySelector("[data-home-jukebox-shelf]");

    if (!section) return;

    render(section);
    load().then(refresh);
  };
})();
