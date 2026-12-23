"use strict";

// Home's Smart Home card: one picker for Scenes, one for Security, and the zones and devices this person pinned.
// Zones and devices are drawn by the Smart Home page's own renderers. Pins are stored with the Home choices
// (dashboard-home-prefs.js) as "zone:<name>" and "device:<id>".
(function () {
  const PICKERS = [
    {
      id: "scenes", name: "Scenes", action: "set-home-light-mode",
      modes: [["day", "Day", "wb_sunny"], ["evening", "Evening", "wb_twilight"], ["night", "Night", "bedtime"], ["away", "Away", "directions_walk"]]
    },
    {
      id: "security", name: "Security", action: "set-home-arm-mode",
      modes: [["day", "At Home", "house"], ["night", "Asleep", "bedtime"], ["away", "Away", "directions_walk"]]
    }
  ];
  const HINT = "Choose Show on Dashboard in a zone or device menu to pin it here.";
  let loading = null;

  const icon = name => window.dashboardIconHtml(name, "dashboard-home-mode-icon");
  const attr = value => window.escAttr(value);
  const prefs = () => window.dashboardHomePrefs;

  function pickerHtml({ id, name, action, modes }) {
    const menu = `smartHome-${id}`;

    return `
      <div class="smart-home-pick" data-smart-pick="${id}">
        <button class="smart-home-pick-face" type="button" popovertarget="${menu}" data-smart-face>
          <span class="ui-icon-circle smart-home-pick-dot" data-smart-dot></span>
          <span class="smart-home-pick-text"><span class="smart-home-pick-name">${name}</span><strong data-smart-value>&nbsp;</strong></span>
          <span class="koti-icon koti-fa-chevron-down" aria-hidden="true"></span>
        </button>
        <div id="${menu}" class="dashboard-home-card-menu" popover="auto">
          ${modes.map(([mode, label, glyph]) => `
          <button class="dashboard-home-card-menu-item smart-home-pick-item" type="button" data-dashboard-action="${action}" data-mode="${mode}">
            <span class="ui-icon-circle smart-home-pick-dot" data-smart-colour="${id}-${mode}">${icon(glyph)}</span>
            <span>${label}</span>
          </button>`).join("")}
        </div>
      </div>`;
  }

  const settingsItem = (action, glyph, label) => `
    <button class="dashboard-home-card-menu-item" type="button" data-dashboard-action="${action}">${window.dashboardIconHtml(glyph)}<span>${label}</span></button>`;

  window.dashboardHomeSmartCardHtml = () => `
    <section class="dashboard-home-card dashboard-home-smart-section" aria-label="Smart Home">
      <div class="dashboard-home-nowplaying-head dashboard-home-card-head">
        <div class="dashboard-home-nowplaying-brand"><span class="smart-home-logo" aria-hidden="true"></span><h2 class="dashboard-home-nowplaying-title">Smart Home</h2></div>
        <button class="ui-icon-circle card-tool" type="button" popovertarget="smartHome-menu" data-smart-face title="Smart Home menu" aria-label="Smart Home menu"><span class="koti-icon koti-fa-ellipsis-vertical"></span></button>
        <div id="smartHome-menu" class="dashboard-home-card-menu" popover="auto">
          ${settingsItem("show-home-lighting-settings", "auto_awesome", "Scenes settings")}
          ${settingsItem("show-home-arming-settings", "security", "Security settings")}
        </div>
      </div>
      <div class="smart-home-picks">${PICKERS.map(pickerHtml).join("")}</div>
      <p class="smart-home-hint" data-smart-hint hidden>${HINT}</p>
      <div class="smart-zones" data-smart-zones></div>
    </section>`;

  // Shows the current scene and security state on the two pickers.
  window.syncDashboardHomeSmartPickers = function (lightMode, armMode) {
    PICKERS.forEach(({ id, modes }) => {
      const current = id === "scenes" ? lightMode : armMode;
      const found = modes.find(([mode]) => mode === current);

      document.querySelectorAll(`[data-smart-pick="${id}"]`).forEach(pick => {
        const value = pick.querySelector("[data-smart-value]");
        const dot = pick.querySelector("[data-smart-dot]");
        const key = found ? `${id}-${found[0]}` : "";

        if (dot.dataset.smartColour === key) return;

        dot.dataset.smartColour = key;
        dot.innerHTML = found ? icon(found[2]) : "";
        value.textContent = found ? found[1] : "\u00a0";
      });
    });
  };

  // Which zones to draw, and which of their devices are pinned.
  function pinnedRooms(pins) {
    const wanted = new Set(pins);
    const rooms = new Map();
    const room = client => {
      const name = String(window.clientRoomName(client) || "").trim();

      if (!name || name.toLowerCase() === "unassigned") return null;
      if (!rooms.has(name)) rooms.set(name, { bulbs: [], controls: [], pinned: [] });

      return rooms.get(name);
    };

    (window.appState.currentClients || []).filter(client => client?.provisioned).forEach(client => {
      const pinned = wanted.has(`device:${client.deviceID}`);
      const isMatter = window.dashboardClientIsMatter?.(client) === true || client.source === "matter";

      if (isMatter) {
        if (pinned && window.dashboardClientIsMatterActionOnly?.(client) === true) room(client)?.pinned.push(client);
        return;
      }

      if (!window.hasClientRole(client, "TAPO") || client.tapo_dashboard_section === "camera") return;

      const entry = room(client);

      if (!entry) return;
      if (pinned) entry.pinned.push(client);
      if (window.dashboardTapoExplicitlyHidden(client)) return;

      const light = client.tapo_is_bulb || ["bulb", "lightstrip"].includes(client.tapo_kind);

      if (light || window.dashboardTapoRoomPowerEnabled(client, false)) entry.bulbs.push(client);
      entry.controls.push(client);
    });

    return window.sortDashboardRoomEntries(Array.from(rooms, ([name, data]) => ({ room: name, data })))
      .map(entry => ({ ...entry, zonePinned: wanted.has(`zone:${entry.room}`) }))
      .filter(entry => entry.zonePinned || entry.data.pinned.length);
  }

  // The renderers and the saved lighting schemes load after the first paint; draw again once they are here.
  function loadMissing(pins) {
    if (loading) return;

    const wanted = [];

    if (typeof window.renderMatterClientCard !== "function") wanted.push(window.loadDashboardMatterSubsystem?.());
    if (window.TAPO_LIGHTING_STATE?.loaded !== true) wanted.push(window.loadTapoLightingState?.());
    if (!pins.length || !wanted.some(Boolean)) return;

    loading = Promise.all(wanted)
      .then(() => window.syncDashboardHomeSmartCard(document.querySelector(".dashboard-home")))
      .catch(error => console.warn("[home-smart] load failed", error))
      .finally(() => { loading = null; });
  }

  function drawZone(host, { room, data, zonePinned }, index) {
    const group = window.ensureRoomGroup(host, room);
    const title = group.querySelector(".room-title");
    const actions = group.querySelector("[data-room-actions]");
    const row = group.querySelector('[data-room-row="controls"]');
    const markup = window.renderTapoRoomActions?.(room, data.bulbs, data.controls) || "";

    title.removeAttribute("title");
    title.removeAttribute("data-dashboard-zone-drag-handle");
    title.classList.remove("dashboard-zone-drag-handle");

    if (actions.__smartMarkup !== `${zonePinned}${markup}`) {
      actions.innerHTML = markup;
      // An unpinned zone keeps its menu, which is where it gets pinned, but no power controls.
      if (!zonePinned) actions.querySelectorAll(".tapo-scheme-button-row, .room-light-power").forEach(node => node.remove());
      actions.__smartMarkup = `${zonePinned}${markup}`;
    }

    ["cameras", "sensors"].forEach(name => window.setDashboardRoomRowVisible(group.querySelector(`[data-room-row="${name}"]`), false));
    window.setDashboardRoomRowVisible(row, data.pinned.length > 0);
    window.renderCardList(row, data.pinned, client => (window.dashboardClientIsMatter?.(client)
      ? window.renderMatterClientCard?.(client)
      : window.renderTapoClientCard?.(client)) || "");

    if (host.children[index] !== group) host.insertBefore(group, host.children[index] || null);
  }

  window.syncDashboardHomeSmartCard = function (home) {
    const card = home?.querySelector?.('[data-layout-card="smarthome"]');
    const host = card?.querySelector("[data-smart-zones]");

    // Only while Home is showing: a second copy of a device card elsewhere would take its updates.
    if (!host || window.appState.activeDashboardPage !== "home") return;

    card.querySelectorAll("[data-smart-face]").forEach(button => {
      if (button.dataset.placed) return;

      button.dataset.placed = "1";
      window.placeDashboardCardMenu?.(card.querySelector(`#${button.getAttribute("popovertarget")}`), button);
    });

    const pins = prefs()?.pins?.() || [];

    card.querySelector("[data-smart-hint]").hidden = pins.length > 0;
    loadMissing(pins);

    const entries = typeof window.renderTapoClientCard === "function" && pins.length ? pinnedRooms(pins) : [];
    const names = new Set(entries.map(entry => entry.room));

    Array.from(host.children).forEach(group => {
      if (!names.has(group.dataset.room)) group.remove();
    });
    entries.forEach((entry, index) => drawZone(host, entry, index));
  };

  // The Show on Dashboard switch in a zone or device menu.
  window.dashboardPinRowHtml = key => (prefs()?.pins
    ? `<label class="tapo-light-check-row">
        <input type="checkbox" data-dashboard-pin="${attr(key)}" ${prefs().pins().includes(key) ? "checked" : ""}>
        <span>Show on Dashboard</span>
      </label>`
    : "");

  document.addEventListener?.("change", event => {
    const key = event.target?.dataset?.dashboardPin;

    if (!key) return;

    const others = prefs().pins().filter(pin => pin !== key);

    prefs().set("smarthome", "pins", event.target.checked ? others.concat(key) : others);
  });
})();
