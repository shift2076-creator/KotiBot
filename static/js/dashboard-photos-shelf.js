// Home-page Photo Album card. Reads KotiBot's own /api/shelves/photos routes only; the browser never holds a
// Photos token. KotiBot reads Photos with the signed-in person's own token, so each person sees only what their
// account sees. Photos from this day are fitted together in three staggered columns, then the newest uploads in
// one row at their own shapes. Album names are untrusted, so every node is built with textContent and every
// link from a checked path.
// The card comes in the HTML (window.KOTIBOT_PHOTOS_BOOTSTRAP) when cached.
(function () {
  const REFRESH_MS = 5 * 60000;
  const API = "/api/shelves/photos";
  const PATH = /^\/photos\/gallery(?:\/[A-Za-z0-9_-]+){0,2}$/;
  const IMAGE = /^\/api\/shelves\/photos\/image\/[A-Za-z0-9_-]+$/;
  // Fewer than this cannot fill three columns, so they are shown whole, side by side.
  const COLUMNS_FROM = 3;
  const DAY_PAGE = 6;
  // The height shares of the tiles in each column: tall over short, short over tall, tall over short.
  const COLUMNS = [[3, 2], [2, 3], [3, 2]];
  // About how wide one photo of the "Recently added" row is.
  const TILE_PX = 120;

  let data = null;
  let loaded = false;
  let loadedAt = 0;
  let inFlight = null;
  let loadedFor = "";
  let ui = null;
  let search = null;

  const parts = () => window.dashboardShelfParts;

  const entries = list => Array.isArray(list)
    && list.every(item => item && typeof item === "object" && typeof item.image === "string");

  function usable(reply) {
    return Boolean(reply && reply.available === true && entries(reply.items) && entries(reply.added)
      && (reply.items.length || reply.added.length || window.dashboardCardSections.hasMore(reply)));
  }

  function takeBootstrap() {
    const boot = window.KOTIBOT_PHOTOS_BOOTSTRAP;

    window.KOTIBOT_PHOTOS_BOOTSTRAP = null;

    if (!boot || boot.ready !== true) return;

    loaded = true;
    loadedAt = Date.now();
    data = usable(boot) ? boot : null;
  }

  function load() {
    const asked = window.dashboardCardSections.query("photos");

    // A category just turned on is read now, after any read already on its way.
    if (inFlight) return asked === loadedFor ? inFlight : inFlight.then(load);

    if (loadedAt && asked === loadedFor && Date.now() - loadedAt < REFRESH_MS) return Promise.resolve();

    loadedFor = asked;
    inFlight = fetch(`${API}/card${asked}`, { cache: "no-store", credentials: "same-origin" })
      .then(res => (res.ok ? res.json() : null))
      .catch(() => null)
      .then(reply => {
        // A refresh that fails keeps what is showing. "No photos" and "no card for you" clear it.
        if (usable(reply)) data = reply;
        else if (reply && reply.available === true) data = null;
        else if (reply && reply.available === false && reply.reason !== "unavailable") data = null;

        loaded = true;
        loadedAt = Date.now();
        inFlight = null;
      });

    return inFlight;
  }

  const photosUrl = path => window.dashboardServiceUrl("photos", path);

  function link(node, href) {
    node.href = href;
    node.target = "_blank";
    node.rel = "noopener noreferrer";

    return node;
  }

  const target = item => photosUrl(PATH.test(String(item.path)) ? item.path : "/photos/gallery");

  function picture(item) {
    const img = parts().el("img", "dashboard-home-media-image");

    img.alt = "";
    img.loading = "lazy";
    img.decoding = "async";
    img.addEventListener("error", () => img.remove());
    if (IMAGE.test(String(item.image))) img.src = item.image;

    return img;
  }

  function head() {
    const { row, brand } = window.dashboardCardHeader({ title: "Photo Album", linked: true });

    link(brand, photosUrl("/photos/"));
    brand.title = "Open Photos";
    brand.setAttribute("aria-label", "Open Photos");
    search = search || window.createDashboardShelfSearch({
      label: "Search photos", hint: "Type an album or photo name", url: `${API}/search`,
      result: found, redraw: refresh
    });
    window.attachDashboardCardTools("photos", row, search.control);

    return row;
  }

  // A search match: the same square tile and name as the Jukebox card's.
  function found(item) {
    const { el } = parts();
    const anchor = link(el("a", "dashboard-home-jukebox-item"), target(item));
    const box = el("div", "dashboard-home-jukebox-cover");

    if (item.image) box.appendChild(picture(item));

    anchor.append(box, el("span", "dashboard-home-jukebox-name", String(item.title || "")));

    return anchor;
  }

  // One photo that opens in Photos. `share` is its part of the column's height or the row's width.
  function tile(item, share) {
    const anchor = link(parts().el("a", "dashboard-home-album-photo"), target(item));
    const year = String(item.takenAt || "").slice(0, 4);
    const words = [item.title, year && !String(item.title).startsWith(year) ? year : ""].filter(Boolean).join(" · ");

    anchor.style.setProperty("--share", String(share));
    anchor.title = words;
    anchor.setAttribute("aria-label", words || "Open photo");
    anchor.appendChild(picture(item));

    return anchor;
  }

  // Pages of up to six, as even as they go, so a long day never ends on a page too thin to fill the columns.
  // A day with no photos has no pages, and "On this day" stays away.
  function dayPages(list) {
    const count = Math.ceil(list.length / DAY_PAGE);
    const pages = [];

    for (let at = 0, left = list.length; at < list.length;) {
      const size = Math.ceil(left / (count - pages.length));

      pages.push(list.slice(at, at + size));
      at += size;
      left -= size;
    }

    return pages;
  }

  const shape = item => Math.min(2, Math.max(.6, Number(item.ratio) || 1));

  // The tallest photos take the tall places.
  function album(list) {
    const { el } = parts();

    if (list.length < COLUMNS_FROM) {
      const thin = el("div", "dashboard-home-album-page is-thin");

      list.forEach(item => thin.appendChild(tile(item, shape(item))));

      return thin;
    }

    const box = el("div", "dashboard-home-album-page");
    const counts = COLUMNS.map((unused, column) => Math.floor(list.length / 3) + (column < list.length % 3 ? 1 : 0));
    const places = [];

    counts.forEach((count, column) => {
      COLUMNS[column].slice(0, count).forEach((share, row) => places.push({ column, row, share }));
    });

    const tall = list.slice().sort((a, b) => (Number(a.ratio) || 1) - (Number(b.ratio) || 1));

    places.slice().sort((a, b) => b.share - a.share).forEach((place, index) => { place.item = tall[index]; });

    counts.forEach((unused, column) => {
      const stack = el("div", "dashboard-home-album-column");

      places.filter(place => place.column === column)
        .forEach(place => stack.appendChild(tile(place.item, place.share)));
      box.appendChild(stack);
    });

    return box;
  }

  // One row of photos, each as wide as its own shape asks; `per` is how many a full row holds.
  function strip(list, per) {
    const { el } = parts();
    const box = el("div", `dashboard-home-album-row${list.length < per ? " is-short" : ""}`);

    list.forEach(item => box.appendChild(tile(item, shape(item))));

    return box;
  }

  // How many of the newest photos a row holds, from the card's width.
  const rowHolds = width => (width ? Math.max(2, Math.min(6, Math.round(width / TILE_PX))) : 4);

  // One photo as a square cover.
  function cover(item) {
    const { el } = parts();
    const anchor = link(el("a", "dashboard-home-jukebox-item"), target(item));
    const box = el("div", "dashboard-home-jukebox-cover");

    if (item.image) box.appendChild(picture(item));

    anchor.appendChild(box);
    anchor.title = String(item.title || "");
    anchor.setAttribute("aria-label", anchor.title || "Open photo");

    return anchor;
  }

  const listOf = (items, more) => ({
    items, cover, words: item => [String(item.title || ""), String(item.takenAt || "").slice(0, 4)],
    rowClass: "dashboard-home-jukebox-row", present: album, pages: dayPages, ...more
  });

  // "On this day" is all this person has turned on, and today has no photo: the card has nothing to show.
  function emptyToday() {
    const prefs = window.dashboardHomePrefs;
    const lit = prefs.categories("photos").map(([category]) => category)
      .filter(category => prefs.list("photos", category).on);

    if (prefs.now("photos")) lit.push(prefs.pres("photos"));

    return !data.items.length && lit.length > 0 && lit.every(category => category === "now");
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

    if (emptyToday()) {
      section.hidden = true;
      return;
    }

    if (section.hidden && window.dashboardFadeIn) window.dashboardFadeIn(section);

    section.hidden = false;

    if (!ui || ui.section !== section) {
      const { el } = parts();

      ui = { section, body: el("div", "dashboard-home-library-body"), signature: "", results: null };
      section.replaceChildren(ui.body);

      // A card that changes width changes how many photos fit; no polling.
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

    window.dashboardCardSections.draw("photos", ui, {
      head,
      redraw: () => render(section),
      lists: {
        now: listOf(data.items, { labels: ["Previous page", "Next page"] }),
        added: listOf(data.added, {
          strip, per: rowHolds, labels: ["Previous new photos", "Next new photos"]
        }),
        ...window.dashboardCardSections.more("photos", data,
          items => listOf(items, { labels: ["Previous page", "Next page"] }))
      }
    });
  }

  function refresh() {
    const live = document.querySelector("[data-home-photos-shelf]");

    if (live) render(live);
  }

  takeBootstrap();

  window.syncDashboardHomePhotosShelf = function (home) {
    const section = home && home.querySelector("[data-home-photos-shelf]");

    if (!section) return;

    render(section);
    load().then(refresh);
  };
})();
