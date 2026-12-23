// Landscape footer layout: named tiles in groups, left to right, each group at most two rows. The nav's
// column gap separates tiles and groups alike; a tile's end margin adds room after its group (Dashboard).
// Portrait keeps the tab bar and does nothing here.
(function () {
  // The tiles of one group that go on the top row and on the bottom row. Smart Home puts one over two,
  // Office two over one, Media alternates so five read as two over three.
  function rows(tiles, kind) {
    if (tiles.length < 2) return [tiles];

    if (kind === "media") {
      return [tiles.filter((_, i) => i % 2 === 1), tiles.filter((_, i) => i % 2 === 0)];
    }

    const top = kind === "office" ? Math.ceil(tiles.length / 2) : Math.floor(tiles.length / 2);

    return [tiles.slice(0, top), tiles.slice(top)];
  }

  // groups: [{ kind, count, after }] left to right. Returns each tile's [x, y] per group, in the group's
  // own order, and the size of the whole block.
  function tiles(groups, width, height, gap) {
    const tall = groups.some(group => group.count > 1);
    const block = tall ? height * 2 + gap : height;
    let x = 0;
    let after = 0;

    const placed = groups.map((group, index) => {
      const lines = rows(Array.from({ length: group.count }, (_, i) => i), group.kind);
      const span = count => count * width + (count - 1) * gap;
      const wide = span(Math.max(...lines.map(line => line.length)));
      const points = [];

      if (index) x += gap + after;

      lines.forEach((line, row) => {
        const top = lines.length === 1 ? (block - height) / 2 : row * (height + gap);
        const left = x + (wide - span(line.length)) / 2;

        line.forEach((tile, i) => {
          points[tile] = [left + i * (width + gap), top];
        });
      });

      x += wide;
      after = group.after || 0;

      return points;
    });

    return { groups: placed, width: x, height: block };
  }

  window.dashboardAsideTiles = tiles;

  const observed = new WeakMap();

  function clear(nav) {
    nav.style.removeProperty("inline-size");
    nav.style.removeProperty("block-size");
    nav.style.removeProperty("margin-block-end");
    nav.style.removeProperty("--aside-scale");
  }

  function kindOf(group) {
    if (group.matches(".aside-group-docs")) return "office";
    if (group.matches(".aside-group-entertainment")) return "media";

    return "smart";
  }

  window.layoutDashboardAside = function (el) {
    const aside = el || document.getElementById("dashboardAside");
    const nav = aside?.querySelector?.(".aside-nav");

    if (!nav) return;

    if (!window.matchMedia?.("(min-aspect-ratio: 2/3)")?.matches) {
      clear(nav);
      return;
    }

    const used = [...nav.querySelectorAll(".aside-group")]
      .map(group => ({
        group,
        links: [...group.querySelectorAll(":scope > .aside-link")].filter(link => link.getClientRects().length)
      }))
      .filter(entry => entry.links.length);

    const first = used[0]?.links[0];
    const width = first?.offsetWidth || 0;
    const height = first?.offsetHeight || 0;

    if (!width || !height) return;

    const gap = parseFloat(getComputedStyle(nav).columnGap) || 0;
    const box = getComputedStyle(aside);
    const available = aside.clientWidth - (parseFloat(box.paddingLeft) || 0) - (parseFloat(box.paddingRight) || 0);
    const result = tiles(used.map(({ group, links }) => ({
      kind: kindOf(group),
      count: links.length,
      after: parseFloat(getComputedStyle(links[0]).marginRight) || 0
    })), width, height, gap);
    const scale = available > 0 && result.width > available ? available / result.width : 1;

    used.forEach(({ links }, index) => {
      links.forEach((link, i) => {
        link.style.setProperty("--x", `${result.groups[index][i][0]}px`);
        link.style.setProperty("--y", `${result.groups[index][i][1]}px`);
      });
    });

    nav.style.inlineSize = `${result.width}px`;
    nav.style.blockSize = `${result.height}px`;
    nav.style.setProperty("--aside-scale", String(scale));
    nav.style.marginBlockEnd = scale < 1 ? `${-result.height * (1 - scale)}px` : "";

    if (!observed.has(aside) && window.ResizeObserver) {
      const watcher = new ResizeObserver(() => {
        const current = aside.clientWidth;

        if (observed.get(aside) !== current) {
          observed.set(aside, current);
          window.layoutDashboardAside(aside);
        }
      });

      observed.set(aside, aside.clientWidth);
      watcher.observe(aside);
    }
  };

  window.addEventListener?.("resize", () => window.layoutDashboardAside?.());
})();
