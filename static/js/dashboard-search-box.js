"use strict";

// The Dashboard header's search: one box and one button that switches where it searches, KotiBot (the results
// page, dashboard-search-page.js) or the web in SearXNG (a new tab). Enter searches the one showing; the choice is
// kept in this browser.
(function () {
  const KEY = "kotibot.headerSearchScope";
  const LABEL = { kotibot: "Searching KotiBot. Switch to the web", web: "Searching the web. Switch to KotiBot" };

  function remembered() {
    try {
      return window.localStorage && window.localStorage.getItem(KEY) === "web" ? "web" : "kotibot";
    } catch (err) {
      return "kotibot";
    }
  }

  function remember(scope) {
    try {
      if (window.localStorage) window.localStorage.setItem(KEY, scope);
    } catch (err) {
      // Private browsing: the choice lasts until the page closes.
    }
  }

  window.initDashboardHeaderSearch = function (form) {
    if (!form) return;

    const input = form.querySelector(".dashboard-header-search-input");
    const toggle = form.querySelector("[data-search-scope]");
    let scope = remembered();

    function show() {
      toggle.dataset.scope = scope;
      toggle.setAttribute("aria-label", LABEL[scope]);
      toggle.setAttribute("title", LABEL[scope]);
    }

    show();
    toggle.addEventListener("click", () => {
      scope = scope === "web" ? "kotibot" : "web";
      remember(scope);
      show();
      input.focus();
    });
    form.addEventListener("submit", event => {
      event.preventDefault();

      const query = input.value.trim();

      if (!query) {
        input.focus();
        return;
      }

      if (scope === "web") {
        const SEARXNG = window.dashboardServiceUrl("search").replace(/\/$/, "");

        window.open(`${SEARXNG}/search?q=${encodeURIComponent(query)}`, "_blank", "noopener");
      } else {
        window.showSearchPage(input.value);
      }
    });
  };

  window.initDashboardHeaderSearch(document.getElementById("headerSearch"));
})();
