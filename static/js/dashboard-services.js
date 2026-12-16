"use strict";

// Settings, Services: one list of the homelab services. Each opens in place with its web address, port and the
// person's own sign-in. An Admin at home can also share it, switch it off or move it; the Pi does the work
// (subsystems/services). Sign-ins are the App Sign-ins API.
(function () {
  // key: [name, icon, the app sign-in it has]
  const SERVICES = {
    arcade: ["Arcade", "koti-icon-joystick", "arcade"],
    documents: ["Documents", "koti-fa-file-lines", "documents"],
    jukebox: ["Jukebox", "koti-fa-itunes-note", "jukebox"],
    library: ["Library", "koti-fa-landmark", "library"],
    passwords: ["Passwords", "koti-fa-lock", ""],
    photos: ["Photos", "koti-fa-image", "photos"],
    search: ["Search", "koti-fa-magnifying-glass", ""],
    theater: ["Theater", "koti-fa-film", ""],
    wiki: ["Wiki", "koti-icon-wiki-w", ""]
  };
  const SIGN_IN_ERRORS = {
    account_required: "Sign in with your own account to connect your apps.",
    sign_in_incomplete: "Enter the user name and password.",
    sign_in_refused: "The app refused that sign-in.",
    too_many_attempts: "Too many tries. Wait a few minutes.",
    app_unreachable: "The app did not answer.",
    administrator_login: "That login is an administrator. Make an ordinary account to share.",
    not_allowed: "Only an Admin can change shared logins."
  };
  const ERRORS = {
    busy: "Another change is still running.",
    not_set_up: "Changes are not set up on the Pi yet. Run the installer once.",
    home_only: "Changes are made from home.",
    bad_name: "Use lower-case letters, numbers or hyphens.",
    name_taken: "That web address is already used.",
    bad_port: "Use a port from 1024 to 65535.",
    port_taken: "That port is already used.",
    address_not_found: "The Pi's settings do not match, so nothing was changed.",
    new_address_silent: "The new address did not answer, so the old one is back.",
    failed: "The Pi could not do that. Nothing else was changed."
  };
  const POLL_MS = 2000;
  const POLL_LIMIT = 120;
  // The shared sign-in starts out named for what it is: the one account the whole household uses.
  const SHARED_NAME = "family";

  let status = { services: [] };
  let signIns = { apps: [], shared: [] };
  const open = new Set();
  const sharing = new Set();
  let working = "";

  const list = () => document.getElementById("dashboardServicesList");
  const say = (text, kind) => dashboardPivaultSay("dashboardServicesStatus", text, kind);
  const icon = name => `<span class="koti-icon ${name}" aria-hidden="true"></span>`;
  const button = (action, key, name, label, extra = "") =>
    `<button class="service-button" type="button" data-dashboard-action="${action}" data-service="${key}" aria-label="${escAttr(label)}" title="${escAttr(label)}"${extra}>${icon(name)}</button>`;

  function row(key) {
    return status.services.find(item => item.key === key) || { key, sub: "", port: null, state: "", editable: false };
  }

  function field(id, label, value, { type = "text", suffix = "", placeholder = "" } = {}) {
    return `<label class="service-field"><span>${esc(label)}</span>
      <span class="service-box"><input id="${id}" type="${type}" value="${escAttr(value)}" placeholder="${escAttr(placeholder)}" maxlength="256" autocomplete="${type === "password" ? "new-password" : "off"}" autocapitalize="off" spellcheck="false" />${suffix ? `<span class="service-suffix">${esc(suffix)}</span>` : ""}</span></label>`;
  }

  function fixed(label, value) {
    return `<div class="service-field"><span>${esc(label)}</span><span class="service-fixed">${icon("koti-fa-lock")}${esc(value)}</span></div>`;
  }

  // The user name and password line. `prefix` keeps a person's own fields apart from the shared ones.
  function signInFields(prefix, app, title) {
    if (!app) return "";

    const saved = app.connected ? "Saved" : "";
    const secret = app.kind === "token" ? "API token" : app.kind === "either" ? "Password or API token" : "Password";

    return `${title ? `<h3>${esc(title)}</h3>` : ""}
      <div class="service-line">
        ${app.kind === "token" ? "" : field(`${prefix}User-${app.key}`, "User name", app.username || (prefix === "shared" ? SHARED_NAME : ""))}
        ${field(`${prefix}Secret-${app.key}`, secret, "", { type: "password", placeholder: saved || (app.given ? "Shared login" : "") })}
      </div>`;
  }

  function addressLine(key, item) {
    const editable = status.manage && item.editable;
    const address = editable
      ? field(`serviceName-${key}`, "Web address", item.sub, { suffix: ".kotibot.lan" })
      : fixed("Web address", `${item.sub}.kotibot.lan`);
    const port = !item.port ? ""
      : editable ? field(`servicePort-${key}`, "Port", item.port) : fixed("Port", item.port);

    return `<div class="service-line${port ? " has-port" : ""}">${address}${port}</div>`;
  }

  function card(key) {
    const [name, glyph, app] = SERVICES[key];
    const item = row(key);
    const isOpen = open.has(key);
    const own = signIns.apps.find(entry => entry.key === app);
    const common = signIns.shared.find(entry => entry.key === app);
    const down = item.state === "down";
    const toggle = status.manage && item.state
      ? `<button class="service-switch" type="button" role="switch" aria-checked="${item.state === "on"}" aria-label="${escAttr(name)} on" data-dashboard-action="service-switch" data-service="${key}"${working ? " disabled" : ""}><span></span></button>`
      : "";
    const disconnect = own?.connected ? button("service-disconnect", key, "koti-fa-ban", "Disconnect my sign-in") : "";
    const save = own || (status.manage && item.editable)
      ? `<button class="service-text-button service-primary" type="button" data-dashboard-action="service-save" data-service="${key}">Save</button>` : "";
    const actions = isOpen && (disconnect || save)
      ? `<div class="service-actions"><span>${disconnect}</span><span>${save}</span></div>` : "";
    const shared = isOpen && common && sharing.has(key) ? `
      ${signInFields("shared", common, "Everyone else's sign-in")}
      <div class="service-actions"><span></span><span>
        ${common.connected ? `<button class="service-text-button" type="button" data-dashboard-action="service-shared-remove" data-service="${key}">Remove</button>` : ""}
        <button class="service-text-button service-primary" type="button" data-dashboard-action="service-shared-save" data-service="${key}">Save</button>
      </span></div>` : "";

    return `<section class="service-card" data-service="${key}">
      <div class="service-row">
        <span class="service-circle">${icon(glyph)}${down ? `<span class="service-warning" title="Not running">${icon("koti-fa-triangle-exclamation")}</span>` : ""}</span>
        <h2>${esc(name)}</h2>
        <a class="service-button" href="${escAttr(window.dashboardServiceUrl(key))}" target="_blank" rel="noopener" aria-label="Open ${escAttr(name)}" title="Open ${escAttr(name)}">${icon("koti-fa-arrow-up-right-from-square")}</a>
        <span class="service-gap"></span>
        ${common ? button("service-sharing", key, "koti-fa-users", `Share ${name}`, ` aria-pressed="${Boolean(common.connected)}"`) : ""}
        ${toggle}
        ${button("service-expand", key, isOpen ? "koti-fa-chevron-up" : "koti-fa-chevron-down", `${isOpen ? "Close" : "Open"} ${name} settings`, ` aria-expanded="${isOpen}"`)}
      </div>
      ${isOpen ? `${addressLine(key, item)}${signInFields("own", own, "")}${actions}${shared}` : ""}
    </section>`;
  }

  // Typed values stay while another card is redrawn.
  function draw() {
    const host = list();
    if (!host) return;

    const typed = new Map([...host.querySelectorAll("input")].map(input => [input.id, [input.value, input.defaultValue]]));
    host.innerHTML = Object.keys(SERVICES).map(card).join("");
    for (const input of host.querySelectorAll("input")) {
      const before = typed.get(input.id);
      if (before && before[0] !== before[1]) input.value = before[0];
    }
  }

  function take(data) {
    status = data;
    window.dashboardServiceAddresses?.(data.services || []);
  }

  async function read() {
    const [services, apps] = await Promise.all([
      dashboardPivaultJson("/api/services"),
      dashboardPivaultJson("/api/app-sign-ins")
    ]);
    if (apps.ok) signIns = apps.data;
    if (services.ok) take(services.data);
    return services;
  }

  // The Pi does the work on its own time. A move restarts the web server, so a failed poll is expected.
  async function change(key, body, message) {
    if (working) return false;
    working = key;
    say(message);
    draw();

    try {
      const asked = await dashboardPivaultJson(`/api/services/manage${key ? `/${encodeURIComponent(key)}` : ""}`, body);
      if (!asked.ok) {
        say(ERRORS[asked.data.error] || "That did not work.", "error");
        return false;
      }

      for (let attempt = 0; attempt < POLL_LIMIT; attempt += 1) {
        await new Promise(resolve => setTimeout(resolve, POLL_MS));
        let next = null;
        try { next = await dashboardPivaultJson("/api/services"); } catch (err) { continue; }
        if (!next.ok || next.data.busy || next.data.last?.id !== asked.data.id) continue;

        take(next.data);
        say(next.data.last.ok ? "" : ERRORS[next.data.last.error] || "That did not work.", next.data.last.ok ? "" : "error");
        return next.data.last.ok;
      }

      say("The Pi has not answered. Open this page again in a few minutes.", "error");
      return false;
    } catch (err) {
      say("That did not work.", "error");
      return false;
    } finally {
      working = "";
      draw();
    }
  }

  async function signIn(app, body) {
    say(body.remove ? "" : "Checking with the app…");
    let result = { ok: false, data: {} };
    try { result = await dashboardPivaultJson(`/api/app-sign-ins/${encodeURIComponent(app)}`, body); } catch (err) { /* shown below */ }

    if (!result.ok) {
      say(SIGN_IN_ERRORS[result.data.error] || "That did not work.", "error");
      return false;
    }

    signIns = result.data;
    say("");
    return true;
  }

  const typed = id => document.getElementById(id)?.value || "";

  async function save(key) {
    const app = SERVICES[key][2];
    const secret = typed(`ownSecret-${app}`);
    const item = row(key);
    const nameInput = document.getElementById(`serviceName-${key}`);
    const name = nameInput ? nameInput.value.trim().toLowerCase() : item.sub;
    const port = document.getElementById(`servicePort-${key}`)?.value.trim() || String(item.port || "");
    const moved = Boolean(nameInput) && (name !== item.sub || port !== String(item.port || ""));

    if (!secret && !moved) return say("Nothing has changed.");
    if (secret && !await signIn(app, { username: typed(`ownUser-${app}`), secret })) return;
    if (secret) document.getElementById(`ownSecret-${app}`).value = "";
    if (moved) await change(key, { op: "edit", name, port }, `Moving ${SERVICES[key][0]}…`);
    else draw();
  }

  async function act(action, key) {
    if (action === "service-expand") {
      if (!open.delete(key)) open.add(key);
      return draw();
    }
    if (action === "service-sharing") {
      // The fields are inside the card, so sharing opens it.
      if (open.has(key) && sharing.has(key)) sharing.delete(key);
      else {
        sharing.add(key);
        open.add(key);
      }
      return draw();
    }
    if (action === "service-switch") {
      const on = row(key).state !== "on";
      return change(key, { op: on ? "on" : "off" }, `Turning ${SERVICES[key][0]} ${on ? "on" : "off"}…`);
    }
    if (action === "service-save") return save(key);

    const app = SERVICES[key][2];
    if (action === "service-disconnect" && await signIn(app, { remove: true })) return draw();
    if (action === "service-shared-remove" && await signIn(app, { remove: true, shared: true })) return draw();
    if (action === "service-shared-save" &&
        await signIn(app, { shared: true, username: typed(`sharedUser-${app}`), secret: typed(`sharedSecret-${app}`) })) {
      document.getElementById(`sharedSecret-${app}`).value = "";
      return draw();
    }
  }

  window.runDashboardServiceAction = (action, key) => (SERVICES[key] ? act(action, key) : undefined);

  window.showDashboardServicesModal = async function () {
    if (!dashboardPivaultOpenModal("dashboardServicesModal")) return;

    say("");
    draw();
    let result = { ok: false };
    try { result = await read(); } catch (err) { /* shown below */ }
    draw();

    if (!result.ok) say("Services could not be loaded.", "error");
    else if (status.admin && !status.home) say(ERRORS.home_only);
    else if (status.admin && !status.ready) say(ERRORS.not_set_up);
    else if (status.manage) await change("", {}, "");
  };

  window.hideDashboardServicesModal = function () {
    // Nothing typed stays in the page.
    const host = list();
    if (host) host.innerHTML = "";
    open.clear();
    sharing.clear();
    dashboardPivaultCloseModal("dashboardServicesModal");
  };

  // Links elsewhere follow a renamed or moved service from the moment the page loads.
  if (typeof dashboardPivaultJson === "function") {
    dashboardPivaultJson("/api/services")
      .then(result => { if (result.ok) take(result.data); })
      .catch(() => {});
  }
})();
