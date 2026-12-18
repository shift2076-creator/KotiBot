"use strict";

// KotiBot search results. The main column holds the best matches, a card for each media service and the rest;
// the side column holds the person's photos, contacts and documents. A part with nothing in it is left out.
// Everything comes from KotiBot's own routes and is untrusted text: nodes are built with textContent, and
// links and pictures are built or checked here.
(function () {
  // A service that has not answered by now is left out, so the page is drawn once and nothing moves later.
  const WAIT_MS = 9000;
  const MORE_EXTRA = 3;
  const DOCUMENTS = 4;
  const SHOTS = 7;
  // Flow positions in the order pictures fill them: the middle first, then out to each side.
  const SLOTS = [0, -1, 1, -2, 2];

  const SOURCES = {
    wiki: "/api/wiki/search?",
    feed: "/api/rss/items?limit=8&",
    theater: "/api/shelves/jellyfin/search?",
    library: "/api/shelves/calibre/search?",
    arcade: "/api/shelves/arcade/search?",
    jukebox: "/api/shelves/jukebox/search?",
    photos: "/api/shelves/photos/search?",
    contacts: "/api/contacts/search?",
    documents: `/api/shelves/paperless/documents?limit=${DOCUMENTS}&`
  };

  const PICTURE = /^\/api\/(?:shelves\/[a-z]+\/(?:image|cover)|rss\/icon)\/[A-Za-z0-9_.-]+(?:\?[A-Za-z0-9_=&%.-]*)?$/;
  const BOOK_FORMATS = /^(epub|kepub|pdf|cbz|cbr|cbt|djvu|txt)$/;
  const GAME_PATH = /^\/library\/platform\/[A-Za-z0-9_%.-]+\/rom\/[A-Za-z0-9_%.()'!~*-]+$/;
  const ALBUM_PATH = /^\/music\/(?:app\/#\/album\/[A-Za-z0-9_-]+\/show)?$/;
  const PHOTO_PATH = /^\/photos\/gallery(?:\/[A-Za-z0-9_-]+){0,2}$/;
  const WIKI_PATH = /^\/wiki\/content\/[^\s\\?#]+$/;

  const url = (key, path) => window.dashboardServiceUrl(key, path);
  const join = words => words.filter(Boolean).join(" · ");

  const MEDIA = {
    theater: {
      title: "Theater", icon: "koti-fa-clapperboard", action: "Play", glyph: "play",
      href: item => (/^[0-9a-f]{32}$/.test(String(item.id)) ? url("theater", `/web/#/details?id=${item.id}`) : ""),
      meta: item => join([item.year || item.subtitle, item.runtime_minutes ? `${item.runtime_minutes} min` : ""]),
      picture: item => item.image
    },
    library: {
      title: "Library", icon: "koti-fa-landmark", action: "Read", glyph: "book-open",
      href: item => url("library", BOOK_FORMATS.test(item.format) ? `/read/${Number(item.id)}/${item.format}` : `/book/${Number(item.id)}`),
      meta: item => String(item.author || ""),
      picture: item => item.cover
    },
    arcade: {
      title: "Arcade", icon: "koti-icon-joystick", action: "Play", glyph: "play",
      href: item => url("arcade", GAME_PATH.test(String(item.path)) ? item.path : "/"),
      meta: item => String(item.platform || ""),
      picture: item => item.cover
    },
    jukebox: {
      title: "Jukebox", icon: "koti-fa-itunes-note", action: "Play", glyph: "play",
      href: item => url("jukebox", ALBUM_PATH.test(String(item.path)) ? item.path : "/music/"),
      meta: item => String(item.subtitle || ""),
      picture: item => item.cover
    }
  };

  let root = null;
  let token = 0;

  const isOpen = () => document.body.dataset.searchOpen === "1";

  function el(tag, className, text) {
    const node = document.createElement(tag);

    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;

    return node;
  }

  function icon(className) {
    const node = el("span", `koti-icon ${className}`);

    node.setAttribute("aria-hidden", "true");

    return node;
  }

  function outward(node, href) {
    if (!href) return node;

    node.href = href;
    node.target = "_blank";
    node.rel = "noopener noreferrer";

    return node;
  }

  function webLink(value) {
    try {
      const address = new URL(String(value || ""));

      return address.protocol === "https:" || address.protocol === "http:" ? address.href : "";
    } catch (err) {
      return "";
    }
  }

  function age(value) {
    const then = Date.parse(value);

    if (!Number.isFinite(then)) return "";

    const minutes = Math.max(0, Math.round((Date.now() - then) / 60000));

    if (minutes < 60) return `${minutes} min ago`;
    if (minutes < 60 * 24) return `${Math.round(minutes / 60)} h ago`;

    return `${Math.round(minutes / 1440)} d ago`;
  }

  // A picture over its title's first letter, which shows until the picture has loaded or when there is none.
  function picture(src, title, tag, className) {
    const box = el(tag, className);
    const initial = el("span", "search-initial", String(title || "?").charAt(0).toUpperCase());

    initial.setAttribute("aria-hidden", "true");
    box.appendChild(initial);

    if (PICTURE.test(String(src || ""))) {
      const img = el("img");

      img.alt = "";
      img.decoding = "async";
      img.addEventListener("load", () => initial.remove());
      img.addEventListener("error", () => img.remove());
      img.src = src;
      box.appendChild(img);
    }

    return box;
  }

  // --- rows -------------------------------------------------------------------

  const ROW_ICONS = { wiki: "koti-icon-wiki-w", feed: "koti-fa-rss" };

  const wikiRow = item => ({
    service: "wiki", title: item.title, text: item.snippet, source: item.book || "Wiki",
    href: WIKI_PATH.test(String(item.path)) ? url("wiki", item.path) : ""
  });

  const feedRow = item => ({
    service: "feed", title: item.title, text: "", source: join([item.feed, age(item.published)]),
    href: webLink(item.link)
  });

  const mediaRow = (service, item) => ({
    service, title: item.title, text: "", source: join([MEDIA[service].title, MEDIA[service].meta(item)]),
    href: MEDIA[service].href(item)
  });

  function row(entry, featured) {
    const wrap = outward(el(entry.href ? "a" : "div", featured ? "search-row is-featured" : "search-row"), entry.href);
    const dot = el("span", "search-dot");
    const body = el("span", "search-row-body");

    dot.dataset.service = entry.service;
    dot.appendChild(icon(ROW_ICONS[entry.service] || MEDIA[entry.service].icon));
    body.appendChild(el("span", "search-row-title", entry.title));

    if (entry.text) body.appendChild(el("span", "search-row-text", entry.text));

    body.appendChild(el("span", "search-row-source", entry.source));
    wrap.append(dot, body);

    return wrap;
  }

  function panel(entries, lead) {
    const box = el("div", "search-panel");

    entries.forEach((entry, index) => box.appendChild(row(entry, lead && index === 0)));

    return box;
  }

  // --- cards ------------------------------------------------------------------

  function head(iconClass, title) {
    const line = el("div", "search-head");
    const mark = el("span", "search-head-mark");

    mark.appendChild(icon(iconClass));
    line.append(mark, el("h2", "", title));

    return line;
  }

  function mediaCard(service, item) {
    const kind = MEDIA[service];
    const href = kind.href(item);
    const card = el("article", "search-card");
    const cover = outward(picture(item && kind.picture(item), item.title, href ? "a" : "span", "search-cover"), href);
    const action = outward(window.dashboardShelfParts.control(href ? "a" : "button", kind.glyph, kind.action, "is-primary"), href);
    const actions = el("div", "dashboard-home-nowplaying-controls");

    card.dataset.service = service;
    cover.setAttribute("aria-label", item.title);
    actions.appendChild(action);
    card.append(head(kind.icon, kind.title), cover, el("div", "search-card-title", item.title),
      el("div", "search-card-meta", kind.meta(item)), actions);

    return card;
  }

  // An angled flow with the chosen picture in the middle, over a strip to choose from.
  function album(items) {
    const shots = items.slice(0, SHOTS);
    const box = el("div", "search-panel search-album");
    const flow = el("div", "search-flow");
    const strip = el("div", "search-strip");
    const open = item => url("photos", PHOTO_PATH.test(String(item.path)) ? item.path : "/photos/gallery");

    function show(chosen) {
      flow.replaceChildren();

      SLOTS.slice(0, shots.length).forEach((slot, place) => {
        // Next in line go to the right, the ones before it to the left.
        const index = (chosen + slot + shots.length) % shots.length;
        const item = shots[index];
        const shot = picture(item.image, item.title, place ? "button" : "a", "search-shot");

        shot.dataset.slot = String(slot);
        shot.setAttribute("aria-label", item.title || "Photo");

        if (place) {
          shot.type = "button";
          shot.addEventListener("click", () => show(index));
        } else {
          outward(shot, open(item));
          shot.appendChild(el("span", "search-shot-name", item.title || ""));
        }

        flow.appendChild(shot);
      });

      Array.from(strip.children).forEach((thumb, index) =>
        thumb.setAttribute("aria-pressed", String(index === chosen)));
    }

    shots.forEach((item, index) => {
      const thumb = picture(item.image, item.title, "button", "search-thumb");

      thumb.type = "button";
      thumb.setAttribute("aria-label", `Show ${item.title || "photo"}`);
      thumb.addEventListener("click", () => show(index));
      strip.appendChild(thumb);
    });
    box.append(flow, strip);
    show(0);

    return box;
  }

  function contactCard(person) {
    const card = el("article", "search-contact");
    const initials = String(person.name).split(/\s+/).filter(Boolean).slice(0, 2).map(word => word.charAt(0).toUpperCase()).join("");
    const body = el("div", "search-contact-body");
    const reach = (value, href) => {
      if (!value) return;

      const line = el("a", "", value);

      line.href = href;
      body.appendChild(line);
    };

    body.appendChild(el("strong", "", person.name));

    if (person.org) body.appendChild(el("span", "", person.org));

    reach(person.email, `mailto:${encodeURIComponent(person.email).replace("%40", "@")}`);
    reach(person.phone, `tel:${String(person.phone).replace(/[^+\d*#]/g, "")}`);
    card.append(el("span", "search-contact-initials", initials), body);

    return card;
  }

  const FILE_KINDS = { pdf: "pdf", doc: "word", docx: "word", odt: "word", rtf: "word", csv: "sheet", ods: "sheet", xls: "sheet", xlsx: "sheet" };
  const FILE_ICONS = { pdf: "koti-fa-file-pdf", word: "koti-fa-file-word", sheet: "koti-fa-file-excel" };

  function paper(item, linkBase) {
    const path = `/documents/${Number(item.id)}/details`;
    const based = /^https?:\/\/[^\s]+$/.test(linkBase) && !window.dashboardServiceOnKotibotDomain();
    const card = outward(el("a", "search-paper"), based ? `${linkBase.replace(/\/+$/, "")}${path}` : url("documents", path));
    const page = el("span", "search-paper-page");
    const foot = el("span", "search-paper-foot");
    const extension = String(item.extension || "");
    const kind = FILE_KINDS[extension] || "file";

    card.dataset.kind = kind;
    page.appendChild(icon(FILE_ICONS[kind] || "koti-fa-file-lines"));

    if (item.correspondent) page.appendChild(el("span", "", item.correspondent));
    if (item.type) page.appendChild(el("span", "", item.type));

    foot.append(el("strong", "", item.title),
      el("span", "", join([extension.toUpperCase(), age(item.modified || item.added || item.created)])));
    card.append(page, foot);

    return card;
  }

  // --- page -------------------------------------------------------------------

  const list = reply => {
    const found = reply && reply.available !== false ? reply.items || reply.books : null;

    return Array.isArray(found) ? found.filter(item => item && (item.title || item.name || item.image)) : [];
  };

  function build(replies) {
    const found = Object.fromEntries(Object.keys(SOURCES).map(key => [key, list(replies[key])]));
    const wiki = found.wiki.map(wikiRow);
    const feed = found.feed.map(feedRow);
    const top = [wiki[0], feed[0], wiki[1]].filter(Boolean);
    const more = [];
    const main = el("div", "search-main");
    const side = el("div", "search-side");
    const media = Object.keys(MEDIA).filter(service => found[service].length);

    // The rest take turns, so neither the Wiki nor the feeds bury the other.
    const rest = [feed.slice(1), wiki.slice(2)];

    for (let index = 0; rest.some(entries => index < entries.length); index += 1) {
      rest.forEach(entries => { if (entries[index]) more.push(entries[index]); });
    }

    media.forEach(service => more.push(...found[service].slice(1, 1 + MORE_EXTRA).map(item => mediaRow(service, item))));

    if (top.length) main.appendChild(panel(top, true));

    if (media.length) {
      const grid = el("div", "search-media");

      media.forEach(service => grid.appendChild(mediaCard(service, found[service][0])));
      main.appendChild(grid);
    }

    if (more.length) main.appendChild(panel(more, false));

    const section = (iconClass, title, body) => {
      const box = el("section", "search-section");

      box.append(head(iconClass, title), body);
      side.appendChild(box);
    };

    const photos = found.photos.filter(item => PICTURE.test(String(item.image || "")));

    if (photos.length) section("koti-fa-image", "Photos", album(photos));

    if (found.contacts.length) {
      const cards = el("div", "search-contacts");

      found.contacts.forEach(person => cards.appendChild(contactCard(person)));
      section("koti-fa-id-badge", "Contacts", cards);
    }

    if (found.documents.length) {
      const papers = el("div", "search-papers");
      const linkBase = String((replies.documents || {}).link_base || "");

      found.documents.slice(0, DOCUMENTS).forEach(item => papers.appendChild(paper(item, linkBase)));
      section("koti-fa-file-lines", "Documents", papers);
    }

    const columns = [main, side].filter(column => column.children.length);

    if (!columns.length) return el("p", "search-message", "No matches");

    const page = el("div", columns.length === 2 ? "search-columns" : "search-columns is-single");

    page.append(...columns);

    return page;
  }

  function ask(address, signal) {
    return fetch(address, { cache: "no-store", credentials: "same-origin", signal })
      .then(res => (res.ok ? res.json() : null))
      .catch(() => null);
  }

  function run(query) {
    const mine = ++token;
    const stop = new AbortController();
    const timer = setTimeout(() => stop.abort(), WAIT_MS);
    const words = `q=${encodeURIComponent(query)}`;
    const keys = Object.keys(SOURCES);

    root.replaceChildren(el("p", "search-message", "Searching…"));

    return Promise.all(keys.map(key => ask(SOURCES[key] + words, stop.signal))).then(answers => {
      clearTimeout(timer);

      // A newer search, or leaving the page, makes this one stale.
      if (mine !== token || !isOpen()) return;

      const page = build(Object.fromEntries(keys.map((key, index) => [key, answers[index]])));

      root.replaceChildren(page);
      window.dashboardFadeIn?.(page);
    });
  }

  window.showSearchPage = function (query) {
    root = document.getElementById("sectionSearch");

    const words = String(query || "").trim();

    if (!root || !words) return Promise.resolve();

    if (!isOpen()) {
      window.hideVideosPage?.();
      window.hideTheaterPage?.();
      window.showDashboardHome?.();
      document.body.dataset.searchOpen = "1";
      root.hidden = false;
      document.getElementById("asideHomeLogoToggle")?.classList.remove("active");
    }

    const header = document.getElementById("dashboardHeader");

    if (header) {
      header.dataset.dashboardPage = "search";
      header.querySelector(".dashboard-home-title").innerHTML = window.dashboardHeaderCrumbs(["KotiBot", "Search"]);
    }

    window.scrollTo(0, 0);

    return run(words);
  };

  window.hideSearchPage = function () {
    if (!isOpen()) return;

    token += 1;
    delete document.body.dataset.searchOpen;
    root.hidden = true;
    root.replaceChildren();

    const input = document.querySelector("#headerSearch .dashboard-header-search-input");

    if (input) input.value = "";

    const header = document.getElementById("dashboardHeader");
    if (header) header.dataset.dashboardPage = "";
    const aside = document.getElementById("dashboardAside");
    if (aside) aside.dataset.asideSignature = "";
  };

  // Runs before the dashboard's own click handling, so the page it opens renders normally.
  document.addEventListener("click", event => {
    const action = event.target.closest?.("[data-dashboard-action]")?.dataset.dashboardAction || "";

    if (action.startsWith("aside-") || action === "settings-crumb" || action === "show-videos") window.hideSearchPage();
  }, true);
})();
