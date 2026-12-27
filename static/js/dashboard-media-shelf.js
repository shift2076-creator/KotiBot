// Home-page media shelves. Reads KotiBot's own /api/shelves/* routes only;
// the browser never talks to Jellyfin and never holds one of its tokens.
(function () {
  const REFRESH_MS = 30000;

  let items = null;
  let added = [];
  let reply = null;
  let loadedFor = "";
  let ui = null;
  let search = null;
  let loadedAt = 0;
  let inFlight = null;

  function load() {
    const asked = window.dashboardCardSections.query("theater");

    // A category just turned on is read now, after any read already on its way.
    if (inFlight) return asked === loadedFor ? inFlight : inFlight.then(load);

    if (loadedAt && asked === loadedFor && Date.now() - loadedAt < REFRESH_MS) {
      return Promise.resolve();
    }

    loadedFor = asked;
    inFlight = fetch(`/api/shelves/jellyfin/continue${asked}`, {
      cache: "no-store",
      credentials: "same-origin"
    })
      .then(res => (res.ok ? res.json() : null))
      .then(data => {
        items = data && data.available && Array.isArray(data.items)
          ? data.items
          : null;
        added = items && Array.isArray(data.added) ? data.added : [];
        reply = items ? data : null;
      })
      .catch(() => {
        items = null;
      })
      .finally(() => {
        loadedAt = Date.now();
        inFlight = null;
      });

    return inFlight;
  }

  function el(tag, className, text) {
    const node = document.createElement(tag);

    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;

    return node;
  }

  function timeLeft(minutes) {
    if (!Number.isFinite(minutes) || minutes < 1) return "";

    return minutes >= 60
      ? `${Math.floor(minutes / 60)}h ${minutes % 60}m left`
      : `${minutes}m left`;
  }

  // Jellyfin's address follows the domain this page was opened on (dashboard-service-links.js). The id was
  // validated as hex by the server; it is checked again before use.
  function detailsUrl(id) {
    if (!/^[0-9a-f]{32}$/.test(String(id || ""))) return "";

    return window.dashboardServiceUrl("theater", `/web/#/details?id=${id}`);
  }

  function lengthText(minutes) {
    if (!Number.isFinite(minutes) || minutes < 1) return "";

    return minutes >= 60
      ? `${Math.floor(minutes / 60)}h ${minutes % 60}m`
      : `${minutes}m`;
  }

  function icon(name, extra) {
    const node = el("span", `koti-icon koti-fa-${name}${extra ? ` ${extra}` : ""}`);

    node.setAttribute("aria-hidden", "true");

    return node;
  }

  // Same component as the Scenes and Security buttons: a circle with an icon
  // and a label under it.
  function control(tag, iconName, label, className) {
    const node = el(tag, `settings-item dashboard-home-light-btn power-toggle ${className || ""}`.trim());
    const circle = el("span", "ui-icon-circle dashboard-home-mode-circle");

    circle.appendChild(icon(iconName, "dashboard-home-mode-icon"));
    node.appendChild(circle);
    node.appendChild(el("span", "", label));

    if (tag === "button") node.type = "button";

    return node;
  }

  function poster(item) {
    const box = el("div", "dashboard-home-nowplaying-poster");
    const initial = el(
      "span",
      "dashboard-home-media-initial",
      String(item.title || "?").charAt(0).toUpperCase()
    );

    initial.setAttribute("aria-hidden", "true");
    box.appendChild(initial);

    if (item.image) {
      const img = el("img", "dashboard-home-media-image");

      img.alt = "";
      img.decoding = "async";
      img.addEventListener("error", () => img.remove());
      img.src = item.image;
      box.appendChild(img);
    }

    return box;
  }

  function percentOf(item) {
    return Math.max(0, Math.min(100, Number(item.percent) || 0));
  }

  function postReset(id) {
    const send = typeof window.dashboardFetch === "function"
      ? window.dashboardFetch
      : (url, options) => fetch(url, { credentials: "same-origin", ...options });

    return send(`/api/shelves/jellyfin/progress/${id}/reset`, { method: "POST" })
      .then(res => !!(res && res.ok))
      .catch(() => false);
  }

  function refreshNow(section) {
    loadedAt = 0;

    return load().then(() => {
      const live = document.querySelector("[data-home-media-shelf]");

      if (live) render(live);
    });
  }

  // The title row: icon, "Theater", then the card's buttons.
  function head() {
    const { row, brand } = window.dashboardCardHeader({ title: "Theater", linked: true });
    // The title opens KotiBot's own Theater page (dashboard-theater-page.js); its covers open Jellyfin.
    brand.href = "#theater";
    brand.title = "Open Theater";
    brand.setAttribute("aria-label", "Open Theater");
    brand.addEventListener("click", event => {
      event.preventDefault();
      if (typeof window.showTheaterPage === "function") window.showTheaterPage();
    });
    search = search || window.createDashboardShelfSearch({
      label: "Search films and shows", hint: "Type a title, name or genre", url: "/api/shelves/jellyfin/search",
      result: found, redraw: refresh
    });
    window.attachDashboardCardTools("theater", row, search.control);

    return row;
  }

  // One title as a cover that opens it in Theater.
  function cover(item) {
    const href = detailsUrl(item.id);
    const box = poster(item);
    const anchor = el(href ? "a" : "span", "dashboard-home-library-cover");

    anchor.append(...Array.from(box.children));

    if (href) {
      anchor.href = href;
      anchor.target = "_blank";
      anchor.rel = "noopener noreferrer";
    }

    anchor.title = [item.title, item.year].filter(Boolean).join(" · ");
    anchor.setAttribute("aria-label", anchor.title);

    return anchor;
  }

  function found(item) {
    const box = el("div", "dashboard-home-library-result");

    box.append(cover(item), el("span", "dashboard-home-library-result-title", item.title));

    return box;
  }

  // One title large: name, overview, progress and buttons, with its cover on the right. The one being watched can
  // be resumed, restarted or removed; any other is only opened.
  function tile(section, item, watched = true) {
    const href = detailsUrl(item.id);
    const afterTitle = item.year ? String(item.year) : item.subtitle;
    const body = [];

    if (item.overview) {
      body.push(el("p", "dashboard-home-nowplaying-overview", item.overview));
    }

    // Length, then how far along they are as a thin bar (where the time left used to be).
    const meta = el("div", "dashboard-home-nowplaying-meta");
    const length = lengthText(item.runtime_minutes);
    const played = el("span", "dashboard-home-nowplaying-track");
    const playedFill = el("span");

    if (length) meta.appendChild(el("span", "dashboard-home-nowplaying-length", length));

    playedFill.style.width = `${percentOf(item)}%`;
    played.setAttribute("role", "progressbar");
    played.setAttribute("aria-valuemin", "0");
    played.setAttribute("aria-valuemax", "100");
    played.setAttribute("aria-valuenow", String(percentOf(item)));
    played.setAttribute("aria-label", `${item.title} progress`);
    played.appendChild(playedFill);
    meta.appendChild(played);
    body.push(meta);

    const resume = control(href ? "a" : "button", "play", watched ? "Resume" : "Play", "is-primary");

    if (href) {
      resume.href = href;
      resume.target = "_blank";
      resume.rel = "noopener noreferrer";
    } else {
      resume.disabled = true;
    }

    const controls = [resume];

    if (watched) {
      const restart = control("button", "rotate", "Restart");
      const remove = control("button", "xmark", "Remove");

      restart.addEventListener("click", () => {
        restart.disabled = true;
        postReset(item.id).then(ok => {
          if (ok && href) window.open(href, "_blank", "noopener,noreferrer");
          return refreshNow(section);
        });
      });

      remove.addEventListener("click", () => {
        remove.disabled = true;
        postReset(item.id).then(() => refreshNow(section));
      });
      controls.push(restart, remove);
    }

    return window.dashboardNowPlaying({
      art: poster(item), title: item.title, after: afterTitle, body, controls
    }).root;
  }

  // Without the silent films while the Theater page's timeline menu hides them (dashboard-shelf-filters.js). The
  // card's search still finds them.
  function shown(list) {
    try {
      if (JSON.parse(window.localStorage.getItem("kotibot.theater.filters") || "null")?.hideSilent !== true) return list;
    } catch (_) {
      return list;
    }

    return list.filter(item => !(item.year > 0 && item.year <= 1929));
  }

  // What each of the card's categories holds and how one of its titles is drawn.
  function lists(section) {
    const one = (list, more) => ({
      items: shown(list), cover, words: item => [item.title, item.year ? String(item.year) : item.subtitle], ...more
    });

    return {
      now: one(items, { present: item => tile(section, item), labels: ["Previous title", "Next title"] }),
      added: one(added, {
        present: item => tile(section, item, false), labels: ["Previous new titles", "Next new titles"]
      }),
      ...window.dashboardCardSections.more("theater", reply, list => one(list, {
        present: item => tile(section, item, false), labels: ["Previous title", "Next title"]
      }))
    };
  }

  // A position carried round either end of a list of this many.
  const loop = (position, count) => (count > 0 ? ((position % count) + count) % count : 0);

  // Rows, columns and page chevrons come from the row template (dashboard-row.js).
  const { paged, grid: coverRows } = window.dashboardRowTemplate;

  function render(section) {
    if (!items || (!items.length && !added.length && !window.dashboardCardSections.hasMore(reply))) {
      section.hidden = true;
      section.replaceChildren();
      ui = null;
      return;
    }

    // A shelf that shows up after the page is up fades in.
    if (section.hidden && window.dashboardFadeIn) window.dashboardFadeIn(section);

    section.hidden = false;

    if (!ui || ui.section !== section) {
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

    window.dashboardCardSections.draw("theater", ui, {
      head, lists: lists(section), redraw: () => render(section)
    });
  }

  function refresh() {
    const live = document.querySelector("[data-home-media-shelf]");

    if (live) render(live);
  }

  // The Library card is built from the same parts as this one.
  function random(seed) {
    let state = (parseInt(String(seed || ""), 16) || 1) >>> 0;

    return function () {
      state = (state + 0x6D2B79F5) >>> 0;

      let mixed = Math.imul(state ^ (state >>> 15), 1 | state);

      mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;

      return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
    };
  }

  // Arcade watermark, placed by a seed the server makes from the person's user name. Icons sit only in the card's
  // empty space (`blocks` are the content rectangles, {x0, y0, x1, y1} in card pixels), scattered with odds that fall
  // off from the bottom-right corner, so they gather there and thin out toward the top-left. Sizes: one big (60-64 px),
  // one mid (46-52), the rest 30-38. An icon may hang off the card by up to a third of its size, however far chance
  // takes it. With `flatBottom` the area ends at `height` like a wall and nothing crosses it.
  // Those are the sizes of a card up to 400px wide. Wider cards grow the cluster until, at 618px (a column on a full
  // screen), icons are 125% and the pull toward the corner reaches 225% as far, as the owner set it.
  const MARK = { pad: 9, gap: 10, edge: 0.33, turn: 25, reach: 70, tries: 2500, narrow: 400, wide: 618, grow: 0.25, spread: 1.25 };

  function markSizes(count, next) {
    const span = (low, high) => Math.round(low + next() * (high - low));
    const sizes = [span(60, 64), span(46, 52)];

    while (sizes.length < count) sizes.push(span(30, 38));

    return sizes.slice(0, count).sort((a, b) => b - a);
  }

  function freeLayout(icons, seed, width, height, blocks, flatBottom) {
    const next = random(seed);
    const wide = Math.min(Math.max((width - MARK.narrow) / (MARK.wide - MARK.narrow), 0), 1);
    const sizes = markSizes(icons.length, next).map(size => size * (1 + MARK.grow * wide));
    const reach = MARK.reach * (1 + MARK.spread * wide);
    const names = icons.slice();
    const placed = [];

    // Which icon is big is the person's own draw.
    for (let i = names.length - 1; i > 0; i -= 1) {
      const j = Math.floor(next() * (i + 1));

      [names[i], names[j]] = [names[j], names[i]];
    }

    sizes.forEach((size, order) => {
      const half = size / 2;
      const low = size * (0.5 - MARK.edge);
      const spots = [];
      let total = 0;

      for (let tries = 0; tries < MARK.tries; tries += 1) {
        const x = low + next() * Math.max(width - 2 * low, 0);
        const yMax = flatBottom ? height - half - MARK.pad : height - low;
        const y = low + next() * Math.max(yMax - low, 0);
        const free = blocks.every(block => {
          const dx = Math.max(block.x0 - x, 0, x - block.x1);
          const dy = Math.max(block.y0 - y, 0, y - block.y1);

          return Math.hypot(dx, dy) > half + MARK.pad;
        }) && placed.every(other => Math.hypot(other.x - x, other.y - y) > other.size / 2 + half + MARK.gap);

        if (free) {
          const odds = Math.exp(-Math.hypot(width - x, height - y) / reach);

          total += odds;
          spots.push({ x, y, odds });
        }
      }

      if (!spots.length) return;

      let draw = next() * total;
      let pick = spots[spots.length - 1];

      for (const spot of spots) {
        draw -= spot.odds;

        if (draw <= 0) {
          pick = spot;
          break;
        }
      }

      placed.push({ name: names[order], size, x: pick.x, y: pick.y, turn: Math.round((next() - 0.5) * 2 * MARK.turn) });
    });

    return placed;
  }

  const MARK_AVOID = 'button, a, img, input, .koti-icon, [class*="poster"], [class*="cover"], [class*="track"], [class*="rule"]';

  // What the card shows, as rectangles relative to its padding box: text lines, covers, buttons, rules.
  function contentBlocks(ui) {
    const section = ui.section;
    const area = section.getBoundingClientRect();
    const left = area.left + (section.clientLeft || 0);
    const top = area.top + (section.clientTop || 0);
    const blocks = [];
    const add = rect => {
      if (rect.width > 0 && rect.height > 0) {
        blocks.push({ x0: rect.left - left, y0: rect.top - top, x1: rect.right - left, y1: rect.bottom - top });
      }
    };

    if (typeof ui.body.querySelectorAll === "function") {
      ui.body.querySelectorAll(MARK_AVOID).forEach(node => add(node.getBoundingClientRect()));
    }

    if (typeof document.createRange === "function" && typeof document.createTreeWalker === "function") {
      const walker = document.createTreeWalker(ui.body, 4);
      const range = document.createRange();

      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        if (!node.nodeValue.trim()) continue;

        range.selectNodeContents(node);
        Array.from(range.getClientRects()).forEach(add);
      }
    }

    return blocks;
  }

  const MARK_HUES = ["teal", "purple"];

  function layoutMarks(ui) {
    ui.markFrame = 0;

    const section = ui.section;

    if (!section || typeof section.getBoundingClientRect !== "function" || !ui.markIcons || !ui.markIcons.length) return;

    const width = section.clientWidth;
    const height = section.clientHeight;

    if (!width || !height) return;

    // The area may end at an element (the Library's rule): nothing is placed below its top edge.
    const wall = ui.markEnd && typeof ui.body.querySelector === "function" ? ui.body.querySelector(ui.markEnd) : null;
    const end = wall ? wall.getBoundingClientRect().top - section.getBoundingClientRect().top - (section.clientTop || 0) : height;
    const spots = freeLayout(ui.markIcons, ui.markSeed, width, Math.min(end, height), contentBlocks(ui), Boolean(wall));
    const signature = JSON.stringify([ui.markSeed, spots]);

    if (ui.markSignature === signature) return;

    const box = el("div", "dashboard-home-marks");

    box.setAttribute("aria-hidden", "true");

    // The icons take teal and purple in turn, so the mix stays even; the seed picks which starts, so a redraw
    // keeps its colours.
    const first = Math.floor(random(`${ui.markSeed}`.slice(0, 8) + "7")() * MARK_HUES.length);

    for (const [index, mark] of spots.entries()) {
      const node = el("span", `koti-icon koti-fa-${mark.name}`);

      const name = MARK_HUES[(first + index) % MARK_HUES.length];

      // The hue's own saturation and lightness where the theme sets one, else the theme's watermark pair.
      node.style.setProperty("--mark-hue", `var(--${name}-5)`);
      node.style.setProperty("--mark-s", `var(--watermark-${name}-s, var(--watermark-s))`);
      node.style.setProperty("--mark-l", `var(--watermark-${name}-l, var(--watermark-l))`);

      node.style.setProperty("--icon-size", `${mark.size}px`);
      node.style.left = `${Math.round(mark.x - mark.size / 2)}px`;
      node.style.top = `${Math.round(mark.y - mark.size / 2)}px`;
      node.style.transform = `rotate(${mark.turn}deg)`;
      box.appendChild(node);
    }

    if (ui.mark) ui.mark.remove();

    ui.mark = box;
    ui.markSignature = signature;
    section.insertBefore(box, ui.body);
  }

  function clearMarks(ui) {
    if (ui.mark) ui.mark.remove();

    ui.mark = null;
    ui.markSignature = "";
    ui.markIcons = [];
  }

  // Lays the watermark out now and again whenever the card changes size (no polling).
  function marks(ui, icons, seed, endSelector) {
    ui.markIcons = icons;
    ui.markSeed = seed;
    ui.markEnd = endSelector || "";

    if (!ui.markWatch && typeof ResizeObserver === "function") {
      ui.markWatch = new ResizeObserver(() => {
        if (!ui.markFrame) ui.markFrame = requestAnimationFrame(() => layoutMarks(ui));
      });
      ui.markWatch.observe(ui.section);
    }

    layoutMarks(ui);
  }

  // How many covers a row holds, from the card's inner width: Library's and Jukebox's rows line up. The
  // narrowest a cover gets is 85px, with 10px between covers.
  // How many --cell-width cells a card holds, four at least. width is the whole body; the rows sit inside it.
  const coversFit = width => {
    const probe = el("span");

    probe.style.cssText = "position:absolute;visibility:hidden;inline-size:var(--cell-width)";
    document.body?.appendChild(probe);
    const cell = probe.offsetWidth || 85;
    probe.remove?.();

    return Math.max(4, Math.floor((width + 10) / (cell + 10)) || 0);
  };


  window.dashboardShelfParts = {
    el, icon, control, marks, clearMarks, freeLayout, loop, paged, coversFit, coverRows,
    cover, poster, detailsUrl, postReset, percentOf
  };

  window.syncDashboardHomeMediaShelf = function (home) {
    const section = home && home.querySelector("[data-home-media-shelf]");

    if (!section) return;

    render(section);

    load().then(() => {
      const live = document.querySelector("[data-home-media-shelf]");

      if (live) render(live);
    });
  };
})();
