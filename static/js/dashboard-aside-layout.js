// Landscape footer layout: the groups are the sections of a honeycomb (dashboard-honeycomb.js), in the order
// they are written, so the Dashboard is section 0. The nav's column gap separates tiles and rows, its row gap
// sections. Portrait keeps the tab bar and does nothing here.
(function () {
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

    const used = [...nav.querySelectorAll(".aside-group")]
      .map(group => [...group.querySelectorAll(":scope > .aside-link")].filter(link => link.getClientRects().length))
      .filter(links => links.length);

    const first = used[0]?.[0];
    const width = first?.offsetWidth || 0;
    const height = first?.offsetHeight || 0;

    if (!width || !height) return;

    const spacing = getComputedStyle(nav);
    const gap = parseFloat(spacing.columnGap) || 0;
    const space = parseFloat(spacing.rowGap) || 0;
    const box = getComputedStyle(aside);
    const available = aside.clientWidth - (parseFloat(box.paddingLeft) || 0) - (parseFloat(box.paddingRight) || 0);
    // The rows overlap so the house roofs of one nest between those of the other.
    const lineGap = -height * 21 / 106;
    const result = window.dashboardHoneycomb(used.map(links => links.length), { width, height, gap, lineGap, space });
    const scale = available > 0 && result.width > available ? available / result.width : 1;

    used.forEach((links, index) => {
      links.forEach((link, i) => {
        link.style.setProperty("--x", `${result.sections[index][i][0]}px`);
        link.style.setProperty("--y", `${result.sections[index][i][1]}px`);
        link.setAttribute("data-row", result.sections[index][i][1] ? "1" : "0");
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
