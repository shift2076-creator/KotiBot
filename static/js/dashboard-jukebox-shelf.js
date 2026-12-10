// Home-page Jukebox card. Reads KotiBot's own /api/shelves/jukebox routes only; the
// browser never holds a Navidrome sign-in. KotiBot signs in to Navidrome as the
// signed-in person, so each person sees only what they played. The card shows the
// last few things played, newest first (an album when the latest songs in a row
// came from it, otherwise the song), then the newest albums. Music text is untrusted, so every node is built
// with textContent and the link from a checked path.
// The card comes in the HTML (window.KOTIBOT_JUKEBOX_BOOTSTRAP) when cached.
(function () {
  const REFRESH_MS = 30000;
  const MIN_PER = 3;
  const API = "/api/shelves/jukebox";
  const ALBUM_PATH = /^\/music\/(?:app\/#\/album\/[A-Za-z0-9_-]+\/show)?$/;
  const COVER = /^\/api\/shelves\/jukebox\/cover\/[A-Za-z0-9_-]+$/;
  const MARKS = ["music", "headphones", "guitar", "drum", "microphone", "record-vinyl", "compact-disc", "radio"];

  let data = null;
  let loaded = false;
  let loadedAt = 0;
  let inFlight = null;
  let ui = null;
  let page = 0;
  let addedPage = 0;
  let per = MIN_PER;
  let search = null;

  const parts = () => window.dashboardShelfParts;

  const entries = list => Array.isArray(list)
    && list.every(item => item && typeof item === "object" && typeof item.title === "string" && item.title);

  function usable(reply) {
    return Boolean(reply && reply.available === true && entries(reply.items) && entries(reply.added || [])
      && (reply.items.length || (reply.added || []).length));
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

  const musicUrl = path => window.dashboardServiceUrl("jukebox", path);

  function link(node, href) {
    node.href = href;
    node.target = "_blank";
    node.rel = "noopener noreferrer";

    return node;
  }

  function head() {
    const { el, icon } = parts();
    const row = el("div", "dashboard-home-nowplaying-head");
    const brand = link(el("a", "ui-icon-circle dashboard-home-mode-circle dashboard-home-nowplaying-brand"), musicUrl("/music/"));

    brand.title = "Open Jukebox";
    brand.setAttribute("aria-label", "Open Jukebox");
    brand.appendChild(icon("music", "dashboard-home-mode-icon"));
    row.appendChild(brand);
    row.appendChild(el("h2", "dashboard-home-nowplaying-title", "Jukebox"));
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

  // One block of covers, in as many rows as asked for, with its own looping chevrons.
  function block(list, at, rows, named, labels, turn) {
    const { coverRows, paged } = parts();
    const grid = coverRows({
      list, page: at, per, rows, rowClass: "dashboard-home-jukebox-row", itemClass: "dashboard-home-jukebox-item",
      tile: item => tile(item, named)
    });

    return paged(grid, Math.ceil(list.length / (per * rows)), labels, turn);
  }

  // Sets how many covers a row holds from the card's width, keeping the first one shown in view.
  function fit() {
    const width = ui && ui.body ? Number(ui.body.clientWidth) || 0 : 0;
    const next = width ? parts().coversFit(width) : per;

    if (next === per) return false;

    page = Math.floor((page * per) / next);
    addedPage = Math.floor((addedPage * per) / next);
    per = next;

    return true;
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
      search.render(ui, head);
      return;
    }

    if (ui.results) {
      ui.results = null;
      ui.signature = "";
    }

    fit();

    const { el, loop, addedBlock } = parts();
    const prefs = window.dashboardHomePrefs;
    const played = prefs.now("jukebox") ? data.items : [];
    const added = prefs.added("jukebox") ? data.added || [] : [];
    const playedRows = prefs.rows("jukebox_now");
    const addedRows = prefs.rows("jukebox_added");
    const pages = Math.ceil(played.length / (per * playedRows));
    const addedPages = Math.ceil(added.length / (per * addedRows));

    page = loop(page, pages);
    addedPage = loop(addedPage, addedPages);

    const signature = JSON.stringify([played, added, data.seed, page, addedPage, per, playedRows, addedRows]);

    if (ui.signature === signature) return;

    const content = [head()];

    if (played.length) {
      content.push(block(played, page, playedRows, true, ["Previous page", "Next page"], delta => {
        page = loop(page + delta, pages);
        render(section);
      }));
    }

    if (added.length) {
      if (played.length) content.push(el("div", "dashboard-home-library-rule"));

      content.push(addedBlock(block(added, addedPage, addedRows, false, ["Previous new albums", "Next new albums"], delta => {
        addedPage = loop(addedPage + delta, addedPages);
        render(section);
      })));
    }

    ui.signature = signature;
    ui.body.replaceChildren(...content);
    parts().scatter(ui, MARKS, data.seed);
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
