// Two-column Home: the third column's cards go under columns one and two, split so the two columns
// end as close to level as possible. One and three columns keep every card where the markup put it.
(() => {
  // For each card height: 0 puts it under column one, 1 under column two. A hidden card has height 0.
  function split(left, right, heights, gap) {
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

  if (typeof module !== "undefined") module.exports = { split };
  if (typeof window === "undefined") return;

  const watched = new WeakSet();
  let observer = null;
  let signature = "";

  const heightOf = node => node.getBoundingClientRect().height;

  function place(wrap) {
    const columns = Array.from(wrap.querySelectorAll(":scope > .dashboard-home-column"));

    if (columns.length !== 3 || !wrap.offsetWidth) return;

    // The third column's cards, in markup order, remembered before any of them moves.
    const extras = wrap.__homeExtras || (wrap.__homeExtras = Array.from(columns[2].children));
    const two = getComputedStyle(wrap).gridTemplateColumns.split(" ").length === 2;
    const heights = extras.map(heightOf);
    // Cards are placed again only when the layout, the width or the set of cards shown changes, so a
    // card never jumps columns while someone is paging through it.
    // The person's Dashboard choices count too: hiding a card or adding rows changes both columns.
    const next = two ? `${wrap.offsetWidth}:${heights.map(Boolean).join()}:${window.dashboardHomePrefs?.key() || ""}` : "";

    if (next === signature && extras.every(card => two === (card.parentNode !== columns[2]))) return;

    signature = next;

    if (!two) {
      if (extras.some(card => card.parentNode !== columns[2])) columns[2].append(...extras);
      return;
    }

    const gap = parseFloat(getComputedStyle(columns[0]).rowGap) || 0;
    const own = column => Array.from(column.children)
      .filter(child => !extras.includes(child) && heightOf(child))
      .reduce((total, child) => total + heightOf(child) + gap, 0);

    split(own(columns[0]), own(columns[1]), heights, gap).forEach((side, index) => {
      columns[side].appendChild(extras[index]);
    });
  }

  window.syncDashboardHomeColumns = function (home) {
    const wrap = home && home.querySelector(":scope > .dashboard-home-control-wrap");

    if (!wrap) return;

    observer = observer || new ResizeObserver(entries => {
      const live = entries[0].target.closest(".dashboard-home-control-wrap");

      if (live) requestAnimationFrame(() => place(live));
    });

    [wrap, ...wrap.querySelectorAll(".dashboard-home-block")].forEach(node => {
      if (!watched.has(node)) {
        watched.add(node);
        observer.observe(node);
      }
    });

    place(wrap);
  };
})();
