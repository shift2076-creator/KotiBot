// Home-page media shelves. Reads KotiBot's own /api/shelves/* routes only;
// the browser never talks to Jellyfin and never holds one of its tokens.
(function () {
  const REFRESH_MS = 30000;

  let items = null;
  let added = [];
  let addedPage = 0;
  let per = 3;
  let ui = null;
  let search = null;
  let index = 0;
  let shownId = "";
  let loadedAt = 0;
  let inFlight = null;

  function load() {
    if (inFlight) return inFlight;

    if (loadedAt && Date.now() - loadedAt < REFRESH_MS) {
      return Promise.resolve();
    }

    inFlight = fetch("/api/shelves/jellyfin/continue", {
      cache: "no-store",
      credentials: "same-origin"
    })
      .then(res => (res.ok ? res.json() : null))
      .then(data => {
        items = data && data.available && Array.isArray(data.items)
          ? data.items
          : null;
        added = items && Array.isArray(data.added) ? data.added : [];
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
    const row = el("div", "dashboard-home-nowplaying-head");
    const brand = el("a", "ui-icon-circle dashboard-home-mode-circle dashboard-home-nowplaying-brand");

    brand.appendChild(icon("clapperboard", "dashboard-home-mode-icon"));
    brand.href = window.dashboardServiceUrl("theater", "/web/");
    brand.target = "_blank";
    brand.rel = "noopener noreferrer";
    brand.title = "Open Theater";
    brand.setAttribute("aria-label", "Open Theater");
    row.appendChild(brand);
    row.appendChild(el("h2", "dashboard-home-nowplaying-title", "Theater"));
    search = search || window.createDashboardShelfSearch({
      label: "Search films and shows", hint: "Type a title", url: "/api/shelves/jellyfin/search",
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

  // The title being watched: name, overview, progress and buttons, with its cover on the right.
  function tile(section, item) {
    const href = detailsUrl(item.id);
    const main = el("div", "dashboard-home-nowplaying-main");
    const line = el("div", "dashboard-home-nowplaying-line");
    const afterTitle = item.year ? String(item.year) : item.subtitle;

    // The film's own name sits one line below the card title, at the same size.
    line.appendChild(el("div", "dashboard-home-nowplaying-title", item.title));

    if (afterTitle) line.appendChild(el("span", "dashboard-home-nowplaying-year", afterTitle));

    main.appendChild(line);

    if (item.overview) {
      main.appendChild(el("p", "dashboard-home-nowplaying-overview", item.overview));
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
    main.appendChild(meta);

    const controls = el("div", "dashboard-home-nowplaying-controls");
    const resume = control(href ? "a" : "button", "play", "Resume", "is-primary");

    if (href) {
      resume.href = href;
      resume.target = "_blank";
      resume.rel = "noopener noreferrer";
    } else {
      resume.disabled = true;
    }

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

    controls.append(resume, restart, remove);
    main.appendChild(controls);

    const wrap = el("div", "dashboard-home-nowplaying");
    const art = poster(item);
    wrap.append(main, art);

    return wrap;
  }

  // A position carried round either end of a list of this many.
  const loop = (position, count) => (count > 0 ? ((position % count) + count) % count : 0);

  // The page chevrons of the Theater, Arcade, Jukebox and Library cards: one down each side, looping round at
  // either end. None when there is only one page.
  function chevrons(pages, [previous, next], turn) {
    if (pages < 2) return [];

    return [["previous", "left", previous, -1], ["next", "right", next, 1]].map(([side, name, label, delta]) => {
      const button = el("button", `dashboard-home-pager is-${side}`);

      button.type = "button";
      button.title = label;
      button.setAttribute("aria-label", label);
      button.appendChild(icon(`chevron-${name}`));
      button.addEventListener("click", () => turn(delta));

      return button;
    });
  }

  // A row of a card with its own chevrons beside it.
  function paged(row, pages, labels, turn) {
    const box = el("div", "dashboard-home-paged");

    box.append(row, ...chevrons(pages, labels, turn));

    return box;
  }

  // Covers in as many rows as asked for. A single short row sits in the middle; in a taller block the last row
  // is padded with blanks so its covers stay in line with the ones above.
  function coverRows({ list, page, per: count, rows, rowClass, itemClass, tile: draw }) {
    const shown = list.slice(page * count * rows, (page + 1) * count * rows);
    const lines = [];

    for (let at = 0; at < shown.length; at += count) {
      const line = shown.slice(at, at + count);
      const box = el("div", `${rowClass}${shown.length < count ? " is-short" : ""}`);

      box.style.setProperty("--cover-count", String(count));
      line.forEach(item => box.appendChild(draw(item)));

      for (let n = line.length; shown.length > count && n < count; n += 1) {
        box.appendChild(el("span", `${itemClass} is-blank`));
      }

      lines.push(box);
    }

    if (lines.length === 1) return lines[0];

    const stack = el("div", "dashboard-home-rows");

    stack.append(...lines);

    return stack;
  }

  function addedBlock(content) {
    const block = el("div", "dashboard-home-library-added");

    block.append(el("h3", "dashboard-home-library-name", "Recently added"), content);

    return block;
  }

  // Sets how many covers a row holds from the card's width, keeping the first one shown in view.
  function fit() {
    const width = ui && ui.body ? Number(ui.body.clientWidth) || 0 : 0;
    const next = width ? coversFit(width) : per;

    if (next === per) return false;

    addedPage = Math.floor((addedPage * per) / next);
    per = next;

    return true;
  }

  function render(section) {
    if (!items || (!items.length && !added.length)) {
      section.hidden = true;
      section.replaceChildren();
      ui = null;
      index = 0;
      shownId = "";
      return;
    }

    // A shelf that shows up after the page is up fades in.
    if (section.hidden && window.dashboardFadeIn) window.dashboardFadeIn(section);

    section.hidden = false;

    if (!ui || ui.section !== section) {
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

    const prefs = window.dashboardHomePrefs;
    const kept = items.findIndex(entry => entry.id === shownId);

    if (kept >= 0) index = kept;
    if (index >= items.length || index < 0) index = 0;

    shownId = items.length ? items[index].id : "";
    fit();

    const watching = prefs.now("theater") ? items : [];
    const newest = prefs.added("theater") ? added : [];
    const rows = prefs.rows("theater_added");
    const pages = Math.ceil(newest.length / (per * rows));

    addedPage = loop(addedPage, pages);

    const signature = JSON.stringify([watching, newest, index, addedPage, per, rows]);

    if (ui.signature === signature) return;

    const content = [head()];

    if (watching.length) {
      content.push(paged(tile(section, watching[index]), watching.length, ["Previous title", "Next title"], delta => {
        index = loop(index + delta, items.length);
        shownId = items[index].id;
        render(section);
      }));
    }

    if (newest.length) {
      const grid = coverRows({
        list: newest, page: addedPage, per, rows, rowClass: "dashboard-home-library-covers",
        itemClass: "dashboard-home-library-cover", tile: cover
      });

      if (watching.length) content.push(el("div", "dashboard-home-library-rule"));

      content.push(addedBlock(paged(grid, pages, ["Previous new titles", "Next new titles"], delta => {
        addedPage = loop(addedPage + delta, pages);
        render(section);
      })));
    }

    ui.signature = signature;
    ui.body.replaceChildren(...content);
  }

  function refresh() {
    const live = document.querySelector("[data-home-media-shelf]");

    if (live) render(live);
  }

  // The Library card is built from the same parts as this one.
  // The faint icon watermark behind a card: one of each icon given, in a fixed spot per person (the server
  // sends a seed made from their user name in that app), over the right of the card with none overlapping.
  const SCATTER_BOX = { width: 450, height: 345 };

  function random(seed) {
    let state = (parseInt(String(seed || ""), 16) || 1) >>> 0;

    return function () {
      state = (state + 0x6D2B79F5) >>> 0;

      let mixed = Math.imul(state ^ (state >>> 15), 1 | state);

      mixed = (mixed + Math.imul(mixed ^ (mixed >>> 7), 61 | mixed)) ^ mixed;

      return ((mixed ^ (mixed >>> 14)) >>> 0) / 4294967296;
    };
  }

  function scatterLayout(icons, seed) {
    const next = random(seed);
    const sizes = icons.map(name => ({ name, size: Math.round(45 + next() * 51) })).sort((a, b) => b.size - a.size);
    const placed = [];

    for (const mark of sizes) {
      const radius = mark.size / 2 + 5;

      for (let tries = 0; tries < 400; tries += 1) {
        const x = radius * 0.4 + next() * (SCATTER_BOX.width - radius * 0.4);
        const y = radius * 0.3 + next() * (SCATTER_BOX.height - radius * 0.6);

        if (placed.every(other => Math.hypot(other.x - x, other.y - y) > other.radius + radius)) {
          placed.push({ name: mark.name, size: mark.size, radius, x, y, turn: Math.round((next() - 0.5) * 50) });
          break;
        }
      }
    }

    return placed;
  }

  // Puts the watermark behind ui.body inside ui.section. It is rebuilt only when the person's seed changes.
  function scatter(ui, icons, seed) {
    if (ui.mark && ui.markSeed === seed) return;

    const box = el("div", "dashboard-home-scatter");

    box.setAttribute("aria-hidden", "true");

    for (const mark of scatterLayout(icons, seed)) {
      const node = el("span", `koti-icon koti-fa-${mark.name}`);

      node.style.setProperty("--icon-size", `${mark.size}px`);
      node.style.left = `${Math.round(mark.x - mark.size / 2)}px`;
      node.style.top = `${Math.round(mark.y - mark.size / 2)}px`;
      node.style.transform = `rotate(${mark.turn}deg)`;
      box.appendChild(node);
    }

    if (ui.mark) ui.mark.remove();

    ui.mark = box;
    ui.markSeed = seed;
    ui.section.insertBefore(box, ui.body);
  }

  // Arcade and Library watermark. Icons sit only in the card's empty space (`blocks` are the content rectangles,
  // {x0, y0, x1, y1} in card pixels), scattered with odds that fall off from the bottom-right corner, so they gather
  // there and thin out toward the top-left. Sizes: one big (60-64 px), one mid (46-52), the rest 30-38. An icon may hang
  // off the card by up to a third of its size, however far chance takes it. With `flatBottom` the area ends at `height`
  // like a wall (the Library's rule) and nothing crosses it.
  const MARK = { pad: 9, gap: 10, edge: 0.33, turn: 25, reach: 70, tries: 2500 };

  function markSizes(count, next) {
    const span = (low, high) => Math.round(low + next() * (high - low));
    const sizes = [span(60, 64), span(46, 52)];

    while (sizes.length < count) sizes.push(span(30, 38));

    return sizes.slice(0, count).sort((a, b) => b - a);
  }

  function freeLayout(icons, seed, width, height, blocks, flatBottom) {
    const next = random(seed);
    const sizes = markSizes(icons.length, next);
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
          const odds = Math.exp(-Math.hypot(width - x, height - y) / MARK.reach);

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

    for (const mark of spots) {
      const node = el("span", `koti-icon koti-fa-${mark.name}`);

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
  const coversFit = width => Math.max(3, Math.floor((width + 10) / 95) || 0);

  window.dashboardShelfParts = { el, icon, control, scatter, scatterLayout, marks, clearMarks, freeLayout, loop, paged, coversFit, coverRows, addedBlock };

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
