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

    function chevron(side, label, step) {
      const button = window.dashboardRowTemplate.chevron(side, label, () => {
        start = Math.max(0, start + step * size());
        onTurn();
      });

      button.hidden = true;

      return button;
    }

    const previous = chevron("previous", "Previous page", -1);
    const next = chevron("next", "Next page", 1);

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
