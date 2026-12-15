"use strict";

// Settings, Add User: Name, Email, Role, what they get, then an invitation to scan or type. KotiBot and the Users
// portal make every account when they join (subsystems/security/invite_routes.py).
(function () {
  const ICONS = {
    contacts: "koti-fa-id-badge",
    games: "koti-icon-joystick",
    documents: "koti-fa-file-lines",
    music: "koti-fa-itunes-note",
    books: "koti-fa-landmark",
    photos: "koti-fa-image",
    videos: "koti-fa-film",
    wiki: "koti-icon-wiki-w",
    passwords: "koti-fa-key",
    kotibot_controls: "koti-fa-toggle-on",
    kotibot_monitor: "koti-fa-video"
  };
  const LABELS = { shared: "Shared", isolated: "Individual", none: "No access" };
  // One column for each choice, so the same choice always sits in the same place.
  const CHOICE_ICONS = { shared: "koti-fa-users", isolated: "koti-fa-user", none: "koti-fa-ban" };
  // Each group is its own card, titled, in alphabetical order.
  const GROUPS = { games: "Media", music: "Media", books: "Media", videos: "Media", contacts: "Office", documents: "Office", passwords: "Office", photos: "Office", wiki: "Office", kotibot_controls: "Smart Home", kotibot_monitor: "Smart Home" };
  const COLOURS = { kotibot_controls: "controls", kotibot_monitor: "monitor", games: "arcade", music: "jukebox", books: "library", videos: "theater", documents: "documents", photos: "photos", wiki: "wiki", passwords: "passwords", contacts: "contacts" };

  let services = [];
  let chosen = {};
  let person = { name: "", email: "", role: "user" };
  let invite = null;
  let busy = false;
  let clock = 0;
  let beat = 0;

  const body = () => document.getElementById("dashboardInviteBody");
  const say = (text, kind) => dashboardPivaultSay("dashboardInviteStatus", text, kind);
  const initial = () => Object.fromEntries(services.map(service => {
    // Shared where it is offered, Individual for the rest.
    return [service.key, service.modes.includes("shared") ? "shared" : service.modes.includes("isolated") ? "isolated" : service.modes[0]];
  }));
  const button = (action, label, attrs = "", primary = false) =>
    `<button class="service-text-button${primary ? " service-primary" : ""}" type="button" data-dashboard-action="${action}"${attrs}>${esc(label)}</button>`;
  const field = (id, label, type, value, extra = "") => `<div class="service-field"><span>${label}</span><span class="service-box">
      <input id="${id}" type="${type}" maxlength="${type === "email" ? 254 : 50}" autocomplete="off" aria-label="${label}" value="${escAttr(value)}"${extra}>
    </span></div>`;

  function row(service) {
    const mode = chosen[service.key];
    const choices = ["isolated", "shared", "none"].map(item => service.modes.includes(item)
      ? `<button class="service-button" type="button" data-dashboard-action="invite-mode" data-service="${escAttr(service.key)}" data-mode="${item}" aria-pressed="${mode === item}" title="${LABELS[item]}" aria-label="${LABELS[item]}"><span class="koti-icon ${CHOICE_ICONS[item]}" aria-hidden="true"></span></button>`
      : `<span class="invite-slot" aria-hidden="true"></span>`).join("");

    return `<div class="service-row invite-row" data-service="${escAttr(COLOURS[service.key] || service.key)}">
        <span class="service-circle"><span class="koti-icon ${ICONS[service.key] || "koti-fa-circle"}" aria-hidden="true"></span></span>
        <span class="invite-name"><h2>${esc(service.name)}</h2><span>${esc(service.detail)}</span></span>
        <span class="service-gap"></span>
        <div class="invite-choices" role="group" aria-label="${escAttr(service.name)}">${choices}</div>
      </div>`;
  }

  // One titled card for each group, in alphabetical order; the rows keep the order the server gave.
  function groups() {
    const titles = [...new Set(services.map(service => GROUPS[service.key] || "Other"))].sort();

    return titles.map(title => `<section class="service-card invite-form"><div class="service-row"><h2>${esc(title)}</h2></div>${
      services.filter(service => (GROUPS[service.key] || "Other") === title).map(row).join("")}</section>`).join("");
  }

  function form() {
    const roles = ["user", "admin"].map(role => button(
      "invite-role", role === "admin" ? "Admin" : "User", ` data-role="${role}" aria-pressed="${person.role === role}"`, person.role === role
    )).join("");

    return `<section class="service-card invite-form">
        ${field("dashboardInviteName", "Name", "text", person.name)}
        ${field("dashboardInviteEmail", "Email", "email", person.email, ' autocapitalize="off" spellcheck="false"')}
        <div class="service-row"><h2>Role</h2><span class="service-gap"></span><div class="invite-choices" role="group" aria-label="Role">${roles}</div></div>
      </section>
      ${groups()}
      ${button("invite-make", "Create invitation", busy ? " disabled" : "", true)}`;
  }

  const left = () => {
    const seconds = Math.max(0, Math.round((invite.until - Date.now()) / 1000));
    return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
  };

  function tick() {
    const el = document.getElementById("dashboardInviteLeft");
    if (!el || !invite) return stop();
    el.textContent = invite.until > Date.now() ? `Expires in ${left()}` : "Expired";
  }

  function stop() {
    if (clock) clearInterval(clock);
    if (beat) clearInterval(beat);
    clock = beat = 0;
  }

  const WORDS = { waiting: "Waiting", created: "Created", failed: "Failed" };

  function accounts() {
    const found = invite && invite.accounts;
    if (!found) return "";
    const head = found.state === "joined" ? "They joined" : found.state === "ended" ? "Invitation ended" : "Waiting for them to join";
    return `<div class="service-row"><h2>${head}</h2></div>` + found.services.map(item =>
      `<div class="service-row invite-row"><span class="invite-name"><h2>${esc(item.name)}</h2></span><span class="service-gap"></span><span>${WORDS[item.state]}</span></div>`
    ).join("");
  }

  async function watch() {
    if (!invite || busy) return;
    let result = { ok: false, data: {} };
    try { result = await dashboardPivaultJson("/api/invite/status", { code: invite.code }); } catch (err) { return; }
    if (!result.ok || !invite) return;
    invite.accounts = result.data;
    const host = document.getElementById("dashboardInviteAccounts");
    if (host) {
      host.hidden = false;
      host.innerHTML = accounts();
    }
    if (result.data.state !== "open") {
      clearInterval(beat);
      beat = 0;
    }
  }

  function code() {
    const text = invite.code.slice(0, 3) + " " + invite.code.slice(3);
    const missing = invite.missing.length
      ? `<p class="settings-note">Not copied to their Password Manager: ${esc(invite.missing.join(", "))}.</p>` : "";

    return `<section class="service-card invite-code">
        <img src="data:image/svg+xml;base64,${escAttr(invite.qr)}" alt="Invitation to scan">
        <h2 aria-label="Invitation code ${escAttr(invite.code.split("").join(" "))}">${esc(text)}</h2>
        <span id="dashboardInviteLeft">Expires in ${left()}</span>
        <span>${esc(person.name)}, ${esc(person.email)}</span>
      </section>
      <section class="service-card invite-form" id="dashboardInviteAccounts"${invite.accounts ? "" : " hidden"}>${accounts()}</section>
      ${missing}
      ${button("invite-cancel", "Cancel invitation")}
      ${button("invite-again", "Add another person")}`;
  }

  function draw() {
    const host = body();
    if (host) host.innerHTML = invite ? code() : services.length ? form() : "";
  }

  function typed() {
    const name = document.getElementById("dashboardInviteName");
    const email = document.getElementById("dashboardInviteEmail");
    if (name) person.name = name.value;
    if (email) person.email = email.value;
  }

  async function make() {
    person.name = person.name.trim();
    person.email = person.email.trim();
    if (!person.name) return say("Enter their name.", "error");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(person.email)) return say("Enter their email address.", "error");
    busy = true;
    draw();
    let result = { ok: false, data: {} };
    try { result = await dashboardPivaultJson("/api/invite", { ...person, access: chosen }); } catch (err) { /* shown below */ }
    busy = false;
    if (result.ok) {
      invite = { ...result.data, until: Date.now() + Number(result.data.minutes) * 60000 };
      stop();
      clock = setInterval(tick, 1000);
      beat = setInterval(watch, 4000);
    }
    say(result.ok ? "" : result.data.error || "That did not work.", result.ok ? "" : "error");
    draw();
    return result.ok;
  }

  async function cancel() {
    busy = true;
    let result = { ok: false, data: {} };
    try { result = await dashboardPivaultJson("/api/invite/cancel", { code: invite.code }); } catch (err) { /* shown below */ }
    busy = false;
    if (!result.ok) return say(result.data.error || "That did not work.", "error");
    reset();
    say("Invitation cancelled.");
    draw();
  }

  function reset() {
    stop();
    invite = null;
    person = { name: "", email: "", role: "user" };
    chosen = initial();
  }

  window.runDashboardInviteAction = async function (action, el) {
    if (busy) return;
    typed();
    if (action === "invite-role") person.role = el.dataset.role;
    if (action === "invite-mode") chosen[el.dataset.service] = el.dataset.mode;
    if (action === "invite-make") return make();
    if (action === "invite-cancel") return cancel();
    if (action === "invite-again") reset();
    say("");
    draw();
  };

  window.showDashboardInviteModal = async function () {
    if (!dashboardPivaultOpenModal("dashboardInviteModal")) return false;
    say("Loading…");
    let result = { ok: false, data: {} };
    try { result = await dashboardPivaultJson("/api/invite"); } catch (err) { /* shown below */ }
    if (!result.ok) {
      services = [];
      draw();
      say(result.data.error || "People cannot be added right now.", "error");
      return false;
    }
    services = result.data.services.filter(service => service.modes.length);
    reset();
    say("");
    draw();
    return true;
  };

  window.hideDashboardInviteModal = function () {
    stop();
    invite = null;
    dashboardPivaultCloseModal("dashboardInviteModal");
  };
})();
