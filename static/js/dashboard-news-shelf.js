// Home-page News card. Reads KotiBot's own /api/rss routes only; the browser
// never contacts a feed host. Feed text is untrusted, so every node is built
// with textContent and links are limited to http(s).
//
// One newest-first stream from every feed, shown a page of two-line entries (3, 6, 9 or 12, picked in the
// title row's menu) at a time and turned with the chevrons at the card's sides. It loads a few rows at
// a time as the pages are turned, and the search in the title row searches the whole stream, not just what has
// loaded. Each row starts with the favicon of the site the item links to (served
// by KotiBot, never fetched by the browser) and ends with a small icon for what
// the item is (article, video or audio). Hidden and saved articles are not
// managed here; KotiBot's per-user routes for them wait for the RSS page.
(function () {
  const REFRESH_MS = 5 * 60 * 1000;
  const BATCH = 10;
  // Rows to a page until this person picks one in the title menu.
  const PAGE_DEFAULT = 6;
  const SEARCH_MS = 250;
  // A site icon the server had not fetched yet is asked for again, twice.
  const ICON_RETRY_MS = [4000, 20000];
  const KINDS = {
    article: { label: "Article", icon: "koti-fa-file-lines" },
    video: { label: "Video", icon: "koti-fa-circle-play" },
    audio: { label: "Audio", icon: "koti-fa-music" }
  };

  let items = null;
  let loadedAt = 0;
  let inFlight = null;
  let query = "";
  let ui = null;
  let pager = null;
  let listSignature = "";
  let rowCache = new Map();
  // False until the first page (from the HTML or from the server) has arrived.
  let loaded = false;
  // Rows that appear after the page is up fade in; rows drawn from the HTML do not.
  let animateRows = true;
  let hasMore = false;
  let loadingMore = false;
  let feedToken = 0;
  let searchTimer = 0;
  let search = null;
  // The rows the list was last laid out for, so a new choice starts again from the first page.
  let rowsShown = 0;

  const perPage = () => (window.dashboardHomePrefs && window.dashboardHomePrefs.feedRows && window.dashboardHomePrefs.feedRows()) || PAGE_DEFAULT;

  function applyFeed(data) {
    loaded = true;
    items = data && Array.isArray(data.items) ? data.items : null;
    hasMore = Boolean(data && data.has_more);
  }

  // The server puts the first page in the HTML (from its cache, never waiting on a
  // feed), so the card is drawn complete on the first frame with nothing to fetch.
  function takeBootstrap() {
    const boot = window.KOTIBOT_NEWS_BOOTSTRAP;

    window.KOTIBOT_NEWS_BOOTSTRAP = null;

    if (!boot || boot.ready !== true || !Array.isArray(boot.items)) return;

    applyFeed(boot);
    loadedAt = Date.now();
    animateRows = false;
  }

  function fadeIn(node) {
    if (typeof window.dashboardFadeIn === "function") window.dashboardFadeIn(node);
  }

  function feedUrl(limit, offset) {
    const text = query.trim();

    return `/api/rss/items?limit=${limit}&offset=${offset}${text ? `&q=${encodeURIComponent(text)}` : ""}`;
  }

  // Loads the first batch, or reloads as many rows as are already loaded so a
  // refresh does not throw away how far the person has paged.
  function load() {
    if (inFlight) return inFlight;

    if (loadedAt && Date.now() - loadedAt < REFRESH_MS) {
      return Promise.resolve();
    }

    const token = ++feedToken;

    inFlight = fetch(feedUrl(Math.max(BATCH, items ? items.length : 0), 0), {
      cache: "no-store",
      credentials: "same-origin"
    })
      .then(res => (res.ok ? res.json() : null))
      .then(data => {
        if (token === feedToken) applyFeed(data);
      })
      .catch(() => {
        if (token === feedToken) items = null;
      })
      .finally(() => {
        loaded = true;
        loadedAt = Date.now();
        inFlight = null;
      });

    return inFlight;
  }

  // The next batch, asked for as the last loaded page comes up.
  function loadMore() {
    if (!hasMore || loadingMore || !items) return;

    const token = feedToken;

    loadingMore = true;
    renderList();

    send(feedUrl(BATCH, items.length)).then(result => {
      loadingMore = false;

      if (token !== feedToken) {
        renderList();
        return;
      }

      if (result.ok && Array.isArray(result.data.items)) {
        const known = new Set(items.map(row => row.id));

        items = items.concat(result.data.items.filter(row => !known.has(row.id)));
        hasMore = Boolean(result.data.has_more) && result.data.items.length > 0;
      } else {
        hasMore = false;
      }

      renderList();

      fillAhead();
    });
  }

  // A page of 12 needs more than one batch of 10 ready behind it, so the next batch is asked for until
  // two pages are in hand (or there is no more).
  function fillAhead() {
    if (items && pager && pager.runningOut(items.length)) loadMore();
  }

  // A search starts the stream again from the top, on the server.
  function searchFeed() {
    const token = ++feedToken;

    if (pager) pager.reset();
    loadingMore = false;

    send(feedUrl(BATCH, 0)).then(result => {
      if (token !== feedToken) return;

      if (result.ok) applyFeed(result.data);

      loadedAt = Date.now();
      refresh();
    });
  }

  function send(url) {
    const call = typeof window.dashboardFetch === "function" ? window.dashboardFetch : fetch;

    return call(url, { cache: "no-store", credentials: "same-origin" })
      .then(res => res.json().catch(() => ({})).then(data => ({ ok: res.ok && data.ok !== false, data })))
      .catch(() => ({ ok: false, data: {} }));
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);

    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;

    return node;
  }

  function icon(name, className) {
    const node = el("span", `koti-icon koti-fa-${name}${className ? ` ${className}` : ""}`);

    node.setAttribute("aria-hidden", "true");

    return node;
  }

  function age(iso) {
    const then = Date.parse(iso);

    if (!Number.isFinite(then)) return "";

    const minutes = Math.max(0, Math.round((Date.now() - then) / 60000));

    if (minutes < 60) return `${Math.max(1, minutes)}m`;
    if (minutes < 1440) return `${Math.floor(minutes / 60)}h`;

    return `${Math.floor(minutes / 1440)}d`;
  }

  function safeLink(value) {
    try {
      const url = new URL(String(value || ""));

      return url.protocol === "https:" || url.protocol === "http:" ? url.href : "";
    } catch (err) {
      return "";
    }
  }

  function subtitle(item) {
    const minutes = Number(item.minutes);

    return [
      item.feed,
      item.kind !== "article" && Number.isFinite(minutes) && minutes > 0 ? `${minutes} min` : "",
      age(item.published)
    ].filter(Boolean).join(" · ");
  }

  // Only KotiBot's own icon route is ever used as an image source.
  function safeIcon(value) {
    return typeof value === "string" && /^\/api\/rss\/icon\/[a-z0-9.-]+$/.test(value) ? value : "";
  }

  function globe() {
    const tile = el("span", "dashboard-home-news-favicon is-fallback");

    tile.appendChild(el("span", "koti-icon koti-fa-globe"));

    return tile;
  }

  // A picture that is not in the browser's memory yet starts transparent and fades in
  // when it arrives; one that is already there shows at once.
  function settleIcon(img) {
    if (img.complete) return;

    img.className += " is-pending";
    img.addEventListener("load", () => {
      img.className = img.className.replace(/\s*is-pending/, "");
    });
  }

  function retryIcon(tile, src, attempt) {
    if (attempt >= ICON_RETRY_MS.length) return;

    setTimeout(() => {
      if (tile.isConnected === false) return;

      const img = el("img", "dashboard-home-news-favicon is-pending");

      img.alt = "";
      img.decoding = "async";
      img.dataset.iconSrc = src;
      // The picture is swapped in only once it has loaded, then fades in.
      img.addEventListener("load", () => {
        tile.replaceWith(img);
        setTimeout(() => {
          img.className = img.className.replace(/\s*is-pending/, "");
        }, 20);
      });
      img.addEventListener("error", () => retryIcon(tile, src, attempt + 1));
      img.src = src;
    }, ICON_RETRY_MS[attempt]);
  }

  function favicon(item) {
    const src = safeIcon(item.icon);

    if (!src) return globe();

    const img = el("img", "dashboard-home-news-favicon");

    img.dataset.iconSrc = src;
    img.src = src;
    img.alt = "";
    img.loading = "lazy";
    img.decoding = "async";
    settleIcon(img);
    img.addEventListener("error", () => {
      const tile = globe();

      tile.dataset.iconSrc = src;
      img.replaceWith(tile);
      retryIcon(tile, src, 0);
    });

    return img;
  }

  // --- rows ----------------------------------------------------------------

  function row(item, previous) {
    const href = safeLink(item.link);
    const wrap = el("div", "dashboard-home-news-row");
    // The whole story is the link. The row around it stays put while the link lifts.
    const hit = el(href ? "a" : "div", "dashboard-home-news-hit");
    const body = el("div", "dashboard-home-news-body");
    const headline = el("span", "dashboard-home-news-title", item.title);
    // The section-head row centres the icon against the text; the subtitle class keeps the text green.
    const line = el("div", "dashboard-home-section-head");
    const kind = KINDS[item.kind] || KINDS.article;
    const kindIcon = el("span", `koti-icon dashboard-home-news-kind ${kind.icon}`);

    wrap.setAttribute("role", "listitem");

    if (href) {
      hit.href = href;
      hit.target = "_blank";
      hit.rel = "noopener noreferrer";
    }

    kindIcon.title = kind.label;
    kindIcon.setAttribute("role", "img");
    kindIcon.setAttribute("aria-label", kind.label);
    line.appendChild(el("span", "dashboard-home-subtitle", subtitle(item)));
    line.appendChild(kindIcon);

    body.appendChild(headline);
    body.appendChild(line);

    // An unchanged icon stays the same element, so a refresh never reloads or blinks it.
    const kept = previous && previous.children && previous.children[0] && previous.children[0].children[0];

    hit.appendChild(kept && (kept.dataset.iconSrc || "") === safeIcon(item.icon) ? kept : favicon(item));
    hit.appendChild(body);
    wrap.appendChild(hit);

    return wrap;
  }

  // Rows are kept per item: a refresh rebuilds only the rows whose content changed.
  function rowFor(item, cache) {
    const signature = JSON.stringify([item, subtitle(item)]);
    const known = rowCache.get(item.id);
    const node = known && known.signature === signature ? known.node : row(item, known && known.node);

    if (!known && animateRows) fadeIn(node);

    cache.set(item.id, { signature, node });

    return node;
  }

  function syncChildren(parent, nodes) {
    if (!parent.insertBefore) {
      parent.replaceChildren(...nodes);
      return;
    }

    const wanted = new Set(nodes);

    Array.from(parent.children).forEach(child => {
      if (!wanted.has(child)) parent.removeChild(child);
    });
    nodes.forEach((node, index) => {
      if (parent.children[index] !== node) parent.insertBefore(node, parent.children[index] || null);
    });
  }

  function renderList() {
    if (!ui) return;

    if (rowsShown !== perPage()) {
      rowsShown = perPage();
      pager.reset();
      ui.list.style.setProperty("--news-rows", String(rowsShown));
      listSignature = "";
    }

    const shown = items || [];
    const page = pager.page(shown, hasMore);
    const signature = JSON.stringify([query, loadingMore, pager.start(), shown]);

    if (signature === listSignature) return;

    listSignature = signature;
    // Rows on other pages are kept, so turning back does not rebuild them.
    const cache = new Map(shown.filter(item => rowCache.has(item.id)).map(item => [item.id, rowCache.get(item.id)]));
    const empty = query.trim() ? "No matches" : "";
    const nodes = page.length
      ? page.map(item => rowFor(item, cache))
      : [el("p", "dashboard-home-news-empty", loadingMore ? "Loading more…" : empty)];

    rowCache = cache;
    syncChildren(ui.list, nodes);

    if (loaded) animateRows = true;
  }

  function turn() {
    renderList();

    if (items && pager.runningOut(items.length)) loadMore();
  }

  function changeQuery(text) {
    query = text;
    if (pager) pager.reset();
    clearTimeout(searchTimer);
    searchTimer = setTimeout(searchFeed, SEARCH_MS);
  }

  // The card is built once per section element: the title row with its search, and the list.
  function build(section) {
    const list = el("div", "dashboard-home-news-list");

    // Card title, in the same format as Documents and Now playing.
    const head = el("div", "dashboard-home-nowplaying-head");
    const brand = el("div", "dashboard-home-nowplaying-brand");

    brand.appendChild(el("span", "koti-icon koti-fa-rss dashboard-home-mode-icon"));
    brand.appendChild(el("h2", "dashboard-home-nowplaying-title", "Feed"));
    head.appendChild(brand);
    search = search || window.createDashboardCardSearch({ label: "Search feed", onInput: changeQuery });
    // The title row's search and its three dots (the rows to a page).
    if (window.attachDashboardCardTools) window.attachDashboardCardTools("feed", head, search);
    else search.attach(head);

    list.setAttribute("role", "list");
    list.style.setProperty("--news-rows", String(perPage()));
    pager = pager || window.createDashboardCardPager({ size: perPage, onTurn: turn });

    section.replaceChildren(head, list);
    pager.attach(section);
    ui = { section, list };
    rowsShown = 0;
    listSignature = "";
    rowCache = new Map();
    section.dataset.newsBuilt = "1";
  }

  function render(section) {
    if (!loaded) {
      // Nothing has arrived yet: the card is drawn at its final size, empty, so the
      // page does not move when the stories come in.
      section.hidden = false;

      if (!ui || ui.section !== section || !section.dataset.newsBuilt) build(section);

      return;
    }

    // Nothing to read, and nothing being searched for: no card.
    if ((!items || !items.length) && !query.trim()) {
      section.hidden = true;
      section.replaceChildren();
      delete section.dataset.newsBuilt;
      ui = null;
      return;
    }

    section.hidden = false;

    if (!ui || ui.section !== section || !section.dataset.newsBuilt) build(section);

    renderList();
    fillAhead();
  }

  function refresh() {
    const live = document.querySelector("[data-home-news-shelf]");

    if (live) render(live);
  }

  takeBootstrap();

  window.syncDashboardHomeNewsShelf = function (home) {
    const section = home && home.querySelector("[data-home-news-shelf]");

    if (!section) return;

    render(section);

    load().then(refresh);
  };

  // Called after the feed list changes so the card does not wait for the timer.
  window.refreshDashboardHomeNewsShelf = function () {
    loadedAt = 0;

    const live = document.querySelector("[data-home-news-shelf]");

    if (live) window.syncDashboardHomeNewsShelf(live.closest(".dashboard-home"));
  };
})();
