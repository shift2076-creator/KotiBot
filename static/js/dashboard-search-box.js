"use strict";

// The Dashboard header's search: one box and a button for each place to search. Only the web is searched so
// far, in SearXNG in a new tab; the other buttons hold the person's choice until those searches are built.
(function () {
  // SearXNG has only its .lan name for now (.app waits for sign-on).
  const SEARXNG = "https://search.kotibot.lan";

  window.initDashboardHeaderSearch = function (form) {
    if (!form) return;

    const input = form.querySelector(".dashboard-header-search-input");
    const scopes = Array.from(form.querySelectorAll("[data-search-scope]"));
    const all = form.querySelector("[data-search-all]");
    const isOn = button => button.getAttribute("aria-pressed") === "true";
    const press = (button, on) => button.setAttribute("aria-pressed", String(on));

    // The box and the all button say what is picked.
    function sync() {
      const picked = scopes.filter(isOn);
      const every = picked.length === scopes.length;
      const label = every ? "Deselect all" : "Select all";

      press(all, every);
      all.setAttribute("aria-label", label);
      all.title = label;

      if (every) input.placeholder = "Search everything";
      else if (picked.length) input.placeholder = `Search ${picked.map(button => button.dataset.searchLabel).join(", ")}`;
      else input.placeholder = "Turn on a place to search";
    }

    scopes.forEach(button => button.addEventListener("click", () => {
      press(button, !isOn(button));
      sync();
    }));
    all.addEventListener("click", () => {
      const on = !scopes.every(isOn);

      scopes.forEach(button => press(button, on));
      sync();
    });
    form.addEventListener("submit", event => {
      event.preventDefault();

      const query = input.value.trim();

      if (!query || !scopes.some(button => button.dataset.searchScope === "web" && isOn(button))) return;

      window.open(`${SEARXNG}/search?q=${encodeURIComponent(query)}`, "_blank", "noopener");
      input.value = "";
    });
  };

  window.initDashboardHeaderSearch(document.getElementById("headerSearch"));
})();
