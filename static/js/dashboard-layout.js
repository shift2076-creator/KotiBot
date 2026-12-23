"use strict";

// Where this person put the cards of a page, for any page. A page describes itself once:
//   {page: "home", cards: [{id, name, size, shape}], defaults: [[ids], [ids], [ids]],
//    columnSelector, hidden: [ids hidden before the page had a layout]}
// and marks each movable block with data-layout-card="<id>". The choices come with the page
// (window.KOTIBOT_LAYOUTS) and are stored on the account by /api/security/my-layout.
(() => {
  const API = "/api/security/my-layout";
  const PORTRAIT = "(max-aspect-ratio: 2/3)";
  const THREE_COLUMNS = 1200;
  // Above this many cards, every split is too slow to try, so each goes under the shorter column.
  const EXACT_SPLIT = 14;

  // For each card height: 0 puts it under column one, 1 under column two. A hidden card has height 0.
  function split(left, right, heights, gap) {
    if (heights.length > EXACT_SPLIT) {
      const totals = [left, right];

      return heights.map(height => {
        const side = totals[0] <= totals[1] ? 0 : 1;

        if (height) totals[side] += height + gap;

        return side;
      });
    }

    let best = null;

    for (let mask = 0; mask < 2 ** heights.length; mask += 1) {
      const totals = [left, right];
      const sides = heights.map((height, index) => {
        const side = (mask >> index) & 1;

        if (height) totals[side] += height + gap;

        return side;
      });
      const difference = Math.abs(totals[0] - totals[1]);

      if (!best || difference < best.difference) best = { difference, sides };
    }

    return best.sides;
  }

  // The page's own arrangement for a number of columns.
  function defaults(spec, count) {
    if (count === 3) return spec.defaults;
    if (count === 1) return [spec.defaults.flat()];

    return [spec.defaults[0], spec.defaults.slice(1).flat()];
  }

  // Saved columns made to fit today's cards: gone and hidden ones are dropped, new ones go to their default column.
  function fit(spec, saved, hidden, count) {
    const known = spec.cards.map(card => card.id);
    const placed = new Set(hidden);
    const cols = Array.from({ length: count }, (unused, at) => (saved[at] || []).map(id => spec.renamed?.[id] || id).filter(id => {
      if (!known.includes(id) || placed.has(id)) return false;

      placed.add(id);
      return true;
    }));
    const usual = defaults(spec, count);

    known.filter(id => !placed.has(id)).forEach(id => {
      const at = usual.findIndex(column => column.includes(id));

      cols[at < 0 ? count - 1 : at].push(id);
    });

    return cols;
  }

  if (typeof module !== "undefined") module.exports = { split, fit, defaults };
  if (typeof window === "undefined") return;

  const copy = value => JSON.parse(JSON.stringify(value || {}));
  let confirmed = copy(window.KOTIBOT_LAYOUTS);
  let layouts = copy(confirmed);
  let sending = Promise.resolve();
  let waiting = 0;
  const listeners = [];
  // Two columns as last levelled from three, so the organizer shows what the page showed.
  const balanced = {};

  const portraitQuery = window.matchMedia?.(PORTRAIT);
  const orientation = () => (portraitQuery?.matches ? "portrait" : "landscape");

  // Portrait is one column. Landscape is three where the device can show three, otherwise two.
  function columns(view) {
    if (view === "portrait") return 1;

    const widest = Math.max(window.screen?.width || 0, window.screen?.height || 0, window.innerWidth || 0);

    return widest >= THREE_COLUMNS ? 3 : 2;
  }

  const entry = (spec, view) => layouts[spec.page]?.[view];

  function hidden(spec, view = orientation()) {
    const saved = entry(spec, view);
    const known = spec.cards.map(card => card.id);

    return (saved ? saved.hidden : spec.hidden || []).filter(id => known.includes(id));
  }

  // The arrangement to show: {cols, hidden}.
  function get(spec, view, count) {
    const out = hidden(spec, view);
    const saved = entry(spec, view)?.columns?.[count];

    if (saved) return { cols: fit(spec, saved, out, count), hidden: out };
    if (count !== 2) return { cols: fit(spec, defaults(spec, count), out, count), hidden: out };

    // No two-column arrangement yet: the three-column one, levelled.
    const three = get(spec, view, 3).cols;

    if (balanced[spec.page]) return { cols: fit(spec, balanced[spec.page], out, 2), hidden: out };

    const size = id => spec.cards.find(card => card.id === id)?.size || 1;
    const total = ids => ids.reduce((sum, id) => sum + size(id), 0);
    const sides = split(total(three[0]), total(three[1]), three[2].map(size), 0);

    return { cols: [0, 1].map(side => three[side].concat(three[2].filter((id, at) => sides[at] === side))), hidden: out };
  }

  const tell = () => listeners.forEach(listener => listener());

  function save(spec, view, count, next) {
    const old = entry(spec, view);
    const page = layouts[spec.page] || (layouts[spec.page] = {});

    page[view] = { hidden: next.hidden, columns: { ...old?.columns, [count]: next.cols } };
    if (count === 2) delete balanced[spec.page];
    tell();
    waiting += 1;

    const send = typeof window.dashboardFetch === "function"
      ? window.dashboardFetch
      : (url, options) => fetch(url, { credentials: "same-origin", ...options });

    // One at a time and in order, so a quick second change cannot be overtaken by the first.
    sending = sending
      .then(() => send(API, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ page: spec.page, orientation: view, columns: count, cols: next.cols, hidden: next.hidden })
      }))
      .then(res => (res && res.ok ? res.json() : null))
      .catch(() => null)
      .then(reply => {
        waiting -= 1;

        if (reply && reply.layouts) confirmed = copy(reply.layouts);

        // A change that was not saved is taken back, so the page shows what the server holds.
        if (!reply && !waiting) {
          layouts = copy(confirmed);
          tell();
        }
      });

    return sending;
  }

  // Puts a page's blocks into its columns. Nothing is moved unless its place changed, so scroll and focus stay.
  function arrange(wrap, spec, key = "") {
    const holders = Array.from(wrap.querySelectorAll(spec.columnSelector));

    if (!holders.length) return;

    const units = new Map(Array.from(wrap.querySelectorAll("[data-layout-card]"), node => [node.dataset.layoutCard, node]));
    const style = getComputedStyle(wrap);
    const shown = style.display === "grid" ? style.gridTemplateColumns.split(" ").length : 1;
    const view = orientation();
    const count = columns(view);
    // A two-column device uses its own arrangement once it has one; otherwise the three-column one is levelled.
    const own = count !== 2 || entry(spec, view)?.columns?.[2];
    const plan = get(spec, view, own ? count : 3);
    let cols = plan.cols;

    const write = (holder, ids) => {
      const nodes = ids.map(id => units.get(id)).filter(Boolean);

      if (nodes.some((node, at) => holder.children[at] !== node)) holder.prepend(...nodes);
    };

    if (shown === 2 && cols.length === 3) {
      if (!wrap.offsetWidth) return;

      const height = id => units.get(id)?.getBoundingClientRect().height || 0;
      // Levelled again only when the width, the choices or the set of cards shown changes, so a card
      // never jumps columns while someone is paging through it.
      const next = [wrap.offsetWidth, JSON.stringify(plan), cols[2].map(id => Boolean(height(id))).join(), key].join("|");

      if (wrap.__layoutSignature !== next) {
        const gap = parseFloat(getComputedStyle(holders[0]).rowGap) || 0;
        const total = ids => ids.map(height).filter(Boolean).reduce((sum, value) => sum + value + gap, 0);

        wrap.__layoutSides = split(total(cols[0]), total(cols[1]), cols[2].map(height), gap);
        wrap.__layoutSignature = next;
      }

      cols = [0, 1].map(side => cols[side].concat(cols[2].filter((id, at) => wrap.__layoutSides[at] === side)));
      balanced[spec.page] = cols;
    } else {
      wrap.__layoutSignature = "";
    }

    holders.forEach((holder, at) => write(holder, (cols[at] || []).concat(at ? [] : plan.hidden)));
  }

  const watched = new WeakSet();
  const pages = new WeakMap();
  let observer = null;

  // Arranges now, and again whenever the page or one of its blocks changes size.
  function watch(wrap, spec, key) {
    pages.set(wrap, { spec, key });
    observer = observer || new ResizeObserver(entries => {
      let live = entries[0].target;

      while (live && !pages.has(live)) live = live.parentElement;

      if (live) requestAnimationFrame(() => arrange(live, pages.get(live).spec, pages.get(live).key?.()));
    });
    [wrap, ...wrap.querySelectorAll("[data-layout-card]")].forEach(node => {
      if (!watched.has(node)) {
        watched.add(node);
        observer.observe(node);
      }
    });
    arrange(wrap, spec, key?.());
  }

  const onChange = listener => listeners.push(listener);

  portraitQuery?.addEventListener?.("change", tell);

  window.dashboardLayout = { orientation, columns, hidden, get, save, watch, onChange };
})();
