// Home-page Documents card. Reads KotiBot's own /api/shelves/paperless route
// only; the browser never talks to Paperless and never holds a Paperless token.
// KotiBot asks Paperless as the signed-in person, so each person sees only their
// own documents. Document text is untrusted, so every node is built with
// textContent and links are built here from numeric ids.
//
// The first page comes in the HTML (window.KOTIBOT_DOCS_BOOTSTRAP), so the card
// is drawn on the first frame. Without it the card is blocked out at its final
// size and the files fade in.
(function () {
  const REFRESH_MS = 60 * 1000;
  // Enough for the first few pages of the widest card on the first frame.
  const BATCH = 50;
  // Three rows of four, until the card has a width to measure.
  const PAGE = 12;
  const SEARCH_MS = 250;
  // Font Awesome icon per file extension; style.css colours them by kind. Anything else gets the blank page.
  const ICONS = new Map(Object.entries({
    "file-pdf": "pdf",
    "file-word": "doc docx odt rtf",
    "file-excel": "ods xls xlsx",
    "file-csv": "csv",
    "file-powerpoint": "ppt pptx",
    "file-image": "gif heic jpeg jpg png tif tiff webp",
    "file-zipper": "zip",
    "file-lines": "md txt",
    "file-code": "html xml"
  }).flatMap(([name, extensions]) => extensions.split(" ").map(extension => [extension, name])));

  let items = null;
  let loaded = false;
  let available = true;
  let animateRows = true;
  let query = "";
  let hasMore = false;
  let linkBase = "";
  let loadingMore = false;
  let loadedAt = 0;
  let inFlight = null;
  let token = 0;
  let ui = null;
  let listSignature = "";
  let rowCache = new Map();
  let pager = null;
  let searchTimer = 0;
  let search = null;

  function el(tag, className, text) {
    const node = document.createElement(tag);

    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;

    return node;
  }

  function icon(name, extra) {
    return el("span", `koti-icon koti-fa-${name}${extra ? ` ${extra}` : ""}`);
  }

  function fadeIn(node) {
    if (typeof window.dashboardFadeIn === "function") window.dashboardFadeIn(node);
  }

  function age(value) {
    const then = Date.parse(value);

    if (!Number.isFinite(then)) return "";

    const minutes = Math.max(0, Math.round((Date.now() - then) / 60000));

    if (minutes < 2) return "just now";
    if (minutes < 60) return `${minutes} min ago`;
    if (minutes < 60 * 24) return `${Math.round(minutes / 60)} h ago`;

    return `${Math.round(minutes / 1440)} d ago`;
  }

  // The newest of the document's three dates.
  function newest(item) {
    return [item.created, item.added, item.modified]
      .filter(value => Number.isFinite(Date.parse(value)))
      .sort((a, b) => Date.parse(b) - Date.parse(a))[0] || "";
  }

  function details(item) {
    return [item.title, item.correspondent, item.type, age(newest(item))].filter(Boolean).join(" · ");
  }

  function paperlessUrl(path) {
    // On kotibot.lan or kotibot.app the link follows the domain this page was opened on. Elsewhere (an IP address)
    // it uses the address the server was told people use (KOTIBOT_PAPERLESS_PUBLIC_URL), else host:port.
    if (linkBase && !window.dashboardServiceOnKotibotDomain()) return `${linkBase}${path}`;

    return window.dashboardServiceUrl("documents", path);
  }

  // --- data ------------------------------------------------------------------

  function apply(data) {
    loaded = true;

    if (!data || data.available !== true || !Array.isArray(data.items)) {
      // Keep what is showing when a refresh fails; hide the card only when there is nothing.
      if (!items) available = Boolean(data && data.available === true);

      return;
    }

    available = true;
    items = data.items;
    hasMore = Boolean(data.has_more);
    linkBase = /^https?:\/\/[^\s]+$/.test(String(data.link_base || "")) ? String(data.link_base).replace(/\/+$/, "") : "";
  }

  function takeBootstrap() {
    const boot = window.KOTIBOT_DOCS_BOOTSTRAP;

    window.KOTIBOT_DOCS_BOOTSTRAP = null;

    if (!boot || boot.ready !== true) return;

    if (boot.available !== true) {
      loaded = true;
      available = false;
      loadedAt = Date.now();
      return;
    }

    apply(boot);
    loadedAt = Date.now();
    animateRows = false;
  }

  function url(limit, offset) {
    const text = query.trim();

    return `/api/shelves/paperless/documents?limit=${limit}&offset=${offset}${text ? `&q=${encodeURIComponent(text)}` : ""}`;
  }

  function fetchPage(limit, offset) {
    return fetch(url(limit, offset), { cache: "no-store", credentials: "same-origin" })
      .then(res => (res.ok ? res.json() : null))
      .catch(() => null);
  }

  // Loads the first batch, or reloads as many files as are already loaded.
  function load(force) {
    if (inFlight) return inFlight;

    if (!force && loadedAt && Date.now() - loadedAt < REFRESH_MS) return Promise.resolve();

    const mine = ++token;

    inFlight = fetchPage(Math.max(BATCH, items ? items.length : 0), 0)
      .then(data => {
        if (mine === token) apply(data);
      })
      .finally(() => {
        loaded = true;
        loadedAt = Date.now();
        inFlight = null;
      });

    return inFlight;
  }

  function loadMore() {
    if (!hasMore || loadingMore || !items) return;

    const mine = token;

    loadingMore = true;
    renderList();

    fetchPage(BATCH, items.length).then(data => {
      loadingMore = false;

      if (mine === token && data && data.available === true && Array.isArray(data.items)) {
        const known = new Set(items.map(row => row.id));

        items = items.concat(data.items.filter(row => !known.has(row.id)));
        hasMore = Boolean(data.has_more) && data.items.length > 0;
      } else {
        hasMore = false;
      }

      renderList();
    });
  }

  function reload() {
    items = null;
    hasMore = false;
    loadedAt = 0;
    if (pager) pager.reset();
    listSignature = "";
    token += 1;
    inFlight = null;
    renderList();

    load(true).then(renderList);
  }

  // --- view ------------------------------------------------------------------

  function fileIcon(item) {
    const name = ICONS.get(item.extension);
    const picture = el("span", `koti-icon koti-fa-${name || "file"} dashboard-home-docs-icon`);

    picture.setAttribute("role", "img");
    picture.setAttribute("aria-label", name ? `${item.extension.toUpperCase()} file` : "File");

    return picture;
  }

  function fileLink(item, className) {
    const link = el("a", className);

    link.href = paperlessUrl(`/documents/${Number(item.id)}/details`);
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    link.title = details(item);

    return link;
  }

  function tile(item, previous) {
    const wrap = fileLink(item, "dashboard-home-docs-tile");
    const old = previous && previous.dataset.extension === String(item.extension || "") && previous.children[0];

    wrap.setAttribute("role", "listitem");
    wrap.dataset.extension = String(item.extension || "");
    wrap.appendChild(old || fileIcon(item));
    const name = el("span", "dashboard-home-docs-name", item.title);

    wrap.appendChild(name);
    window.dashboardRowTemplate.fade?.(name, { lines: 2 });

    return wrap;
  }

  // The same file as a house, from the shared beehive: its page is the art, its name fills both label lines.
  function house(item) {
    const link = fileLink(item, "dashboard-home-docs-cover");
    const name = el("span", "dashboard-home-jukebox-name dashboard-home-jukebox-by dashboard-home-docs-name", item.title);

    link.setAttribute("aria-label", item.title);
    link.appendChild(fileIcon(item));
    window.dashboardRowTemplate.fade?.(name, { lines: 2 });

    const box = window.dashboardCardSections.hiveTile(link, [name]);

    box.setAttribute("role", "listitem");

    return box;
  }

  function tileFor(item, cache) {
    const signature = JSON.stringify([item, details(item), beehive()]);
    const known = rowCache.get(item.id);
    const node = known && known.signature === signature ? known.node
      : beehive() ? house(item) : tile(item, known && known.node);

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

  function emptyText() {
    return query.trim() ? "No matches" : "No documents yet";
  }

  function renderList() {
    if (!ui) return;

    applyRows();

    const shown = items || [];
    const page = pager.page(shown, hasMore);
    const hive = beehive();
    const signature = JSON.stringify([query, loadingMore, pager.start(), page.length, shown, hive && hiveSizes()]);

    if (signature === listSignature) return;

    listSignature = signature;

    // Files on other pages are kept, so turning back does not rebuild them.
    const cache = new Map(shown.filter(item => rowCache.has(item.id)).map(item => [item.id, rowCache.get(item.id)]));
    const nodes = page.length
      ? page.map(item => tileFor(item, cache))
      : [el("p", "dashboard-home-news-empty", loadingMore ? "Loading more…" : items ? emptyText() : "")];

    rowCache = cache;
    ui.list.className = `dashboard-home-row-grid dashboard-home-docs-grid${hive ? " is-hive" : ""}`;

    if (hive && page.length) {
      syncChildren(ui.list, [hiveRows(nodes)]);
    } else {
      syncChildren(ui.list, nodes);
    }

    if (loaded) animateRows = true;
  }

  // A count picked from the card's menu replaces the one style.css chooses by width.
  function applyRows() {
    const chosen = window.dashboardHomePrefs?.documentRows?.();

    if (chosen) ui.list.style?.setProperty("--docs-rows", String(chosen));
    else ui.list.style?.removeProperty("--docs-rows");
  }

  function rowsShown() {
    return (ui && parseInt(window.getComputedStyle?.(ui.list).getPropertyValue("--docs-rows"), 10)) || 2;
  }

  const beehive = () => window.dashboardHomePrefs?.documentView?.() === "beehive";

  // How many houses each row of a beehive holds, from the card's width and its rows.
  function hiveSizes() {
    const per = (ui.list.clientWidth && window.dashboardShelfParts?.coversFit(ui.list.clientWidth)) || 4;

    return window.dashboardCardSections.lineSizes("beehive", rowsShown(), per);
  }

  // The files as the shared beehive.
  function hiveRows(nodes) {
    const sizes = hiveSizes();
    const comb = el("div", "dashboard-home-rows is-beehive");

    for (let line = 0, from = 0; line < sizes.length && from < nodes.length; from += sizes[line], line += 1) {
      comb.appendChild(window.dashboardCardSections.hiveRow(
        nodes.slice(from, from + sizes[line]), line, sizes[0], sizes[line]));
    }

    return comb;
  }

  // The columns and rows the card's width gives the grid.
  function perPage() {
    if (!ui || !ui.list.clientWidth) return PAGE;

    if (beehive()) return hiveSizes().reduce((sum, count) => sum + count, 0);

    const style = window.getComputedStyle(ui.list);
    const columns = style.gridTemplateColumns.split(" ").filter(width => parseFloat(width) > 0).length;

    return columns * (parseInt(style.getPropertyValue("--docs-rows"), 10) || 2) || PAGE;
  }

  function turn() {
    renderList();

    if (items && pager.runningOut(items.length)) loadMore();
  }

  function changeQuery(text) {
    query = text;
    clearTimeout(searchTimer);
    searchTimer = setTimeout(reload, SEARCH_MS);
  }

  function build(section) {
    const list = el("div", "dashboard-home-row-grid dashboard-home-docs-grid");
    // The Documents icon (the one the footer uses), linking to Paperless.
    const { row: head, brand } = window.dashboardCardHeader({ title: "Documents", linked: true });
    brand.href = paperlessUrl("/documents");
    brand.target = "_blank";
    brand.rel = "noopener noreferrer";
    brand.title = "Open Paperless";
    search = search || window.createDashboardCardSearch({ label: "Search documents", onInput: changeQuery });
    // Search, and the three dots whose menu picks the rows.
    if (window.attachDashboardCardTools) window.attachDashboardCardTools("documents", head, search, rowsShown);
    else search.attach(head);

    list.setAttribute("role", "list");
    pager = pager || window.createDashboardCardPager({ size: perPage, onTurn: turn });

    section.replaceChildren(head, list);
    pager.attach(section);
    ui = { section, list };
    listSignature = "";
    rowCache = new Map();
    section.dataset.docsBuilt = "1";

    // A new width can change how many files fit a page.
    if (window.ResizeObserver) new window.ResizeObserver(() => renderList()).observe(list);
  }

  function render(section) {
    if (loaded && !available && !items) {
      section.hidden = true;
      section.replaceChildren();
      delete section.dataset.docsBuilt;
      ui = null;
      return;
    }

    section.hidden = false;

    if (!ui || ui.section !== section || !section.dataset.docsBuilt) build(section);

    if (!loaded) return;

    renderList();
  }

  takeBootstrap();

  window.syncDashboardHomeDocumentsShelf = function (home) {
    const section = home && home.querySelector("[data-home-docs-shelf]");

    if (!section) return;

    render(section);

    load().then(() => {
      const live = document.querySelector("[data-home-docs-shelf]");

      if (live) render(live);
    });
  };
})();
