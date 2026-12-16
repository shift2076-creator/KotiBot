"use strict";

// The one place that decides where a link to a homelab service points.
// Opened on kotibot.lan, every service link uses its <name>.kotibot.lan address; opened on kotibot.app, its
// <name>.kotibot.app address. Any other host (an IP address, localhost) keeps the old host:port form.
// Subdomains match the Caddy blocks and DNS names in the homelab (see docs); a service with no subdomain of its
// own has none to follow.
(function () {
  const DOMAIN = /(?:^|\.)(kotibot\.(?:lan|app))$/i;

  // The PiVault portal pages have no .lan name; on .lan they are still only served at the Pi's IP address.
  const PIVAULT_LAN_HOST = "192.168.4.90";

  const SERVICES = {
    documents: { subdomain: "paperless", port: 8085 },
    photos: { subdomain: "photos", port: 8446 },
    arcade: { subdomain: "arcade", port: 8000 },
    library: { subdomain: "library", port: 8083 },
    jukebox: { subdomain: "music", path: "/music/" },
    theater: { subdomain: "jellyfin", port: 8096 },
    wiki: { subdomain: "wiki", port: 8084 },
    // SearXNG has only its .lan name for now (.app waits for sign-on).
    search: { subdomain: "search", lanOnly: true },
    passwords: { subdomain: "vault", port: 8448 },
    addUser: { path: "/users/add", lanHost: PIVAULT_LAN_HOST },
    // Pocket ID is reached by one name everywhere: passkeys are tied to it, so it never follows the page's domain.
    signin: { host: "id.kotibot.app" }
  };

  function here() {
    return (typeof window !== "undefined" && window.location) || globalThis.location || {};
  }

  function domainOf(hostname) {
    const match = DOMAIN.exec(String(hostname || ""));

    return match ? match[1].toLowerCase() : "";
  }

  // An Admin can rename or move a service on Settings, Services; the server says where each one is now.
  window.dashboardServiceAddresses = function (rows) {
    for (const row of rows) {
      const service = SERVICES[row.key];

      if (!service) continue;
      if (row.sub) service.subdomain = row.sub;
      if (row.port && service.port) service.port = row.port;
    }

    if (typeof document === "undefined" || !document.querySelectorAll) return;

    for (const link of document.querySelectorAll(".aside-link[data-aside][href]")) {
      const key = link.getAttribute("data-aside");
      if (SERVICES[key]) link.setAttribute("href", window.dashboardServiceUrl(key));
    }
  };

  window.dashboardServiceOnKotibotDomain = function () {
    return domainOf(here().hostname) !== "";
  };

  window.dashboardServiceUrl = function (key, path) {
    const service = SERVICES[key];

    if (!service) return "";
    if (service.host) return `https://${service.host}${path || service.path || "/"}`;

    const hostname = String(here().hostname || "");
    const domain = service.lanOnly ? "kotibot.lan" : domainOf(hostname);
    const tail = path || service.path || "/";

    if (domain && service.subdomain) return `https://${service.subdomain}.${domain}${tail}`;

    const host = domain === "kotibot.lan" && service.lanHost ? service.lanHost : hostname;
    const port = service.port ? `:${service.port}` : "";

    return `https://${host}${port}${tail}`;
  };
})();
