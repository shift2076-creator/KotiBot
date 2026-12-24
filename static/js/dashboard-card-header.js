// Card header template: the title row of every Dashboard card (icon and name in one box, then the card's buttons).
// Its spacing and look are in style.css; a card says what its icon and name are and adds its own link and buttons.
(function () {
  const HEAD = "dashboard-home-nowplaying-head";
  const BRAND = "dashboard-home-nowplaying-brand";
  const TITLE = "dashboard-home-nowplaying-title";

  // For cards built node by node. icon: the koti-icon class that draws it. linked: the box is an <a>, for the
  // card to point somewhere.
  window.dashboardCardHeader = function ({ title, icon, linked = false }) {
    const row = document.createElement("div");
    const brand = document.createElement(linked ? "a" : "div");
    const glyph = document.createElement("span");
    const name = document.createElement("h2");

    row.className = HEAD;
    brand.className = BRAND;
    glyph.className = `koti-icon ${icon} dashboard-home-mode-icon`;
    glyph.setAttribute("aria-hidden", "true");
    name.className = TITLE;
    name.textContent = title;
    brand.appendChild(glyph);
    brand.appendChild(name);
    row.appendChild(brand);

    return { row, brand };
  };

  // For cards written as markup. Every argument is the card's own markup, never text from a service.
  window.dashboardCardHeaderHtml = function ({ title, icon, rowClass, brandAttributes = "", tools = "" }) {
    return `<div class="${HEAD} ${rowClass}">
        <div ${brandAttributes}class="${BRAND}">${icon}<h2 class="${TITLE}">${title}</h2></div>${tools}
      </div>`;
  };
})();
