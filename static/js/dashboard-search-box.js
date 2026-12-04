"use strict";

// The Home page's web search box. A search opens SearXNG in a new tab.
(function () {
  // SearXNG has only its .lan name for now (.app waits for sign-on).
  const SEARXNG = "https://search.kotibot.lan";

  // One head is kept for the life of the page: Home rebuilds its cards often, and
  // moving the same nodes into the new card keeps what has been typed.
  let head = null;
  let input = null;
  let focused = false;

  function el(tag, className, text) {
    const node = document.createElement(tag);

    if (className) node.className = className;
    if (text) node.textContent = text;

    return node;
  }

  function build() {
    const brand = el("a", "ui-icon-circle dashboard-home-mode-circle dashboard-home-nowplaying-brand");
    const form = el("form", "dashboard-home-search-form");

    head = el("div", "dashboard-home-nowplaying-head");
    brand.href = `${SEARXNG}/`;
    brand.target = "_blank";
    brand.rel = "noopener";
    brand.title = "Open SearXNG";
    brand.setAttribute("aria-label", "Open SearXNG");
    brand.appendChild(el("span", "koti-icon koti-fa-magnifying-glass dashboard-home-mode-icon"));

    input = el("input", "dashboard-home-search-input");
    input.type = "search";
    input.placeholder = "Search the web";
    input.autocomplete = "off";
    input.setAttribute("aria-label", "Search the web");
    input.addEventListener("focus", () => {
      focused = true;
    });
    input.addEventListener("blur", () => {
      // A removed input also blurs; only a real blur clears the flag.
      if (input.isConnected !== false) focused = false;
    });

    form.setAttribute("role", "search");
    form.addEventListener("submit", (event) => {
      event.preventDefault();

      const query = input.value.trim();

      if (!query) return;

      window.open(`${SEARXNG}/search?q=${encodeURIComponent(query)}`, "_blank", "noopener");
      input.value = "";
    });
    form.appendChild(input);

    head.appendChild(brand);
    head.appendChild(form);
  }

  window.syncDashboardHomeSearch = function (home) {
    const section = home?.querySelector?.("[data-home-search]");

    if (!section) return;

    if (!head) build();

    if (head.parentNode === section) return;

    section.replaceChildren(head);

    if (focused) setTimeout(() => input.focus(), 0);
  };
})();
