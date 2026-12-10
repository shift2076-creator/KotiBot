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

  // One row of covers with its own looping chevrons.
  function row(list, at, named, labels, turn) {
    const { el, paged } = parts();
    const shown = list.slice(at * per, (at + 1) * per);
    // A page with room to spare sits in the middle instead of spreading to the sides.
    const box = el("div", `dashboard-home-jukebox-row${shown.length < per ? " is-short" : ""}`);

    box.style.setProperty("--cover-count", String(per));
    shown.forEach(item => box.appendChild(tile(item, named)));

    return paged(box, Math.ceil(list.length / per), labels, turn);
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

      ui = { section, body: el("div", "dashboard-home-library-body"), signature: "" };
      section.replaceChildren(ui.body);

      // A card that changes width changes how many covers fit; no polling.
      if (typeof ResizeObserver === "function") {
        new ResizeObserver(() => {
          if (fit()) refresh();
        }).observe(ui.body);
      }
    }

    fit();

    const { el, loop } = parts();
    const added = data.added || [];

    page = loop(page, Math.ceil(data.items.length / per));
    addedPage = loop(addedPage, Math.ceil(added.length / per));

    const signature = JSON.stringify([data.items, added, data.seed, page, addedPage, per]);

    if (ui.signature === signature) return;

    const content = [head()];

    if (data.items.length) {
      content.push(row(data.items, page, true, ["Previous page", "Next page"], delta => {
        page = loop(page + delta, Math.ceil(data.items.length / per));
        render(section);
      }));
    }

    if (added.length) {
      const block = el("div", "dashboard-home-library-added");

      if (data.items.length) content.push(el("div", "dashboard-home-library-rule"));

      block.append(el("h3", "dashboard-home-library-name", "Recently added"),
        row(added, addedPage, false, ["Previous new albums", "Next new albums"], delta => {
          addedPage = loop(addedPage + delta, Math.ceil(added.length / per));
          render(section);
        }));
      content.push(block);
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
