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
  const STEAM_ERRORS = {
    account_required: "Sign in with your own account to link Steam.",
    not_set_up: "An Admin needs to add the Steam key first.",
    not_allowed: "Only an Admin can change the Steam key.",
    key_incomplete: "Paste the whole 32-character key.",
    key_refused: "Steam refused that key.",
    steam_unreachable: "Steam did not answer.",
    too_many_attempts: "Too many tries. Wait a few minutes.",
    bad_origin: "Open KotiBot at its own address to link Steam."
  };
  const STEAM_RETURN = { linked: "Steam is linked.", failed: "Steam could not be linked. Try again." };
  // Steam's own sign-in page, the only place the link button may send the browser.
  const STEAM_LOGIN = "https://steamcommunity.com/openid/login";
  const POLL_MS = 2000;
  const POLL_LIMIT = 120;
  // The shared sign-in starts out named for what it is: the one account the whole household uses.
  const SHARED_NAME = "family";

  let status = { services: [] };
  let signIns = { apps: [], shared: [] };
  const open = new Set();
  let working = "";
  // Settings, Steam: what /api/steam says. Linked, name, whether the key is saved (Admin only) and what Steam shows.
  let steam = { ready: false, linked: false, name: "" };
  // Whether the steps for getting a key are showing.
  let steamHelp = false;

  const list = () => document.getElementById("dashboardServicesList");
  // A message about one service sits inside that service's box. Only messages about the whole page (the list
  // could not load, changes are home-only) go to the status line at the top.
  const notes = new Map();
  const noteHtml = key => {
    const note = notes.get(key);

    return note ? `<p class="service-note" role="status">${esc(note.text)}</p>` : "";
  };
  function say(text, kind, key) {
    if (!key) return dashboardPivaultSay("dashboardServicesStatus", text, kind);

    if (text) notes.set(key, { text, kind: kind || "" });
    else notes.delete(key);
    draw();
  }
  const icon = name => `<span class="koti-icon ${name}" aria-hidden="true"></span>`;
  const button = (action, key, name, label, extra = "", plain = false) =>
    `<button class="service-button${plain ? " service-plain" : ""}" type="button" data-dashboard-action="${action}" data-service="${key}" aria-label="${escAttr(label)}" title="${escAttr(label)}"${extra}>${icon(name)}</button>`;

  function row(key) {
    return status.services.find(item => item.key === key) || { key, sub: "", port: null, state: "", editable: false };
  }

  function field(id, label, value, { type = "text", suffix = "", placeholder = "" } = {}) {
    return `<label class="service-field"><span>${esc(label)}</span>
      <span class="service-row"><input class="settings-input" id="${id}" type="${type}" value="${escAttr(value)}" placeholder="${escAttr(placeholder)}" maxlength="256" autocomplete="${type === "password" ? "new-password" : "off"}" autocapitalize="off" spellcheck="false" />${suffix ? `<span class="service-suffix">${esc(suffix)}</span>` : ""}</span></label>`;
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
      ? button("service-switch", key, "koti-fa-power-off", `${name} on`, ` aria-pressed="${item.state === "on"}"${working ? " disabled" : ""}`)
      : "";
    const disconnect = own?.connected
      ? `<button class="client-menu-btn" type="button" data-dashboard-action="service-disconnect" data-service="${key}">Disconnect</button>` : "";
    const save = own || (status.manage && item.editable)
      ? `<button class="client-menu-btn" type="button" data-dashboard-action="service-save" data-service="${key}">Save</button>` : "";
    const actions = isOpen && (disconnect || save)
      ? `<div class="service-actions"><span></span><span>${disconnect}${save}</span></div>` : "";
    const shared = isOpen && common ? `
      ${signInFields("shared", common, "User sign-in")}
      <div class="service-actions"><span></span><span>
        ${common.connected ? `<button class="client-menu-btn" type="button" data-dashboard-action="service-shared-remove" data-service="${key}">Remove</button>` : ""}
        <button class="client-menu-btn" type="button" data-dashboard-action="service-shared-save" data-service="${key}">Save</button>
      </span></div>` : "";

    return `<section class="service-card" data-service="${key}">
      <div class="service-row">
        <span class="service-circle">${icon(glyph)}${down ? `<span class="service-warning" title="Not running">${icon("koti-fa-triangle-exclamation")}</span>` : ""}</span>
        <h2>${esc(name)}</h2>
        <a class="service-button service-plain service-open" href="${escAttr(window.dashboardServiceUrl(key))}" target="_blank" rel="noopener" aria-label="Open ${escAttr(name)}" title="Open ${escAttr(name)}">${icon("koti-fa-arrow-up-right-from-square")}</a>
        <span class="service-gap"></span>
        ${toggle}
        ${button("service-expand", key, isOpen ? "koti-fa-chevron-up" : "koti-fa-chevron-down", `${isOpen ? "Close" : "Open"} ${name} settings`, ` aria-expanded="${isOpen}"`, true)}
      </div>
      ${isOpen ? `${addressLine(key, item)}${signInFields("own", own, common ? "Admin sign-in" : "")}${actions}${shared}` : ""}${noteHtml(key)}
    </section>`;
  }


  // The Steam card is not a homelab service: no address, port or switch. It reuses the service actions with
  // key "steam": expand, info, disconnect = unlink, shared-save and shared-remove = the Admin's web API key,
  // save = link for a person who has no key box.
  const steamSay = (text, kind) => say(text, kind, "steam");

  function steamLine(label, value) {
    return `<div class="service-field is-inline"><span>${esc(label)}</span><span class="service-fixed">${esc(value)}</span></div>`;
  }

  // The Admin's way to a key: the link to Steam, the steps behind the info button, then the box with Save.
  function steamKeyBox() {
    const get = '<a class="client-menu-btn" href="https://steamcommunity.com/dev/apikey" target="_blank" rel="noopener noreferrer">Get a Steam web API key</a>';
    const info = `<button class="client-menu-btn" type="button" data-dashboard-action="service-info" data-service="steam" aria-label="How to get a Steam web API key" title="How to get a Steam web API key" aria-expanded="${steamHelp}">${icon("koti-fa-circle-info")}</button>`;
    const steps = steamHelp
      ? `<div class="service-steps">
        <p class="service-note">* In Steam privacy settings, set your profile and game details to Public.</p>
        <ol>
          <li>In your Steam account, use your KotiBot's server address. Tick the terms box and press Register.</li>
          <li>In the Steam phone app, open Menu (☰), then Confirmations, and approve.</li>
          <li>Back in Steam, copy the web API key and paste it below.</li>
        </ol>
      </div>` : "";

    return `<div class="service-actions"><span>${get}${info}</span><span></span></div>${steps}
      <div class="service-row"><input class="settings-input" id="steamKey" type="password" value="" placeholder="${steam.key_saved ? "Steam web API key (saved)" : "Steam web API key"}" aria-label="Steam web API key" maxlength="256" autocomplete="new-password" autocapitalize="off" spellcheck="false" /><button class="client-menu-btn" type="button" data-dashboard-action="service-shared-save" data-service="steam">Save</button></div>`;
  }

  // One compact box like the other services. An Admin's Save keeps the key and goes on to link the account.
  // Messages about a click appear under it (noteHtml).
  function steamBody() {
    const admin = steam.key_saved !== undefined;
    // The name is in the header. Only a problem is said here: Steam hiding the games, which would leave the
    // Home card empty.
    const lines = [];

    if (steam.linked && steam.ready && steam.profile_public === false) lines.push(steamLine("Profile", "Private: set it to Public on Steam"));
    else if (steam.linked && steam.ready && steam.games_visible === false) lines.push(steamLine("Game details", "Private: set them to Public on Steam"));

    const buttons = [];

    if (admin && steam.key_saved) buttons.push('<button class="client-menu-btn" type="button" data-dashboard-action="service-shared-remove" data-service="steam">Remove key</button>');
    if (steam.linked) buttons.push('<button class="client-menu-btn" type="button" data-dashboard-action="service-disconnect" data-service="steam">Unlink</button>');
    else if (!admin && steam.ready) buttons.push('<button class="client-menu-btn" type="button" data-dashboard-action="service-save" data-service="steam">Link Steam account</button>');

    return `${lines.length ? `<div class="service-line">${lines.join("")}</div>` : ""}${admin ? steamKeyBox() : ""}${buttons.length
      ? `<div class="service-actions"><span></span><span>${buttons.join("")}</span></div>` : ""}`;
  }

  function steamCard() {
    const isOpen = open.has("steam");
    const state = steam.linked ? `<span class="service-state">${esc(steam.name || "Linked")}</span>` : "";

    return `<section class="service-card" data-service="steam">
      <div class="service-row">
        <span class="service-circle">${icon("koti-fa-steam")}</span>
        <h2>Steam</h2>
        <span class="service-gap"></span>
        ${state}
        ${button("service-expand", "steam", isOpen ? "koti-fa-chevron-up" : "koti-fa-chevron-down", `${isOpen ? "Close" : "Open"} Steam settings`, ` aria-expanded="${isOpen}"`, true)}
      </div>
      ${isOpen ? steamBody() : ""}${noteHtml("steam")}
    </section>`;
  }

  async function steamRead() {
    try {
      const reply = await dashboardPivaultJson("/api/steam");

      if (reply.ok) steam = reply.data;
    } catch (err) { /* the card stays as it was */ }
  }

  async function steamPost(path, body) {
    let result = { ok: false, data: {} };

    try { result = await dashboardPivaultJson(path, body); } catch (err) { /* shown below */ }

    if (!result.ok) {
      steamSay(STEAM_ERRORS[result.data.error] || "That did not work.", "error");
      return null;
    }

    return result.data;
  }

  // Steam's sign-in page, then back to /api/steam/return, which brings the person back here.
  async function steamLink() {
    steamSay("Opening Steam…");
    const started = await steamPost("/api/steam/start", { origin: window.location.origin });

    if (started && typeof started.url === "string" && started.url.startsWith(`${STEAM_LOGIN}?`)) {
      window.location.assign(started.url);
    } else if (started) {
      steamSay("That did not work.", "error");
    }
  }

  async function steamAct(action) {
    if (action === "service-expand") {
      if (!open.delete("steam")) open.add("steam");
      return draw();
    }

    if (action === "service-info") {
      steamHelp = !steamHelp;
      return draw();
    }

    if (action === "service-save") return steam.ready ? steamLink() : undefined;

    if (action === "service-disconnect") {
      const next = await steamPost("/api/steam/unlink", {});

      if (next) { steam = next; steamSay(""); }
    } else if (action === "service-shared-remove") {
      const next = await steamPost("/api/steam/key", { remove: true });

      if (next) { steam = next; steamSay(""); }
    } else if (action === "service-shared-save") {
      const key = typed("steamKey").trim();

      if (!key) {
        // Nothing typed and a key already saved: Save links the account.
        if (!steam.key_saved) return steamSay("Paste the key first.", "error");
        return steam.linked || !steam.ready ? undefined : steamLink();
      }
      steamSay("Checking with Steam…");

      const next = await steamPost("/api/steam/key", { key });

      if (next) {
        steam = next;
        document.getElementById("steamKey").value = "";
        if (!steam.linked && steam.ready) return steamLink();
        steamSay("");
      }
    }

    draw();
  }

  // Typed values stay while another card is redrawn.
  function draw() {
    const host = list();
    if (!host) return;

    const typed = new Map([...host.querySelectorAll("input")].map(input => [input.id, [input.value, input.defaultValue]]));
    // One list in A to Z order; Steam sits among the others by its name.
    host.innerHTML = [...Object.keys(SERVICES).map(key => [SERVICES[key][0], card(key)]), ["Steam", steamCard()]]
      .sort((a, b) => a[0].localeCompare(b[0])).map(item => item[1]).join("");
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
    await steamRead();
    if (services.ok) take(services.data);
    return services;
  }

  // The Pi does the work on its own time. A move restarts the web server, so a failed poll is expected.
  async function change(key, body, message) {
    if (working) return false;
    working = key;
    say(message, "", key);
    draw();

    try {
      const asked = await dashboardPivaultJson(`/api/services/manage${key ? `/${encodeURIComponent(key)}` : ""}`, body);
      if (!asked.ok) {
        say(ERRORS[asked.data.error] || "That did not work.", "error", key);
        return false;
      }

      for (let attempt = 0; attempt < POLL_LIMIT; attempt += 1) {
        await new Promise(resolve => setTimeout(resolve, POLL_MS));
        let next = null;
        try { next = await dashboardPivaultJson("/api/services"); } catch (err) { continue; }
        if (!next.ok || next.data.busy || next.data.last?.id !== asked.data.id) continue;

        take(next.data);
        say(next.data.last.ok ? "" : ERRORS[next.data.last.error] || "That did not work.", next.data.last.ok ? "" : "error", key);
        return next.data.last.ok;
      }

      say("The Pi has not answered. Open this page again in a few minutes.", "error", key);
      return false;
    } catch (err) {
      say("That did not work.", "error", key);
      return false;
    } finally {
      working = "";
      draw();
    }
  }

  async function signIn(app, body) {
    say(body.remove ? "" : "Checking with the app…", "", app);
    let result = { ok: false, data: {} };
    try { result = await dashboardPivaultJson(`/api/app-sign-ins/${encodeURIComponent(app)}`, body); } catch (err) { /* shown below */ }

    if (!result.ok) {
      say(SIGN_IN_ERRORS[result.data.error] || "That did not work.", "error", app);
      return false;
    }

    signIns = result.data;
    say("", "", app);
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

    if (!secret && !moved) return say("Nothing has changed.", "", key);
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

  window.runDashboardServiceAction = (action, key) => {
    if (key === "steam") return steamAct(action);

    return SERVICES[key] ? act(action, key) : undefined;
  };

  window.showDashboardServicesModal = async function () {
    if (!dashboardPivaultOpenModal("dashboardServicesModal")) return;

    say("");
    open.add("steam");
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
    notes.clear();
    steamHelp = false;
    dashboardPivaultCloseModal("dashboardServicesModal");
  };

  // Coming back from Steam's sign-in, the page opens on this list with the result, and the address is cleaned.
  function steamReturned() {
    let outcome = "";

    try {
      const query = new URLSearchParams(window.location.search);

      outcome = query.get("steam") || "";
      if (!outcome) return;

      query.delete("steam");
      const rest = query.toString();
      window.history.replaceState(null, "", `${window.location.pathname}${rest ? `?${rest}` : ""}${window.location.hash}`);
    } catch (err) { return; }

    if (!STEAM_RETURN[outcome]) return;

    // The dashboard draws itself after load, so try until the list opens.
    let tries = 0;
    const attempt = async () => {
      tries += 1;

      try {
        if (typeof window.showDashboardServicesModal === "function") {
          await window.showDashboardServicesModal();
          open.add("steam");
          draw();
        }
      } catch (err) { /* tried again below */ }

      if (document.getElementById("dashboardServicesModal")?.hidden === false) {
        steamSay(STEAM_RETURN[outcome], outcome === "failed" ? "error" : "");
        return;
      }

      if (tries < 20) setTimeout(attempt, 500);
    };

    setTimeout(attempt, 500);
  }

  if (typeof window.addEventListener === "function") window.addEventListener("load", steamReturned);

  // Links elsewhere follow a renamed or moved service from the moment the page loads.
  if (typeof dashboardPivaultJson === "function") {
    dashboardPivaultJson("/api/services")
      .then(result => { if (result.ok) take(result.data); })
      .catch(() => {});
  }
})();
