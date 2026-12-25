// Home-page Library card. Reads KotiBot's own /api/shelves/calibre routes only;
// the browser never holds a Calibre-Web sign-in. KotiBot asks Calibre-Web as the
// signed-in person, so each person sees only their own books. Book text is
// untrusted, so every node is built with textContent and links from numeric ids.
//
// Opening a cover or a search result adds that book to "Reading".
// Under the title row: the current book from the person's "Reading" shelf (cover,
// name, Read, Remove), then "Recently added", four or more covers to a page. Each
// row has its own page chevrons. Search is in the title row and shows its results in
// the card.
// The card comes in the HTML (window.KOTIBOT_LIBRARY_BOOTSTRAP) when cached.
(function () {
  const REFRESH_MS = 30000;
  const SEARCH_MS = 400;
  // The results area is never shorter than this, in pixels.
  const RESULTS_MIN_PX = 240;
  const API = "/api/shelves/calibre";
  const FORMATS = /^(epub|kepub|pdf|cbz|cbr|cbt|djvu|txt)$/;

  let data = null;
  let loaded = false;
  let loadedAt = 0;
  let inFlight = null;
  let loadedFor = "";
  let ui = null;
  let search = null;
  let query = "";
  // What the last finished search found: books, or null before one and after a failure.
  let found = null;
  let foundFor = "";
  let searching = false;
  let searchTimer = 0;

  const parts = () => window.dashboardShelfParts;
  function usable(reply) {
    return Boolean(reply && reply.available === true
      && Array.isArray(reply.reading) && Array.isArray(reply.added));
  }

  function takeBootstrap() {
    const boot = window.KOTIBOT_LIBRARY_BOOTSTRAP;

    window.KOTIBOT_LIBRARY_BOOTSTRAP = null;

    if (!boot || boot.ready !== true) return;

    loaded = true;
    loadedAt = Date.now();
    data = usable(boot) ? boot : null;
  }

  function load() {
    const asked = window.dashboardCardSections.query("library");

    // A category just turned on is read now, after any read already on its way.
    if (inFlight) return asked === loadedFor ? inFlight : inFlight.then(load);

    if (loadedAt && asked === loadedFor && Date.now() - loadedAt < REFRESH_MS) return Promise.resolve();

    loadedFor = asked;
    inFlight = fetch(`${API}/card${asked}`, { cache: "no-store", credentials: "same-origin" })
      .then(res => (res.ok ? res.json() : null))
      .catch(() => null)
      .then(reply => {
        // A refresh that fails keeps what is showing; "no card for you" clears it.
        if (usable(reply)) data = reply;
        else if (reply && reply.available === false && reply.reason !== "unavailable") data = null;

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

  const libraryUrl = path => window.dashboardServiceUrl("library", path);

  // Calibre-Web's reader for a format it opens, else the book's own page; a shelf's page for a shelf.
  function bookUrl(book) {
    const id = Number(book.id);

    if (book.kind === "shelf") return libraryUrl(`/shelf/${id}`);

    return libraryUrl(FORMATS.test(book.format) ? `/read/${id}/${book.format}` : `/book/${id}`);
  }

  function art(book, className, tag = "div") {
    const { el } = parts();
    const box = el(tag, className);
    const initial = el("span", "dashboard-home-media-initial", String(book.title || "?").charAt(0).toUpperCase());

    initial.setAttribute("aria-hidden", "true");
    box.appendChild(initial);

    if (book.cover) {
      const img = el("img", "dashboard-home-media-image");

      img.alt = "";
      img.loading = "lazy";
      img.decoding = "async";
      img.addEventListener("error", () => img.remove());
      // The first letter stands in only until the cover has loaded.
      img.addEventListener("load", () => initial.remove());
      img.src = book.cover;
      box.appendChild(img);
    }

    return box;
  }

  // The title row every card has: icon, "Library", search. It sits above the contents, never beside a cover.
  function head() {
    const { row, brand } = window.dashboardCardHeader({ title: "Library", icon: "koti-fa-landmark", linked: true });

    link(brand, libraryUrl("/"));
    brand.title = "Open Library";
    brand.setAttribute("aria-label", "Open Library");
    search = search || window.createDashboardCardSearch({
      label: "Search books", onInput: changeQuery, onSubmit: runSearch, onToggle: refresh
    });
    window.attachDashboardCardTools("library", row, search);

    return row;
  }

  function changeQuery(text) {
    query = String(text || "").trim();
    clearTimeout(searchTimer);

    if (!query) {
      found = null;
      foundFor = "";
      refresh();
      return;
    }

    searchTimer = setTimeout(runSearch, SEARCH_MS);
    refresh();
  }

  // One search at a time, so typing never stacks up requests on the server.
  function runSearch() {
    const wanted = query;

    clearTimeout(searchTimer);

    if (!wanted || searching) return;

    searching = true;
    fetch(`${API}/search?q=${encodeURIComponent(wanted)}`, { cache: "no-store", credentials: "same-origin" })
      .then(res => (res.ok ? res.json() : null))
      .catch(() => null)
      .then(reply => {
        searching = false;

        if (!query) return;

        found = reply && reply.available === true && Array.isArray(reply.books) ? reply.books : null;
        foundFor = wanted;
        refresh();

        if (query !== wanted) runSearch();
      });
  }

  // One change to a book on the server: true when it was done.
  function post(book, what) {
    const send = typeof window.dashboardFetch === "function"
      ? window.dashboardFetch
      : (url, options) => fetch(url, { credentials: "same-origin", ...options });

    return send(`${API}/books/${Number(book.id)}/${what}`, { method: "POST" })
      .then(res => !!(res && res.ok))
      .catch(() => false);
  }

  // A book opened from the card joins the Reading shelf and becomes the one showing.
  function startReading(book) {
    return post(book, "reading").then(ok => {
      if (!ok) return undefined;

      // The book just opened is the one the Reading presentation shows next.
      if (ui) ui.shown = String(book.id);
      loadedAt = 0;

      return load().then(refresh);
    });
  }

  function act(book, what, button) {
    button.disabled = true;

    return post(book, what)
      .then(ok => {
        loadedAt = 0;

        return load().then(() => {
          // A failed action rebuilds the buttons, so they can be pressed again.
          if (!ok && ui) ui.signature = "";
          refresh();
        });
      });
  }

  // One book large. A book on the Reading shelf can be taken off it; reading any other puts it there.
  function current(book, reading) {
    const { el, control } = parts();
    const shelf = book.kind === "shelf";
    const read = link(shelf ? control("a", "folder", "Open", "is-primary")
      : control("a", "book-open", "Read", "is-primary"), bookUrl(book));
    const controls = [read];

    if (reading) {
      const remove = control("button", "xmark", "Remove");

      remove.addEventListener("click", () => act(book, "remove", remove));
      controls.push(remove);
    } else if (!shelf) {
      read.addEventListener("click", () => startReading(book));
    }

    return window.dashboardNowPlaying({
      art: art(book, "dashboard-home-nowplaying-poster"), thumb: "left", title: book.title,
      body: [el("div", "dashboard-home-nowplaying-meta",
        [book.author, String(book.format || "").toUpperCase()].filter(Boolean).join(" · "))],
      controls
    }).root;
  }

  // A cover that opens the book in Calibre-Web's reader and adds it to Reading.
  function cover(book) {
    const anchor = link(art(book, "dashboard-home-library-cover", "a"), bookUrl(book));

    // The link itself still opens as usual; the shelf is updated alongside it.
    if (book.kind !== "shelf") anchor.addEventListener("click", () => startReading(book));
    anchor.title = [book.title, book.author].filter(Boolean).join(" · ");
    anchor.setAttribute("aria-label", anchor.title);

    return anchor;
  }

  function result(book) {
    const { el } = parts();
    const item = el("div", "dashboard-home-library-result");

    item.append(cover(book), el("span", "dashboard-home-library-result-title", book.title));

    return item;
  }

  function resultsMessage() {
    if (!query) return "Type a title or author";
    if (!foundFor) return "Searching…";
    if (!found) return "Search is unavailable";

    return found.length ? "" : "No matches";
  }

  // The title row and the results area are built once per search, so the field
  // keeps its focus while results come and go.
  function renderSearch() {
    const { el } = parts();

    if (!ui.results) {
      // The results take the room the card already had, so nothing below moves.
      const height = Number(ui.body.offsetHeight) || 0;
      const results = el("div", "dashboard-home-library-results");
      const row = head();

      if (height) results.style.blockSize = `${Math.max(height - 60, RESULTS_MIN_PX)}px`;

      results.setAttribute("aria-live", "polite");
      ui.results = results;
      ui.signature = "";
      ui.body.replaceChildren(row, results);
    }

    const message = resultsMessage();
    const signature = JSON.stringify(["search", message, message ? [] : found]);

    if (ui.signature === signature) return;

    ui.signature = signature;
    ui.results.replaceChildren(...(message
      ? [el("p", "dashboard-home-news-empty", message)]
      : found.map(result)));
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
      if (typeof ResizeObserver === "function") new ResizeObserver(refresh).observe(ui.body);
    }

    if (search && search.isOpen()) {
      ui.head = null;
      renderSearch();
      return;
    }

    if (ui.results) {
      ui.results = null;
      ui.signature = "";
    }

    const one = (list, reading, labels) => ({
      items: list, present: book => current(book, reading), cover, words: book => [book.title, book.author], labels
    });

    window.dashboardCardSections.draw("library", ui, {
      head,
      redraw: refresh,
      lists: {
        now: one(data.reading, true, ["Previous book", "Next book"]),
        added: one(data.added, false, ["Previous new books", "Next new books"]),
        ...window.dashboardCardSections.more("library", data, books => one(books, false, ["Previous page", "Next page"]))
      }
    });
  }

  function refresh() {
    const live = document.querySelector("[data-home-library-shelf]");

    if (live) render(live);
  }

  takeBootstrap();

  window.syncDashboardHomeLibraryShelf = function (home) {
    const section = home && home.querySelector("[data-home-library-shelf]");

    if (!section) return;

    render(section);
    load().then(refresh);
  };
})();
