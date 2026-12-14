"use strict";

// The Dashboard header's search: one box, a button that searches the web in SearXNG (a new tab) and one that
// searches KotiBot (the results page, dashboard-search-page.js). Enter searches KotiBot.
(function () {
  // SearXNG has only its .lan name for now (.app waits for sign-on).
  const SEARXNG = "https://search.kotibot.lan";

  window.initDashboardHeaderSearch = function (form) {
    if (!form) return;

    const input = form.querySelector(".dashboard-header-search-input");

    form.querySelector("[data-search-web]").addEventListener("click", () => {
      const query = input.value.trim();

      window.open(query ? `${SEARXNG}/search?q=${encodeURIComponent(query)}` : `${SEARXNG}/`, "_blank", "noopener");
    });
    form.addEventListener("submit", event => {
      event.preventDefault();

      if (input.value.trim()) window.showSearchPage(input.value);
      else input.focus();
    });
  };

  window.initDashboardHeaderSearch(document.getElementById("headerSearch"));
})();
