"use strict";

// The page chevrons of a Home card: one down each side of the card's contents.
// A chevron is hidden when there is nothing further that way.
//
// Each card keeps one pager for the life of the page and attaches it to every
// section it builds, so the page showing survives the card being rebuilt.
(function () {
  // size() is how many entries one page holds; onTurn() redraws the card.
  window.createDashboardCardPager = function ({ size, onTurn }) {
    // The first entry showing.
    let start = 0;

    function chevron(side, direction, label, step) {
      const button = document.createElement("button");
      const glyph = document.createElement("span");

      button.className = `dashboard-home-pager is-${side}`;
      button.type = "button";
      button.hidden = true;
      button.title = label;
      button.setAttribute("aria-label", label);
      glyph.className = `koti-icon koti-fa-chevron-${direction}`;
      glyph.setAttribute("aria-hidden", "true");
      button.appendChild(glyph);
      button.addEventListener("click", () => {
        start = Math.max(0, start + step * size());
        onTurn();
      });

      return button;
    }

    const previous = chevron("previous", "left", "Previous page", -1);
    const next = chevron("next", "right", "Next page", 1);

    return {
      attach(section) {
        section.appendChild(previous);
        section.appendChild(next);
      },
      reset() {
        start = 0;
      },
      start: () => start,
      // The next page is not all loaded yet.
      runningOut: count => count < start + size() * 2,
      // The entries on the page showing. hasMore: the server holds more than these.
      page(entries, hasMore) {
        const per = size();

        if (start >= entries.length && !hasMore) start = Math.max(0, entries.length - 1);

        start -= start % per;
        previous.hidden = start === 0;
        next.hidden = !(start + per < entries.length || (hasMore && start < entries.length));

        return entries.slice(start, start + per);
      }
    };
  };
})();
