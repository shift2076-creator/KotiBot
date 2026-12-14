"use strict";

// Settings, Add User: name, Family or Guest, what they get, then a code to scan. KotiBot and the Users portal
// make every account when they join (subsystems/security/invite_routes.py).
(function () {
  // key: [icon, the Services card colour it shares]
  const LOOK = {
    games: ["koti-icon-joystick", "arcade"],
    documents: ["koti-fa-file-lines", "documents"],
    music: ["koti-fa-itunes-note", "jukebox"],
    books: ["koti-fa-landmark", "library"],
    photos: ["koti-fa-image", "photos"],
    videos: ["koti-fa-film", "theater"],
    wiki: ["koti-icon-wiki-w", "wiki"]
  };
  const LABELS = { shared: "Shared", isolated: "Own", none: "Off" };
  // Family gets yours where that is safe; Library and Documents are their own. Guest gets nothing until chosen.
  const FAMILY = { games: "shared", documents: "isolated", music: "shared", books: "isolated", photos: "shared", videos: "shared", wiki: "shared" };

  let services = [];
  let chosen = {};
  let name = "";
  let invite = null;
  let busy = false;

  const body = () => document.getElementById("dashboardInviteBody");
  const say = (text, kind) => dashboardPivaultSay("dashboardInviteStatus", text, kind);
  const preset = kind => Object.fromEntries(services.map(service => {
    const wanted = kind === "family" ? FAMILY[service.key] : "none";
    return [service.key, service.modes.includes(wanted) ? wanted : "none"];
  }));
  const matches = kind => Object.entries(preset(kind)).every(([key, mode]) => chosen[key] === mode);
  const button = (action, label, attrs = "", primary = false) =>
    `<button class="service-text-button${primary ? " service-primary" : ""}" type="button" data-dashboard-action="${action}"${attrs}>${esc(label)}</button>`;

  function card(service) {
    const [glyph, colour] = LOOK[service.key];
    const choices = [...service.modes, "none"].map(mode => button(
      "invite-mode", LABELS[mode], ` data-service="${escAttr(service.key)}" data-mode="${mode}" aria-pressed="${chosen[service.key] === mode}"`,
      chosen[service.key] === mode
    )).join("");

    return `<section class="service-card" data-service="${escAttr(colour)}">
      <div class="service-row">
        <span class="service-circle"><span class="koti-icon ${glyph}" aria-hidden="true"></span></span>
        <h2>${esc(service.name)}</h2>
        <span class="service-gap"></span>
        <div class="invite-choices" role="group" aria-label="${escAttr(service.name)}">${choices}</div>
      </div>
    </section>`;
  }

  function form() {
    return `<div class="service-field"><span>Name</span><span class="service-box">
        <input id="dashboardInviteName" type="text" maxlength="50" autocomplete="off" aria-label="Name" value="${escAttr(name)}">
      </span></div>
      <div class="invite-presets">
        ${button("invite-preset", "Family", ' data-preset="family"', matches("family"))}
        ${button("invite-preset", "Guest", ' data-preset="guest"', matches("guest"))}
      </div>
      ${services.map(card).join("")}
      ${button("invite-make", "Make invite", busy ? " disabled" : "", true)}`;
  }

  function code() {
    const missing = invite.missing.length
      ? `<p class="settings-note">Not copied to their Password Manager: ${esc(invite.missing.join(", "))}.</p>` : "";

    return `<section class="service-card invite-code">
        <img src="data:image/svg+xml;base64,${escAttr(invite.qr)}" alt="Invite code to scan">
        <h2>Scan with their phone</h2>
        <span>Works for ${Number(invite.minutes)} minutes</span>
      </section>
      ${missing}
      ${button("invite-again", "Add another person")}`;
  }

  function draw() {
    const host = body();
    if (host) host.innerHTML = invite ? code() : services.length ? form() : "";
  }

  function typed() {
    const input = document.getElementById("dashboardInviteName");
    if (input) name = input.value;
  }

  async function make() {
    name = name.trim();
    if (!name) return say("Enter their name.", "error");
    busy = true;
    draw();
    let result = { ok: false, data: {} };
    try { result = await dashboardPivaultJson("/api/invite", { name, access: chosen }); } catch (err) { /* shown below */ }
    busy = false;
    if (result.ok) invite = result.data;
    say(result.ok ? "" : result.data.error || "That did not work.", result.ok ? "" : "error");
    draw();
    return result.ok;
  }

  window.runDashboardInviteAction = async function (action, el) {
    if (busy) return;
    typed();
    if (action === "invite-preset") chosen = preset(el.dataset.preset);
    if (action === "invite-mode") chosen[el.dataset.service] = el.dataset.mode;
    if (action === "invite-make") return make();
    if (action === "invite-again") {
      invite = null;
      name = "";
      chosen = preset("family");
    }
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
    services = result.data.services.filter(service => service.modes.length && LOOK[service.key]);
    chosen = preset("family");
    invite = null;
    name = "";
    say("");
    draw();
    return true;
  };

  window.hideDashboardInviteModal = function () {
    invite = null;
    dashboardPivaultCloseModal("dashboardInviteModal");
  };
})();
