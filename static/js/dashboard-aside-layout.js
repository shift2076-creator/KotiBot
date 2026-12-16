"use strict";

// Landscape footer layout. Every icon sits on one honeycomb (each circle's nearest neighbours are one
// circle plus one gap away). The groups are packed left to right: the gap between the nearest circles of
// two groups is RATIO times the gap inside a group, and RATIO flexes between MIN_RATIO and MAX_RATIO
// with the width the footer has. A group of three is a triangle (A on its base, then V on its tip, and
// so on), five is a W (after an A) or an M (after a V), and two or four are a zigzag. A category with one
// icon sits on the honeycomb too (a top or a bottom row); only Home and Settings are centred between
// the rows, as does the single Smart Home icon of a combined account. Portrait keeps the tab bar and does nothing here.
(function () {
  const MIN_RATIO = 1.75;
  const MAX_RATIO = 3;
  const ROW = Math.sqrt(3) / 2;

  // Circle centres of one group, relative to its left circle, on a row of 0 (top) to `rows` (bottom).
  function localPoints(count, flip, shape, step, rows, centered) {
    const half = step / 2;

    if (count === 1 && centered) return [[0, rows / 2]];

    if (count === 3) {
      return shape === "tip"
        ? [[0, 0], [step, 0], [half, rows]]
        : [[half, 0], [0, rows], [step, rows]];
    }

    return Array.from({ length: count }, (_, k) => [k * half, (k % 2 === 0) !== flip ? 0 : rows]);
  }

  // counts: the icons in each group, left to right; `centered[i]` is true for a single icon (Home,
  // Settings) that sits between the rows instead of on the honeycomb. Returns each group's circle centres,
  // the width and height of the icons, and where each group's name goes.
  function lattice(counts, ratio, size, gap, centered = []) {
    const step = size + gap;
    const rows = step * ROW;
    const reach = size + ratio * gap;
    const placed = [];
    const groups = [];
    let triangles = 0;
    let last = "";

    const fit = points => {
      let x = 0;

      for (const [px, py] of placed) {
        for (const [lx, ly] of points) {
          const dy = Math.abs(py - ly);

          if (dy < reach) x = Math.max(x, px - lx + Math.sqrt(reach * reach - dy * dy));
        }
      }

      return x;
    };

    for (const [index, count] of counts.entries()) {
      let shape = "base";
      let flips = [false];

      if (count === 3) {
        shape = triangles++ % 2 === 0 ? "base" : "tip";
        last = shape === "base" ? "A" : "V";
      } else if (count === 5) {
        flips = [last === "V"];
      } else if (count !== 1 || !centered[index]) {
        flips = [false, true];
      }

      let best = null;

      for (const flip of flips) {
        const points = localPoints(count, flip, shape, step, rows, centered[index]);
        const x = fit(points);

        if (!best || x < best.x - 0.01) best = { points, x };
      }

      const points = best.points.map(([x, y]) => [x + best.x, y]);

      placed.push(...points);
      groups.push({ points });
    }

    const xs = placed.map(point => point[0]);
    const ys = placed.map(point => point[1]);
    const minX = Math.min(...xs);
    const minY = Math.min(...ys);
    const half = size / 2;

    for (const group of groups) {
      group.points = group.points.map(([x, y]) => [x - minX + half, y - minY + half]);

      const gx = group.points.map(point => point[0]);

      group.centerX = (Math.min(...gx) + Math.max(...gx)) / 2;
    }

    return {
      groups,
      width: Math.max(...xs) - minX + size,
      height: Math.max(...ys) - minY + size
    };
  }

  // The widest ratio (MIN_RATIO to MAX_RATIO) that fits `available`. If even MIN_RATIO is too wide the
  // footer is scaled down instead of letting the gaps get tighter.
  function fitRatio(counts, available, size, gap, centered) {
    const widthAt = ratio => lattice(counts, ratio, size, gap, centered).width;

    if (!(available > 0) || widthAt(MAX_RATIO) <= available) return { ratio: MAX_RATIO, scale: 1 };

    const narrowest = widthAt(MIN_RATIO);

    if (narrowest >= available) return { ratio: MIN_RATIO, scale: available / narrowest };

    let low = MIN_RATIO;
    let high = MAX_RATIO;

    for (let i = 0; i < 24; i += 1) {
      const middle = (low + high) / 2;

      if (widthAt(middle) <= available) low = middle;
      else high = middle;
    }

    return { ratio: low, scale: 1 };
  }

  window.dashboardAsideLattice = lattice;
  window.dashboardAsideFitRatio = fitRatio;
  window.DASHBOARD_ASIDE_RATIOS = { min: MIN_RATIO, max: MAX_RATIO };

  const observed = new WeakMap();

  function clear(nav) {
    nav.style.removeProperty("inline-size");
    nav.style.removeProperty("block-size");
    nav.style.removeProperty("margin-block-end");
    nav.style.removeProperty("--aside-scale");
  }

  window.layoutDashboardAside = function (el) {
    const aside = el || document.getElementById("dashboardAside");
    const nav = aside?.querySelector?.(".aside-nav");

    if (!nav) return;

    if (!window.matchMedia?.("(min-aspect-ratio: 2/3)")?.matches) {
      clear(nav);
      return;
    }

    const groups = [...nav.querySelectorAll(".aside-group")].map(group => ({
      group,
      links: [...group.querySelectorAll(":scope > .aside-link")].filter(link => link.getClientRects().length)
    }));

    for (const { group, links } of groups) {
      const title = group.querySelector(":scope > .aside-group-title");

      if (title) title.hidden = links.length === 0;
    }

    const used = groups.filter(entry => entry.links.length);
    const circle = nav.querySelector(".aside-circle");
    const size = circle?.getBoundingClientRect().width || 0;

    if (!used.length || !size) return;

    const style = getComputedStyle(nav);
    const gap = parseFloat(style.columnGap) || 0;
    const box = getComputedStyle(aside);
    const available = aside.clientWidth - (parseFloat(box.paddingLeft) || 0) - (parseFloat(box.paddingRight) || 0);
    const counts = used.map(entry => entry.links.length);
    const centered = used.map(entry => entry.group.matches(".aside-group-brand, .aside-group-combined, .aside-group-settings"));
    const { ratio, scale } = fitRatio(counts, available, size, gap, centered);
    const result = lattice(counts, ratio, size, gap, centered);

    const titles = [];

    used.forEach(({ group, links }, index) => {
      const place = result.groups[index];

      links.forEach((link, i) => {
        link.style.setProperty("--x", `${place.points[i][0] - size / 2}px`);
        link.style.setProperty("--y", `${place.points[i][1] - size / 2}px`);
      });

      const title = group.querySelector(":scope > .aside-group-title");

      if (title) {
        title.style.setProperty("--x", `${place.centerX}px`);
        titles.push({ title, centerX: place.centerX, width: title.getBoundingClientRect().width });
      }
    });

    // Names sit under their groups. Two neighbours that are too close for both names on one line (a pair of
    // single-icon categories) put the second one a line lower.
    const line = titles.reduce((tallest, entry) => Math.max(tallest, entry.title.getBoundingClientRect().height), 0);
    const reached = [-Infinity, -Infinity];
    let lines = 0;

    for (const { title, centerX, width } of titles) {
      const row = reached[0] + gap / 2 <= centerX - width / 2 ? 0 : 1;

      reached[row] = centerX + width / 2;
      lines = Math.max(lines, row + 1);
      title.style.setProperty("--y", `${result.height + gap / 2 + row * line}px`);
    }

    const height = result.height + (lines ? gap / 2 + lines * line : 0);

    nav.style.inlineSize = `${result.width}px`;
    nav.style.blockSize = `${height}px`;
    nav.style.setProperty("--aside-scale", String(scale));
    nav.style.marginBlockEnd = scale < 1 ? `${-height * (1 - scale)}px` : "";

    if (!observed.has(aside) && window.ResizeObserver) {
      const watcher = new ResizeObserver(() => {
        const width = aside.clientWidth;

        if (observed.get(aside) !== width) {
          observed.set(aside, width);
          window.layoutDashboardAside(aside);
        }
      });

      observed.set(aside, aside.clientWidth);
      watcher.observe(aside);
    }
  };

  window.addEventListener?.("resize", () => window.layoutDashboardAside?.());
})();
