// Home-page Library card. Reads KotiBot's own /api/shelves/calibre routes only;
// the browser never holds a Calibre-Web sign-in. KotiBot asks Calibre-Web as the
// signed-in person, so each person sees only their own books. Book text is
// untrusted, so every node is built with textContent and links from numeric ids.
//
// Top: the current book from the person's "Reading" shelf (cover, Read,
// Finished, Remove, and a pager for more than one). Below: new covers, search.
// The card comes in the HTML (window.KOTIBOT_LIBRARY_BOOTSTRAP) when cached.
(function () {
  const REFRESH_MS = 30000;
  const API = "/api/shelves/calibre";
  const FORMATS = /^(epub|kepub|pdf|cbz|cbr|cbt|djvu|txt)$/;

  let data = null;
  let loaded = false;
  let index = 0;
  let shownId = 0;
  let loadedAt = 0;
  let inFlight = null;
  let ui = null;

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
    if (inFlight) return inFlight;

    if (loadedAt && Date.now() - loadedAt < REFRESH_MS) return Promise.resolve();

    inFlight = fetch(`${API}/card`, { cache: "no-store", credentials: "same-origin" })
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

  // Calibre-Web's reader for a format it opens, else the book's own page.
  function bookUrl(book) {
    const id = Number(book.id);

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
      img.decoding = "async";
      img.addEventListener("error", () => img.remove());
      img.src = book.cover;
      box.appendChild(img);
    }

    return box;
  }

  function head(title) {
    const { el, icon } = parts();
    const row = el("div", "dashboard-home-nowplaying-head");
    const brand = link(el("a", "ui-icon-circle dashboard-home-mode-circle dashboard-home-nowplaying-brand"), libraryUrl("/"));

    brand.title = "Open Library";
    brand.setAttribute("aria-label", "Open Library");
    brand.appendChild(icon("book", "dashboard-home-mode-icon"));
    row.appendChild(brand);
    row.appendChild(el("h2", "dashboard-home-nowplaying-title", title));

    return row;
  }

  function act(book, what, button) {
    const send = typeof window.dashboardFetch === "function"
      ? window.dashboardFetch
      : (url, options) => fetch(url, { credentials: "same-origin", ...options });

    button.disabled = true;

    return send(`${API}/books/${Number(book.id)}/${what}`, { method: "POST" })
      .then(res => !!(res && res.ok))
      .catch(() => false)
      .then(ok => {
        loadedAt = 0;

        return load().then(() => {
          // A failed action rebuilds the buttons, so they can be pressed again.
          if (!ok && ui) ui.signature = "";
          refresh();
        });
      });
  }

  function current(books) {
    const { el, icon, control } = parts();
    const book = books[index];
    const wrap = el("div", "dashboard-home-library-current");
    const row = el("div", "dashboard-home-nowplaying");
    const main = el("div", "dashboard-home-nowplaying-main");
    const controls = el("div", "dashboard-home-nowplaying-controls");
    const read = link(control("a", "play", "Read", "is-primary"), bookUrl(book));
    const finished = control("button", "check", "Finished");
    const remove = control("button", "xmark", "Remove");

    finished.addEventListener("click", () => act(book, "finished", finished));
    remove.addEventListener("click", () => act(book, "remove", remove));
    controls.append(read, finished, remove);
    main.appendChild(head(book.title));
    main.appendChild(el("div", "dashboard-home-nowplaying-meta",
      [book.author, String(book.format || "").toUpperCase()].filter(Boolean).join(" · ")));
    main.appendChild(controls);
    row.append(art(book, "dashboard-home-nowplaying-poster"), main);
    wrap.appendChild(row);

    if (books.length > 1) {
      const bar = el("nav", "dashboard-home-nowplaying-nav");
      const segments = el("div", "dashboard-home-nowplaying-segments");
      const show = position => {
        index = (position + books.length) % books.length;
        shownId = books[index].id;
        refresh();
      };
      const step = (name, label, delta) => {
        const button = el("button", "dashboard-home-nowplaying-step");

        button.type = "button";
        button.setAttribute("aria-label", label);
        button.appendChild(icon(name));
        button.addEventListener("click", () => show(index + delta));

        return button;
      };

      bar.setAttribute("aria-label", "Books being read");
      books.forEach((entry, position) => {
        const segment = el("button", `dashboard-home-nowplaying-segment${position === index ? " is-current" : ""}`);

        segment.type = "button";
        segment.setAttribute("aria-label", entry.title);
        if (position === index) segment.setAttribute("aria-current", "true");
        segment.appendChild(el("span", "dashboard-home-nowplaying-track"));
        segment.addEventListener("click", () => show(position));
        segments.appendChild(segment);
      });
      bar.append(step("chevron-left", "Previous book", -1), segments, step("chevron-right", "Next book", 1));
      wrap.appendChild(bar);
    }

    return wrap;
  }

  function added(books) {
    const { el } = parts();
    const wrap = el("div", "dashboard-home-library-new");
    const row = el("div", "dashboard-home-library-covers");

    books.forEach(book => {
      const anchor = link(art(book, "dashboard-home-library-cover", "a"), libraryUrl(`/book/${Number(book.id)}`));

      anchor.title = [book.title, book.author].filter(Boolean).join(" · ");
      anchor.setAttribute("aria-label", anchor.title);
      row.appendChild(anchor);
    });
    wrap.append(el("span", "dashboard-home-library-label", "Just added"), row);

    return wrap;
  }

  // Built once per section, so typed text survives the refreshes.
  function foot() {
    const { el, icon } = parts();
    const bar = el("form", "dashboard-home-library-foot");
    const label = el("label", "dashboard-home-news-search");
    const input = el("input", "dashboard-home-news-search-input");
    const count = el("span", "dashboard-home-library-label");

    input.type = "search";
    input.placeholder = "Search books";
    input.setAttribute("aria-label", "Search books");
    bar.addEventListener("submit", event => {
      event.preventDefault();

      const text = String(input.value || "").trim();

      if (text) window.open(libraryUrl(`/search?query=${encodeURIComponent(text)}`), "_blank", "noopener,noreferrer");
    });
    label.append(icon("magnifying-glass"), input);
    bar.append(label, count);

    return { bar, count };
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

      ui = { section, body: el("div", "dashboard-home-library-body"), signature: "", ...foot() };
      section.replaceChildren(ui.body, ui.bar);
    }

    const books = data.reading;
    const kept = books.findIndex(book => book.id === shownId);

    if (kept >= 0) index = kept;
    if (index >= books.length || index < 0) index = 0;

    shownId = books.length ? books[index].id : 0;
    ui.count.textContent = Number.isInteger(data.count) ? `${data.count} books` : "";

    const signature = JSON.stringify([books, data.added, index]);

    if (ui.signature === signature) return;

    ui.signature = signature;
    ui.body.replaceChildren(
      books.length ? current(books) : head("Library"),
      ...(data.added.length ? [added(data.added)] : [])
    );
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
