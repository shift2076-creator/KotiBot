// Header template: the title row of every Dashboard card, zone and device (icon and name in one box, then the
// buttons). Spacing and look are in style.css; a caller says what its name is, whether it has an icon, and adds its
// own buttons. Leave icon out for a title without one.
(function () {
  const HEAD = "dashboard-home-nowplaying-head";
  const BRAND = "dashboard-home-nowplaying-brand";
  const TITLE = "dashboard-home-nowplaying-title";

  // For cards built node by node. icon: the koti-icon class that draws it, left out for none. linked: the box is
  // an <a>, for the card to point somewhere.
  window.dashboardCardHeader = function ({ title, icon, linked = false }) {
    const row = document.createElement("div");
    const brand = document.createElement(linked ? "a" : "div");
    const glyph = icon ? document.createElement("span") : null;
    const name = document.createElement("h2");

    row.className = HEAD;
    brand.className = BRAND;
    if (glyph) {
      glyph.className = `koti-icon ${icon} dashboard-home-mode-icon`;
      glyph.setAttribute("aria-hidden", "true");
      brand.appendChild(glyph);
    }
    name.className = TITLE;
    name.textContent = title;
    brand.appendChild(name);
    row.appendChild(brand);

    return { row, brand };
  };

  // The shape every markup header shares. rowAttributes and brandAttributes are whole attributes.
  const headerHtml = ({ rowAttributes, brandAttributes, icon = "", name, extra = "", tools = "" }) =>
    `<div ${rowAttributes}>
        <div ${brandAttributes}>${icon}${name}${extra}</div>${tools}
      </div>`;

  // Every argument below is the caller's own markup: text from a device or service must arrive already escaped.
  window.dashboardCardHeaderHtml = function ({ title, icon, rowClass, brandAttributes = "", tools = "" }) {
    return headerHtml({
      rowAttributes: `class="${HEAD} ${rowClass}"`,
      brandAttributes: `${brandAttributes}class="${BRAND}"`,
      icon,
      name: `<h2 class="${TITLE}">${title}</h2>`,
      tools
    });
  };

  // A zone on the Smart Home page and card. The title drags to reorder; the zone's readings and buttons are
  // filled in later.
  window.dashboardZoneHeaderHtml = function ({ title, icon = "" }) {
    return headerHtml({
      rowAttributes: 'class="room-head"',
      brandAttributes: 'class="room-title-wrap"',
      icon: icon && `<span class="ui-icon-circle dashboard-zone-icon" aria-hidden="true">${icon}</span>`,
      name: `<h3 class="modal-section-title room-title dashboard-zone-drag-handle" title="Drag to reorder" data-dashboard-zone-drag-handle>${title}</h3>`,
      extra: '<span class="room-environment" data-room-environment hidden></span>',
      tools: '<div class="room-actions" data-room-actions></div>'
    });
  };

  // A device: icon, name over its type, then its buttons.
  window.dashboardDeviceHeaderHtml = function ({
    title, subtitle, icon, actions, extra = "", headClass = "lone", headAttributes = "", actionsClass = ""
  }) {
    return headerHtml({
      rowAttributes: `class="card-head ${headClass}"${headAttributes}`,
      brandAttributes: 'class="status-area"',
      icon,
      name: `<div class="card-title-group"><div class="card-title">${title}</div><div class="card-type-label">${subtitle}</div></div>`,
      extra,
      tools: `<div class="card-actions${actionsClass ? ` ${actionsClass}` : ""}">${actions}</div>`
    });
  };
})();
