"use strict";
var S = window.appState;

// Settings, Appearance pop-ups. Text Size is a four-stop slider; Theme is a grid of the page and card colours.
window.ensureDashboardAppearanceModalShells = function () {
  if (!document.getElementById("dashboardHomeCardsModal")) {
    document.body.insertAdjacentHTML("beforeend", `
      <div id="dashboardHomeCardsModal" class="modal" hidden data-dashboard-modal="settings-dashboard">
        <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardHomeCardsModalTitle">
          <div class="modal-head">
            <h1 id="dashboardHomeCardsModalTitle" class="modal-title">Dashboard</h1>
            <button class="modal-close" type="button" aria-label="Close dashboard settings" data-dashboard-action="hide-dashboard-home-cards">
              ${window.dashboardIconHtml("close")}
            </button>
          </div>
          <div class="modal-body">
            <div id="dashboardHomeCardsList" class="dashboard-layout"></div>
          </div>
        </div>
      </div>
    `);
  }

  if (!document.getElementById("dashboardTextSizeModal")) {
    document.body.insertAdjacentHTML("beforeend", `
      <div id="dashboardTextSizeModal" class="modal" hidden data-dashboard-modal="text-size">
        <div class="modal-shell appearance-popup" role="dialog" aria-modal="true" aria-labelledby="dashboardTextSizeModalTitle">
          <div class="modal-head">
            <div class="modal-title-wrap">
              <h1 id="dashboardTextSizeModalTitle" class="modal-title">Text Size</h1>
            </div>
            <button class="modal-close" type="button" aria-label="Close text size" data-dashboard-action="hide-dashboard-text-size">
              ${window.dashboardIconHtml("close")}
            </button>
          </div>

          <div class="modal-body">
            <section class="modal-section appearance-text-size">
              <div class="appearance-text-sample">
                <div class="appearance-text-sample-title">Living Room</div>
                <div class="appearance-text-sample-line">Lamp is on, 21.5 degrees</div>
              </div>
              <input id="dashboardTextSizeSlider" class="appearance-text-slider" type="range" min="0" max="3" step="1" value="1" aria-label="Text size" aria-valuetext="Normal">
              <div id="dashboardTextSizeStops" class="appearance-text-stops" aria-hidden="true"></div>
            </section>
          </div>
        </div>
      </div>
    `);
  }

  if (!document.getElementById("dashboardThemeModal")) {
    document.body.insertAdjacentHTML("beforeend", `
      <div id="dashboardThemeModal" class="modal" hidden data-dashboard-modal="theme">
        <div class="modal-shell appearance-popup" role="dialog" aria-modal="true" aria-labelledby="dashboardThemeModalTitle">
          <div class="modal-head">
            <div class="modal-title-wrap">
              <h1 id="dashboardThemeModalTitle" class="modal-title">Theme</h1>
            </div>
            <button class="modal-close" type="button" aria-label="Close theme" data-dashboard-action="hide-dashboard-theme">
              ${window.dashboardIconHtml("close")}
            </button>
          </div>

          <div class="modal-body">
            <section class="modal-section">
              <div id="dashboardThemePicker" class="appearance-theme-picker"></div>
            </section>
          </div>
        </div>
      </div>
    `);
  }

};

window.ensureDashboardHomeLightingModalShells = function () {
  if (!document.getElementById("dashboardHomeLightingModal")) {
    document.body.insertAdjacentHTML("beforeend", `
      <div id="dashboardHomeLightingModal" class="modal" hidden data-dashboard-modal="home-lighting">
        <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardHomeLightingModalTitle">
          <div class="modal-head">
            <div class="modal-title-wrap">
              <h1 id="dashboardHomeLightingModalTitle" class="modal-title">Scenes</h1>
            </div>
            <button class="modal-close" type="button" aria-label="Close lighting mode settings" data-dashboard-action="hide-home-lighting-settings">
              ${window.dashboardIconHtml("close")}
            </button>
          </div>

          <div id="dashboardHomeLightingModalBody" class="modal-body"></div>
        </div>
      </div>
    `);
  }

  if (!document.getElementById("dashboardHomeLightingAutomationModal")) {
    document.body.insertAdjacentHTML("beforeend", `
      <div id="dashboardHomeLightingAutomationModal" class="modal" hidden data-dashboard-modal="home-lighting-automation">
        <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardHomeLightingAutomationTitle">
          <div class="modal-head">
            <div class="modal-title-wrap">
              <h1 id="dashboardHomeLightingAutomationTitle" class="modal-title">Add to Mode</h1>
              <div id="dashboardHomeLightingAutomationSubtitle" class="modal-subtitle">Choose what this mode controls</div>
            </div>
            <button class="modal-close" type="button" aria-label="Close lighting preset" data-dashboard-action="hide-home-lighting-automation-editor">
              ${window.dashboardIconHtml("close")}
            </button>
          </div>

          <div id="dashboardHomeLightingAutomationBody" class="modal-body"></div>
        </div>
      </div>
    `);
  }
};

window.ensureDashboardHomeArmingModalShells = function () {
  if (!document.getElementById("dashboardHomeArmingModal")) {
    document.body.insertAdjacentHTML("beforeend", `
      <div id="dashboardHomeArmingModal" class="modal" hidden data-dashboard-modal="home-arming">
        <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardHomeArmingModalTitle">
          <div class="modal-head">
            <div class="modal-title-wrap">
<h1 id="dashboardHomeArmingModalTitle" class="modal-title">Security System Actions</h1>
            </div>
            <button class="modal-close" type="button" aria-label="Close arming state actions" data-dashboard-action="hide-home-arming-settings">
              ${window.dashboardIconHtml("close")}
            </button>
          </div>

          <div id="dashboardHomeArmingModalBody" class="modal-body"></div>
        </div>
      </div>
    `);
  }

  if (!document.getElementById("dashboardHomeArmingActionModal")) {
    document.body.insertAdjacentHTML("beforeend", `
      <div id="dashboardHomeArmingActionModal" class="modal" hidden data-dashboard-modal="home-arming-action">
        <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardHomeArmingActionTitle">
          <div class="modal-head">
            <div class="modal-title-wrap">
              <h1 id="dashboardHomeArmingActionTitle" class="modal-title">New Security System Action</h1>
              <div id="dashboardHomeArmingActionSubtitle" class="modal-subtitle"></div>
            </div>
            <button class="modal-close" type="button" aria-label="Close arming action picker" data-dashboard-action="hide-home-arming-action-picker">
              ${window.dashboardIconHtml("close")}
            </button>
          </div>

          <div id="dashboardHomeArmingBreadcrumb" class="dashboard-home-arming-breadcrumb" aria-label="Security system action steps"></div>

          <div id="dashboardHomeArmingActionBody" class="modal-body"></div>
        </div>
      </div>
    `);
  }
};

window.ensureDashboardActivityModalShell = function () {
  if (document.getElementById("dashboardActivityModal")) return;

  document.body.insertAdjacentHTML("beforeend", `
    <div id="dashboardActivityModal" class="modal dashboard-activity-modal" hidden data-dashboard-modal="activity">
      <div class="modal-shell dashboard-activity-modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardActivityModalTitle">
        <div class="modal-head">
          <div class="modal-title-wrap">
            <h1 id="dashboardActivityModalTitle" class="modal-title">Recent Automation Activity</h1>
          </div>
          <button class="modal-close" type="button" aria-label="Close activity" data-dashboard-action="hide-activity-modal">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section">
            <div class="dashboard-activity-toolbar">
              <div class="dashboard-activity-filters" aria-label="Activity category">
                <button
                  class="dashboard-activity-filter"
                  type="button"
                  title="Automations"
                  aria-label="Automations"
                  data-dashboard-action="set-activity-filter"
                  data-activity-category="automation"
                >
                  ${window.dashboardIconHtml("auto_awesome")}
                </button>

                <button
                  class="dashboard-activity-filter"
                  type="button"
                  title="Security"
                  aria-label="Security"
                  data-dashboard-action="set-activity-filter"
                  data-activity-category="security"
                >
                  ${window.dashboardIconHtml("security")}
                </button>
              </div>

              <div
                class="dashboard-activity-time-filter"
                aria-label="Activity time range"
              >
                <span class="dashboard-activity-time-filter-icon">
                  ${window.dashboardIconHtml("schedule")}
                </span>

                <span class="dashboard-activity-time-filter-body">
                  <span id="dashboardActivityRangeText">
                    Loading range…
                  </span>

                  <span
                    id="dashboardActivityRange"
                    class="dashboard-activity-range"
                  >
                    <span
                      class="dashboard-activity-range-track"
                      aria-hidden="true"
                    ></span>

                    <span
                      class="dashboard-activity-range-selection"
                      aria-hidden="true"
                    ></span>

                    <input
                      id="dashboardActivityFromHours"
                      class="dashboard-activity-range-input dashboard-activity-range-from"
                      type="range"
                      min="0"
                      max="168"
                      value="168"
                      step="1"
                      data-activity-range-bound="from"
                      data-dashboard-input="preview-activity-range"
                      data-dashboard-change="set-activity-range"
                      aria-label="Oldest activity age"
                    >

                    <input
                      id="dashboardActivityToHours"
                      class="dashboard-activity-range-input dashboard-activity-range-to"
                      type="range"
                      min="0"
                      max="168"
                      value="0"
                      step="1"
                      data-activity-range-bound="to"
                      data-dashboard-input="preview-activity-range"
                      data-dashboard-change="set-activity-range"
                      aria-label="Newest activity age"
                    >
                  </span>
                </span>
              </div>
            </div>

            <div id="dashboardActivityList" class="dashboard-activity-list"></div>
            <div
              id="dashboardActivitySentinel"
              class="dashboard-activity-sentinel"
              aria-hidden="true"
              hidden
            ></div>
          </div>
        </div>
      </div>
    </div>
  `);
};

window.ensureDashboardModalShells = function () {
  window.ensureAndroidHomeModalShells?.();
  window.ensureDashboardHomeLightingModalShells?.();
  window.ensureDashboardHomeArmingModalShells?.();
  window.ensureDashboardActivityModalShell?.();

  if (!document.getElementById("clientMetaModal")) {
    document.body.insertAdjacentHTML("beforeend", `
      <div id="clientMetaModal" class="modal" hidden data-dashboard-modal="client-meta">
        <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="clientMetaModalTitle" data-dashboard-stop-click>
          <div class="modal-head">
            <div class="modal-title-wrap">
              <div id="clientMetaModalTitle" class="modal-title">Edit Device</div>
              <div id="clientMetaModalSubtitle" class="modal-subtitle"></div>
            </div>

            <button class="modal-close" type="button" aria-label="Close device details" data-dashboard-action="hide-client-meta">
              ${window.dashboardIconHtml("close")}
            </button>
          </div>

          <div id="clientMetaModalBody" class="modal-body"></div>
        </div>
      </div>
    `);
  }

  if (!document.getElementById("audioModal")) {
    document.body.insertAdjacentHTML("beforeend", `
      <div id="audioModal" class="modal" hidden data-dashboard-modal="audio">
        <div class="modal-shell" data-dashboard-stop-click>
          <div class="modal-head">
            <div class="modal-title">Select Audio</div>
            <button class="modal-close" type="button" aria-label="Close audio selection" data-dashboard-action="hide-audio">${window.dashboardIconHtml("close")}</button>
          </div>
          <div id="audioModalBody" class="modal-body"></div>
        </div>
      </div>
    `);
  }
};

function dashboardClientIsTapoCamera(c) {
  if (!c || !hasClientRole(c, "TAPO")) return false;

  const section = String(c.tapo_dashboard_section || "").trim().toLowerCase();
  const kind = String(c.tapo_kind || c.tapo_device_type || c.device_type || c.type || "").trim().toLowerCase();

  return (
    section === "camera" ||
    kind === "camera" ||
    kind.includes("camera") ||
    c.tapo_is_camera === true ||
    c.tapo_is_camera === 1 ||
    String(c.tapo_is_camera || "").trim().toLowerCase() === "true" ||
    !!c.tapo_hls_url ||
    !!c.tapo_rtsp_url
  );
}

function dashboardClientIsCamera(c) {
  return hasClientRole(c, "CAM") || dashboardClientIsTapoCamera(c);
}

function dashboardOptionalFunction(name) {
  const fn = window[name];
  return typeof fn === "function" ? fn : null;
}

function dashboardRenderCameraCard(c) {
  return dashboardOptionalFunction("renderCameraCard")?.(c) || "";
}

function dashboardRenderDoorCard(c) {
  return dashboardOptionalFunction("renderDoorCard")?.(c) || "";
}

function dashboardRenderMotionSensorCard(c) {
  return dashboardOptionalFunction("renderAndroidMotionSensorCard")?.(c) || "";
}

function dashboardSyncHomeDiscoveryAttention(clients) {
  dashboardOptionalFunction("syncDashboardHomeDiscoveryAttention")?.(clients);
}

function dashboardSyncServerViewControls() {
  dashboardOptionalFunction("syncServerViewControls")?.();
}

function dashboardSyncHomeModeButtons() {
  dashboardOptionalFunction("syncDashboardHomeModeButtons")?.();
}

function dashboardUpdatePreviewViewerState(cameras) {
  dashboardOptionalFunction("updatePreviewViewerState")?.(cameras);
}

function dashboardApplyColumnBuilderLayoutVars() {
  return dashboardOptionalFunction("applyColumnBuilderLayoutVars")?.();
}

function dashboardClientHasAssignedRoom(c) {
  const room = String(
    c?.zone_name ||
    c?.zoneName ||
    c?.room_name ||
    c?.room ||
    c?.zone ||
    c?.area ||
    ""
  ).trim();

  return !!room && room.toLowerCase() !== "unassigned";
}

window.clientVisibleInCurrentMode = function (c) {
  if (!c?.provisioned) return false;

  const actionOnly = window.dashboardClientIsMatterActionOnly?.(c) === true;

  if (actionOnly && !S.renderControls && !S.renderSmartHome) return false;
  if ((S.renderMonitors || S.renderControls || S.renderSensors || S.renderSmartHome) && !dashboardClientHasAssignedRoom(c)) return false;

  const isCamera = dashboardClientIsCamera(c);
  const isDoorSensor = hasClientRole(c, "DSS");
  const isTapoControl = hasClientRole(c, "TAPO") && c.tapo_dashboard_section !== "camera";
  const isMatterDevice = window.dashboardClientIsMatter?.(c) === true;
  const isAndroidMotionSensor = isCamera && !hasClientRole(c, "TAPO") && !isMatterDevice;

  // The combined page shows every kind of device a zone has.
  if (S.renderSmartHome) {
    return isCamera || actionOnly || isDoorSensor || isAndroidMotionSensor || isMatterDevice ||
      (isTapoControl && !dashboardTapoExplicitlyHidden(c));
  }

  if (S.renderMonitors) {
    return isCamera;
  }

  if (S.renderControls) {
    return actionOnly || (
      isTapoControl &&
      !dashboardTapoExplicitlyHidden(c)
    );
  }

  if (S.renderSensors) {
    return (
      isDoorSensor ||
      isAndroidMotionSensor ||
      isMatterDevice
    );
  }

  return !dashboardTapoExplicitlyHidden(c);
};

let dashboardHomeDiscoveryAcknowledgedSignature = "";
let dashboardHomeDiscoveryAttentionActive = false;

function dashboardHomeDiscoverySignature(clients) {
  const foundClients = typeof window.dashboardHomeFoundClients === "function"
    ? window.dashboardHomeFoundClients(clients || [])
    : [];

  return foundClients
    .map(c => `${String(c?.__homeFoundKind || "device").trim()}:${String(c?.deviceID || "").trim()}`)
    .filter(value => !value.endsWith(":"))
    .sort()
    .join("|");
}

window.dashboardHomeHasDiscoveryAttention = function () {
  return dashboardHomeDiscoveryAttentionActive;
};

window.syncDashboardHomeDiscoveryAttention = function (clients = S.currentClients || []) {
  const signature = dashboardHomeDiscoverySignature(clients);
  const pageMode = cleanDashboardPage?.(S.activeDashboardPage) || "home";
  const renderHomepage = pageMode === "home";

  if (!signature) {
    dashboardHomeDiscoveryAcknowledgedSignature = "";
    dashboardHomeDiscoveryAttentionActive = false;
  } else if (renderHomepage) {
    dashboardHomeDiscoveryAcknowledgedSignature = signature;
    dashboardHomeDiscoveryAttentionActive = false;
  } else {
    dashboardHomeDiscoveryAttentionActive = signature !== dashboardHomeDiscoveryAcknowledgedSignature;
  }

  document.body.dataset.homeDiscoveryAttention = dashboardHomeDiscoveryAttentionActive ? "on" : "off";

  const homeToggle = document.getElementById("asideHomeLogoToggle");
  if (homeToggle) {
    homeToggle.classList.toggle("attention", dashboardHomeDiscoveryAttentionActive);
  }
};

function dashboardActivityClientIcon(
  client,
  item = {}
) {
  const kind = String(
    item?.kind || ""
  ).trim().toLowerCase();

  if (!client?.deviceID) {
    if (kind === "matter_motion") {
      return "motion_sensor_active";
    }

    if (kind === "matter_contact") {
      return "door_front";
    }

    if (kind === "matter_switch_power") {
      return "toggle_on";
    }

    if (kind === "matter_button_press") {
      return "buttons_alt";
    }

    if (kind === "tapo_light_power") {
      return "emoji_objects";
    }

    if (
      kind === "tapo_power" ||
      kind === "tapo_extender_child_power" ||
      kind === "tapo_recharge"
    ) {
      return "power";
    }

    return "history";
  }

  return window.dashboardDeviceIconName(client);
}

function dashboardActivityItemsHtml({
  items = S.recentActivity,
  limit = null
} = {}) {
  let activity = Array.isArray(items) ? items : [];

  if (limit !== null && Number.isFinite(Number(limit))) {
    activity = activity.slice(0, Math.max(0, Number(limit)));
  }

  if (S.recentActivityLoading && !activity.length) return "";

  if (!activity.length) {
    return `<div class="dashboard-activity-empty">No recent activity</div>`;
  }

  const clientsByID = new Map(
    (S.currentClients || []).map(client => [String(client?.deviceID || ""), client])
  );

  return activity.map(item => {
    const deviceID = String(
      item.deviceID || ""
    );
    const parentDeviceID = deviceID
      .split("|", 1)[0];
    const client = (
      clientsByID.get(deviceID) ||
      clientsByID.get(parentDeviceID) ||
      {}
    );
    const zone = esc(item.zone || client.zone_name || client.zoneName || client.room || "—");
    const name = esc(item.name || client.name || "Device");
    const icon = esc(
      dashboardActivityClientIcon(
        client,
        item
      )
    );
    const accent = esc(
      item.accent || "system"
    );
    const statusText = String(
      item.status ||
      item.state ||
      "Activity"
    ).trim();
    const detailText = String(
      item.detail || ""
    ).trim();
    const status = esc(statusText);
    const detail = (
      detailText &&
      detailText !== statusText
    )
      ? esc(detailText)
      : "";
    const time = esc(item.time || "");

    return `
      <article class="dashboard-activity-item">
        ${window.dashboardIconHtml(icon, `icon-glow dashboard-activity-icon dashboard-activity-icon-${accent}`)}
        <span class="dashboard-activity-copy">
          <span class="dashboard-activity-name">${name}</span>
          <span class="dashboard-activity-zone">${zone}</span>
        </span>
        <span class="dashboard-activity-event-copy">
          <span class="dashboard-activity-event">${status}</span>
          ${detail
            ? `<span class="dashboard-activity-detail">${detail}</span>`
            : ""}
        </span>
        <span class="dashboard-activity-time">${time}</span>
      </article>
    `;
  }).join("");
}

function dashboardActivityAgeLabel(hours) {
  const cleanHours = Math.max(
    0,
    Math.round(Number(hours) || 0)
  );

  if (!cleanHours) {
    return "Now";
  }

  if (cleanHours < 24) {
    return `${cleanHours}h ago`;
  }

  const days = Math.floor(cleanHours / 24);
  const remainder = cleanHours % 24;

  return remainder
    ? `${days}d ${remainder}h ago`
    : `${days}d ago`;
}

function dashboardActivityRangeText(
  fromHours,
  toHours
) {
  return (
    `${dashboardActivityAgeLabel(fromHours)} – ` +
    dashboardActivityAgeLabel(toHours)
  );
}

window.syncDashboardActivityRange = function (
  changedInput = null
) {
  const fromRange = document.getElementById(
    "dashboardActivityFromHours"
  );
  const toRange = document.getElementById(
    "dashboardActivityToHours"
  );
  const range = document.getElementById(
    "dashboardActivityRange"
  );
  const rangeText = document.getElementById(
    "dashboardActivityRangeText"
  );
  const selection = range?.querySelector(
    ".dashboard-activity-range-selection"
  );

  if (!fromRange || !toRange) {
    return null;
  }

  const availableHours = Math.max(
    1,
    Math.round(
      Number(S.activityAvailableHours || 1)
    )
  );
  const rangeStyles = range
    ? window.getComputedStyle(range)
    : null;
  const thumbSize = Math.max(
    1,
    Number.parseFloat(
      rangeStyles?.getPropertyValue(
        "--activity-range-thumb-size"
      ) || ""
    ) || 12
  );
  const rangeWidth = Math.max(
    thumbSize + 1,
    range?.getBoundingClientRect().width ||
    thumbSize + 1
  );
  const travelWidth = Math.max(
    1,
    rangeWidth - thumbSize
  );
  const minimumGapHours = Math.min(
    availableHours,
    Math.max(
      1,
      Math.ceil(
        (
          thumbSize /
          travelWidth
        ) *
        availableHours
      )
    )
  );

  let fromHours = Math.max(
    minimumGapHours,
    Math.min(
      availableHours,
      Math.round(
        Number(fromRange.value) ||
        availableHours
      )
    )
  );

  let toHours = Math.max(
    0,
    Math.min(
      availableHours - minimumGapHours,
      Math.round(Number(toRange.value) || 0)
    )
  );

  if (
    fromHours - toHours <
    minimumGapHours
  ) {
    if (changedInput === fromRange) {
      fromHours = Math.min(
        availableHours,
        toHours + minimumGapHours
      );
    } else {
      toHours = Math.max(
        0,
        fromHours - minimumGapHours
      );
    }
  }

  fromRange.value = String(fromHours);
  toRange.value = String(toHours);

  fromRange.setAttribute(
    "aria-valuetext",
    dashboardActivityAgeLabel(fromHours)
  );
  toRange.setAttribute(
    "aria-valuetext",
    dashboardActivityAgeLabel(toHours)
  );

  if (range && selection) {
    const startRatio = (
      availableHours - fromHours
    ) / availableHours;
    const endRatio = (
      availableHours - toHours
    ) / availableHours;
    const startPosition = (
      thumbSize / 2
    ) + (
      startRatio * travelWidth
    );
    const endPosition = (
      thumbSize / 2
    ) + (
      endRatio * travelWidth
    );

    selection.style.insetInlineStart = (
      `${startPosition}px`
    );
    selection.style.inlineSize = (
      `${Math.max(
        0,
        endPosition - startPosition
      )}px`
    );
  }

  if (rangeText) {
    rangeText.textContent = S.activityOldestTs
      ? dashboardActivityRangeText(
          fromHours,
          toHours
        )
      : (
          S.recentActivityLoading
            ? "Loading range…"
            : "No activity yet"
        );
  }

  return {
    availableHours,
    fromHours,
    toHours
  };
};

window.syncDashboardActivityAutoLoad = function () {
  S.activityAutoLoadObserver?.disconnect();
  S.activityAutoLoadObserver = null;

  const modal = document.getElementById("dashboardActivityModal");
  const body = modal?.querySelector(".modal-body");
  const sentinel = document.getElementById("dashboardActivitySentinel");

  if (
    !modal ||
    modal.hidden ||
    !body ||
    !sentinel ||
    !S.activityHasMore ||
    S.recentActivityLoading
  ) {
    return;
  }

  S.activityAutoLoadObserver = new IntersectionObserver(entries => {
    if (entries.some(entry => entry.isIntersecting)) {
      window.loadOlderActivity?.();
    }
  }, {
    // As a page the window scrolls, not the window's own body.
    root: modal.classList.contains("settings-page") ? null : body,
    rootMargin: "0px 0px 160px",
    threshold: 0
  });

  S.activityAutoLoadObserver.observe(sentinel);
};

window.syncDashboardActivityModal = function () {
  const modal = document.getElementById(
    "dashboardActivityModal"
  );
  const list = document.getElementById(
    "dashboardActivityList"
  );
  const title = document.getElementById(
    "dashboardActivityModalTitle"
  );

  if (!modal || !list) return;

  if (title) {
    const mode = (
      S.activityFilter === "security"
        ? "Security"
        : "Automation"
    );

    title.textContent = (
      `Recent ${mode} Activity`
    );
  }

  list.innerHTML = dashboardActivityItemsHtml();

  modal.querySelectorAll("[data-activity-category]").forEach(button => {
    const active = button.dataset.activityCategory === S.activityFilter;
    button.classList.toggle("active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  });

  const fromRange = document.getElementById(
    "dashboardActivityFromHours"
  );
  const toRange = document.getElementById(
    "dashboardActivityToHours"
  );
  const availableHours = Math.max(
    1,
    Math.round(
      Number(S.activityAvailableHours || 1)
    )
  );
  const selectedFromHours = (
    S.activityFromHours > 0
      ? Math.min(
          availableHours,
          Math.round(S.activityFromHours)
        )
      : availableHours
  );
  const selectedToHours = Math.min(
    Math.max(
      0,
      Math.round(
        Number(S.activityToHours || 0)
      )
    ),
    Math.max(0, selectedFromHours - 1)
  );

  if (fromRange && toRange) {
    fromRange.min = "0";
    fromRange.max = String(availableHours);
    fromRange.value = String(
      selectedFromHours
    );

    toRange.min = "0";
    toRange.max = String(availableHours);
    toRange.value = String(
      selectedToHours
    );

    fromRange.disabled = !S.activityOldestTs;
    toRange.disabled = !S.activityOldestTs;
  }

  window.syncDashboardActivityRange?.();

  const sentinel = document.getElementById("dashboardActivitySentinel");
  if (sentinel) {
    sentinel.hidden = !S.activityHasMore;
  }

  window.syncDashboardActivityAutoLoad?.();
};

function revealDashboardNavigation(el) {
  if (!el || el.dataset.dashboardNavigationRevealStarted === "1") return;

  el.dataset.dashboardNavigationRevealStarted = "1";
  el.classList.add("dashboard-navigation-measuring");

  const bounds = el.getBoundingClientRect();

  el.classList.remove("dashboard-navigation-measuring");
  el.style.setProperty(
    "--dashboard-navigation-expanded-inline-size",
    `${bounds.width}px`
  );
  el.style.setProperty(
    "--dashboard-navigation-expanded-block-size",
    `${bounds.height}px`
  );

  requestAnimationFrame(() => {
    requestAnimationFrame(() => {
      document.body.dataset.dashboardNavigationRevealed = "1";

      window.setTimeout(() => {
        document.body.dataset.dashboardNavigationSettled = "1";
        el.style.removeProperty("--dashboard-navigation-expanded-inline-size");
        el.style.removeProperty("--dashboard-navigation-expanded-block-size");

      }, 800);
    });
  });
}

// PiVault service links in the navbar. Each one follows the domain this page was
// opened on (kotibot.lan or kotibot.app); see dashboard-service-links.js. They open in a new tab and make no
// request from this page.
// Office: Contacts (a KotiBot window, so a button) then these, alphabetical.
const DASHBOARD_ASIDE_SERVICES_TOP = [
  { label: "Documents", lead: "My", icon: "koti-fa-file-lines", service: "documents" },
  { label: "Wiki", lead: "Offline", icon: "koti-icon-wiki-w", service: "wiki" }
];

// Media, alphabetical.
const DASHBOARD_ASIDE_SERVICES_ENTERTAINMENT = [
  { label: "Arcade", icon: "koti-icon-joystick", service: "arcade" },
  { label: "Jukebox", icon: "koti-fa-itunes-note", service: "jukebox" },
  { label: "Library", icon: "koti-fa-book", service: "library" },
  { label: "Photos", icon: "koti-fa-image", service: "photos" },
  { label: "Theater", icon: "movie", service: "theater", action: "show-theater" }
];

function dashboardAsideServiceUrl(service) {
  return window.dashboardServiceUrl(service.service);
}

function dashboardAsideServiceLinksHtml(services) {
  return services.map(service => {
    const open = service.action
      ? `<button type="button" data-dashboard-action="${escAttr(service.action)}"`
      : `<a href="${escAttr(dashboardAsideServiceUrl(service))}" target="_blank" rel="noopener noreferrer"`;
    const close = service.action ? "button" : "a";

    return `
      ${open}
        class="aside-link"
        data-aside="${escAttr(service.service)}"
        title="${escAttr(service.label)}"
        aria-label="${escAttr(service.label)}"
      >
        <span class="aside-circle">${window.dashboardIconHtml(service.icon)}</span>
        <span class="aside-label">${service.lead ? `<span class="aside-label-wide">${esc(service.lead)} </span>` : ""}${esc(service.label)}</span>
      </${close}>
  `;
  }).join("");
}

// Portrait: the "More" panel is a popover. It closes when one of its links is picked or the page turns
// landscape. The click listener is on window in the capture phase because dashboard-events.js stops
// action clicks (System) at the document.
function closeDashboardAsideSheet() {
  const sheet = document.getElementById("asideMoreSheet");

  try {
    if (sheet?.matches(":popover-open")) sheet.hidePopover();
  } catch (_) {}
}

window.addEventListener?.("click", event => {
  if (event.target?.closest?.("#asideMoreSheet .aside-link")) closeDashboardAsideSheet();
}, true);

window.matchMedia?.("(min-aspect-ratio: 2/3)")?.addEventListener?.("change", closeDashboardAsideSheet);

// The combined page's filter row: All, Monitor, Controls, Sensors. It only sets an attribute on the body;
// CSS hides the rows and zones that do not match, so choosing one never re-renders the devices.
const DASHBOARD_SMART_HOME_FILTERS = [
  ["all", "All", "koti-fa-house"],
  ["monitor", "Monitor", "videocam"],
  ["controls", "Controls", "toggle_on"],
  ["sensors", "Sensors", "sensors"]
];

function syncDashboardSmartHomeFilter(show) {
  const slot = document.querySelector("#dashboardHeader [data-dashboard-header-nav]");
  let row = document.getElementById("smartHomeFilter");

  if (!show || !slot) {
    row?.remove();
    return;
  }

  const current = document.body.dataset.smartHomeFilter || "all";

  if (!row) {
    row = document.createElement("div");
    row.id = "smartHomeFilter";
    row.className = "smart-home-filter";
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", "Show devices");
    row.innerHTML = DASHBOARD_SMART_HOME_FILTERS.map(([key, label, icon]) => `
      <button class="smart-home-filter-btn" type="button" data-dashboard-action="set-smart-home-filter" data-filter="${key}">
        <span class="smart-home-filter-circle">${window.dashboardIconHtml(icon)}</span>
        <span class="smart-home-filter-label">${label}</span>
      </button>
    `).join("");
  }

  if (row.parentElement !== slot) slot.prepend(row);

  row.querySelectorAll("[data-filter]").forEach(button => {
    button.setAttribute("aria-pressed", button.dataset.filter === current ? "true" : "false");
  });
}

window.setDashboardSmartHomeFilter = function (filter) {
  const clean = ["monitor", "controls", "sensors"].includes(filter) ? filter : "all";

  document.body.dataset.smartHomeFilter = clean;
  syncDashboardSmartHomeFilter(S.renderSmartHome);
};

window.renderDashboardAside = function () {
  const el = document.getElementById("dashboardAside");
  if (!el) return;

  const pageMode = cleanDashboardPage?.(S.activeDashboardPage) || "home";
  const renderHomepage = pageMode === "home";
  const renderControls = pageMode === "controls";
  const renderMonitors = pageMode === "monitor";
  const renderSensors = pageMode === "sensors";
  const renderSmartHome = pageMode === "smarthome";
  const combinedView = document.body.dataset.smartHomeView === "combined";
  const homeDiscoveryAttention = window.dashboardHomeHasDiscoveryAttention?.() === true;

  const asideSignature = JSON.stringify({
    pageMode,
    combinedView,
    homeDiscoveryAttention
  });

  if (el.dataset.asideSignature === asideSignature) {
    return;
  }

  el.dataset.asideSignature = asideSignature;

  // Landscape: named tiles in groups (Dashboard, Smart Home, Office, Media), two rows each;
  // dashboard-aside-layout.js places them. Settings is the header gear there.
  // Portrait: the home links and "More" are a tab bar; the other links sit in the More panel.
  // In landscape the panel wrapper has no box and "More" is hidden.
  el.innerHTML = `
    <nav class="aside-nav">
      <div class="aside-group aside-group-brand">
        <button
          id="asideHomeLogoToggle"
          data-aside="home"
          class="aside-link ${renderHomepage ? "active" : ""} ${homeDiscoveryAttention ? "attention" : ""}"
          type="button"
          title="KotiBot Home"
          aria-label="KotiBot Home"
          data-dashboard-action="aside-home"
        >
          <span class="aside-circle">${window.dashboardIconHtml("kotibot", "aside-home-icon")}</span>
          <span class="aside-label"><span class="aside-label-narrow">Home</span><span class="aside-label-wide">KotiBot<br>Dashboard</span></span>
        </button>
      </div>

      <div class="aside-group aside-group-home ${combinedView ? "aside-group-combined" : ""}">
${combinedView ? `
        <button
          id="asideRenderSmartHomeToggle"
          data-aside="smarthome"
          class="aside-link ${renderSmartHome ? "active" : ""}"
          type="button"
          title="Smart Home"
          aria-label="Smart Home"
          data-dashboard-action="aside-render-smarthome"
        >
          <span class="aside-circle">${window.dashboardIconHtml("kotibot", "aside-smarthome-icon")}</span>
          <span class="aside-label">Smart Home</span>
        </button>
` : `
        <button
          id="asideRenderControlsToggle"
          data-aside="controls"
          class="aside-link ${renderControls ? "active" : ""}"
          type="button"
          title="System Controls"
          aria-label="System Controls"
          data-dashboard-action="aside-render-controls"
        >
          <span class="aside-circle">${window.dashboardIconHtml("toggle_on", "aside-controls-icon")}</span>
          <span class="aside-label"><span class="aside-label-wide">Smarthome </span>Controls</span>
        </button>

        <button
          id="asideRenderMonitorsToggle"
          data-aside="monitor"
          class="aside-link ${renderMonitors ? "active" : ""}"
          type="button"
          title="Monitor Camera Feeds"
          aria-label="Monitor Camera Feeds"
          data-dashboard-action="aside-render-monitors"
        >
          <span class="aside-circle">${window.dashboardIconHtml("videocam")}</span>
          <span class="aside-label"><span class="aside-label-wide">Smarthome </span>Monitor</span>
        </button>

        <button
          id="asideRenderSensorsToggle"
          data-aside="sensors"
          class="aside-link ${renderSensors ? "active" : ""}"
          type="button"
          title="System Sensors"
          aria-label="System Sensors"
          data-dashboard-action="aside-render-sensors"
        >
          <span class="aside-circle">${window.dashboardIconHtml("sensors")}</span>
          <span class="aside-label"><span class="aside-label-wide">Smarthome </span>Sensors</span>
        </button>
`}

        <button
          id="asideMoreToggle"
          data-aside="more"
          class="aside-link"
          type="button"
          title="More"
          aria-label="More"
          popovertarget="asideMoreSheet"
        >
          <span class="aside-circle">${window.dashboardIconHtml("koti-fa-grip")}</span>
          <span class="aside-label">More</span>
        </button>
      </div>

      <div id="asideMoreSheet" class="aside-sheet" popover>
      <div class="aside-group aside-group-docs">
        <button
          data-aside="contacts"
          class="aside-link"
          type="button"
          title="Contacts"
          aria-label="Contacts"
          data-dashboard-action="show-contacts"
        >
          <span class="aside-circle">${window.dashboardIconHtml("koti-fa-id-badge")}</span>
          <span class="aside-label"><span class="aside-label-wide">My </span>Contacts</span>
        </button>
        ${dashboardAsideServiceLinksHtml(DASHBOARD_ASIDE_SERVICES_TOP)}
      </div>

      <div class="aside-group aside-group-entertainment">
        ${dashboardAsideServiceLinksHtml(DASHBOARD_ASIDE_SERVICES_ENTERTAINMENT)}
      </div>

      <div class="aside-group aside-group-settings">
        <button
          id="asideSettingsToggle"
          data-aside="settings"
          class="aside-link"
          type="button"
          title="KotiBot Settings"
          aria-label="KotiBot Settings"
          data-dashboard-action="aside-show-settings"
        >
          <span class="aside-circle">${window.dashboardIconHtml("settings")}</span>
          <span class="aside-label">Settings</span>
        </button>
      </div>
      </div>
    </nav>
  `;

  window.layoutDashboardAside?.(el);
  revealDashboardNavigation(el);
};

window.renderCardSubtitle = function (c) {
  return esc(clientRoomName(c));
};

function dashboardDebugText(value, fallback = "—") {
  if (value === undefined || value === null) return fallback;

  const text = String(value).trim();
  return text || fallback;
}

function dashboardDebugPercent(value) {
  if (value === undefined || value === null || value === "") return "—";

  const number = Number(value);

  if (Number.isFinite(number)) {
    return `${number.toFixed(number % 1 === 0 ? 0 : 1)}%`;
  }

  return dashboardDebugText(value);
}

function dashboardBatteryIsMatter(c) {
  return String(c?.source || "").trim().toLowerCase() === "matter" || String(c?.deviceID || "").startsWith("matter:");
}

function dashboardBatteryPercentValue(c) {
  if (dashboardBatteryIsMatter(c)) return null;

  const candidates = [
    c?.battery,
    c?.tapo_battery_percent,
    c?.tapo_battery_level,
    c?.tapo_battery
  ];

  for (const value of candidates) {
    if (value === undefined || value === null || value === "") continue;

    const number = Number(value);
    if (Number.isFinite(number)) return number;
  }

  return null;
}

function dashboardBatteryLowValue(c) {
  const lowCandidates = [
    c?.matter_battery_low,
    c?.battery_low,
    c?.matter_battery_replacement_needed,
    c?.tapo_battery_low
  ];

  for (const value of lowCandidates) {
    const boolValue = dashboardBool(value);

    if (boolValue !== null) return boolValue;
  }

  const stateText = String(c?.battery_state ?? "").trim().toLowerCase();

  if (["low", "warning", "critical", "replace", "replacement_needed", "replacement-needed"].includes(stateText)) return true;
  if (["ok", "okay", "normal", "good", "nominal", "healthy"].includes(stateText)) return false;

  const chargeLevel = Number(c?.matter_battery_charge_level);

  if (Number.isFinite(chargeLevel)) {
    return chargeLevel > 0;
  }

  const chargeText = String(c?.matter_battery_charge_level ?? "").trim().toLowerCase();

  if (["warning", "critical", "low", "replace", "replacement_needed", "replacement-needed"].includes(chargeText)) return true;
  if (["ok", "okay", "normal", "good", "nominal", "healthy"].includes(chargeText)) return false;

  return null;
}

function dashboardBatteryIconValue(c) {
  const low = dashboardBatteryLowValue(c);

  if (dashboardBatteryIsMatter(c)) {
    if (low === true) return 10;
    if (low === false) return 100;
    return null;
  }

  const percent = dashboardBatteryPercentValue(c);

  if (percent !== null) return percent;
  if (low === true) return 10;
  if (low === false) return 100;

  return null;
}

function dashboardBatteryHoverText(c) {
  const percent = dashboardBatteryPercentValue(c);

  if (percent !== null) return dashboardDebugPercent(percent);

  const low = dashboardBatteryLowValue(c);

  if (low === true) return "Low Battery";
  if (low === false) return "Battery OK";

  return "";
}

window.dashboardBatteryHoverText = dashboardBatteryHoverText;

function dashboardDebugBatteryText(c) {
  const low = dashboardBatteryLowValue(c);

  if (dashboardBatteryIsMatter(c)) {
    if (low === true) return "Low";
    if (low === false) return "OK";
    return "—";
  }

  const percent = dashboardBatteryPercentValue(c);

  if (percent !== null) return dashboardDebugPercent(percent);
  if (low === true) return "Low";
  if (low === false) return "OK";

  return "—";
}

function dashboardTapoKind(c) {
  const kind = String(c?.tapo_kind || c?.tapo_device_type || "").trim().toLowerCase();

  if (c?.tapo_is_camera === true || c?.tapo_dashboard_section === "camera" || kind === "camera") return "camera";
  if (c?.tapo_is_bulb === true || kind === "bulb" || kind === "lightstrip") return kind || "bulb";
  if (c?.tapo_is_outlet_extender === true || kind === "outlet_extender") return "outlet_extender";
  if (c?.tapo_is_plug === true || kind === "plug" || kind === "outlet" || kind === "socket") return "plug";

  return kind || "unknown";
}

function dashboardTapoPowerText(c) {
  const power = dashboardBool(c?.tapo_is_on ?? c?.is_on ?? c?.device_on ?? c?.state);

  if (power === true) return "On";
  if (power === false) return "Off";

  return "—";
}

function dashboardTapoControlText(c) {
  const controlReady = dashboardBool(c?.tapo_control_ready ?? c?.control_ready);
  const controlError = dashboardDebugText(c?.tapo_control_error ?? c?.control_error, "");

  if (controlError) return `Error: ${controlError}`;
  if (controlReady === true) return "Ready";
  if (controlReady === false) return "Error";

  return "—";
}

function dashboardTapoStreamText(c) {
  if (c?.tapo_hls_url) return "HLS";
  if (c?.tapo_rtsp_url) return "RTSP";

  const rtsp = dashboardBool(c?.tapo_supports_rtsp);
  const onvif = dashboardBool(c?.tapo_supports_onvif);

  if (rtsp === true && onvif === true) return "RTSP/ONVIF";
  if (rtsp === true) return "RTSP";
  if (onvif === true) return "ONVIF";

  return "—";
}

function dashboardTapoStatusText(c) {
  if (c?.stale) return "Unknown";

  const kind = dashboardTapoKind(c);
  const controlText = dashboardTapoControlText(c);

  if (kind === "camera") {
    if (c?.tapo_recording || c?.tapo_recording_enabled) return "Recording";
    if (dashboardTapoStreamText(c) !== "—") return "Online";

    return controlText === "Ready" ? "Ready" : "Idle";
  }

  if (controlText.startsWith("Error")) {
    return controlText;
  }

  const powerText = dashboardTapoPowerText(c);

  if (powerText !== "—") return powerText;

  return controlText === "Ready" ? "Ready" : "Online";
}

function dashboardAndroidStatusText(c) {
  if (c?.stale) return "Unknown";

  if (hasClientRole(c || {}, "CAM")) {
    return c?.frame_live ? "Online" : "No Feed";
  }

  if (hasClientRole(c || {}, "DSS")) {
    const openScore = Number(c?.openness_score || 0).toFixed(2);
    const door = String(c?.door_status || "unknown");

    return `${door.charAt(0).toUpperCase()}${door.slice(1)} (${openScore})`;
  }

  return c?.provisioned ? "Online" : "New";
}

// What a device settings window shows besides its controls. The model and type are in its
// subtitle, so they are not repeated here.
function dashboardDeviceInfoTailRows(c) {
  return [
    ["Zone", dashboardDebugText(c?.zone_name || c?.zoneName)],
    ["Last Update", dashboardDebugText(formatLastUpdateText(c?.last_update))]
  ];
}

function dashboardDeviceInfoRowsForTapo(c) {
  const kind = dashboardTapoKind(c);
  const rows = [["Status", dashboardTapoStatusText(c)]];

  if (kind === "camera") {
    rows.push(["RTSP", dashboardBool(c?.tapo_supports_rtsp) === true ? "Yes" : "—"]);
    rows.push(["ONVIF", dashboardBool(c?.tapo_supports_onvif) === true ? "Yes" : "—"]);
    rows.push(["Stream", dashboardTapoStreamText(c)]);
  } else {
    rows.push(["Power", dashboardTapoPowerText(c)]);
  }

  if (kind === "bulb" || kind === "lightstrip") {
    if (c?.tapo_supports_brightness || c?.tapo_brightness !== undefined) {
      rows.push(["Brightness", dashboardDebugPercent(c?.tapo_brightness)]);
    }

    if (c?.tapo_supports_color_temp || c?.tapo_color_temperature !== undefined) {
      rows.push(["Color Temp", c?.tapo_color_temperature ? `${dashboardDebugText(c.tapo_color_temperature)}K` : "—"]);
    }

    if (c?.tapo_supports_color) {
      rows.push(["Color", `${dashboardDebugText(c?.tapo_hue)} / ${dashboardDebugText(c?.tapo_saturation)}%`]);
    }
  }

  rows.push(["Control", dashboardTapoControlText(c)]);

  if (c?.tapo_parent_name || c?.tapo_child_name || c?.tapo_child_id) {
    rows.push(["Parent", dashboardDebugText(c?.tapo_parent_name)]);
    rows.push(["Child", dashboardDebugText(c?.tapo_child_name || c?.tapo_child_id)]);
  }

  if (kind === "outlet_extender") {
    const childCount = Array.isArray(c?.tapo_children) ? c.tapo_children.length : 0;

    rows.push(["Children", childCount ? String(childCount) : "—"]);
  }

  return [...rows, ...dashboardDeviceInfoTailRows(c), ["ID", dashboardDebugText(c?.deviceID)]];
}

function dashboardDeviceInfoRowsForAndroid(c) {
  const rows = [
    ["Status", dashboardAndroidStatusText(c)],
    ["Battery", dashboardDebugBatteryText(c)],
    ...dashboardDeviceInfoTailRows(c)
  ];

  if (c?.brand || c?.androidVersion) {
    rows.push(["Brand", dashboardDebugText(c?.brand)]);
    rows.push(["Android Ver", dashboardDebugText(c?.androidVersion)]);
  }

  rows.push(["Client Ver", dashboardDebugText(c?.version)]);
  rows.push(["ID", dashboardDebugText(c?.deviceID)]);

  return rows;
}

function dashboardDeviceInfoClient(deviceID) {
  const id = String(deviceID || "");
  const clients = S.currentClients || [];
  const match = client => String(client?.deviceID || "") === id;

  // Extender outlets exist only in the expanded list, as parent::child.
  return clients.find(match) || dashboardExpandTapoExtenderClients(clients).find(match) || null;
}

function dashboardDeviceInfoRows(deviceID) {
  let client = dashboardDeviceInfoClient(deviceID);
  if (!client) return [];

  if (window.dashboardClientIsMatter?.(client)) {
    return window.matterDeviceInfoRows?.(deviceID) || [];
  }

  if (typeof window.dashboardEffectiveClientStale === "function") {
    client = { ...client, stale: window.dashboardEffectiveClientStale(client) };
  }

  return hasClientRole(client, "TAPO")
    ? dashboardDeviceInfoRowsForTapo(client)
    : dashboardDeviceInfoRowsForAndroid(client);
}

function dashboardDeviceInfoHtml(deviceID, title) {
  const rows = dashboardDeviceInfoRows(deviceID)
    .map(([label, value]) => `
      <div class="client-menu-row">
        <span class="client-menu-label">${esc(String(label || ""))}</span>
        <span class="client-menu-value">${esc(String(dashboardDebugText(value)))}</span>
      </div>
    `)
    .join("");

  return `<div class="modal-section-title">${esc(title)}</div>${rows}`;
}

// Fills every device info section on the page; called when a window opens and on each render.
window.syncDeviceInfoSections = function () {
  document.querySelectorAll("[data-device-info]").forEach(section => {
    const deviceID = section.dataset.deviceInfo;
    if (!deviceID) return;

    const html = dashboardDeviceInfoHtml(deviceID, section.dataset.deviceInfoTitle || "Device Info");

    if (section.deviceInfoHtml === html) return;

    section.deviceInfoHtml = html;
    section.innerHTML = html;
  });
};

function dashboardCardListItemID(c) {
  return String(c?.__dashboardCardID || c?.deviceID || "");
}

function findCardListItem(container, cardID) {
  const id = String(cardID || "");

  return Array.from(container.children).find(el =>
    String(el?.dataset?.dashboardCardId || el?.dataset?.deviceId || "") === id
  ) || null;
}

window.normalizeDashboardDeviceCard = function (el) {
  if (!el) return null;

  el.classList.add("dashboard-device-card");
  el.dataset.dashboardDeviceCard = "1";

  const head = el.querySelector(".card-head");
  const status = head?.querySelector(":scope > .status-area");
  const titleIcon = status?.querySelector(":scope > .koti-icon:first-child");
  const titleGroup = status?.querySelector(":scope > .card-title-group");
  const actions = head?.querySelector(":scope > .card-actions");

  head?.classList.add("dashboard-device-card-head");
  status?.classList.add("dashboard-device-card-status");
  titleIcon?.classList.add("icon-glow");
  titleGroup?.classList.add("dashboard-device-card-title-group");
  actions?.classList.add("dashboard-device-card-actions");

  return el;
};

window.renderCardList = function (container, clients, renderFunc) {
  if (!container) return;

  const activeEl = document.activeElement;
  if (container.contains(activeEl) && activeEl.tagName === "INPUT") return;

  const list = (clients || []).filter(c => c?.deviceID);
  const newIds = new Set(list.map(dashboardCardListItemID));

  Array.from(container.children).forEach(el => {
    const id = String(el?.dataset?.dashboardCardId || el?.dataset?.deviceId || "");

    if (!id || !newIds.has(id)) {
      el.remove();
    }
  });

  list.forEach(c => {
    const cardID = dashboardCardListItemID(c);
    let el = findCardListItem(container, cardID);

    if (!el) {
      const html = String(renderFunc(c) || "").trim();
      if (!html) return;

      const temp = document.createElement("div");
      temp.innerHTML = html;
      el = temp.firstElementChild;

      if (!el) return;

      el.dataset.dashboardCardId = cardID;
      el.dataset.deviceId = String(c.deviceID || "");
      container.appendChild(el);
    }

    window.normalizeDashboardDeviceCard(el);
    updateCard(el, c);
  });
};

window.ensureRoomGroup = function (container, room) {
  let group = container.querySelector(`.room-group[data-room="${CSS.escape(room)}"]`);
  const roomTitle = room;

  if (!group) {
    container.insertAdjacentHTML("beforeend", `
      <section class="room-group" data-room="${esc(room)}" data-room-label="${esc(roomTitle)}">
        <div class="room-head">
          <div class="room-title-wrap">
            <span class="ui-icon-circle dashboard-zone-icon" aria-hidden="true">${window.dashboardIconHtml(window.getRoomIcon?.(room) || "meeting_room")}</span>
            <h3
              class="modal-section-title room-title dashboard-zone-drag-handle"
              title="Drag to reorder"
              data-dashboard-zone-drag-handle
            >${esc(roomTitle)}</h3>
            <span class="room-environment" data-room-environment hidden></span>
          </div>
          <div class="room-actions" data-room-actions></div>
        </div>
        <div class="room-card-row room-control-row" data-room-row="controls" data-room-label="${esc(roomTitle)}"></div>
        <div class="room-card-row room-camera-row" data-room-row="cameras" data-room-label="${esc(roomTitle)}"></div>
        <div class="room-card-row room-sensor-row" data-room-row="sensors" data-room-label="${esc(roomTitle)}"></div>
      </section>
    `);

    group = container.querySelector(`.room-group[data-room="${CSS.escape(room)}"]`);
  }

  return group;
};

window.ensureRoomLanes = function (container, laneCount) {
  container.querySelectorAll(":scope > .room-lane").forEach((lane, index) => {
    if (index >= laneCount) lane.remove();
  });

  for (let i = 0; i < laneCount; i += 1) {
    if (!container.querySelector(`:scope > .room-lane[data-room-lane="${i}"]`)) {
      const lane = document.createElement("div");
      lane.className = "room-lane";
      lane.dataset.roomLane = String(i);
      container.appendChild(lane);
    }
  }

  return Array.from(container.querySelectorAll(":scope > .room-lane"));
};

function setDashboardRoomRowVisible(row, visible) {
  if (!row) return;

  row.hidden = !visible;
  row.setAttribute("aria-hidden", visible ? "false" : "true");

  if (visible) {
    row.style.removeProperty("display");
  } else {
    row.style.setProperty("display", "none", "important");
  }
}

function dashboardCameraLabel(c) {
  return c?.clientName || c?.tapo_alias || c?.name || c?.deviceID || "Camera";
}

function setDashboardButtonHint(button, hint) {
  const cleanHint = String(hint || "").trim();

  if (!button || !cleanHint) return;

  button.title = cleanHint;
  button.setAttribute("aria-label", cleanHint);
}

function getDashboardSelectedCamera(cameras) {
  const cameraList = Array.isArray(cameras) ? cameras : [];

  if (!cameraList.length) {
    S.selectedDashboardCameraId = "";
    return null;
  }

  const savedId = String(S.selectedDashboardCameraId || localStorage.getItem("dashboardSelectedCameraId") || "");
  const selected = cameraList.find(c => String(c?.deviceID || "") === savedId) || cameraList[0];
  const selectedId = String(selected?.deviceID || "");

  S.selectedDashboardCameraId = selectedId;

  if (selectedId) {
    localStorage.setItem("dashboardSelectedCameraId", selectedId);
  }

  return selected || null;
}

window.selectDashboardCamera = function (deviceID) {
  const selectedId = String(deviceID || "").trim();
  if (!selectedId) return;
  if (document.body.dataset.dashboardLayout !== "portrait") return;

  S.selectedDashboardCameraId = selectedId;
  localStorage.setItem("dashboardSelectedCameraId", selectedId);

  window.requestDashboardRender?.({
    clients: S.currentClients || [],
    server: S.serverState || S.server || {},
    used_zones: S.currentUsedZones || []
  });
};

function ensureDashboardFeaturedCamera(container) {
  let featured = container.querySelector(":scope > .dashboard-featured-camera");

  if (!featured) {
    featured = document.createElement("section");
    featured.className = "dashboard-featured-camera";
    featured.setAttribute("aria-label", "Selected camera");
    featured.innerHTML = '<div class="dashboard-featured-camera-row" data-dashboard-featured-camera-row></div>';
  }

  const expectedNext = container.firstElementChild || null;

  if (featured.parentElement !== container || featured !== expectedNext) {
    container.insertBefore(featured, expectedNext);
  }

  return featured;
}

function renderDashboardFeaturedCamera(container, cameras) {
  container.querySelectorAll(":scope > .dashboard-featured-camera").forEach((el, index) => {
    if (index > 0) el.remove();
  });

  const portraitRenderMonitors = !!S.renderMonitors && document.body.dataset.dashboardLayout === "portrait";

  if (!portraitRenderMonitors) {
    container.querySelector(":scope > .dashboard-featured-camera")?.remove();
    return null;
  }

  const selected = getDashboardSelectedCamera(cameras);
  const featured = ensureDashboardFeaturedCamera(container);
  const row = featured.querySelector("[data-dashboard-featured-camera-row]");

  featured.hidden = !selected;
  renderCardList(row, selected ? [selected] : [], dashboardRenderCameraCard);

  return selected;
}

function renderDashboardCameraPickerCard(c, selectedId) {
  const temp = document.createElement("div");
  temp.innerHTML = dashboardRenderCameraCard(c);

  const card = temp.firstElementChild;
  if (!card) return "";

  const id = String(c?.deviceID || "");
  const isSelected = id === String(selectedId || "");
  const previewContainer = card.querySelector(".camera-preview-container");
  const previewHead = card.querySelector(".camera-preview-head");

  card.classList.add("dashboard-camera-picker-card");
  card.dataset.dashboardCameraPicker = "1";
  card.dataset.selected = isSelected ? "1" : "0";
  card.setAttribute("aria-current", isSelected ? "true" : "false");

  card.querySelector(".camera-preview-rotator")?.remove();

  if (previewContainer) {
    previewContainer.removeAttribute("data-camera-video-open");
    previewContainer.dataset.dashboardAction = "select-dashboard-camera";
    previewContainer.dataset.deviceId = id;
    previewContainer.setAttribute("role", "button");
    previewContainer.setAttribute("tabindex", "0");
    previewContainer.setAttribute("aria-label", `Show ${dashboardCameraLabel(c)} camera`);
  }

  if (previewHead) {
    previewHead.dataset.dashboardAction = "select-dashboard-camera";
    previewHead.dataset.deviceId = id;
  }

  return card.outerHTML;
}

function syncDashboardCameraPickerCards(container, selectedId) {
  container.querySelectorAll(".dashboard-camera-picker-card").forEach(card => {
    const id = String(card.dataset.deviceId || "");
    const isSelected = id === String(selectedId || "");

    card.dataset.selected = isSelected ? "1" : "0";
    card.setAttribute("aria-current", isSelected ? "true" : "false");

    card.querySelectorAll(".camera-preview-head").forEach(el => {
      el.removeAttribute("data-camera-video-open");
      el.dataset.dashboardAction = "select-dashboard-camera";
      el.dataset.deviceId = id;
      el.setAttribute("role", "button");
      el.setAttribute("tabindex", "0");
      el.setAttribute("aria-label", `Show ${card.querySelector(".card-title")?.textContent || "selected"} camera`);
    });

    card.querySelector(".camera-preview-rotator")?.remove();
  });
};

function syncNonPortraitCameraHeaders(root = document) {
  const nonPortrait = document.body.dataset.dashboardLayout !== "portrait";

  root.querySelectorAll(".cameracard").forEach(card => {
    const preview = card.querySelector(":scope > .camera-preview-container");
    const nestedHead = preview?.querySelector(":scope > .camera-preview-head");
    const detachedHead = card.querySelector(":scope > .camera-preview-head");

    if (nonPortrait && preview && nestedHead) {
      card.insertBefore(nestedHead, preview);
    } else if (!nonPortrait && preview && detachedHead) {
      preview.insertBefore(detachedHead, preview.firstElementChild);
    }

    const head = card.querySelector(":scope > .camera-preview-head")
      || preview?.querySelector(":scope > .camera-preview-head");

    if (nonPortrait && head) {
      delete head.dataset.dashboardAction;
      delete head.dataset.deviceId;
      head.removeAttribute("role");
      head.removeAttribute("tabindex");
      head.removeAttribute("aria-current");
      head.removeAttribute("aria-label");
      head.removeAttribute("data-camera-video-open");
    }

    card.classList.toggle("camera-head-detached", nonPortrait);
  });
}

window.renderGroupedDashboard = function ({
  controlClients,
  sensorClients,
  cameras,
  tapoPlugs,
  tapoBulbs
}) {
  const container = document.getElementById("clientCards");
  if (!container) return;

  container.classList.add("room-dashboard");

  const home = container.querySelector(":scope > .dashboard-home");
  if (home) {
    home.hidden = true;
    home.setAttribute("aria-hidden", "true");
  }

  syncDashboardPageHeader();

  Array.from(container.children).forEach(child => {
    if (
      !child.classList.contains("dashboard-home") &&
      !child.classList.contains("dashboard-featured-camera") &&
      !child.classList.contains("room-group") &&
      !child.classList.contains("room-lane")
    ) {
      child.remove();
    }
  });

  const portraitRenderMonitors = !!S.renderMonitors && document.body.dataset.dashboardLayout === "portrait";
  const selectedCamera = renderDashboardFeaturedCamera(container, cameras || []);
  const selectedCameraId = portraitRenderMonitors ? String(selectedCamera?.deviceID || "") : "";

  const rooms = new Map();

  const ensureRoom = (c) => {
    const room = clientRoomName(c);
    if (!rooms.has(room)) {
      rooms.set(room, {
        controls: [],
        cameras: [],
        sensors: [],
        bulbs: []
      });
    }
    return rooms.get(room);
  };

  (tapoPlugs || []).forEach(c => {
    const room = ensureRoom(c);
    const roomPowerEnabled = dashboardTapoRoomPowerEnabled(c, false);

    if (!dashboardTapoHideIndividualCard(c)) {
      room.controls.push(c);
    }

    if (roomPowerEnabled) {
      room.bulbs.push(c);
    }
  });

  (tapoBulbs || []).forEach(c => {
    const room = ensureRoom(c);

    if (!dashboardTapoHideIndividualCard(c)) {
      room.controls.push(c);
    }

    room.bulbs.push(c);
  });

  const groupedControlClients = typeof window.dashboardGroupMatterClients === "function"
    ? window.dashboardGroupMatterClients(controlClients || [])
    : (controlClients || []);

  groupedControlClients.forEach(c => {
    ensureRoom(c).controls.push(c);
  });

  (cameras || []).forEach(c => ensureRoom(c).cameras.push(c));

  const groupedSensorClients = typeof window.dashboardGroupMatterClients === "function"
    ? window.dashboardGroupMatterClients(sensorClients || [])
    : (sensorClients || []);

  groupedSensorClients.forEach(c => ensureRoom(c).sensors.push({
    c,
    kind: c.__dashboardSensorKind || (
      window.dashboardClientIsMatter?.(c)
        ? "matter"
        : (
            hasClientRole(c, "TAPO") &&
            String(
              c.tapo_dashboard_section || ""
            ).trim().toLowerCase() === "sensor"
          )
          ? "tapo"
          : "door"
    )
  }));

  (S.currentClients || [])
    .filter(
      c =>
        window.dashboardClientIsMatterEnvironment?.(c) === true
    )
    .forEach(c => ensureRoom(c));

  const roomEntries = sortDashboardRoomEntries(
    Array.from(rooms.entries())
      .map(([room, data]) => ({
        room,
        data,
        weight: estimateRoomLayoutWeight(room, data)
      }))
      .filter(entry => {
        if (String(entry.room || "").trim().toLowerCase() === "unassigned") {
          return false;
        }

        if (S.renderMonitors) {
          return entry.data.cameras.length;
        }

        if (S.renderControls || S.renderSmartHome) {
          return entry.data.controls.length || entry.data.bulbs.length ||
            (S.renderSmartHome && (entry.data.cameras.length || entry.data.sensors.length));
        }

        if (S.renderSensors) {
          return entry.data.sensors.length;
        }

        return (
          entry.data.controls.length ||
          entry.data.cameras.length ||
          entry.data.sensors.length ||
          entry.data.bulbs.length
        );
      })
  );

  const activeRooms = roomEntries.map(entry => entry.room);
  const zoneOrderIndex = new Map(roomEntries.map((entry, index) => [entry.room, index]));

  container.querySelectorAll(".room-group").forEach(group => {
    if (!activeRooms.includes(group.dataset.room || "")) group.remove();
  });

  const gridColumns = getRoomGridColumnCount(roomEntries);

  container.style.setProperty("--room-grid-columns", String(gridColumns));

  const laneEntries = [];

  roomEntries.forEach(entry => {
    const roomSpan = Math.max(
      1,
      Math.min(gridColumns, getRoomColumnSpan(entry.data, gridColumns))
    );
    let lane = laneEntries[laneEntries.length - 1];

    if (!lane || lane.roomSpan + roomSpan > gridColumns) {
      lane = {
        roomSpan: 0,
        entries: []
      };
      laneEntries.push(lane);
    }

    lane.roomSpan += roomSpan;
    lane.entries.push({
      ...entry,
      roomSpan
    });
  });

  const lanes = ensureRoomLanes(container, laneEntries.length);

  dashboardApplyColumnBuilderLayoutVars();

  laneEntries.forEach((laneData, laneIndex) => {
    const lane = lanes[laneIndex];

    laneData.entries.forEach(({ room, data: roomData, roomSpan: packedRoomSpan }, roomIndex) => {
      const group = ensureRoomGroup(container, room);
      const zoneOrder = zoneOrderIndex.get(room) ?? roomIndex;

      group.dataset.dashboardZoneOrder = String(zoneOrder);
      group.dataset.renderControlsZoneOrder = S.renderControls ? String(zoneOrder) : "";
      group.dataset.renderMonitorsZoneOrder = S.renderMonitors ? String(zoneOrder) : "";
      group.dataset.renderSensorsZoneOrder = S.renderSensors ? String(zoneOrder) : "";
      const roomSpan = Math.max(
        1,
        Math.min(gridColumns, Number(packedRoomSpan) || getRoomColumnSpan(roomData, gridColumns))
      );
      const roomItemCount = S.renderSmartHome
        ? Math.max(roomData.controls.length, roomData.cameras.length, roomData.sensors.length)
        : S.renderControls
        ? roomData.controls.length
        : S.renderSensors
          ? roomData.sensors.length
          : roomData.cameras.length;
      const roomDashboardColumns = getRoomDashboardColumns(roomItemCount, roomSpan);

      group.style.setProperty("--room-column-span", String(roomSpan));
      group.style.setProperty("--room-dashboard-columns", String(roomDashboardColumns));

      const expectedIndex = laneData.entries.findIndex(entry => entry.room === room);
      const roomGroups = Array.from(lane.querySelectorAll(":scope > .room-group"));
      const expectedNext = roomGroups[expectedIndex] || null;
      const zoneDragActive = document.body?.classList.contains("dashboard-zone-drag-active");

      if (!zoneDragActive && (group.parentElement !== lane || group !== expectedNext)) {
        lane.insertBefore(group, expectedNext);
      }

      const controlRow = group.querySelector('[data-room-row="controls"]');
      const cameraRow = group.querySelector('[data-room-row="cameras"]');
      const sensorRow = group.querySelector('[data-room-row="sensors"]');
      const roomActions = group.querySelector("[data-room-actions]");
      const roomBulbs = roomData.bulbs || [];
      const roomControls = (roomData.controls || []).filter(c => hasClientRole(c, "TAPO"));

      const roomEnvironment = group.querySelector("[data-room-environment]");

      if (S.renderSensors || S.renderSmartHome) {
        window.syncMatterRoomEnvironmentHeader?.(
          group,
          room,
          S.currentClients || []
        );
      } else if (roomEnvironment) {
        roomEnvironment.hidden = true;
        roomEnvironment.replaceChildren();
      }

      if (roomActions) {
        const renderedRoomActions = S.renderMonitors || S.renderSensors
          ? ""
          : (
              window.renderTapoRoomActions?.(
                room,
                roomBulbs,
                roomControls
              ) || ""
            );

        roomActions.innerHTML = renderedRoomActions;
      }

      setDashboardRoomRowVisible(controlRow, roomData.controls.length > 0);
      setDashboardRoomRowVisible(cameraRow, roomData.cameras.length > 0);
      setDashboardRoomRowVisible(sensorRow, roomData.sensors.length > 0);

      renderCardList(
        controlRow,
        roomData.controls,
        c => window.dashboardClientIsMatter?.(c)
          ? window.renderMatterClientCard?.(c) || ""
          : window.renderTapoClientCard?.(c) || ""
      );

      if (portraitRenderMonitors) {
        cameraRow.querySelectorAll(":scope > :not(.dashboard-camera-picker-card)").forEach(el => el.remove());
      } else {
        cameraRow.querySelectorAll(".dashboard-camera-picker-card").forEach(el => el.remove());
      }

      renderCardList(
        cameraRow,
        roomData.cameras,
        c => portraitRenderMonitors
          ? renderDashboardCameraPickerCard(c, selectedCameraId)
          : dashboardRenderCameraCard(c)
      );

      if (portraitRenderMonitors) {
        syncDashboardCameraPickerCards(cameraRow, selectedCameraId);
      } else {
        syncNonPortraitCameraHeaders(cameraRow);
      }

      renderCardList(
        sensorRow,
        roomData.sensors.map(item => ({
          ...item.c,
          __roomSensorKind: item.kind
        })),
        c => (c.__roomSensorKind === "matter" && typeof window.renderMatterClientCard === "function")
          ? window.renderMatterClientCard(c)
          : (c.__roomSensorKind === "tapo" && typeof window.renderTapoClientCard === "function")
            ? window.renderTapoClientCard(c)
            : c.__roomSensorKind === "android-motion"
              ? dashboardRenderMotionSensorCard(c)
              : dashboardRenderDoorCard(c)
      );
    });
  });
};

function dashboardPageHeaderMode() {
  return cleanDashboardPage?.(S.activeDashboardPage) || (
    S.renderControls
      ? "controls"
      : S.renderMonitors
        ? "monitor"
        : S.renderSensors
          ? "sensors"
          : "home"
  );
}

// The standard page header is one element in index.html, shown on every page and never rebuilt: the logo
// stays put and only the title (a breadcrumb of plain words) and the page's own navigation change.
const DASHBOARD_HEADER_TRAILS = {
  home: ["KotiBot"],
  smarthome: ["KotiBot", "Smart Home"],
  controls: ["KotiBot", "Controls"],
  monitor: ["KotiBot", "Monitor"],
  sensors: ["KotiBot", "Sensors"],
  activity: ["KotiBot", "Activity"]
};

// Every crumb but the last takes the person back: the first goes Home, and one with a page id in
// `pages` goes to that Settings page. Their colours alternate (style.css).
function dashboardHeaderCrumbs(trail, pages = []) {
  const last = trail.length - 1;

  return trail.map((part, index) => index === last
    ? `<span aria-current="page">${part}</span>`
    : pages[index]
      ? `<button class="dashboard-header-crumb" type="button" data-dashboard-action="settings-crumb" data-settings-page-id="${pages[index]}">${part}</button>`
      : `<button class="dashboard-header-crumb" type="button" data-dashboard-action="aside-home">${part}</button>`
  ).join(" ");
}

function dashboardHomeEnvironmentSnapshot() {
  return S.environmentState && typeof S.environmentState === "object" ? S.environmentState : {};
}

function dashboardHomeEnvironmentNumber(value) {
  if (value === undefined || value === null || value === "") return null;

  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

function dashboardHomeEnvironmentEsc(value) {
  return typeof window.esc === "function" ? window.esc(value) : String(value ?? "");
}

function dashboardHomeEnvironmentEscAttr(value) {
  return typeof window.escAttr === "function"
    ? window.escAttr(value)
    : dashboardHomeEnvironmentEsc(value).replace(/"/g, "&quot;");
}

function dashboardHomeEnvironmentIconName(icon, id) {
  const cleanIcon = String(icon || "").trim().toLowerCase();
  const cleanID = String(id || "").trim().toLowerCase();

  if (["thermometer", "device_thermostat"].includes(cleanIcon) || cleanID === "indoor_temp") return "device_thermostat";
  if (["droplet", "water_drop"].includes(cleanIcon) || cleanID === "humidity") return "water_drop";
  if (["leaf", "eco"].includes(cleanIcon) || cleanID === "air_quality") return "eco";
  if (["sun", "wb_sunny"].includes(cleanIcon)) return "wb_sunny";
  if (cleanID !== "outdoor") return cleanIcon || "sensors";

  const snapshot = dashboardHomeEnvironmentSnapshot();
  const condition = String(snapshot.outdoor?.condition || "").toLowerCase();
  const iconUrl = String(snapshot.outdoor?.icon || "").toLowerCase();
  const iconCondition = iconUrl.split("?")[0].split("/").pop() || "";
  const weatherText = `${condition} ${iconCondition.replace(/_/g, " ")}`;
  const isNight = iconUrl.includes("/night/") || iconUrl.includes("night");

  if (weatherText.includes("thunder") || weatherText.includes("t-storm")) return "thunderstorm";
  if (weatherText.includes("snow") || weatherText.includes("sleet") || weatherText.includes("ice")) return "weather_snowy";

  if (weatherText.includes("heavy rain")) return "rainy_heavy";

  if (
    weatherText.includes("rain showers") ||
    weatherText.includes("rain_showers")
  ) {
    return "rain_showers";
  }

  if (
    weatherText.includes("rain") ||
    weatherText.includes("shower") ||
    weatherText.includes("drizzle")
  ) {
    return "rainy";
  }

  if (weatherText.includes("smoke")) return "smoke";

  if (
    weatherText.includes("fog") ||
    weatherText.includes("haze") ||
    weatherText.includes("mist")
  ) {
    return "foggy";
  }

  if (weatherText.includes("wind")) return "air";

  if (
    weatherText.includes("partly") ||
    weatherText.includes("few clouds") ||
    weatherText.includes("mostly clear")
  ) {
    return isNight ? "partly_cloudy_night" : "partly_cloudy_day";
  }

  if (weatherText.includes("overcast")) return "overcast";
  if (weatherText.includes("cloud")) return "cloud";

  if (
    weatherText.includes("clear") ||
    weatherText.includes("sun") ||
    weatherText.includes("fair")
  ) {
    return isNight ? "dark_mode" : "wb_sunny";
  }

  return isNight ? "dark_mode" : "wb_sunny";
}

function dashboardHomeEnvironmentValueSlotHtml(options = {}) {
  if (typeof window.dashboardValueSlotHtml === "function") {
    return window.dashboardValueSlotHtml(options);
  }

  const value = String(options.value ?? "").trim() || String(options.placeholder ?? "");

  return `<span class="${dashboardHomeEnvironmentEscAttr(options.contentClass || "")}">${dashboardHomeEnvironmentEsc(value)}</span>`;
}

function dashboardHomeEnvironmentAqiLabel(snapshot = dashboardHomeEnvironmentSnapshot()) {
  const aqi = dashboardHomeEnvironmentNumber(snapshot.air_quality?.aqi);
  const category = String(snapshot.air_quality?.label || "Unavailable").trim() || "Unavailable";

  if (aqi === null) {
    const source = String(snapshot.air_quality?.source || "").trim();
    return source && source !== "Not configured" ? "Unavailable" : "Not Configured";
  }

  return category;
}

// "Good air", "Very unhealthy air"; a missing reading keeps its own words.
function dashboardHomeEnvironmentAirWords(snapshot) {
  const category = dashboardHomeEnvironmentAqiLabel(snapshot);

  return /^(Unavailable|Not Configured)$/.test(category) ? category : `${category[0]}${category.slice(1).toLowerCase()} air`;
}

// "New moon", "Waxing crescent", "Waning half moon".
function dashboardHomeEnvironmentMoonWords(phase, waxing) {
  if (phase === "New" || phase === "Full") return `${phase} moon`;

  return `${waxing ? "Waxing" : "Waning"} ${phase.toLowerCase()}${phase === "Half" ? " moon" : ""}`;
}

function dashboardHomeEnvironmentMetricHtml(metric = {}) {
  const id = String(metric.id || "environment").trim().toLowerCase().replace(/[^a-z0-9_-]/g, "-") || "environment";
  const icon = dashboardHomeEnvironmentIconName(metric.icon, id);
  const iconClass = String(icon || "sensors").trim().toLowerCase().replace(/[^a-z0-9_-]/g, "-") || "sensors";
  const valueText = String(metric.value ?? "").trim();
  const labelText = String(metric.label ?? "").trim();
  const valuePlaceholder = String(metric.valuePlaceholder ?? "");
  const labelPlaceholder = String(metric.labelPlaceholder || "Loading");
  const valueReady = metric.valueReady ?? window.dashboardValueIsReady?.(valueText, valuePlaceholder) ?? valueText !== valuePlaceholder;
  const labelReady = metric.labelReady ?? window.dashboardValueIsReady?.(labelText, labelPlaceholder) ?? !!labelText;
  const labelHtml = metric.noLabel === true
    ? ""
    : metric.labelFades === true
    ? dashboardHomeEnvironmentValueSlotHtml({
        key: `home-environment:${id}:label`,
        value: labelText || labelPlaceholder,
        placeholder: labelPlaceholder,
        slotClass: `dashboard-home-environment-label-slot dashboard-home-environment-${id}-label-slot`,
        contentClass: "dashboard-home-environment-label",
        ready: labelReady
      })
    : `<span class="dashboard-home-environment-label">${dashboardHomeEnvironmentEsc(labelText)}</span>`;

  return `
    <article${metric.open ? ' role="button" tabindex="0" data-dashboard-action="show-environment-modal" aria-label="Open weather and conditions"' : ""} class="dashboard-home-environment-metric dashboard-home-environment-metric-${dashboardHomeEnvironmentEscAttr(id)} dashboard-home-environment-icon-${dashboardHomeEnvironmentEscAttr(iconClass)}${metric.hero ? " dashboard-home-environment-metric-hero" : ""}" data-environment-metric="${dashboardHomeEnvironmentEscAttr(id)}"${metric.noLabel === true && labelText ? ` title="${dashboardHomeEnvironmentEscAttr(labelText)}" aria-label="${dashboardHomeEnvironmentEscAttr(labelText)}"` : ""}>
      <span class="dashboard-home-environment-icon-wrap">
        ${window.dashboardIconHtml(icon, "dashboard-home-environment-icon")}
      </span>
      ${dashboardHomeEnvironmentValueSlotHtml({
        key: `home-environment:${id}:value`,
        value: valueText,
        placeholder: valuePlaceholder,
        slotClass: `dashboard-home-environment-value-slot dashboard-home-environment-${id}-value-slot`,
        contentClass: "dashboard-home-environment-value",
        ready: valueReady
      })}
      ${labelHtml}
    </article>
  `;
}

// The Home weather tile: hero, the rooms, forecast paragraph, then six gauges.
const DASHBOARD_HOME_ENVIRONMENT_DAY = 86400;
const DASHBOARD_HOME_ENVIRONMENT_ARC_STEP = 300;
// A cloud takes this long to cross the arc from the left end to the right.
const DASHBOARD_HOME_ENVIRONMENT_DRIFT_SECONDS = 120;
const DASHBOARD_HOME_ENVIRONMENT_ARC = "M6 36A30 30 0 0 1 66 36";
// Subdued, yellow, red, shared by the wind and rain gauges.
// The lowest level is the subdued control colour (owner, 2026-12-20; it was teal).
const DASHBOARD_HOME_ENVIRONMENT_STATUS = ["var(--subdued-control)", "var(--tetrad-yellow)", "var(--tetrad-red)"];
// Wind fills its arc at 60 mph; yellow from 20 mph, red from 40 mph (an NWS high wind warning).
const DASHBOARD_HOME_ENVIRONMENT_WIND_FULL = 60;
// Rain shows when the chance over the next 6 h is at least this (below it NWS says "unlikely"), else humidity.
const DASHBOARD_HOME_ENVIRONMENT_RAIN_CHANCE = 20;
// Air quality fills its ring against the top of "Very Unhealthy".
const DASHBOARD_HOME_ENVIRONMENT_AQI_FULL = 300;
// Wind shows from "Breezy" (15 mph) up, air quality only above the Good range (owner, 2026-12-20).
const DASHBOARD_HOME_ENVIRONMENT_WIND_SHOWN_FROM = 15;
const DASHBOARD_HOME_ENVIRONMENT_AQI_GOOD_MAX = 50;
const DASHBOARD_HOME_ENVIRONMENT_ROOM_ICONS = [
  [/living|lounge|family|den/i, "koti-fa-couch"],
  [/bed/i, "koti-fa-bed"],
  [/office|study|desk/i, "koti-fa-laptop"],
  [/kitchen|dining/i, "koti-fa-kitchen-set"],
  [/bath/i, "koti-fa-bath"]
];

function dashboardHomeEnvironmentText(value, suffix = "") {
  const number = dashboardHomeEnvironmentNumber(value);
  return number === null ? "—" : `${Math.round(number)}${suffix}`;
}

// The share of the moon that is lit, from its mean cycle; good to a few percent.
function dashboardHomeEnvironmentMoon(nowSeconds) {
  const synodic = 29.530588853 * DASHBOARD_HOME_ENVIRONMENT_DAY;
  const newMoon = 947182440; // 2000-01-06 18:14 UTC
  const age = ((((nowSeconds - newMoon) % synodic) + synodic) % synodic) / synodic;
  const lit = (1 - Math.cos(2 * Math.PI * age)) / 2;
  const waxing = age < 0.5;
  const label = lit < 0.02 ? "New moon" : lit > 0.98 ? "Full moon" : waxing ? "Waxing" : "Waning";

  return { lit, waxing, label, age };
}

function dashboardHomeEnvironmentMoonSvg(moon) {
  const rx = (Math.abs(1 - 2 * moon.lit) * 10).toFixed(1);
  const sweep = moon.lit < 0.5 ? 0 : 1;
  const mirror = moon.waxing ? "" : ' transform="matrix(-1 0 0 1 24 0)"';

  return `<svg class="dashboard-home-environment-moon" viewBox="0 0 24 24" aria-hidden="true">
    <circle class="dashboard-home-environment-moon-dark" cx="12" cy="12" r="10"/>
    <path class="dashboard-home-environment-moon-lit"${mirror} d="M12 2A10 10 0 0 1 12 22A${rx} 10 0 0 ${sweep} 12 2Z"/>
  </svg>`;
}

// Where today stands: daytime runs sunrise to sunset, night the rest of the day. The position moves in
// five-minute steps so the tile is not rebuilt on every status update.
function dashboardHomeEnvironmentSky(sun, nowSeconds) {
  const rise = dashboardHomeEnvironmentNumber(sun?.sunrise);
  const set = dashboardHomeEnvironmentNumber(sun?.sunset);
  const day = DASHBOARD_HOME_ENVIRONMENT_DAY;

  if (rise === null || set === null || set <= rise || set - rise >= day) return null;

  const now = Math.floor(nowSeconds / DASHBOARD_HOME_ENVIRONMENT_ARC_STEP) * DASHBOARD_HOME_ENVIRONMENT_ARC_STEP;
  const since = (((now - rise) % day) + day) % day;
  const length = set - rise;
  const night = since >= length;
  const t = night ? (since - length) / (day - length) : since / length;

  return { night, t, rise, set };
}

// 7:21 without AM or PM: the pair reads sunrise to sunset.
function dashboardHomeEnvironmentClock(seconds) {
  return new Date(seconds * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }).replace(/\s?[AP]M$/i, "");
}

// A point on a gauge arc in its 72 by 58 drawing: share 0 is the left end, 1 the right end, 0.5 the top.
function dashboardHomeEnvironmentArcPoint(share, radius = 30) {
  const angle = Math.PI * Math.min(1, Math.max(0, share));
  return [(36 - radius * Math.cos(angle)).toFixed(1), (36 - radius * Math.sin(angle)).toFixed(1)];
}

// The top half of a circle round the gauge's icon: its track, the filled share, and any extra drawing.
function dashboardHomeEnvironmentArcSvg(share, extra = "", track = "") {
  const fill = share > 0
    ? `<path class="dashboard-home-environment-fill" d="${DASHBOARD_HOME_ENVIRONMENT_ARC}" pathLength="100" stroke-dasharray="${(Math.min(1, share) * 100).toFixed(2)} 100"/>`
    : "";

  return `<svg viewBox="0 0 72 58" aria-hidden="true">
    <path class="dashboard-home-environment-track${track ? ` is-${track}` : ""}" d="${DASHBOARD_HOME_ENVIRONMENT_ARC}"/>${fill}${extra}
  </svg>`;
}

// The sun or the moon, riding the arc.
function dashboardHomeEnvironmentDotSvg(share, name) {
  const [x, y] = dashboardHomeEnvironmentArcPoint(share);
  return `<circle class="dashboard-home-environment-${name}-dot" cx="${x}" cy="${y}" r="${name === "sun" ? 6.5 : 6}"/>`;
}

// The owner's cloud look at 0%, 50% and 100% cover (2026-12-17), blended between: how many patches the cloud is
// split into (a fraction means the last patch is part-grown), and how grey it is (0 white, 100 the greyest).
const DASHBOARD_HOME_ENVIRONMENT_CLOUD_PATCHES = [1, 1.7, 2];
const DASHBOARD_HOME_ENVIRONMENT_CLOUD_GREY = [0, 0, 57];
const DASHBOARD_HOME_ENVIRONMENT_CLOUD_WEIGHTS = [0.46, 0.32, 0.22, 0.4, 0.3, 0.26, 0.44, 0.34, 0.24, 0.38, 0.3, 0.28];

// A value that is [at 0%, at 50%, at 100%] cover, read at frac (0 to 1).
function dashboardHomeEnvironmentAtCover([low, mid, high], frac) {
  return frac < 0.5 ? low + (mid - low) * frac * 2 : mid + (high - mid) * (frac - 0.5) * 2;
}

// Patches of cloud along the arc, covering the same share of it as the sky.
// The sky behind the clouds: subdued from sunrise to sunset, purple the rest of the day.
function dashboardHomeEnvironmentCloudSvg(percent, track = "") {
  const frac = Math.min(100, Math.max(0, dashboardHomeEnvironmentNumber(percent) ?? 0)) / 100;
  const patches = dashboardHomeEnvironmentAtCover(DASHBOARD_HOME_ENVIRONMENT_CLOUD_PATCHES, frac);
  const whole = Math.floor(patches + 1e-9);
  const part = patches - whole;
  const patchCount = Math.ceil(patches - 1e-9);
  const raw = Array.from({ length: patchCount }, (unused, at) => DASHBOARD_HOME_ENVIRONMENT_CLOUD_WEIGHTS[at % DASHBOARD_HOME_ENVIRONMENT_CLOUD_WEIGHTS.length] * (at < whole ? 1 : part));
  const total = raw.reduce((sum, weight) => sum + weight, 0) || 1;
  const weights = raw.map(weight => weight / total);
  const grey = dashboardHomeEnvironmentAtCover(DASHBOARD_HOME_ENVIRONMENT_CLOUD_GREY, frac) / 100;
  const gap = (1 - frac) / (weights.length || 1);
  const circle = (share, radius, r) => {
    const [x, y] = dashboardHomeEnvironmentArcPoint(share, radius);
    return `<circle cx="${x}" cy="${y}" r="${r}"/>`;
  };
  let puffs = "";
  let at = 0;

  if (frac > 0) {
    weights.forEach((weight) => {
      const span = frac * weight;
      // A patch is at least a little puff (end, bump, end), smaller the narrower it is, so a small cover is not
      // two stray dots.
      const count = Math.max(3, Math.round(span * Math.PI * 30 / 6.5) + 1);
      const size = Math.min(1, Math.max(0.4, span * Math.PI * 30 / 9));

      for (let i = 0; i < count; i += 1) {
        const share = at + span * i / (count - 1);
        const end = i === 0 || i === count - 1;
        const [r, out] = end ? [3, 0] : i % 2 ? [5.2, 1.2] : [4.2, 0.4];
        puffs += circle(share, 28.8 + out * size, r * size) + circle(share, 28.2, 2.6 * size);
      }

      at += span + gap;
    });
  }

  if (!puffs) return dashboardHomeEnvironmentArcSvg(0, "", track);

  // The pattern spans the arc, so half a turn brings it round to where it began. A second copy half a turn
  // behind rises at the left end as the first sets at the right; the clip cuts both off at the horizon.
  return dashboardHomeEnvironmentArcSvg(0, `<clipPath id="dashboard-home-environment-horizon"><rect width="72" height="39"/></clipPath>
    <g clip-path="url(#dashboard-home-environment-horizon)"><g class="dashboard-home-environment-puffs dashboard-home-environment-drift" style="--cloud-grey:${grey.toFixed(3)}">${puffs}<g transform="rotate(-180 36 36)">${puffs}</g></g></g>`, track);
}

// A rebuilt tile takes up the clouds' crossing where the clock has it, so they do not jump back.
function dashboardHomeEnvironmentResumeDrift(slot, nowSeconds = Date.now() / 1000) {
  const drift = slot?.querySelector?.(".dashboard-home-environment-drift");
  if (drift) drift.style.animationDelay = `-${(nowSeconds % DASHBOARD_HOME_ENVIRONMENT_DRIFT_SECONDS).toFixed(1)}s`;
}

// A black or white canopy (by theme) on a brown handle. Shapes: Font Awesome Free 6.7.2 "umbrella",
// split into its two parts (https://fontawesome.com/license/free, CC BY 4.0).
function dashboardHomeEnvironmentUmbrellaSvg() {
  return `<svg class="dashboard-home-environment-glyph" viewBox="0 0 576 512" aria-hidden="true">
    <path class="dashboard-home-environment-umbrella-handle" d="M288 304c12.3 0 23.5 4.6 32 12.2l0 114.3c0 45-36.5 81.4-81.4 81.4c-30.8 0-59-17.4-72.8-45l-2.3-4.7c-7.9-15.8-1.5-35 14.3-42.9s35-1.5 42.9 14.3l2.3 4.7c3 5.9 9 9.6 15.6 9.6c9.6 0 17.4-7.8 17.4-17.4l0-114.3c8.5-7.6 19.7-12.2 32-12.2z"/>
    <path class="dashboard-home-environment-umbrella-canopy" d="M288 0c17.7 0 32 14.3 32 32l0 17.7C451.8 63.4 557.7 161 573.9 285.9c2 15.6-17.3 24.4-27.8 12.7C532.1 283 504.8 272 480 272c-38.7 0-71 27.5-78.4 64.1c-1.7 8.7-8.7 15.9-17.6 15.9s-15.8-7.2-17.6-15.9C359 299.5 326.7 272 288 272s-71 27.5-78.4 64.1c-1.7 8.7-8.7 15.9-17.6 15.9s-15.8-7.2-17.6-15.9C167 299.5 134.7 272 96 272c-24.8 0-52.1 11-66.1 26.7C19.4 310.4 .1 301.5 2.1 285.9C18.3 161 124.2 63.4 256 49.7L256 32c0-17.7 14.3-32 32-32z"/>
  </svg>`;
}

// The plain words for a reading: the first step whose limit the value is under.
function dashboardHomeEnvironmentWord(value, steps, otherwise) {
  const number = dashboardHomeEnvironmentNumber(value);
  if (number === null) return "—";

  const step = steps.find(([limit]) => number < limit);
  return step ? step[1] : otherwise;
}

// Rain chance words are the National Weather Service's (20% slight chance, 30-50% chance, 60-70% likely).
const DASHBOARD_HOME_ENVIRONMENT_RAIN_ALONE = {
  Unlikely: "Rain unlikely", Slight: "Slight rain chance", Chance: "Rain possible", Likely: "Rain likely", Certain: "Rain certain"
};
const DASHBOARD_HOME_ENVIRONMENT_RAIN_SIZED = {
  Unlikely: "unlikely", Slight: "possible", Chance: "possible", Likely: "likely", Certain: "certain"
};

function dashboardHomeEnvironmentRainWords(chance, amount) {
  const inches = dashboardHomeEnvironmentNumber(amount);
  const odds = dashboardHomeEnvironmentWord(chance, [[20, "Unlikely"], [30, "Slight"], [60, "Chance"], [80, "Likely"]], "Certain");
  const size = inches === null || inches <= 0 ? ""
    : dashboardHomeEnvironmentWord(inches, [[0.25, "Light"], [1, "Moderate"]], "Heavy");

  if (odds === "—") return size ? `${size} rain` : odds;

  return size
    ? `${size} rain ${DASHBOARD_HOME_ENVIRONMENT_RAIN_SIZED[odds]}`
    : DASHBOARD_HOME_ENVIRONMENT_RAIN_ALONE[odds];
}

// The words follow the same relative humidity the gauge's arc shows, so the two always agree.
function dashboardHomeEnvironmentWindText(outdoor, fuzzy) {
  const speed = fuzzy
    ? dashboardHomeEnvironmentWord(outdoor.wind_mph, [[5, "Light wind"], [15, "Gentle breeze"], [20, "Breezy"], [30, "Windy"]], "Very windy")
    : dashboardHomeEnvironmentText(outdoor.wind_mph);

  return speed === "—" ? speed : `${speed} ${outdoor.wind_direction || ""}`.trim();
}

// One reading: an arc over a round holding its icon, then its value and what it is.
function dashboardHomeEnvironmentGaugeHtml({ id, arc, round, value, label, labelHtml = "", color = "", fuzzy = false }) {
  const style = color ? ` style="--gauge-color: ${dashboardHomeEnvironmentEscAttr(color)}"` : "";

  return `
    <span class="dashboard-home-environment-gauge${fuzzy ? " is-fuzzy" : ""}" data-environment-gauge="${id}"${style}>
      <span class="dashboard-home-environment-ring">${arc}<span class="dashboard-home-environment-round">${round}</span></span>
      ${dashboardHomeEnvironmentValueSlotHtml({
        key: `home-environment:${id}:value`,
        value,
        placeholder: "—",
        slotClass: "dashboard-home-environment-gauge-value",
        ready: value !== "—"
      })}
      ${labelHtml || `<span class="dashboard-home-environment-gauge-label">${dashboardHomeEnvironmentEsc(label)}</span>`}
    </span>
  `;
}

// Green below the first limit, yellow from it, red from the second.
function dashboardHomeEnvironmentStatus(value, cautionAt, dangerAt) {
  const level = value >= dangerAt ? 2 : value >= cautionAt ? 1 : 0;
  return DASHBOARD_HOME_ENVIRONMENT_STATUS[level];
}

// Outdoor temperature and humidity, rain, wind, air quality, sun, cloud, moon. Rain shows when it is likely, wind from a
// breeze up and air quality above Good, exact or fuzzy. All seven in three columns put the cloud in the middle.
function dashboardHomeEnvironmentGaugesHtml(snapshot, nowSeconds, fuzzy = window.dashboardHomePrefs?.fuzzy?.() === true) {
  const outdoor = snapshot.outdoor || {};
  const glyph = (name) => `<span class="koti-icon koti-fa-${name} dashboard-home-environment-glyph" aria-hidden="true"></span>`;
  const share = (value, full = 100) => (dashboardHomeEnvironmentNumber(value) ?? 0) / full;
  const word = dashboardHomeEnvironmentWord;
  const moon = dashboardHomeEnvironmentMoon(nowSeconds);
  const sky = dashboardHomeEnvironmentSky(snapshot.sun, nowSeconds);
  const chance = dashboardHomeEnvironmentNumber(outdoor.precip_chance_6h_percent);
  const rain = dashboardHomeEnvironmentNumber(outdoor.rain_next_6h_in);
  const flood = outdoor.flood_alert === true || /flood/i.test(`${outdoor.forecast_name || ""} ${outdoor.forecast_text || ""}`);
  const raining = flood || (chance !== null && chance >= DASHBOARD_HOME_ENVIRONMENT_RAIN_CHANCE);
  const rainExact = [dashboardHomeEnvironmentText(chance, "%"), rain === null ? "—" : `${rain} in`]
    .filter((part) => part !== "—").join(" · ") || "—";
  const wind = dashboardHomeEnvironmentNumber(outdoor.wind_mph);
  const aqi = dashboardHomeEnvironmentNumber(snapshot.air_quality?.aqi);
  const phase = moon.lit < 0.02 ? "New" : moon.lit > 0.98 ? "Full"
    : word(moon.lit, [[0.35, "Crescent"], [0.65, "Half"]], "Gibbous");
  const night = sky?.night === true;
  const stars = `<span class="dashboard-home-environment-stars" aria-hidden="true">${
    [1, 2, 3].map(() => '<span class="koti-icon koti-fa-star"></span>').join("")}</span>`;
  const sunset = '<span class="koti-icon koti-icon-lighting-sundown dashboard-home-environment-glyph is-sunset" aria-hidden="true"></span>';
  const condition = String(outdoor.condition || "").trim();
  // The sky's own icon keeps the colours it had as the title's.
  const sensor = () => {
    const icon = dashboardHomeEnvironmentIconName("", "outdoor");
    const name = String(icon).toLowerCase().replace(/[^a-z0-9_-]/g, "-");

    return `<span class="dashboard-home-environment-condition-icon dashboard-home-environment-metric-outdoor dashboard-home-environment-icon-${name}">${
      window.dashboardIconHtml(icon, "dashboard-home-environment-icon dashboard-home-environment-glyph")}</span>`;
  };
  const byId = {
    // The sky's own icon, then the temperature and humidity the way a room shows them, never fuzzy.
    outdoor: {
      id: "outdoor", arc: dashboardHomeEnvironmentArcSvg(share(outdoor.humidity_percent)), round: sensor(),
      value: dashboardHomeEnvironmentText(outdoor.temperature_f, "°"),
      labelHtml: `<span class="dashboard-home-environment-gauge-label dashboard-home-environment-gauge-humidity"${condition ? ` title="${dashboardHomeEnvironmentEscAttr(condition)}"` : ""}><span class="koti-icon koti-fa-droplet" aria-hidden="true"></span>${dashboardHomeEnvironmentText(outdoor.humidity_percent, "%")}</span>`
    },
    precip: raining ? {
      id: "precip", arc: dashboardHomeEnvironmentArcSvg(share(chance)), round: dashboardHomeEnvironmentUmbrellaSvg(),
      value: fuzzy ? dashboardHomeEnvironmentRainWords(chance, rain) : rainExact,
      label: fuzzy ? "" : "Rain, 6 h",
      color: flood ? DASHBOARD_HOME_ENVIRONMENT_STATUS[2]
        : dashboardHomeEnvironmentStatus(rain ?? 0, 0.25, 1)
    } : null,
    wind: wind !== null && wind >= DASHBOARD_HOME_ENVIRONMENT_WIND_SHOWN_FROM ? {
      id: "wind", arc: dashboardHomeEnvironmentArcSvg(share(wind, DASHBOARD_HOME_ENVIRONMENT_WIND_FULL)), round: glyph("wind"),
      value: dashboardHomeEnvironmentWindText(outdoor, fuzzy), label: fuzzy ? "" : "Wind",
      color: dashboardHomeEnvironmentStatus(wind, 20, 40)
    } : null,
    air_quality: aqi !== null && aqi > DASHBOARD_HOME_ENVIRONMENT_AQI_GOOD_MAX ? {
      id: "air_quality", arc: dashboardHomeEnvironmentArcSvg(share(aqi, DASHBOARD_HOME_ENVIRONMENT_AQI_FULL)), round: glyph("leaf"),
      value: fuzzy ? dashboardHomeEnvironmentAirWords(snapshot) : dashboardHomeEnvironmentText(aqi),
      label: fuzzy ? "" : "AQI"
    } : null,
    cloud: {
      id: "cloud", arc: dashboardHomeEnvironmentCloudSvg(outdoor.cloud_cover_percent, sky ? (night ? "night" : "day") : ""), round: glyph("earth-americas"),
      value: fuzzy ? word(outdoor.cloud_cover_percent, [[12.5, "Clear sky"], [37.5, "Mostly clear"], [62.5, "Partly cloudy"], [87.5, "Mostly cloudy"]], "Cloudy sky") : dashboardHomeEnvironmentText(outdoor.cloud_cover_percent, "%"),
      label: fuzzy ? "" : "Cloud"
    },
    sun: {
      id: "sun", arc: dashboardHomeEnvironmentArcSvg(0, sky ? dashboardHomeEnvironmentDotSvg(sky.t, night ? "night" : "sun") : ""),
      // By day the next event is the sunset: its own icon, in the sunset orange.
      round: night ? stars : sky ? sunset : glyph("sun"),
      // The next sunrise or sunset, whichever comes first.
      // Fuzzy puts the name and the time in one phrase, like the other readings, and leaves the label empty.
      value: !sky ? "—" : fuzzy ? `${night ? "Sunrise" : "Sunset"} ${dashboardHomeEnvironmentClock(night ? sky.rise : sky.set)}`
        : dashboardHomeEnvironmentClock(night ? sky.rise : sky.set),
      label: fuzzy ? "" : sky ? (night ? "Sunrise" : "Sunset") : "Sun"
    },
    moon: {
      id: "moon", arc: dashboardHomeEnvironmentArcSvg(0, dashboardHomeEnvironmentDotSvg(moon.age, "moon")),
      round: dashboardHomeEnvironmentMoonSvg(moon),
      value: fuzzy ? dashboardHomeEnvironmentMoonWords(phase, moon.waxing) : `${Math.round(moon.lit * 100)}%`,
      label: fuzzy ? "" : "Moon"
    }
  };
  const html = (id) => dashboardHomeEnvironmentGaugeHtml({ ...byId[id], fuzzy });
  const shown = Object.keys(byId).filter((id) => byId[id]);

  if (shown.length === Object.keys(byId).length) {
    // Weather either side of the sky: Sun over the Earth over the Moon down the middle.
    const column = (ids, name) => `<span class="dashboard-home-environment-gauges-column ${name}">${ids.map(html).join("")}</span>`;

    return column(["outdoor", "precip"], "is-side") + column(["sun", "cloud", "moon"], "is-middle") + column(["wind", "air_quality"], "is-side");
  }

  return shown.map(html).join("");
}

const DASHBOARD_HOME_ENVIRONMENT_MAX_ROOMS = 6;

function dashboardHomeEnvironmentRoomsHtml(snapshot) {
  const devices = (typeof window.dashboardEnvironmentIndoorDevices === "function"
    ? window.dashboardEnvironmentIndoorDevices(snapshot)
    : snapshot.indoor?.devices || [])
    .filter((device) => dashboardHomeEnvironmentNumber(device.temperature_f) !== null
      || dashboardHomeEnvironmentNumber(device.humidity_percent) !== null);

  if (!devices.length) return "";

  const zoneOf = (device) => {
    const zone = String(device.zone_name || "").trim();
    return zone === "Unassigned" ? "" : zone;
  };

  const nameOf = (device) => zoneOf(device) || String(device.name || "Sensor");
  // Two rows by three columns at most: six rooms.
  const shown = devices
    .filter((device) => window.dashboardHomePrefs?.zoneShown?.(nameOf(device)) !== false)
    .slice(0, DASHBOARD_HOME_ENVIRONMENT_MAX_ROOMS);

  if (!shown.length) return "";

  const rows = shown.map((device) => {
    const name = nameOf(device);
    const match = DASHBOARD_HOME_ENVIRONMENT_ROOM_ICONS.find(([pattern]) => pattern.test(name));

    return `
      <span class="dashboard-home-environment-room" role="group" title="${dashboardHomeEnvironmentEscAttr(name)}" aria-label="${dashboardHomeEnvironmentEscAttr(name)}">
        <span class="dashboard-home-environment-room-round"><span class="koti-icon ${match ? match[1] : "koti-fa-temperature-half"} dashboard-home-environment-room-icon" aria-hidden="true"></span></span>
        <span class="dashboard-home-environment-room-temp">${dashboardHomeEnvironmentText(device.temperature_f, "°")}</span>
        <span class="dashboard-home-environment-room-humidity"><span class="koti-icon koti-fa-droplet" aria-hidden="true"></span>${dashboardHomeEnvironmentText(device.humidity_percent, "%")}</span>
      </span>
    `;
  }).join("");

  // The count lets a card too narrow to hold few rooms beside the readings run them across (the CSS).
  return `<span class="dashboard-home-environment-rooms" data-rooms="${shown.length}">${rows}</span>`;
}

function dashboardHomeEnvironmentLoadingSection() {
  const snapshot = dashboardHomeEnvironmentSnapshot();
  const nowSeconds = Date.now() / 1000;
  const aqiColor = String(snapshot.air_quality?.color || "").trim();
  const aqiStyle = aqiColor ? ` style="--environment-aqi-color: ${dashboardHomeEnvironmentEscAttr(aqiColor)}"` : "";
  const outdoor = snapshot.outdoor || {};
  const forecast = String(outdoor.forecast_text || "").trim();
  const forecastName = String(outdoor.forecast_name || "").trim();

  return `
    <div class="dashboard-home-card dashboard-home-environment-section"${aqiStyle}>
      <span class="dashboard-home-environment-head">
        <div role="button" tabindex="0" data-dashboard-action="show-environment-modal" aria-label="Open weather and conditions" class="dashboard-home-nowplaying-brand">${window.dashboardIconHtml("cloud", "dashboard-home-mode-icon")}<h2 class="dashboard-home-nowplaying-title">Weather</h2></div>
        <button class="ui-icon-circle card-tool" type="button" data-dashboard-action="show-environment-settings" title="Weather settings" aria-label="Weather settings"><span class="koti-icon koti-fa-ellipsis-vertical"></span></button>
      </span>
      <span class="dashboard-home-environment-forecast">${forecast
        ? dashboardHomeEnvironmentEsc(forecastName ? `${forecastName}: ${forecast}` : forecast)
        : ""}</span>
      <span class="dashboard-home-environment-board">
        ${dashboardHomeEnvironmentRoomsHtml(snapshot)}
        <span class="dashboard-home-environment-gauges">${dashboardHomeEnvironmentGaugesHtml(snapshot, nowSeconds)}</span>
      </span>
    </div>
  `;
}

window.dashboardHomeEnvironmentTileHtml = dashboardHomeEnvironmentLoadingSection;

function syncDashboardPageHeader() {
  const header = document.getElementById("dashboardHeader");
  if (!header) return null;
  if (document.body.dataset.videosOpen || document.body.dataset.settingsPage || document.body.dataset.searchOpen || document.body.dataset.theaterOpen) return header;

  const mode = dashboardPageHeaderMode();

  if (header.dataset.dashboardPage !== mode) {
    header.dataset.dashboardPage = mode;
    header.querySelector(".dashboard-home-title").innerHTML = dashboardHeaderCrumbs(
      DASHBOARD_HEADER_TRAILS[mode] || DASHBOARD_HEADER_TRAILS.home
    );
  }

  syncDashboardSmartHomeFilter(mode === "smarthome");
  return header;
}

let dashboardHomeFoundSectionShown = false;

function clearDashboardHomeFoundReveal(slot) {
  slot.classList.remove(
    "dashboard-home-matter-found-entering",
    "dashboard-home-matter-found-visible"
  );
  slot.style.removeProperty("--dashboard-home-found-height");
}

function revealDashboardHomeFoundSection(slot) {
  const section = slot.querySelector('[data-home-client-section="matter"]');

  if (!section) {
    dashboardHomeFoundSectionShown = false;
    clearDashboardHomeFoundReveal(slot);
    return;
  }

  if (dashboardHomeFoundSectionShown) return;

  dashboardHomeFoundSectionShown = true;

  slot.style.setProperty(
    "--dashboard-home-found-height",
    `${Math.ceil(section.getBoundingClientRect().height)}px`
  );
  slot.classList.add("dashboard-home-matter-found-entering");
  slot.classList.remove("dashboard-home-matter-found-visible");

  window.requestAnimationFrame(() => {
    window.requestAnimationFrame(() => {
      slot.classList.add("dashboard-home-matter-found-visible");
    });
  });

  window.setTimeout(() => {
    clearDashboardHomeFoundReveal(slot);
  }, 700);
}

function syncDashboardHomeFoundSection(homeControls, clients) {
  const syncFoundSection = window.syncMatterFoundHomeSection;

  if (typeof syncFoundSection !== "function") return false;

  syncFoundSection(homeControls, clients);

  const slot = homeControls.querySelector("[data-home-matter-found-slot]");

  if (!slot || slot.hidden) {
    dashboardHomeFoundSectionShown = false;

    if (slot) clearDashboardHomeFoundReveal(slot);

    return true;
  }

  revealDashboardHomeFoundSection(slot);
  return true;
}

window.renderDashboardHome = function () {
  const clientContainer = document.getElementById("clientCards");

  if (!clientContainer) return;

  const clientModal = document.getElementById("clientMenuModal");

  if (clientModal && !clientModal.hidden) {
    return;
  }

  clientContainer.classList.remove("room-dashboard");

  let home = clientContainer.querySelector(":scope > .dashboard-home");

  if (!home) {
    home = document.createElement("div");
    home.className = "dashboard-home";
    clientContainer.appendChild(home);
  }

  home.hidden = false;
  home.removeAttribute("aria-hidden");

  let homeControls = home.querySelector(":scope > .dashboard-home-control-wrap");

  if (!homeControls) {
    homeControls = document.createElement("div");
    homeControls.className = "dashboard-home-control-wrap dashboard-home-columns";
    home.appendChild(homeControls);
  }

  const homeControlsMarkup = `
    <div class="dashboard-home-spacer"></div>

    <div class="dashboard-home-matter-found-slot" data-home-matter-found-slot hidden></div>

    <div class="dashboard-home-column">

    <div class="dashboard-home-pair" data-layout-card="scenes">
    <div class="dashboard-home-block">
    <section class="dashboard-home-card dashboard-home-light-section" aria-label="Scenes">
      <span class="dashboard-home-watermark dashboard-home-watermark-scenes koti-fa-lightbulb" aria-hidden="true"></span>
      <div class="dashboard-home-nowplaying-head dashboard-home-card-head">
        <div class="dashboard-home-nowplaying-brand">${window.dashboardIconHtml("emoji_objects", "dashboard-home-mode-icon")}<h2 class="dashboard-home-nowplaying-title">Scenes</h2></div>
        <button class="ui-icon-circle card-tool" type="button" data-dashboard-action="show-home-lighting-settings" title="Scenes settings" aria-label="Scenes settings"><span class="koti-icon koti-fa-ellipsis-vertical"></span></button>
      </div>
      <div class="dashboard-home-light-row">
        <button class="settings-item dashboard-home-light-btn power-toggle" type="button" data-dashboard-action="set-home-light-mode" data-mode="day">
          <span class="ui-icon-circle dashboard-home-mode-circle">${window.dashboardIconHtml("wb_sunny", "dashboard-home-mode-icon")}</span>
          <span>Day</span>
        </button>
        <button class="settings-item dashboard-home-light-btn power-toggle" type="button" data-dashboard-action="set-home-light-mode" data-mode="evening">
          <span class="ui-icon-circle dashboard-home-mode-circle">${window.dashboardIconHtml("wb_twilight", "dashboard-home-mode-icon")}</span>
          <span>Evening</span>
        </button>
        <button class="settings-item dashboard-home-light-btn power-toggle" type="button" data-dashboard-action="set-home-light-mode" data-mode="night">
          <span class="ui-icon-circle dashboard-home-mode-circle">${window.dashboardIconHtml("bedtime", "dashboard-home-mode-icon")}</span>
          <span>Night</span>
        </button>
        <button class="settings-item dashboard-home-light-btn power-toggle" type="button" data-dashboard-action="set-home-light-mode" data-mode="away">
          <span class="ui-icon-circle dashboard-home-mode-circle">${window.dashboardIconHtml("directions_walk", "dashboard-home-mode-icon")}</span>
          <span>Away</span>
        </button>
      </div>
    </section>
    </div>
    </div>

    <div class="dashboard-home-pair" data-layout-card="security">
    <div class="dashboard-home-block">
    <section class="dashboard-home-card dashboard-home-arm-section" aria-label="Security">
      <span class="dashboard-home-watermark dashboard-home-watermark-security koti-fa-shield-halved" aria-hidden="true"></span>
      <div class="dashboard-home-nowplaying-head dashboard-home-card-head">
        <div class="dashboard-home-nowplaying-brand">${window.dashboardIconHtml("security", "dashboard-home-mode-icon")}<h2 class="dashboard-home-nowplaying-title">Security</h2></div>
        <button class="ui-icon-circle card-tool" type="button" data-dashboard-action="show-home-arming-settings" title="Security settings" aria-label="Security settings"><span class="koti-icon koti-fa-ellipsis-vertical"></span></button>
      </div>
      <div class="dashboard-home-arm-row">
        <button class="settings-item dashboard-home-arm-btn power-toggle" type="button" data-dashboard-action="set-home-arm-mode" data-mode="day">
          <span class="ui-icon-circle dashboard-home-mode-circle">${window.dashboardIconHtml("house", "dashboard-home-mode-icon")}</span>
          <span>At Home</span>
        </button>
        <button class="settings-item dashboard-home-arm-btn power-toggle" type="button" data-dashboard-action="set-home-arm-mode" data-mode="night">
          <span class="ui-icon-circle dashboard-home-mode-circle">${window.dashboardIconHtml("bedtime", "dashboard-home-mode-icon")}</span>
          <span>Asleep</span>
        </button>
        <button class="settings-item dashboard-home-arm-btn power-toggle" type="button" data-dashboard-action="set-home-arm-mode" data-mode="away">
          <span class="ui-icon-circle dashboard-home-mode-circle">${window.dashboardIconHtml("directions_walk", "dashboard-home-mode-icon")}</span>
          <span>Away</span>
        </button>
      </div>
    </section>
    </div>
    </div>

    <div class="dashboard-home-block" data-layout-card="documents">
    <section class="dashboard-home-card dashboard-home-media-section dashboard-home-news-section dashboard-home-docs-section" aria-label="Documents" data-home-docs-shelf hidden></section>
    </div>
    </div>

    <div class="dashboard-home-column">
    <div class="dashboard-home-block" data-home-weather data-layout-card="weather"></div>

    <div class="dashboard-home-block" data-layout-card="feed">
    <section class="dashboard-home-card dashboard-home-media-section dashboard-home-news-section" aria-label="News" data-home-news-shelf hidden></section>
    </div>
    </div>

    <div class="dashboard-home-column">
    <div class="dashboard-home-block" data-layout-card="arcade">
    <section class="dashboard-home-card dashboard-home-media-section dashboard-home-library-section" aria-label="Arcade" data-home-arcade-shelf hidden></section>
    </div>

    <div class="dashboard-home-block" data-layout-card="jukebox">
    <section class="dashboard-home-card dashboard-home-media-section dashboard-home-library-section" aria-label="Jukebox" data-home-jukebox-shelf hidden></section>
    </div>

    <div class="dashboard-home-block" data-layout-card="library">
    <section class="dashboard-home-card dashboard-home-media-section dashboard-home-library-section" aria-label="Library" data-home-library-shelf hidden></section>
    </div>

    <div class="dashboard-home-block" data-layout-card="photos">
    <section class="dashboard-home-card dashboard-home-media-section dashboard-home-library-section" aria-label="Photo Album" data-home-photos-shelf hidden></section>
    </div>

    <div class="dashboard-home-block" data-layout-card="steam">
    <section class="dashboard-home-card dashboard-home-media-section dashboard-home-library-section" aria-label="Steam" data-home-steam-shelf hidden></section>
    </div>

    <div class="dashboard-home-block" data-layout-card="theater">
    <section class="dashboard-home-card dashboard-home-media-section" aria-label="Continue watching" data-home-media-shelf hidden></section>
    </div>
    </div>
  `;

  if (homeControls.__dashboardHomeControlsMarkup !== homeControlsMarkup) {
    homeControls.innerHTML = homeControlsMarkup;
    homeControls.__dashboardHomeControlsMarkup = homeControlsMarkup;
  }

  // Weather readings change often, so the tile is replaced on its own. Putting it
  // in the markup above would rebuild every Home card on each new reading.
  const weatherSlot = homeControls.querySelector("[data-home-weather]");
  const weatherMarkup = typeof window.renderDashboardHomeEnvironmentSection === "function"
    ? window.renderDashboardHomeEnvironmentSection()
    : dashboardHomeEnvironmentLoadingSection();

  if (weatherSlot && weatherSlot.__dashboardHomeWeatherMarkup !== weatherMarkup) {
    weatherSlot.innerHTML = weatherMarkup;
    weatherSlot.__dashboardHomeWeatherMarkup = weatherMarkup;
    dashboardHomeEnvironmentResumeDrift(weatherSlot);
  }

  if (!syncDashboardHomeFoundSection(homeControls, S.currentClients || [])) {
    setTimeout(() => {
      syncDashboardHomeFoundSection(homeControls, S.currentClients || []);
    }, 0);
  }

  // A card this person turned off is hidden and asks the server for nothing.
  const shows = card => window.dashboardHomePrefs?.shows(card) !== false;

  window.applyDashboardHomeCards?.(home);
  if (shows("theater")) window.syncDashboardHomeMediaShelf?.(home);
  if (shows("library")) window.syncDashboardHomeLibraryShelf?.(home);
  if (shows("arcade")) window.syncDashboardHomeArcadeShelf?.(home);
  if (shows("steam")) window.syncDashboardHomeSteamShelf?.(home);
  if (shows("jukebox")) window.syncDashboardHomeJukeboxShelf?.(home);
  if (shows("photos")) window.syncDashboardHomePhotosShelf?.(home);
  if (shows("feed")) window.syncDashboardHomeNewsShelf?.(home);
  if (shows("documents")) window.syncDashboardHomeDocumentsShelf?.(home);
  window.syncDashboardHomeColumns?.(home);

  syncDashboardPageHeader();

  Array.from(clientContainer.children).forEach(child => {
    if (child !== home) child.remove();
  });

  window.syncDashboardValueSlots?.(homeControls.querySelector(".dashboard-home-environment-section") || homeControls);
  dashboardSyncHomeModeButtons();
};

window.renderSensorRow = function (label, value) {
  return `
    <div class="sensor-modal-label">${esc(label)}</div>
    <div class="sensor-modal-value">${esc(value || "—")}</div>
  `;
};

window.renderBattery = function (pct, hoverText = "") {
  const numericLevel = Number(pct);
  const hasLevel = (
    pct !== undefined &&
    pct !== null &&
    pct !== "" &&
    Number.isFinite(numericLevel)
  );
  const level = hasLevel ? Math.max(0, Math.min(100, numericLevel)) : 0;
  const colorClass = hasLevel ? (level < 20 ? "danger" : (level < 50 ? "warning" : "")) : "";
  const placeholderClass = hasLevel ? "" : " battery-placeholder";
  const ariaHidden = hasLevel ? "false" : "true";
  const cleanHoverText = String(hoverText || "").trim() || (
    hasLevel ? dashboardDebugPercent(level) : ""
  );
  const hoverAttributes = cleanHoverText
    ? ` title="${escAttr(cleanHoverText)}" aria-label="${escAttr(cleanHoverText)}"`
    : "";

  return `
    <div class="battery-container${placeholderClass}" aria-hidden="${ariaHidden}"${hoverAttributes}>
      <div class="battery-icon-wrapper battery-vertical">
        <div class="battery-level ${colorClass}" style="height: ${level}%"></div>
      </div>
    </div>
  `;
};

window.updateContainer = function (containerId, clients, renderFunc) {
  const container = document.getElementById(containerId);
  const activeEl = document.activeElement;

  if (container.contains(activeEl) && activeEl.tagName === "INPUT") return;

  const existingIds = Array.from(container.children).map(c => c.dataset.deviceId);
  const newIds = clients.map(c => c.deviceID);

  existingIds.forEach(id => {
    if (!newIds.includes(id)) {
      const selectorID = CSS.escape(String(id || ""));
      const el = container.querySelector(`[data-device-id="${selectorID}"]`);

      if (el) el.remove();
    }
  });

  clients.forEach(c => {
    const selectorID = CSS.escape(String(c.deviceID || ""));
    let el = container.querySelector(`[data-device-id="${selectorID}"]`);
    if (!el) {
      let html = "";

      try {
        html = String(renderFunc(c) || "").trim();
      } catch (err) {
        console.warn("[dashboard-render] card render failed", c?.deviceID, err);
        return;
      }

      if (!html) return;

      const temp = document.createElement("div");
      temp.innerHTML = html;
      el = temp.firstElementChild;

      if (!el) return;

      el.dataset.deviceId = c.deviceID;
      container.appendChild(el);
    } else {
      updateCard(el, c);
    }
  });
};

function syncDashboardCardMetadata(el, c) {
  if (!el || !c) return false;

  const cardTitle = el.querySelector(".card-title");
  const nextCardTitle = String(
    c.matter_card_title ||
    c.clientName ||
    c.tapo_alias ||
    c.matter_node_label ||
    c.name ||
    c.deviceID ||
    ""
  ).trim();
  const nextZoneName = String(c.zone_name || c.zoneName || "").trim();

  if (cardTitle && nextCardTitle && cardTitle.textContent !== nextCardTitle) {
    cardTitle.textContent = nextCardTitle;
  }

  // Tapo settings launchers cache their modal bootstrap values in data
  // attributes. Keep those values synchronized with the title so reopening
  // Edit cannot resurrect the pre-save name or zone from a reused card.
  el.querySelectorAll("[data-tapo-name]").forEach(control => {
    control.dataset.tapoName = nextCardTitle;
  });
  el.querySelectorAll("[data-zone-name]").forEach(control => {
    control.dataset.zoneName = nextZoneName;
  });

  el.querySelectorAll("[data-camera-video-open]").forEach(control => {
    control.setAttribute(
      "aria-label",
      `Open ${nextCardTitle || "camera"} video`
    );
  });

  return true;
}

window.syncDashboardClientMetadataCards = function (
  deviceIDs,
  metadata = {}
) {
  const targetIDs = new Set(
    (Array.isArray(deviceIDs) ? deviceIDs : [deviceIDs])
      .map(deviceID => String(deviceID || "").trim())
      .filter(Boolean)
  );

  if (!targetIDs.size) return 0;

  let updated = 0;

  // A metadata save is accepted while its editor still covers the dashboard.
  // Reconcile the already-mounted cards directly instead of depending on a
  // whole-page render reaching the current Controls/Monitor/Sensors tree.
  // The normal render still runs afterward for structural work such as moving
  // a card to a newly selected zone.
  document.querySelectorAll(
    "#clientCards [data-dashboard-device-card][data-device-id]"
  ).forEach(card => {
    const cardDeviceID = String(card.dataset.deviceId || "").trim();

    if (!targetIDs.has(cardDeviceID)) return;

    if (syncDashboardCardMetadata(card, {
      deviceID: cardDeviceID,
      ...metadata
    })) {
      updated += 1;
    }
  });

  return updated;
};

window.updateCard = function (el, c) {
  const activeEl = document.activeElement;

  if (
    activeEl &&
    el.contains(activeEl) &&
    (
      activeEl.tagName === "INPUT" ||
      activeEl.tagName === "TEXTAREA" ||
      activeEl.tagName === "SELECT" ||
      activeEl.isContentEditable
    )
  ) {
    return;
  }

  const effectiveStale = typeof window.dashboardEffectiveClientStale === "function"
    ? window.dashboardEffectiveClientStale(c)
    : !!c.stale;

  c = { ...c, stale: effectiveStale };
  el.classList.toggle("stale-client", effectiveStale);

  // renderCardList reuses card elements to preserve media players, focus, and
  // in-flight controls. Keep metadata reconciliation on that ordinary status
  // path as well as the targeted save path above.
  syncDashboardCardMetadata(el, c);

  const tapoVideo = el.querySelector("video.tapo-camera-video");

  if (!tapoVideo) {
    const img = el.querySelector("img.camera-preview");

    if (img) {
      const previewUrl = typeof window.dashboardCameraPreviewUrl === "function"
        ? window.dashboardCameraPreviewUrl(c)
        : String(c.latest_frame_url || "").trim();
      const previewBaseUrl = String(c.latest_frame_url || "").trim();

      if (previewUrl) {
        if (img.dataset.previewBaseUrl !== previewBaseUrl || img.dataset.src !== previewUrl) {
          img.dataset.previewBaseUrl = previewBaseUrl;
          img.dataset.src = previewUrl;
          img.src = previewUrl;
        }

        img.loading = "eager";
        img.decoding = "async";
        img.fetchPriority = "high";
        img.style.display = "block";
      } else {
        img.dataset.previewBaseUrl = "";
        img.dataset.src = "";
        img.removeAttribute("src");
        img.style.display = "none";
      }

      img.style.width = "100%";
      img.style.height = "auto";
      img.style.maxWidth = "100%";
      img.style.maxHeight = "none";
    }
  }

  const cardKind = el.dataset.nodeCard || "";
  const isTapoCameraCard = !!tapoVideo;
  const isCameraCard = isTapoCameraCard || cardKind === "camera" || !!el.querySelector(".camera-preview");
  const isDoorCard = cardKind === "door";
  const isMotionCard = cardKind === "motion";

  const motionEnabled = dashboardBool(c.motion_detection_enabled ?? c.motionDetectionEnabled) === true;
  const motionActive = dashboardBool(c.visual_motion_active ?? c.motion_active ?? c.motionActive) === true;
  const cameraMotionActive = motionEnabled && motionActive;
  let batteryLevel = el.querySelector(".battery-level");
  const batteryPct = dashboardBatteryIconValue(c);
  const batteryHoverText = dashboardBatteryHoverText(c);
  const shouldReserveBatterySlot = dashboardBatteryIsMatter(c) && isDoorCard;

  if (!batteryLevel && (Number.isFinite(batteryPct) || shouldReserveBatterySlot) && typeof window.renderBattery === "function") {
    const actions = el.querySelector(".card-actions");

    if (actions) {
      actions.insertAdjacentHTML(
        "afterbegin",
        window.renderBattery(batteryPct, batteryHoverText)
      );
      batteryLevel = el.querySelector(".battery-level");
    }
  }

  const batteryContainer = batteryLevel?.closest(".battery-container");

  if (batteryContainer) {
    if (batteryHoverText) {
      batteryContainer.title = batteryHoverText;
      batteryContainer.setAttribute("aria-label", batteryHoverText);
    } else {
      batteryContainer.removeAttribute("title");
      batteryContainer.removeAttribute("aria-label");
    }
  }

  if (batteryLevel && Number.isFinite(batteryPct)) {
    const clampedBatteryPct = Math.max(0, Math.min(100, batteryPct));

    batteryContainer?.classList.remove("battery-placeholder");
    batteryContainer?.setAttribute("aria-hidden", "false");
    batteryLevel.style.height = `${clampedBatteryPct}%`;
    batteryLevel.classList.toggle("danger", clampedBatteryPct < 20);
    batteryLevel.classList.toggle("warning", clampedBatteryPct >= 20 && clampedBatteryPct < 50);
  } else if (batteryLevel && !Number.isFinite(batteryPct)) {
    if (shouldReserveBatterySlot) {
      batteryContainer?.classList.add("battery-placeholder");
      batteryContainer?.setAttribute("aria-hidden", "true");
      batteryLevel.style.height = "0%";
      batteryLevel.classList.remove("danger", "warning");
    } else {
      batteryContainer?.remove();
    }
  }

  const camIcon = el.querySelector(".status-cam");

  if (camIcon && isCameraCard) {
    camIcon.classList.remove("stale", "green", "orange-blink", "no-feed", "security-active");
    camIcon.classList.add(
      c.stale ? "stale" : (isTapoCameraCard ? (c.preview_requested ? "green" : "no-feed") : (c.frame_live ? "green" : "no-feed"))
    );
    camIcon.classList.toggle("security-active", !c.stale && cameraMotionActive);
  }

  const motionIcon = el.querySelector(".status-motion");

  if (motionIcon && isMotionCard) {
    const visibleMotionActive = !c.stale && cameraMotionActive;

    motionIcon.classList.remove("stale", "green", "security-active");
    motionIcon.classList.add(c.stale ? "stale" : "green");
    motionIcon.classList.toggle("security-active", visibleMotionActive);
  }

  const doorIcon = el.querySelector(".status-door");

  if (doorIcon && isDoorCard) {
    const matterKinds = Array.isArray(c.matter_kinds) ? c.matter_kinds : [c.matter_kind];
    const isMatterMotionCard = window.dashboardClientIsMatter?.(c) === true && matterKinds.some(kind => String(kind || "").trim().toLowerCase() === "motion");

    if (doorIcon.parentElement) {
      doorIcon.parentElement.style.overflow = isMatterMotionCard ? "visible" : "";
    }

    const isMatterContactCard = window.dashboardClientIsMatter?.(c) === true && matterKinds.some(kind => String(kind || "").trim().toLowerCase() === "contact");
    const occupancy = Number(c.occupancy_state_value);
    const matterMotionActive = dashboardBool(c.motion_active) ?? (Number.isFinite(occupancy) ? Boolean(occupancy & 1) : false);
    const matterContactOpen = dashboardBool(c.contact_open) ?? dashboardBool(c.contact_state_value);
    const doorOpen = String(c.door_status || "").trim().toLowerCase() === "open" || (isMatterContactCard && matterContactOpen === true);
    const securityActive = isMatterMotionCard ? matterMotionActive : doorOpen;

    doorIcon.classList.remove("stale", "green", "orange-blink", "mint-blue-flash", "security-active");

    const doorStatusClass = c.stale
      ? "stale"
      : (c.calibrating
          ? "mint-blue-flash"
          : "green"
        );

    doorIcon.classList.add(doorStatusClass);
    doorIcon.classList.toggle("security-active", !c.stale && !c.calibrating && securityActive);

    window.setDashboardIcon(
      doorIcon,
      isMatterMotionCard
        ? "motion_sensor_active"
        : isMatterContactCard
          ? "door_front"
          : doorOpen
            ? "door_open"
            : "door_front"
    );
  }

  const switchCameraBtn = el.querySelector(".switch-camera-btn");
  if (switchCameraBtn && isCameraCard) {
    const selectedCamera = String(c.selected_camera || c.selectedCamera || "back").toLowerCase();
    const switchCameraHint = selectedCamera === "front"
      ? "Switch to Back Camera"
      : "Switch to Front Camera";

    switchCameraBtn.textContent = switchCameraHint;
    setDashboardButtonHint(switchCameraBtn, switchCameraHint);
  }

  const recordBtn = el.querySelector(".camera-record-btn, .tapo-camera-record-btn");
  const isRecording = isTapoCameraCard
    ? !!(c.tapo_recording_enabled || c.tapo_recording)
    : !!c.recording_enabled;

  const motionBtn = el.querySelector(".camera-motion-btn");

  if (motionBtn && isCameraCard && !isTapoCameraCard) {
    motionBtn.dataset.nextVal = motionEnabled ? "0" : "1";
    setDashboardButtonHint(
      motionBtn,
      motionEnabled ? "Disable Motion Detection" : "Enable Motion Detection"
    );
    motionBtn.classList.toggle("active", motionEnabled);
    motionBtn.setAttribute("aria-pressed", motionEnabled ? "true" : "false");
    motionBtn.classList.toggle("motion-active", cameraMotionActive);
  }

  window.setDashboardIcon(
    motionBtn?.querySelector(".koti-icon"),
    cameraMotionActive ? "motion_sensor_active" : "motion_sensor_idle"
  );

  if (recordBtn && isCameraCard) {
    if (isTapoCameraCard) {
      recordBtn.dataset.recording = isRecording ? "1" : "0";
    } else {
      recordBtn.dataset.nextVal = isRecording ? "0" : "1";
    }

    setDashboardButtonHint(recordBtn, isRecording ? "Stop Recording" : "Start Recording");
    recordBtn.classList.toggle("active", isRecording);
    recordBtn.setAttribute("aria-pressed", isRecording ? "true" : "false");
  }

  const talkBtn = el.querySelector(".camera-talk-btn");
  if (talkBtn) {
    setDashboardButtonHint(
      talkBtn,
      talkBtn.classList.contains("active") ? "Stop Talking" : "Start Talking"
    );
  }

  el.querySelectorAll('button.card-tool, button[data-dashboard-action="open-client-menu"]').forEach(button => {
    if (button.matches(".camera-record-btn, .tapo-camera-record-btn, .camera-motion-btn, .camera-talk-btn")) return;

    setDashboardButtonHint(button, "Open Settings");
  });

  el.querySelectorAll("button").forEach(button => {
    const hint =
      button.getAttribute("aria-label") ||
      button.title ||
      button.textContent;

    if (String(hint || "").trim()) {
      setDashboardButtonHint(button, hint);
    }
  });

  window.syncMatterCardEnvironment?.(el, c);
};

function dashboardBool(value) {
  if (value === true || value === 1) return true;
  if (value === false || value === 0) return false;

  const clean = String(value ?? "").trim().toLowerCase();
  if (["true", "1", "yes", "on", "enabled"].includes(clean)) return true;
  if (["false", "0", "no", "off", "disabled"].includes(clean)) return false;

  return null;
}

function dashboardTapoChildID(child, index = 0) {
  return String(
    child?.id
    ?? child?.device_id
    ?? child?.deviceId
    ?? child?.child_id
    ?? child?.childId
    ?? child?.position
    ?? child?.index
    ?? index + 1
  ).trim();
}

function dashboardTapoChildName(child, index = 0, parent = null) {
  const position = String(child?.position ?? child?.index ?? index + 1).trim() || String(index + 1);
  const rawName = String(
    child?.alias
    ?? child?.nickname
    ?? child?.name
    ?? `Outlet ${position}`
  ).trim();
  const parentName = String(
    parent?.clientName
    ?? parent?.tapo_alias
    ?? parent?.name
    ?? parent?.tapo_model
    ?? "Tapo Extender"
  ).trim() || "Tapo Extender";

  if (/^(tapo\s*)?p306[_\s-]*\d+$/i.test(rawName) || /^outlet\s+\d+$/i.test(rawName)) {
    return `Extender ${parentName} ${position}`;
  }

  return rawName || `Extender ${parentName} ${position}`;
}

function dashboardTapoChildLooksLikeLight(child) {
  const text = String([
    child?.kind,
    child?.type,
    child?.category,
    child?.component,
    child?.alias,
    child?.nickname,
    child?.name
  ].filter(Boolean).join(" ")).toLowerCase();

  return /night\s*light|nightlight|\blight\b|\bled\b/.test(text);
}

function dashboardTapoRoomPowerEnabled(client, defaultEnabled = false) {
  const raw = client?.tapo_room_power ?? client?.tapoRoomPower ?? client?.room_power ?? client?.include_in_room_power;

  if (raw === undefined || raw === null || raw === "") {
    return defaultEnabled;
  }

  return dashboardBool(raw) === true;
}

function dashboardTapoIsLightControl(client) {
  return (
    client?.tapo_is_bulb ||
    client?.tapo_kind === "bulb" ||
    client?.tapo_kind === "lightstrip"
  );
}

function dashboardTapoExplicitlyHidden(client) {
  const raw = client?.tapo_hide_dashboard
    ?? client?.tapoHideDashboard
    ?? client?.tapo_dashboard_hidden
    ?? client?.dashboard_hidden
    ?? client?.hide_dashboard;

  return dashboardBool(raw) === true;
}

// Controls and room settings must use this exact shared hide decision so one
// physical device cannot be classified as both dashboard-visible and hidden.
window.dashboardTapoExplicitlyHidden = dashboardTapoExplicitlyHidden;

function dashboardTapoHideIndividualCard(client) {
  if (dashboardTapoExplicitlyHidden(client)) return true;

  return dashboardTapoRoomPowerEnabled(client, dashboardTapoIsLightControl(client));
}

function dashboardRemoveHiddenTapoCards(clients = []) {
  const hiddenIDs = new Set(
    (clients || [])
      .filter(client => client?.provisioned && hasClientRole(client, "TAPO"))
      .filter(dashboardTapoExplicitlyHidden)
      .map(client => String(client.deviceID || "").trim())
      .filter(Boolean)
  );

  if (!hiddenIDs.size) return;

  document.querySelectorAll('#clientCards [data-node-card="tapo"]').forEach(card => {
    const cardID = String(card.dataset.deviceId || "").trim();

    if (hiddenIDs.has(cardID)) {
      card.remove();
    }
  });
}

function dashboardExpandTapoExtenderClients(clients = []) {
  const expanded = [];

  (clients || []).forEach(client => {
    const tapoKind = String(client?.tapo_kind || "").toLowerCase();
    const isExtender = tapoKind === "outlet_extender" || client?.tapo_is_outlet_extender === true;
    const children = Array.isArray(client?.tapo_children)
      ? client.tapo_children
      : Array.isArray(client?.children)
        ? client.children
        : [];

    if (!client?.provisioned || !isExtender || !children.length) {
      expanded.push(client);
      return;
    }

    children.forEach((child, index) => {
      if (!child || typeof child !== "object") return;

      const childID = dashboardTapoChildID(child, index);
      if (!childID) return;

      const childName = dashboardTapoChildName(child, index, client);
      const isLight = dashboardTapoChildLooksLikeLight(child);
      const childPower = dashboardBool(child.is_on ?? child.device_on ?? child.on ?? child.state);
      const roomPowerRaw = child.tapo_room_power ?? child.room_power ?? child.include_in_room_power;
      const roomPower = roomPowerRaw === undefined || roomPowerRaw === null || roomPowerRaw === ""
        ? isLight
        : dashboardBool(roomPowerRaw) === true;
      const hideRaw = child.tapo_hide_dashboard
        ?? child.tapoHideDashboard
        ?? child.tapo_dashboard_hidden
        ?? child.dashboard_hidden
        ?? child.hide_dashboard;
      const childZone = String(
        client.zone_name
        ?? client.room
        ?? client.room_name
        ?? client.zone
        ?? child.zone_name
        ?? child.room
        ?? child.room_name
        ?? child.zone
        ?? ""
      ).trim();

      expanded.push({
        ...client,
        deviceID: `${client.deviceID}::${childID}`,
        clientName: childName,
        tapo_alias: childName,
        zone_name: childZone,
        room: childZone,
        room_name: childZone,
        tapo_kind: isLight ? "bulb" : "plug",
        tapo_is_bulb: isLight,
        tapo_is_plug: !isLight,
        tapo_is_outlet_extender: false,
        tapo_is_outlet_child: true,
        tapo_parent_device_id: client.deviceID || "",
        tapo_parent_name: client.clientName || client.tapo_alias || client.tapo_model || "Tapo Extender",
        tapo_child_id: childID,
        tapo_child_index: child.cli_index ?? child.index ?? index,
        tapo_child_position: child.position ?? "",
        tapo_child_name: childName,
        tapo_children: [],
        children: [],
        tapo_is_on: childPower,
        is_on: childPower,
        device_on: childPower,
        state: childPower,
        tapo_room_power: roomPower,
        tapo_hide_dashboard: dashboardBool(hideRaw) === true,
        tapo_supports_power: true,
        tapo_supports_brightness: false,
        tapo_supports_color_temp: false,
        tapo_supports_color: false,
        tapo_recharge_target_id: `${client.deviceID}|${childID}`
      });
    });
  });

  return expanded;
}

function dashboardPhysicalClients(clients = []) {
  const list = [...(clients || [])];

  // Matter intentionally keeps one client record per endpoint for telemetry.
  // Every device-facing UI must pass through this function so endpoints from
  // one physical device are never rendered or counted separately. A T310's
  // temperature and humidity endpoints are one device, not two sensors.
  return typeof window.dashboardGroupMatterClients === "function"
    ? window.dashboardGroupMatterClients(list)
    : list;
}

function dashboardClientCollections(clients = []) {
  const controlClients = [];
  const sensorClients = [];

  clients.forEach(c => {
    if (!c.provisioned) return;

    const deviceID = String(c.deviceID || "");
    const isMatterDevice =
      window.dashboardClientIsMatter?.(c) === true ||
      c?.source === "matter";
    const isMatterControl =
      window.dashboardClientIsMatterActionOnly?.(c) === true;
    const isTapoDevice = hasClientRole(c, "TAPO");

    if (isMatterDevice) {
      if (isMatterControl) {
        controlClients.push({
          ...c,
          __dashboardCardID: `control:matter:${deviceID}`,
          __dashboardControlKind: "matter"
        });
      } else {
        sensorClients.push({
          ...c,
          __dashboardCardID: `sensor:matter:${deviceID}`,
          __dashboardSensorKind: "matter"
        });
      }

      return;
    }

    if (isTapoDevice) return;

    if (hasClientRole(c, "DSS")) {
      sensorClients.push({
        ...c,
        __dashboardCardID: `sensor:door:${deviceID}`,
        __dashboardSensorKind: "door"
      });
    }

    if (hasClientRole(c, "CAM")) {
      sensorClients.push({
        ...c,
        __dashboardCardID: `sensor:motion:${deviceID}`,
        __dashboardSensorKind: "android-motion"
      });
    }
  });

  const cameras = clients.filter(c =>
    c.provisioned && dashboardClientIsCamera(c)
  );

  const keyClients = clients.filter(c =>
    c.provisioned && hasClientRole(c, "KEY")
  );

  const tapoControlDevices = clients.filter(c => {
    if (
      !c.provisioned ||
      !hasClientRole(c, "TAPO") ||
      c.tapo_dashboard_section === "camera" ||
      dashboardTapoExplicitlyHidden(c)
    ) {
      return false;
    }

    const kind = String(
      c.tapo_kind || c.tapo_device_type || ""
    ).trim().toLowerCase();

    return (
      kind === "bulb" ||
      kind === "lightstrip" ||
      kind === "plug" ||
      kind === "outlet_extender" ||
      c.tapo_is_bulb === true ||
      c.tapo_is_plug === true ||
      c.tapo_is_outlet_extender === true
    );
  });

  return {
    controlClients,
    sensorClients,
    cameras,
    keyClients,
    tapoControlDevices
  };
}

function dashboardSensorDeviceCount(sensorClients = []) {
  return sensorClients.filter(
    client => client?.__dashboardSensorKind !== "android-motion"
  ).length;
}

window.dashboardClientCounts = function (clients = S.currentClients || []) {
  const physicalClients = dashboardPhysicalClients(clients);
  const {
    sensorClients,
    cameras,
    keyClients,
    tapoControlDevices
  } = dashboardClientCollections(physicalClients);

  return {
    clients: physicalClients.length,
    sensors: dashboardSensorDeviceCount(sensorClients),
    cameras: cameras.length,
    tapoControls: tapoControlDevices.length,
    keys: keyClients.length
  };
};

function dashboardRegistryClientName(c) {
  return String(
    c?.clientName ||
    c?.tapo_alias ||
    c?.matter_node_label ||
    c?.matter_product_name ||
    c?.deviceID ||
    "Unknown Client"
  ).trim();
}

function dashboardRegistryClientType(c) {
  return window.dashboardDeviceTypeName(c);
}

function dashboardRegistryClientIcon(c) {
  return window.dashboardDeviceIconName(c);
}

function dashboardRenderRegistryClientCard(c, groupByRoom) {
  const deviceID = String(c?.deviceID || "");
  const name = dashboardRegistryClientName(c);
  const type = dashboardRegistryClientType(c);
  const room = clientRoomName(c);
  const subtitle = groupByRoom ? type : room;
  const icon = dashboardRegistryClientIcon(c);

  return `
    <article
      class="modal-device-card card ${c?.stale ? "stale-client" : ""}"
      data-device-id="${escAttr(deviceID)}"
      data-dashboard-client-card
    >
      <div class="modal-device-card-head card-head">
        <div class="modal-device-card-identity status-area">
          ${window.dashboardIconHtml(icon, "icon-glow")}

          <div class="modal-device-card-copy card-title-group">
            <div class="modal-device-card-title card-title">${esc(name)}</div>
            <div class="modal-device-card-label card-type-label">${esc(subtitle)}</div>
          </div>
        </div>

        <div class="modal-device-card-actions card-actions">
          <button
            class="ui-icon-circle card-tool"
            type="button"
            title="Open settings for ${escAttr(name)}"
            aria-label="Open settings for ${escAttr(name)}"
            data-dashboard-action="open-dashboard-client-settings"
            data-device-id="${escAttr(deviceID)}"
          >
            ${window.dashboardIconHtml("more_vert")}
          </button>
        </div>
      </div>
    </article>
  `;
}

function dashboardRegistryGroupHtml(label, clients, groupByRoom) {
  const listClass = groupByRoom
    ? "room-settings-device-list"
    : "modal-device-card-grid";

  return `
    <section
      class="settings-server-card"
      data-dashboard-client-group
      data-group-label="${escAttr(label)}"
    >
      <h2 class="modal-section-title">${esc(label)}</h2>

      <div class="${listClass}">
        ${clients
          .map(client =>
            dashboardRenderRegistryClientCard(client, groupByRoom)
          )
          .join("")}
      </div>
    </section>
  `;
}

window.setDashboardClientGrouping = function (mode) {
  S.clientRegistryGroupByRoom = String(mode || "").trim() !== "device";
  window.renderDashboardClientsModal?.(S.currentClients || []);
};

window.renderDashboardClientsModal = function (
  clients = S.currentClients || []
) {
  const container = document.getElementById("dashboardClientsModalBody");
  if (!container) return;

  const groupByRoom = S.clientRegistryGroupByRoom !== false;
  const physicalClients = dashboardPhysicalClients(clients);
  const foundClients = typeof window.dashboardHomeFoundClients === "function"
    ? window.dashboardHomeFoundClients(clients)
    : [];
  const foundClientIDs = new Set(
    foundClients
      .flatMap(client => [
        client?.deviceID,
        ...(Array.isArray(client?.matter_device_ids)
          ? client.matter_device_ids
          : [])
      ])
      .map(deviceID => String(deviceID || "").trim())
      .filter(Boolean)
  );
  const registryClients = physicalClients.filter(client => {
    const clientIDs = [
      client?.deviceID,
      ...(Array.isArray(client?.matter_device_ids)
        ? client.matter_device_ids
        : [])
    ]
      .map(deviceID => String(deviceID || "").trim())
      .filter(Boolean);

    return !clientIDs.some(deviceID => foundClientIDs.has(deviceID));
  });
  const sortedClients = [...registryClients].sort((a, b) =>
    dashboardRegistryClientName(a).localeCompare(
      dashboardRegistryClientName(b),
      undefined,
      { sensitivity: "base" }
    )
  );
  const clientsByGroup = new Map();

  sortedClients.forEach(client => {
    let label = groupByRoom
      ? clientRoomName(client)
      : dashboardRegistryClientType(client);

    if (groupByRoom && label.toLowerCase() === "unassigned") {
      label = "KotiBot Keys";
    }

    if (!clientsByGroup.has(label)) {
      clientsByGroup.set(label, []);
    }

    clientsByGroup.get(label).push(client);
  });

  const groups = [...clientsByGroup.entries()].sort(
    ([labelA], [labelB]) => {
      if (groupByRoom) {
        const aControlClients = labelA.toLowerCase() === "kotibot keys";
        const bControlClients = labelB.toLowerCase() === "kotibot keys";

        if (aControlClients !== bControlClients) {
          return aControlClients ? -1 : 1;
        }
      }

      return labelA.localeCompare(labelB, undefined, {
        sensitivity: "base"
      });
    }
  );
  const count = document.querySelector(
    "#dashboardClientsModal [data-dashboard-client-count]"
  );

  if (count) {
    count.textContent = `${physicalClients.length} total`;
  }

  const foundSectionHtml = typeof window.renderMatterFoundHomeSection === "function"
    ? window.renderMatterFoundHomeSection(clients)
    : "";

  container.innerHTML = `
    ${foundSectionHtml}

    <section class="modal-section">
      <div class="settings-actions" aria-label="Group devices">
        <button
          class="settings-item ${groupByRoom ? "active" : ""}"
          type="button"
          aria-pressed="${groupByRoom ? "true" : "false"}"
          data-dashboard-action="set-dashboard-client-grouping"
          data-group-mode="room"
        >
          ${window.dashboardIconHtml("view_column")}
          <span>Group by Room</span>
        </button>

        <button
          class="settings-item ${groupByRoom ? "" : "active"}"
          type="button"
          aria-pressed="${groupByRoom ? "false" : "true"}"
          data-dashboard-action="set-dashboard-client-grouping"
          data-group-mode="device"
        >
          ${window.dashboardIconHtml("koti-fa-network-wired")}
          <span>Group by Device</span>
        </button>
      </div>
    </section>

    ${groups
      .map(([label, groupClients]) =>
        dashboardRegistryGroupHtml(
          label,
          groupClients,
          groupByRoom
        )
      )
      .join("")}

    <div
      class="modal-subtitle"
      data-dashboard-client-empty
      ${physicalClients.length ? "hidden" : ""}
    >
      No devices found.
    </div>
  `;
};

window.render = function (data) {
  const dashboardRenderStartedAt = window.dashboardLoadProfiler?.now?.();

  data = data || {};
  const rawClients = (data.clients || []).map(c => (
    typeof window.normalizeClient === "function" ? window.normalizeClient(c) : c
  ));
  const clients = dashboardExpandTapoExtenderClients(rawClients);

  if (!S.activeView) S.activeView = "dashboard";

  S.currentClients = clients;
  dashboardRemoveHiddenTapoCards(clients);

  const serverObject =
    data.server && typeof data.server === "object" && !Array.isArray(data.server)
      ? data.server
      : {};

  const rootServerState = {
    uptime_text: data.uptime_text,
    server_uptime_text: data.server_uptime_text,
    uptime_human: data.uptime_human,
    uptime_label: data.uptime_label,
    server_uptime: data.server_uptime,
    process_uptime: data.process_uptime,
    uptime_seconds: data.uptime_seconds,
    server_uptime_seconds: data.server_uptime_seconds,
    process_uptime_seconds: data.process_uptime_seconds,
    uptime_sec: data.uptime_sec,
    uptime_s: data.uptime_s,
    uptime: data.uptime,
    server_ip: data.server_ip,
    server_ip_address: data.server_ip_address,
    local_ip: data.local_ip,
    lan_ip: data.lan_ip,
    host_ip: data.host_ip,
    ip_address: data.ip_address,
    local_address: data.local_address,
    host_address: data.host_address,
    ip: data.ip,
    host: data.host,
    address: data.address
  };

  const cleanRootServerState = Object.fromEntries(
    Object.entries(rootServerState).filter(([, value]) => (
      value !== undefined &&
      value !== null &&
      String(value).trim() !== ""
    ))
  );

  S.serverState = {
    ...(S.serverState || S.server || {}),
    ...cleanRootServerState,
    ...serverObject
  };

  if (data.environment && typeof data.environment === "object") {
    if (typeof window.dashboardSetEnvironmentState === "function") {
      window.dashboardSetEnvironmentState(data.environment);
    } else {
      S.environmentState = data.environment;
    }
  }

  S.currentUsedZones = data.used_zones || S.currentUsedZones || [];

  dashboardSyncHomeDiscoveryAttention(clients);
  renderDashboardAside();


  if (document.getElementById("dashboardClientsModal")?.hidden === false) {
    window.renderDashboardClientsModal?.(clients);
  }

  if (typeof updateOpenSensorModal === "function") {
    updateOpenSensorModal();
  }

  const {
    controlClients,
    sensorClients,
    cameras,
    keyClients,
    tapoControlDevices
  } = dashboardClientCollections(clients);

  const tapoBulbs = tapoControlDevices.filter(c => (
    c.tapo_kind === "bulb" ||
    c.tapo_kind === "lightstrip" ||
    c.tapo_is_bulb
  ));

  const tapoPlugs = tapoControlDevices.filter(c =>
    !tapoBulbs.includes(c)
  );

  const pageMode = cleanDashboardPage?.(S.activeDashboardPage) || "home";
  const renderControls = pageMode === "controls";
  const renderMonitors = pageMode === "monitor";
  const renderSensors = pageMode === "sensors";
  const renderHomepage = pageMode === "home";
  const renderSmartHome = pageMode === "smarthome";

  S.renderSmartHome = renderSmartHome;
  S.renderHomepage = renderHomepage;
  S.renderControls = renderControls;
  S.renderMonitors = renderMonitors;
  S.renderSensors = renderSensors;

  const visibleControlClients = (renderControls || renderSmartHome)
    ? controlClients.filter(dashboardClientHasAssignedRoom)
    : [];

  const visibleSensorClients = (renderSensors || renderSmartHome)
    ? sensorClients.filter(dashboardClientHasAssignedRoom)
    : [];

  const visibleCameras = (renderMonitors || renderSmartHome)
    ? cameras.filter(dashboardClientHasAssignedRoom)
    : [];

  const visibleTapoPlugs = (renderControls || renderSmartHome)
    ? tapoPlugs.filter(dashboardClientHasAssignedRoom)
    : [];

  const visibleTapoBulbs = (renderControls || renderSmartHome)
    ? tapoBulbs.filter(dashboardClientHasAssignedRoom)
    : [];

  document.body.dataset.dashboardPage = pageMode;
  document.body.dataset.dashboardRender = window.dashboardRenderModeName?.(pageMode) || pageMode;
  syncDashboardSmartHomeFilter(renderSmartHome);
  document.body.removeAttribute("data-render-controls");
  document.body.removeAttribute("data-render-monitors");
  document.body.removeAttribute("data-render-sensors");

  if (S.activeView === "debug") {
    document.getElementById("sectionClients").style.display = "none";
    document.getElementById("sectionEmpty").style.display = "none";
    document.getElementById("sectionLog").style.display = "";
    dashboardUpdatePreviewViewerState([]);
    window.dashboardLoadMeasure?.("render dashboard debug view", dashboardRenderStartedAt, {
      clients: clients.length
    });
    return;
  }

  const hasVisibleDashboardContent = (
    renderHomepage ||
    visibleControlClients.length ||
    visibleSensorClients.length ||
    visibleCameras.length ||
    visibleTapoPlugs.length ||
    visibleTapoBulbs.length
  );
  const emptySection = document.getElementById("sectionEmpty");

  document.getElementById("sectionClients").style.display = hasVisibleDashboardContent ? "" : "none";

  if (emptySection) {
    emptySection.textContent = renderSmartHome
      ? "No devices assigned."
      : renderControls
      ? "No controls assigned."
      : renderMonitors
        ? "No monitors assigned."
        : "No sensors assigned.";
    emptySection.style.display = hasVisibleDashboardContent ? "none" : "";
  }

  document.getElementById("sectionLog").style.display = "none";

  const cameraClientsEl = document.getElementById("cameraClients");
  if (cameraClientsEl) {
    cameraClientsEl.innerHTML = "";
  }

  if (renderHomepage) {
    renderDashboardHome();
  } else {
    renderGroupedDashboard({
      controlClients: visibleControlClients,
      sensorClients: visibleSensorClients,
      cameras: visibleCameras,
      tapoPlugs: visibleTapoPlugs,
      tapoBulbs: visibleTapoBulbs
    });
  }

  if (!renderHomepage) {
    dashboardApplyColumnBuilderLayoutVars();
    syncNonPortraitCameraHeaders(document);
    dashboardUpdatePreviewViewerState(visibleCameras);
    window.initTapoCameraVideos?.();
  }

  window.syncDeviceInfoSections();
  window.dashboardLoadMeasure?.("render dashboard page", dashboardRenderStartedAt, {
    page: pageMode,
    registryClients: rawClients.length,
    renderedDevices: clients.length,
    sensors: dashboardSensorDeviceCount(sensorClients),
    cameras: cameras.length,
    tapoControls: tapoControlDevices.length,
    keys: keyClients.length
  });
};

function dashboardApkVersionParts(apk) {
  return String(apk?.version || "")
    .split(".")
    .map(part => Number.parseInt(part, 10))
    .filter(part => Number.isFinite(part));
}

function dashboardCompareApkVersions(a, b) {
  const av = dashboardApkVersionParts(a);
  const bv = dashboardApkVersionParts(b);
  const len = Math.max(av.length, bv.length);

  for (let i = 0; i < len; i += 1) {
    const ai = av[i] || 0;
    const bi = bv[i] || 0;

    if (ai !== bi) return ai - bi;
  }

  return Number(a?.modified || 0) - Number(b?.modified || 0);
}

function dashboardLatestApk(kind) {
  const cleanKind = String(kind || "").trim().toLowerCase();
  const apks = (S.fileServerApks || [])
    .filter(apk => String(apk?.kind || "").trim().toLowerCase() === cleanKind)
    .filter(apk => String(apk?.url || apk?.download_url || "").trim());

  if (!apks.length) return null;

  return apks.sort((a, b) => dashboardCompareApkVersions(b, a))[0];
}

// PiVault tools linked from Settings. Each link follows the domain this page was opened
// on (dashboard-service-links.js). KotiBot only links to them; the PiVault portal still decides who may
// open each one (the admin-only pages ask for an admin sign-in).
const DASHBOARD_PIVAULT_TOOLS = [
  { label: "Passwords", icon: "lock", service: "passwords" },
  { label: "SSO", icon: "koti-fa-user-shield", service: "signin" }
];

function dashboardPivaultToolUrl(tool) {
  return window.dashboardServiceUrl(tool.service);
}

function dashboardSettingsTileInnerHtml({ icon, label, valueId = "", value = "", valueClass = "settings-row-value" }) {
  return `
    <span class="settings-tile-circle">${window.dashboardIconHtml(icon)}</span>
    <span class="settings-tile-label">${esc(label)}</span>
    ${valueId ? `<span id="${escAttr(valueId)}" class="${escAttr(valueClass)}">${value}</span>` : ""}
  `;
}

function dashboardSettingsTileHtml(tile) {
  return `
    <button${tile.id ? ` id="${escAttr(tile.id)}"` : ""} class="settings-tile" type="button" data-dashboard-action="${escAttr(tile.action)}"${tile.admin ? " data-dashboard-admin-only hidden" : ""}>
      ${dashboardSettingsTileInnerHtml(tile)}
    </button>
  `;
}

function dashboardPivaultToolTileHtml(label) {
  const tool = DASHBOARD_PIVAULT_TOOLS.find(item => item.label === label);

  return `
    <a class="settings-tile" href="${escAttr(dashboardPivaultToolUrl(tool))}" target="_blank" rel="noopener noreferrer">
      ${dashboardSettingsTileInnerHtml(tool)}
    </a>
  `;
}

function dashboardSettingsGroupHtml(title, tiles, { admin = false } = {}) {
  return `
    <section class="modal-section settings-group"${admin ? " data-dashboard-admin-only hidden" : ""}>
      <h2 class="modal-section-title">${esc(title)}</h2>
      <div class="settings-grid">${tiles.join("")}</div>
    </section>
  `;
}

// Groups and the icons inside each group are listed alphabetically.
function dashboardSettingsBodyHtml() {
  const tile = dashboardSettingsTileHtml;

  return `
    ${dashboardSettingsGroupHtml("Appearance", [
      tile({ action: "show-dashboard-home-cards", icon: "koti-fa-table-columns", label: "Dashboard" }),
      tile({ id: "dashboardSmartHomeViewToggle", action: "toggle-dashboard-smart-home-view", icon: "koti-icon-grid-split", label: "Smart Home", valueId: "dashboardSmartHomeViewToggleLabel", value: "Separate" }),
      tile({ id: "dashboardTextSizeToggle", action: "show-dashboard-text-size", icon: "format_size", label: "Text Size", valueId: "dashboardTextSizeToggleLabel", value: "Normal" }),
      tile({ id: "dashboardThemeToggle", action: "show-dashboard-theme", icon: "dark_mode", label: "Theme", valueId: "dashboardThemeToggleLabel", value: "System" })
    ])}
    ${dashboardSettingsGroupHtml("My Content", [
      tile({ action: "show-pivault-devices", icon: "koti-fab-android", label: "Apps", admin: true }),
      tile({ action: "show-contacts", icon: "koti-fa-id-badge", label: "Contacts" }),
      tile({ action: "show-rss-feeds", icon: "koti-fa-rss", label: "News Feeds" }),
      dashboardPivaultToolTileHtml("Passwords"),
      tile({ action: "show-videos", icon: "koti-fa-clapperboard", label: "Videos" })
    ])}
    ${dashboardSettingsGroupHtml("People", [
      tile({ action: "show-dashboard-users-settings", icon: "manage_accounts", label: "Accounts" }),
      tile({ action: "show-invite", icon: "person_add", label: "Add User", admin: true }),
      tile({ action: "show-dashboard-sessions", icon: "koti-fa-laptop", label: "Sessions" })
    ])}
    ${dashboardSettingsGroupHtml("Smart Home", [
      tile({ action: "aside-show-activity", icon: "history", label: "Activity" }),
      tile({ action: "show-dashboard-clients-modal", icon: "koti-fa-table-cells-large", label: "Clients", admin: true }),
      tile({ action: "show-dashboard-matter-settings", icon: "matter", label: "Matter", admin: true }),
      tile({ action: "show-home-lighting-settings", icon: "auto_awesome", label: "Scenes" }),
      tile({ action: "show-home-arming-settings", icon: "security", label: "Security" }),
      tile({ action: "show-environment-settings", icon: "koti-fa-cloud-sun", label: "Weather" })
    ])}
    ${dashboardSettingsGroupHtml("System", [
      tile({ action: "show-bluetooth-settings", icon: "bluetooth", label: "Bluetooth" }),
      tile({ action: "show-pivault-certificate", icon: "key", label: "Certificate" }),
      tile({ action: "show-dashboard-jobs", icon: "schedule", label: "Jobs", valueId: "settingsJobsSummary" }),
      tile({ action: "show-pivault-network", icon: "koti-fa-network-wired", label: "Network" }),
      tile({ action: "show-pivault-notifications", icon: "notifications", label: "Notifications", valueId: "settingsNotificationsSummary", valueClass: "settings-tile-badge" }),
      tile({ action: "restart-server", icon: "restart_alt", label: "Restart Server" }),
      tile({ action: "show-services", icon: "koti-fa-server", label: "Services" }),
      dashboardPivaultToolTileHtml("SSO")
    ], { admin: true })}
  `;
}

// Trusting PiVault's local certificate authority once per device removes the
// "connection is not private" warning on every local address. The file is the
// public root certificate only; KotiBot serves it from a read-only mount.
const DASHBOARD_CERTIFICATE_STEPS = [
  ["Firefox on desktop", [
    "Open Settings, then Privacy &amp; Security, then Certificates, then View Certificates.",
    "On the Authorities tab, choose Import, select kotibot-root.crt, and tick \"Trust this CA to identify websites\".",
    "Reload the page."
  ]],
  ["Chrome or Chromium on Linux", [
    "Open Settings, then Privacy and security, then Security, then Manage certificates.",
    "On the Authorities tab, choose Import, select kotibot-root.crt, and tick \"Trust this certificate for identifying websites\".",
    "Reload the page."
  ]],
  ["Chrome or Edge on Windows", [
    "Open kotibot-root.crt and choose Install Certificate.",
    "Choose Current User, then Place all certificates in the following store, then Browse, then Trusted Root Certification Authorities, then Finish.",
    "Restart the browser and reload the page."
  ]],
  ["Chrome or Safari on macOS", [
    "Open kotibot-root.crt. Keychain Access adds it to the login keychain.",
    "Open the certificate whose name starts with Caddy Local Authority, expand Trust, and set \"When using this certificate\" to Always Trust.",
    "Reload the page."
  ]],
  ["Android", [
    "Download the file on the phone.",
    "Open Settings, then Security (or Security and privacy), then Encryption and credentials, then Install a certificate, then CA certificate. Menu names vary by phone.",
    "Select kotibot-root.crt from Downloads and confirm."
  ]],
  ["iPhone or iPad", [
    "Open the download link in Safari and allow the configuration profile download.",
    "Open Settings, then General, then VPN &amp; Device Management, and install the profile.",
    "Open Settings, then General, then About, then Certificate Trust Settings, and turn on full trust for the Caddy root."
  ]],
  ["Any other browser or device", [
    "Look in the browser's settings for \"certificates\" or \"authorities\" and import kotibot-root.crt. Choose \"identifying websites\" if asked.",
    "If the browser has no such option, it uses the system store: install the file through the operating system instead.",
    "Check the fingerprint above, then reload the page."
  ]]
];

function dashboardCertificateStepsHtml() {
  // One row per platform; choosing a row opens its steps and closes the others.
  return `
    <div class="modal-section">
      <h2 class="modal-section-title">How to trust it</h2>

      <p>Choose your device to see its steps.</p>

      <div class="settings-list">
        ${DASHBOARD_CERTIFICATE_STEPS.map(([title, steps], index) => `
          <button class="settings-item settings-row" type="button" aria-expanded="false" data-dashboard-action="pivault-certificate-platform" data-platform="${index}">
            ${window.dashboardIconHtml("koti-fa-chevron-down")}
            <span>${title}</span>
          </button>

          <div data-certificate-steps="${index}" hidden>
            ${steps.map((step, number) => `<p>${number + 1}. ${step}</p>`).join("")}
          </div>
        `).join("")}
      </div>
    </div>
  `;
}

window.syncSettingsCertificate = async function () {
  const status = document.getElementById("settingsCertificateStatus");
  const link = document.getElementById("settingsCertificateDownload");
  const print = document.getElementById("settingsCertificateFingerprint");
  if (!status || !link || !print) return;

  let data = null;
  try {
    const res = await dashboardFetch("/api/pivault/certificate", { cache: "no-store" });
    data = res.ok ? await res.json() : null;
  } catch (err) {
    data = null;
  }

  const ready = Boolean(data && data.ready);
  link.hidden = !ready;
  print.hidden = !(ready && data.fingerprint);
  print.textContent = ready && data.fingerprint ? `SHA-256 fingerprint: ${data.fingerprint}` : "";
  if (ready) { status.className = ""; delete status.dataset.status; } else { status.className = "settings-note"; status.dataset.status = "error"; }
  status.textContent = ready
    ? "Download the file and trust it on each phone or computer. After a fresh PiVault install, download it again."
    : "The certificate is not available yet. Run the PiVault installer to publish it, then reopen this window.";
};

window.ensureSettingsModal = function () {
  if (document.getElementById("settingsModal")) return;

  document.body.insertAdjacentHTML("beforeend", `
    <div id="settingsModal" class="modal" hidden data-dashboard-modal="settings">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="settingsModalTitle">
        <div class="modal-head">
          <h1 id="settingsModalTitle" class="modal-title">Settings</h1>
          <button class="modal-close" type="button" aria-label="Close settings" data-dashboard-action="hide-settings">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          ${dashboardSettingsBodyHtml()}
        </div>
      </div>
    </div>

    <div id="dashboardClientsModal" class="modal" hidden data-dashboard-modal="settings-clients">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardClientsModalTitle">
        <div class="modal-head">
          <div class="modal-title-wrap">
            <h1 id="dashboardClientsModalTitle" class="modal-title">
              Clients
            </h1>
            <div class="modal-subtitle" data-dashboard-client-count>
              0 total
            </div>
          </div>

          <button
            class="modal-close"
            type="button"
            aria-label="Close Clients"
            data-dashboard-action="hide-dashboard-clients-modal"
          >
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div id="dashboardClientsModalBody" class="modal-body"></div>
      </div>
    </div>

    <div id="dashboardMatterSettingsModal" class="modal" hidden data-dashboard-modal="settings-matter">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardMatterSettingsModalTitle">
        <div class="modal-head">
          <h1 id="dashboardMatterSettingsModalTitle" class="modal-title">Matter</h1>

          <button
            class="modal-close"
            type="button"
            aria-label="Close Matter settings"
            data-dashboard-action="hide-dashboard-matter-settings"
          >
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section settings-server-section">
            <div class="settings-server-card-grid">
              <div class="settings-server-card settings-server-matter-card">
                <div class="settings-server-info settings-matter-info">
                  <div class="settings-server-info-row">
                    <span>Connection</span>
                    <span id="settingsMatterConnection" class="settings-server-info-value">—</span>
                  </div>

                  <div class="settings-server-info-row">
                    <span>Last Sync</span>
                    <span id="settingsMatterLastSync" class="settings-server-info-value">—</span>
                  </div>

                  <div class="settings-server-info-row">
                    <span>Node</span>
                    <span id="settingsMatterNode" class="settings-server-info-value">—</span>
                  </div>

                  <div class="settings-server-info-row">
                    <span>Endpoints</span>
                    <span id="settingsMatterEndpoints" class="settings-server-info-value">—</span>
                  </div>
                </div>

                <div id="settingsMatterStatus" class="settings-note" hidden></div>

                <div class="settings-actions settings-matter-actions">
                  <button
                    id="settingsMatterSyncButton"
                    class="settings-item"
                    type="button"
                    data-dashboard-action="sync-dashboard-matter"
                  >
                    ${window.dashboardIconHtml("restart_alt")}
                    <span>Sync Now</span>
                  </button>

                  <button
                    id="settingsMatterRecommissionButton"
                    class="settings-item danger"
                    type="button"
                    data-dashboard-action="show-dashboard-matter-recommission"
                  >
                    ${window.dashboardIconHtml("add_link")}
                    <span>Recommission H110</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div id="dashboardMatterRecommissionModal" class="modal" hidden data-dashboard-modal="settings-matter-recommission">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardMatterRecommissionModalTitle">
        <div class="modal-head">
          <h1 id="dashboardMatterRecommissionModalTitle" class="modal-title settings-icon-modal-title">
            ${window.dashboardIconHtml("sensors")}
            <span>Recommission H110</span>
          </h1>

          <button
            class="modal-close"
            type="button"
            aria-label="Close Matter settings"
            data-dashboard-action="hide-dashboard-matter-recommission"
          >
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section settings-server-section">
            <div class="settings-server-card settings-matter-recommission-card">
              <p class="settings-matter-recommission-copy">
                Generate a new Matter setup code for the H110 in the Tapo app. KotiBot will back up its current Matter controller storage before pairing again.
              </p>

              <label class="settings-field-row">
                <span class="settings-field-label">Matter setup code</span>

                <input
                  id="dashboardMatterSetupCode"
                  class="settings-input"
                  type="password"
                  inputmode="numeric"
                  autocomplete="off"
                  spellcheck="false"
                  data-dashboard-input="sync-dashboard-matter-recommission"
                />
              </label>

              <label class="settings-check-row settings-matter-confirm-row">
                <input
                  id="dashboardMatterRecommissionConfirm"
                  type="checkbox"
                  data-dashboard-change="sync-dashboard-matter-recommission"
                />

                <span>I have generated a new H110 Matter setup code and want to replace KotiBot’s current Matter connection.</span>
              </label>

              <div id="dashboardMatterRecommissionStatus" class="settings-note" hidden></div>

              <div class="settings-actions settings-server-actions">
                <button
                  class="settings-item"
                  type="button"
                  data-dashboard-action="hide-dashboard-matter-recommission"
                >
                  ${window.dashboardIconHtml("close")}
                  <span>Cancel</span>
                </button>

                <button
                  id="dashboardMatterRecommissionSubmit"
                  class="settings-item danger"
                  type="button"
                  data-dashboard-action="recommission-dashboard-matter"
                  disabled
                >
                  ${window.dashboardIconHtml("add_link")}
                  <span>Recommission H110</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div id="dashboardCertificateModal" class="modal" hidden data-dashboard-modal="settings-certificate">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardCertificateModalTitle">
        <div class="modal-head">
          <h1 id="dashboardCertificateModalTitle" class="modal-title">PiVault Certificate</h1>
          <button class="modal-close" type="button" aria-label="Close PiVault certificate" data-dashboard-action="hide-pivault-certificate">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section">
            <h2 class="modal-section-title">Trust on this device</h2>

            <p id="settingsCertificateStatus">Checking…</p>

            <div class="settings-list settings-control-grid">
              <a
                id="settingsCertificateDownload"
                class="settings-item settings-row"
                href="/api/pivault/certificate/ca.crt"
                download="kotibot-root.crt"
                hidden
              >
                ${window.dashboardIconHtml("security")}
                <span>Download kotibot-root.crt</span>
              </a>
            </div>

            <p id="settingsCertificateFingerprint" hidden></p>
          </div>

          ${dashboardCertificateStepsHtml()}
        </div>
      </div>
    </div>

    <div id="dashboardNetworkModal" class="modal" hidden data-dashboard-modal="settings-network">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardNetworkModalTitle">
        <div class="modal-head">
          <h1 id="dashboardNetworkModalTitle" class="modal-title">Network</h1>
          <button class="modal-close" type="button" aria-label="Close network" data-dashboard-action="hide-pivault-network">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section">
            <h2 class="modal-section-title">Ports</h2>

            <p>Off, Internet or Local. Only one port can be Internet. Saving records the choice; it does not change the Pi's network yet.</p>

            <div class="settings-list settings-control-grid">
              <button id="dashboardNetworkEthernet" class="settings-item settings-row" type="button" data-dashboard-action="pivault-network-cycle" data-network-port="ethernet">
                ${window.dashboardIconHtml("koti-fa-network-wired")}
                <span>Ethernet</span>
                <span class="settings-row-value">—</span>
              </button>

              <button id="dashboardNetworkWifi" class="settings-item settings-row" type="button" data-dashboard-action="pivault-network-cycle" data-network-port="wifi">
                ${window.dashboardIconHtml("koti-fa-tower-broadcast")}
                <span>Wi-Fi</span>
                <span class="settings-row-value">—</span>
              </button>
            </div>
          </div>

          <div class="modal-section">
            <h2 class="modal-section-title">Internet jobs</h2>

            <p>Nightly jobs that need the internet (client downloads, cinema). Paused keeps the Pi offline.</p>

            <div class="settings-list settings-control-grid">
              <button id="dashboardNetworkJobs" class="settings-item settings-row" type="button" data-dashboard-action="pivault-network-cycle" data-network-port="jobs">
                ${window.dashboardIconHtml("restart_alt")}
                <span>Internet jobs</span>
                <span class="settings-row-value">—</span>
              </button>
            </div>
          </div>

          <div class="modal-section">
            <div id="dashboardNetworkStatus" class="settings-note" hidden></div>

            <div class="settings-actions">
              <button id="dashboardNetworkSave" class="settings-item" type="button" data-dashboard-action="pivault-network-save">
                ${window.dashboardIconHtml("save")}
                <span>Save</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div id="dashboardInviteModal" class="modal" hidden data-dashboard-modal="settings-invite">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardInviteModalTitle">
        <div class="modal-head">
          <h1 id="dashboardInviteModalTitle" class="modal-title">Add User</h1>
          <button class="modal-close" type="button" aria-label="Close add user" data-dashboard-action="hide-invite">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div id="dashboardInviteStatus" class="settings-note" role="status" hidden></div>
          <div id="dashboardInviteBody" class="services-list"></div>
        </div>
      </div>
    </div>

    <div id="dashboardServicesModal" class="modal" hidden data-dashboard-modal="settings-services">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardServicesModalTitle">
        <div class="modal-head">
          <h1 id="dashboardServicesModalTitle" class="modal-title">Services</h1>
          <button class="modal-close" type="button" aria-label="Close services" data-dashboard-action="hide-services">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div id="dashboardServicesStatus" class="settings-note" role="status" hidden></div>
          <div id="dashboardServicesList" class="services-list"></div>
        </div>
      </div>
    </div>

    <div id="dashboardContactsModal" class="modal" hidden data-dashboard-modal="settings-contacts">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardContactsModalTitle">
        <div class="modal-head">
          <h1 id="dashboardContactsModalTitle" class="modal-title">Contacts</h1>
          <button class="modal-close" type="button" aria-label="Close contacts" data-dashboard-action="hide-contacts">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section">
            <h2 class="modal-section-title">Sync a device</h2>

            <p>Each phone or computer gets its own password. In its contacts sync app (CardDAV), enter the address, your user name and that password. Syncing works on the home network only.</p>

            <p id="dashboardContactsAddress"></p>

            <label class="settings-field-row">
              <span class="settings-field-label">Device name</span>
              <input id="dashboardContactsDeviceName" class="form-input settings-input" type="text" maxlength="60" autocomplete="off" />
            </label>

            <div class="settings-actions">
              <button class="settings-item" type="button" data-dashboard-action="contacts-device-add">
                ${window.dashboardIconHtml("save")}
                <span>Create password</span>
              </button>
            </div>

            <p id="dashboardContactsPassword" hidden></p>

            <div id="dashboardContactsStatus" class="settings-note" hidden></div>
          </div>

          <div class="modal-section">
            <h2 class="modal-section-title">Your devices</h2>

            <div id="dashboardContactsDevices" class="settings-bluetooth-device-list" aria-busy="true">
              <div class="settings-bluetooth-device-row">
                <span class="settings-bluetooth-device-copy">
                  <span class="settings-bluetooth-device-name">&nbsp;</span>
                  <span class="settings-bluetooth-device-meta">&nbsp;</span>
                </span>
              </div>
            </div>
          </div>

          <div class="modal-section">
            <h2 class="modal-section-title">Import</h2>

            <p>Choose exported .vcf files. They are added to your contacts, and a contact you already have is skipped.</p>

            <label class="settings-field-row">
              <span class="settings-field-label">Files</span>
              <input id="dashboardContactsFiles" class="form-input settings-input" type="file" accept=".vcf,text/vcard" multiple />
            </label>

            <div class="settings-actions">
              <button class="settings-item" type="button" data-dashboard-action="contacts-import">
                ${window.dashboardIconHtml("save")}
                <span>Import</span>
              </button>
            </div>

            <div id="dashboardContactsImportStatus" class="settings-note" hidden></div>
          </div>
        </div>
      </div>
    </div>

    <div id="dashboardRssModal" class="modal" hidden data-dashboard-modal="settings-rss">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardRssModalTitle">
        <div class="modal-head">
          <h1 id="dashboardRssModalTitle" class="modal-title">News feeds</h1>
          <button class="modal-close" type="button" aria-label="Close news feeds" data-dashboard-action="hide-rss-feeds">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section">
            <h2 class="modal-section-title">Add a feed</h2>

            <p>Paste the address of an RSS or Atom feed. Only public internet addresses work. The Home page shows the newest items from all feeds in one list. Each row ends with an icon for article, video or audio. Type: Auto goes by what the feed says; set it by hand when the feed gets it wrong, for example a video show published as a podcast.</p>

            <label class="settings-field-row">
              <span class="settings-field-label">Address</span>
              <input id="dashboardRssUrl" class="form-input settings-input" type="url" maxlength="500" placeholder="https://example.com/feed.xml" autocomplete="off" />
            </label>

            <div class="settings-actions">
              <button class="settings-item" type="button" data-dashboard-action="rss-feed-add">
                ${window.dashboardIconHtml("save")}
                <span>Add feed</span>
              </button>
            </div>

            <div id="dashboardRssStatus" class="settings-note" hidden></div>
          </div>

          <div class="modal-section">
            <h2 class="modal-section-title">Your feeds</h2>

            <div id="dashboardRssList" class="settings-bluetooth-device-list"></div>
          </div>
        </div>
      </div>
    </div>

    <div id="dashboardNotificationsModal" class="modal" hidden data-dashboard-modal="settings-notifications">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardNotificationsModalTitle">
        <div class="modal-head">
          <h1 id="dashboardNotificationsModalTitle" class="modal-title">Admin notifications</h1>
          <button class="modal-close" type="button" aria-label="Close admin notifications" data-dashboard-action="hide-pivault-notifications">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section">
            <h2 class="modal-section-title">Open</h2>

            <div id="dashboardNotificationsStatus" class="settings-note" hidden></div>

            <div id="dashboardNotificationsList" class="settings-bluetooth-device-list"></div>
          </div>

          <div class="modal-section">
            <div class="settings-actions">
              <button class="settings-item" type="button" data-dashboard-action="pivault-notifications-clear">
                ${window.dashboardIconHtml("restart_alt")}
                <span>Clear failure notices</span>
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div id="dashboardJobsModal" class="modal" hidden data-dashboard-modal="settings-jobs">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardJobsModalTitle">
        <div class="modal-head">
          <h1 id="dashboardJobsModalTitle" class="modal-title">Jobs</h1>
          <button class="modal-close" type="button" aria-label="Close jobs" data-dashboard-action="hide-dashboard-jobs">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section">
            <div id="dashboardJobsInternet" class="settings-bluetooth-device-row dashboard-jobs-internet is-pending" aria-live="polite"></div>

            <h2 class="modal-section-title">Scheduled</h2>

            <div id="dashboardJobsStatus" class="settings-note" hidden></div>

            <div id="dashboardJobsList" class="settings-bluetooth-device-list dashboard-jobs-list" aria-busy="true">
              ${'<div class="settings-bluetooth-device-row dashboard-jobs-row is-pending" aria-hidden="true"></div>'.repeat(3)}
            </div>
          </div>

          <div id="dashboardJobsPending" class="modal-section" hidden>
            <h2 class="modal-section-title">Waiting for approval</h2>
            <div class="settings-bluetooth-device-list dashboard-jobs-pending-list"></div>
          </div>

          <div id="dashboardJobsAdd" class="modal-section" hidden>
            <h2 class="modal-section-title">Add a script</h2>
            <div class="settings-bluetooth-device-row">
              <span class="settings-bluetooth-device-copy">
                <span class="settings-bluetooth-device-meta">A script you add here does nothing until you approve it on the Pi. It then runs every night as the snx user after the built-in jobs, never as root. Start it with #!/bin/sh, #!/bin/bash or #!/usr/bin/env python3.</span>
              </span>
            </div>
            <input id="dashboardJobName" class="form-input settings-input" type="text" maxlength="80" placeholder="Name" autocomplete="off" />
            <input id="dashboardJobDescription" class="form-input settings-input" type="text" maxlength="300" placeholder="What it does" autocomplete="off" />
            <textarea id="dashboardJobScript" class="form-input settings-input" rows="8" maxlength="65536" spellcheck="false" placeholder="#!/bin/sh"></textarea>
            <button class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="dashboard-job-submit"><span>Save for approval</span></button>
          </div>
        </div>
      </div>
    </div>

    <div id="dashboardDevicesModal" class="modal" hidden data-dashboard-modal="settings-devices">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardDevicesModalTitle">
        <div class="modal-head">
          <h1 id="dashboardDevicesModalTitle" class="modal-title">Apps</h1>
          <button class="modal-close" type="button" aria-label="Close Apps" data-dashboard-action="hide-pivault-devices">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section">
            <h2 class="modal-section-title">Pair a phone</h2>

            <p>Once per phone, on the same Wi-Fi as KotiBot: open Developer options, Wireless debugging, Pair device with pairing code. Keep that screen open and enter its six digits here.</p>

            <input id="dashboardDevicesCode" class="form-input settings-input" type="text" inputmode="numeric" maxlength="6" placeholder="Pairing code" aria-label="Pairing code" autocomplete="off" />
            <input id="dashboardDevicesAddress" class="form-input settings-input" type="text" maxlength="60" placeholder="IP address and port on the pairing screen" aria-label="Pairing address" autocomplete="off" hidden />
            <input id="dashboardDevicesConnect" class="form-input settings-input" type="text" maxlength="60" placeholder="IP address and port on the Wireless debugging screen" aria-label="Connection address" autocomplete="off" hidden />
            <button class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="pivault-device-pair"><span>Pair</span></button>
            <p>Or pick Pair device with QR code on the phone, press the button below and scan the code that appears.</p>
            <button class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="pivault-device-pair-qr"><span>Pair with QR code</span></button>
            <div id="dashboardDevicesQr" class="invite-code" hidden></div>

            <div id="dashboardDevicesStatus" class="settings-note" hidden></div>
          </div>

          <div class="modal-section">
            <h2 class="modal-section-title">Apps</h2>

            <p>Downloaded each night at 2:00 AM from the official sources. The version chosen here is what every phone syncs; pick an older one to revert.</p>

            <div id="dashboardDevicesApps" class="android-sync-grid"></div>
            <div id="dashboardDevicesApp" class="settings-bluetooth-device-list" hidden></div>
          </div>
        </div>
      </div>
    </div>

    <div id="dashboardSessionsModal" class="modal" hidden data-dashboard-modal="settings-sessions">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardSessionsModalTitle">
        <div class="modal-head">
          <h1 id="dashboardSessionsModalTitle" class="modal-title">Sessions</h1>
          <button class="modal-close" type="button" aria-label="Close sessions" data-dashboard-action="hide-dashboard-sessions">
            Close
          </button>
        </div>

        <div class="modal-body">
          <div id="dashboardSessionsSection" class="modal-section settings-server-section settings-dashboard-users-section" hidden>
            <div id="dashboardSessionsStatus" class="settings-note" hidden></div>

            <div class="settings-actions settings-server-actions settings-dashboard-session-actions">
              <button class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="refresh-dashboard-sessions">
                <span>Refresh</span>
              </button>

              <button id="dashboardSignOutOtherSessions" class="settings-item danger settings-dashboard-user-action" type="button" data-dashboard-action="revoke-other-dashboard-sessions">
                <span>Sign Out Other Sessions</span>
              </button>
            </div>

            <div id="dashboardSessionList" class="settings-dashboard-session-list"></div>

            <div data-dashboard-admin-only class="settings-server-section">
              <div class="settings-server-card-head">
                <span>Session Credential Rotation</span>
              </div>

              <div id="dashboardSessionCredentialStatus" class="settings-note">
                Rotate the server credential that signs dashboard sessions. Every dashboard session will be signed out and the prior credential will remain protected for rollback.
              </div>

              <div class="settings-actions settings-server-actions settings-dashboard-session-actions">
                <button id="dashboardRotateSessionCredential" class="settings-item danger settings-dashboard-user-action" type="button" data-dashboard-action="rotate-dashboard-session-credential">
                  <span>Rotate and Sign Out All</span>
                </button>

                <button id="dashboardRollbackSessionCredential" class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="rollback-dashboard-session-credential" hidden>
                  <span>Restore Previous Credential</span>
                </button>

                <button id="dashboardFinalizeSessionCredential" class="settings-item danger settings-dashboard-user-action" type="button" data-dashboard-action="finalize-dashboard-session-credential" hidden>
                  <span>Finalize and Delete Previous</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div id="dashboardUsersSettingsModal" class="modal" hidden data-dashboard-modal="settings-users">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardUsersSettingsModalTitle">
        <div class="modal-head">
          <h1 id="dashboardUsersSettingsModalTitle" class="modal-title settings-icon-modal-title">
            ${window.dashboardIconHtml("manage_accounts")}
            <span>User Accounts</span>
          </h1>
          <button class="modal-close" type="button" aria-label="Close dashboard users" data-dashboard-action="hide-dashboard-users-settings">
            Close
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section settings-server-section">
            <div id="dashboardSecurityStatus" class="settings-note" hidden></div>

            <div id="dashboardKeyUnlockSection" class="settings-server-card settings-security-section">
              <div class="settings-server-card-head">
                <span>Dashboard Key</span>
              </div>

              <input
                id="dashboardSecurityKey"
                class="form-input settings-input"
                type="password"
                autocomplete="current-password"
                spellcheck="false"
                placeholder="Dashboard key"
              />

              <div class="settings-actions settings-server-actions">
                <button class="settings-item settings-dashboard-user-action" data-action="dashboard-unlock" type="button" data-dashboard-action="dashboard-unlock">
                  <span>Unlock</span>
                </button>
              </div>
            </div>

            <div id="dashboardLoggedInSection" class="settings-server-card settings-dashboard-users-section" hidden>
              <div class="settings-server-card-head">
                <span>Logged in as</span>
              </div>

              <div class="settings-dashboard-user-session-row">
                <span class="settings-dashboard-user-copy">
                  <span id="dashboardLoggedInEmail" class="settings-dashboard-user-email">Authenticated dashboard session</span>
                  <span id="dashboardLoggedInMeta" class="settings-dashboard-user-meta">Current dashboard login</span>
                </span>

                <div class="settings-dashboard-user-actions">
                  <button id="dashboardRotateCurrentUserPassword" class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="show-dashboard-password-rotation">
                    <span>Password</span>
                  </button>

                  <button id="dashboardRollbackCurrentUserPassword" class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="rollback-dashboard-user-password" hidden>
                    <span>Restore</span>
                  </button>

                  <button id="dashboardFinalizeCurrentUserPassword" class="settings-item danger settings-dashboard-user-action" type="button" data-dashboard-action="finalize-dashboard-user-password" hidden>
                    <span>Finalize</span>
                  </button>

                  <button class="settings-item settings-dashboard-user-logout settings-dashboard-user-action" data-action="dashboard-logout" type="button" data-dashboard-action="dashboard-logout">
                    <span>Logout</span>
                  </button>
                </div>
              </div>
            </div>

            <div class="settings-server-card settings-dashboard-users-section" data-dashboard-admin-only>
              <div class="settings-server-card-head">
                <span>Other User Accounts</span>
              </div>

              <div id="dashboardUserList" class="settings-dashboard-user-list"></div>
            </div>

            <div id="dashboardPasswordRotationSection" class="settings-server-card settings-dashboard-users-section" hidden>
              <div class="settings-server-card-head">
                <span>Rotate Account Password</span>
              </div>

              <div class="settings-note">
                Account: <span id="dashboardPasswordRotationEmail"></span>
              </div>

              <div class="settings-dashboard-user-form">
                <input
                  id="dashboardPasswordRotationPassword"
                  class="form-input settings-input"
                  type="password"
                  autocomplete="new-password"
                  spellcheck="false"
                  placeholder="New password"
                />

                <input
                  id="dashboardPasswordRotationConfirm"
                  class="form-input settings-input"
                  type="password"
                  autocomplete="new-password"
                  spellcheck="false"
                  placeholder="Confirm new password"
                />

                <div class="settings-actions settings-server-actions settings-dashboard-user-form-actions">
                  <button class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="cancel-dashboard-password-rotation">
                    <span>Cancel</span>
                  </button>

                  <button class="settings-item danger settings-dashboard-user-action" type="button" data-dashboard-action="rotate-dashboard-user-password">
                    <span>Rotate Password</span>
                  </button>
                </div>
              </div>
            </div>

            <div class="settings-server-card settings-dashboard-users-section" data-dashboard-admin-only>
              <div class="settings-server-card-head">
                <span>Import Portal Accounts</span>
              </div>

              <div class="settings-bluetooth-device-row">
                <span class="settings-bluetooth-device-copy">
                  <span class="settings-bluetooth-device-meta">Only until the installer retires the old Users portal, on the Pi run: sudo docker exec kotibot-users python manage.py export_accounts. Paste its output here. People with a KotiBot account already are skipped. Imported people sign in with their portal password.</span>
                </span>
              </div>

              <textarea id="dashboardPortalImport" class="form-input settings-input" rows="4" spellcheck="false" autocomplete="off" placeholder='{"accounts": [...]}'></textarea>

              <div class="settings-actions settings-server-actions">
                <button class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="import-portal-accounts">
                  <span>Import</span>
                </button>
              </div>
            </div>

            <div id="dashboardAddUserSection" class="settings-server-card settings-dashboard-users-section settings-dashboard-add-user-section" hidden>
              <div class="settings-server-card-head">
                <span>Add User Account</span>
              </div>

              <div id="dashboardUserFormCollapsed" class="settings-actions settings-server-actions">
                <button class="settings-item settings-dashboard-user-action" type="button" aria-expanded="false" aria-controls="dashboardUserFormFields" data-dashboard-action="toggle-dashboard-user-form">
                  <span>Add User Account</span>
                </button>
              </div>

              <div id="dashboardUserFormFields" class="settings-dashboard-user-form" hidden>
                <input
                  id="dashboardUserEmail"
                  class="form-input settings-input"
                  type="email"
                  inputmode="email"
                  autocomplete="username"
                  spellcheck="false"
                  placeholder="Email address"
                />

                <input
                  id="dashboardUserPassword"
                  class="form-input settings-input"
                  type="password"
                  autocomplete="new-password"
                  spellcheck="false"
                  placeholder="Password"
                />

                <input
                  id="dashboardUserPasswordConfirm"
                  class="form-input settings-input"
                  type="password"
                  autocomplete="new-password"
                  spellcheck="false"
                  placeholder="Confirm password"
                />

                <select id="dashboardUserRole" class="form-input settings-input" aria-label="Account role">
                  <option value="user" selected>User: sees only what they are given</option>
                  <option value="admin">Admin: Settings and Add User</option>
                </select>

                <div id="dashboardUserServices" class="settings-bluetooth-device-list">
                  ${dashboardServiceSelectsHtml()}
                </div>

                <div class="settings-actions settings-server-actions settings-dashboard-user-form-actions">
                  <button class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="cancel-dashboard-user-form">
                    <span>Cancel</span>
                  </button>

                  <button class="settings-item active settings-dashboard-user-action" type="button" data-dashboard-action="add-dashboard-user">
                    <span>Save User</span>
                  </button>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <div id="dashboardBluetoothSettingsModal" class="modal" hidden data-dashboard-modal="settings-bluetooth">
      <div class="modal-shell" role="dialog" aria-modal="true" aria-labelledby="dashboardBluetoothSettingsModalTitle">
        <div class="modal-head">
          <h1 id="dashboardBluetoothSettingsModalTitle" class="modal-title settings-bluetooth-modal-title">
            ${window.dashboardIconHtml("bluetooth")}
            <span>KotiBot Bluetooth Manager</span>
          </h1>
          <button class="modal-close" type="button" aria-label="Close Bluetooth manager" data-dashboard-action="hide-bluetooth-settings">
            ${window.dashboardIconHtml("close")}
          </button>
        </div>

        <div class="modal-body">
          <div class="modal-section settings-server-section">
            <div class="settings-server-card settings-bluetooth-section">
              <div class="settings-server-card-head settings-bluetooth-card-head">
                <h2 class="modal-section-title settings-bluetooth-paired-title">Paired Devices</h2>
                <button id="dashboardBluetoothPowerBtn" class="settings-item settings-bluetooth-power-btn" type="button" aria-pressed="false" data-dashboard-action="bluetooth-adapter-action" data-bluetooth-action="power_on">
                  ${window.dashboardIconHtml("power_settings_new")}
                  <span data-bluetooth-power-label>Bluetooth Power: Off</span>
                </button>
              </div>

              <div id="dashboardBluetoothDeviceList" class="settings-bluetooth-device-list"></div>

              <div class="settings-actions settings-server-actions settings-bluetooth-pair-actions">
                <button id="dashboardBluetoothPairBtn" class="settings-item" type="button" aria-expanded="false" data-dashboard-action="toggle-bluetooth-pairing">
                  ${window.dashboardIconHtml("add_link")}
                  <span data-bluetooth-pair-label>Pair with a Bluetooth Device</span>
                </button>
              </div>

              <div id="dashboardBluetoothPairingMessage" class="settings-note" hidden>
                Make sure your Bluetooth device is turned on and set to pair.
              </div>

              <div id="dashboardBluetoothPairingDeviceList" class="settings-bluetooth-device-list" hidden></div>

              <div class="settings-actions settings-server-actions settings-bluetooth-pair-cancel" hidden>
                <button id="dashboardBluetoothPairCancelBtn" class="settings-item" type="button" data-dashboard-action="cancel-bluetooth-pairing">
                  ${window.dashboardIconHtml("close")}
                  <span>Cancel</span>
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  `);

  dashboardSyncServerViewControls();
};

function dashboardBluetoothDeviceKey(device) {
  return String(device?.address || "").trim().toUpperCase();
}

function dashboardBluetoothDeviceName(device) {
  return String(device?.alias || device?.name || device?.address || "Bluetooth Device").trim() || "Bluetooth Device";
}

function dashboardBluetoothDeviceMeta(device) {
  const parts = [];
  const address = dashboardBluetoothDeviceKey(device);

  if (address) parts.push(address);
  if (Number.isFinite(Number(device?.rssi))) parts.push(`${Number(device.rssi)} dBm`);

  return parts.join(" · ");
}

function dashboardBluetoothDeviceRow(device) {
  const address = dashboardBluetoothDeviceKey(device);
  const connected = !!device?.connected;
  const paired = !!device?.paired;

  return `
    <div class="settings-bluetooth-device-row">
      <span class="settings-bluetooth-device-copy">
        <span class="settings-bluetooth-device-name">${esc(dashboardBluetoothDeviceName(device))}</span>
        <span class="settings-bluetooth-device-meta">${esc(dashboardBluetoothDeviceMeta(device))}</span>
      </span>
      <span class="settings-bluetooth-device-actions">
        ${!paired ? `
          <button
            class="settings-room-order-btn"
            type="button"
            title="Pair ${escAttr(dashboardBluetoothDeviceName(device))}"
            aria-label="Pair ${escAttr(dashboardBluetoothDeviceName(device))}"
            data-dashboard-action="bluetooth-device-action"
            data-bluetooth-address="${escAttr(address)}"
            data-bluetooth-device-action="pair"
          >
            ${window.dashboardIconHtml("add_link")}
          </button>
        ` : `
          <button
            class="settings-room-order-btn settings-bluetooth-connect-btn ${connected ? "active" : ""}"
            type="button"
            title="${connected ? "Disconnect" : "Connect"} ${escAttr(dashboardBluetoothDeviceName(device))}"
            aria-label="${connected ? "Disconnect" : "Connect"} ${escAttr(dashboardBluetoothDeviceName(device))}"
            aria-pressed="${connected ? "true" : "false"}"
            data-dashboard-action="bluetooth-device-action"
            data-bluetooth-address="${escAttr(address)}"
            data-bluetooth-device-action="${connected ? "disconnect" : "connect"}"
          >
            ${window.dashboardIconHtml("bluetooth_connected")}
          </button>
          <button
            class="settings-room-order-btn"
            type="button"
            title="Remove ${escAttr(dashboardBluetoothDeviceName(device))}"
            aria-label="Remove ${escAttr(dashboardBluetoothDeviceName(device))}"
            data-dashboard-action="bluetooth-device-action"
            data-bluetooth-address="${escAttr(address)}"
            data-bluetooth-device-action="remove"
          >
            ${window.dashboardIconHtml("delete")}
          </button>
        `}
      </span>
    </div>
  `;
}

function dashboardBluetoothRender(data = {}) {
  const list = document.getElementById("dashboardBluetoothDeviceList");
  const powerBtn = document.getElementById("dashboardBluetoothPowerBtn");
  const pairBtn = document.getElementById("dashboardBluetoothPairBtn");
  const pairLabel = pairBtn?.querySelector("[data-bluetooth-pair-label]");
  const pairingMessage = document.getElementById("dashboardBluetoothPairingMessage");
  const pairingList = document.getElementById("dashboardBluetoothPairingDeviceList");
  const pairingCancel = document.querySelector(".settings-bluetooth-pair-cancel");
  const adapter = data.adapter || {};
  const paired = Array.isArray(data.paired) ? data.paired : [];
  const pairingDevices = Array.isArray(window.dashboardBluetoothPairingDevices)
    ? window.dashboardBluetoothPairingDevices
    : [];
  const pairingActive = window.dashboardBluetoothPairingActive === true;

  if (powerBtn) {
    const label = powerBtn.querySelector("[data-bluetooth-power-label]");

    powerBtn.classList.toggle("active", !!adapter.powered);
    powerBtn.setAttribute("aria-pressed", adapter.powered ? "true" : "false");
    powerBtn.dataset.bluetoothAction = adapter.powered ? "power_off" : "power_on";

    if (label) label.textContent = `Bluetooth Power: ${adapter.powered ? "On" : "Off"}`;
  }

  if (pairBtn) {
    pairBtn.classList.toggle("active", pairingActive);
    pairBtn.setAttribute("aria-expanded", pairingActive ? "true" : "false");
    pairBtn.dataset.dashboardAction = pairingActive ? "cancel-bluetooth-pairing" : "toggle-bluetooth-pairing";

    if (pairLabel) pairLabel.textContent = "Pair with a Bluetooth Device";
  }

  if (pairingMessage) pairingMessage.hidden = !pairingActive;
  if (pairingList) pairingList.hidden = !pairingActive;
  if (pairingCancel) pairingCancel.hidden = !pairingActive;

  if (list) {
    list.innerHTML = paired.length
      ? paired.map(dashboardBluetoothDeviceRow).join("")
      : "";
  }

  if (!pairingList) return;

  if (!pairingActive) {
    pairingList.innerHTML = "";
    return;
  }

  pairingList.innerHTML = pairingDevices.length
    ? pairingDevices.map(dashboardBluetoothDeviceRow).join("")
    : `<div class="settings-note">Scanning for Bluetooth devices in pairing mode...</div>`;
}

window.renderDashboardBluetoothManager = async function () {
  const list = document.getElementById("dashboardBluetoothDeviceList");

  if (!list) return;

  try {
    const data = await getBluetoothStatus();

    window.dashboardBluetoothStatus = data;
    dashboardBluetoothRender(data);
  } catch (err) {
    list.innerHTML = `<div class="settings-note">${esc(err?.message || "Bluetooth manager is unavailable.")}</div>`;
  }
};

function dashboardUserDateText(value) {
  const timestamp = Number(value || 0);

  if (!timestamp) return "Unknown";

  try {
    return new Date(timestamp * 1000).toLocaleDateString();
  } catch {
    return "Unknown";
  }
}

function dashboardSessionDateTime(value) {
  const timestamp = Number(value || 0);

  if (!Number.isFinite(timestamp) || timestamp <= 0) {
    return "Unknown";
  }

  try {
    return new Date(timestamp * 1000).toLocaleString([], {
      dateStyle: "short",
      timeStyle: "short"
    });
  } catch {
    return "Unknown";
  }
}

function dashboardSessionText(value, fallback = "Unknown") {
  const text = String(value || "").trim();
  return text || fallback;
}

const DASHBOARD_SERVICE_CHOICES = [
  ["kotibot_controls", "KotiBot Smart Home Controls", ["off", "on"]],
  ["kotibot_monitor", "KotiBot Smart Home Monitor", ["off", "on"]],
  ["games", "Arcade", ["shared", "none"]],
  ["music", "Jukebox", ["shared", "isolated", "none"]],
  ["books", "Library", ["shared", "isolated", "none"]],
  ["videos", "Theater", ["shared", "none"]],
  ["contacts", "Contacts", ["isolated", "none"]],
  ["documents", "Documents", ["isolated", "none"]],
  ["photos", "Photos", ["shared", "isolated", "none"]],
  ["wiki", "Wiki", ["shared", "none"]],
  ["passwords", "Password Manager", ["isolated", "none"]]
];
const DASHBOARD_SERVICE_DEFAULTS = { kotibot_controls: "off", kotibot_monitor: "off", contacts: "isolated", passwords: "isolated", books: "shared", games: "shared", videos: "shared", wiki: "shared" };
const DASHBOARD_SERVICE_MODE_LABELS = { off: "Off", on: "On", shared: "Shared", isolated: "Individual", none: "No access" };

function dashboardServiceSelectsHtml(access = {}, attributes = "") {
  return DASHBOARD_SERVICE_CHOICES.map(([key, label, modes]) => {
    const current = access[key] || DASHBOARD_SERVICE_DEFAULTS[key] || "none";

    return `
      <label class="settings-bluetooth-device-row">
        <span class="settings-bluetooth-device-copy"><span class="settings-bluetooth-device-name">${esc(label)}</span></span>
        <select class="form-input settings-input" aria-label="${escAttr(label)}" data-service="${key}" ${attributes}>
          ${modes.map(mode => `<option value="${mode}"${mode === current ? " selected" : ""}>${esc(DASHBOARD_SERVICE_MODE_LABELS[mode])}</option>`).join("")}
        </select>
      </label>`;
  }).join("");
}

window.dashboardServiceAccessFrom = function (container) {
  const access = {};

  container?.querySelectorAll("select[data-service]").forEach(select => {
    access[select.dataset.service] = select.value;
  });

  return access;
};

// The portal's Add user page creates the person's service accounts and the invitation. It lives on the same machine without KotiBot's port.
window.dashboardPortalAddUserUrl = function (user) {
  const query = new URLSearchParams({
    name: String(user?.display_name || String(user?.email || "").split("@")[0]).slice(0, 80),
    role: user?.role === "admin" ? "admin" : "user"
  });

  Object.entries(user?.service_access || {}).forEach(([key, mode]) => query.set(`service_${key}`, mode));

  return `${location.protocol}//${location.hostname}/users/add?${query.toString()}`;
};

function dashboardAccessLabel(access) {
  return { admin: "Admin", user: "User", none: "No access" }[String(access || "user")] || "User";
}

function renderDashboardUserRows(users = [], currentEmail = "") {
  const normalizedCurrentEmail = String(currentEmail || "").trim().toLowerCase();
  const visibleUsers = normalizedCurrentEmail
    ? users.filter(user => String(user?.email || "").trim().toLowerCase() !== normalizedCurrentEmail)
    : users;

  if (!visibleUsers.length) {
    return `<div class="settings-note">No other dashboard users found.</div>`;
  }

  const activeCount = users.filter(user => String(user?.status || "active").toLowerCase() === "active").length;

  return visibleUsers.map(user => {
    const email = String(user?.email || "").trim();
    const status = String(user?.status || "active").trim() || "active";
    const recoveryStatus = String(
      user?.password_rotation_recovery || "none"
    ).trim().toLowerCase();
    const recoveryAvailable = recoveryStatus === "available";
    const recoveryBlocked = recoveryStatus !== "none";
    const removeDisabled = (
      recoveryBlocked ||
      (
        activeCount <= 1 &&
        status.toLowerCase() === "active"
      )
    );
    const removeTitle = recoveryBlocked
      ? "Resolve password rotation recovery before removing this user"
      : removeDisabled
        ? "At least one dashboard user is required"
        : `Remove ${escAttr(email)}`;
    const recoveryText = recoveryAvailable
      ? " · Password rollback protected"
      : recoveryStatus === "malformed"
        ? " · Password recovery malformed"
        : "";

    return `
      <div class="settings-dashboard-user-row">
        <span class="settings-dashboard-user-copy">
          <span class="settings-dashboard-user-email">${esc(email)}</span>
          <span class="settings-dashboard-user-meta"><span class="settings-dashboard-user-status">${esc(dashboardAccessLabel(user?.access))}</span><span> · Updated ${esc(dashboardUserDateText(user?.updated_at || user?.created_at))}${esc(recoveryText)}</span></span>
        </span>

        <div class="settings-dashboard-user-actions">
          <select
            class="form-input settings-input"
            aria-label="Access for ${escAttr(email)}"
            data-dashboard-change="dashboard-user-access"
            data-dashboard-user-email="${escAttr(email)}"
          >
            ${["admin", "user", "none"].map(level => `<option value="${level}"${String(user?.access || "user") === level ? " selected" : ""}>${esc(dashboardAccessLabel(level))}</option>`).join("")}
          </select>

          <button
            class="settings-item settings-dashboard-user-action"
            type="button"
            aria-expanded="false"
            data-dashboard-action="toggle-dashboard-user-services"
            data-dashboard-user-email="${escAttr(email)}"
          >
            <span>Services</span>
          </button>

          <button
            class="settings-item settings-dashboard-user-action"
            type="button"
            title="${recoveryBlocked ? "Resolve the protected password recovery first" : `Rotate password for ${escAttr(email)}`}"
            aria-label="${recoveryBlocked ? "Resolve the protected password recovery first" : `Rotate password for ${escAttr(email)}`}"
            data-dashboard-action="show-dashboard-password-rotation"
            data-dashboard-user-email="${escAttr(email)}"
            ${recoveryBlocked ? "disabled" : ""}
          >
            <span>Password</span>
          </button>

          <button
            class="settings-item settings-dashboard-user-action"
            type="button"
            title="New passkey link for ${escAttr(email)}"
            aria-label="New passkey link for ${escAttr(email)}"
            data-dashboard-action="dashboard-user-passkey-link"
            data-dashboard-user-email="${escAttr(email)}"
          >
            <span>Passkey link</span>
          </button>

          ${recoveryAvailable ? `
            <button
              class="settings-item settings-dashboard-user-action"
              type="button"
              title="Restore the previous password for ${escAttr(email)}"
              aria-label="Restore the previous password for ${escAttr(email)}"
              data-dashboard-action="rollback-dashboard-user-password"
              data-dashboard-user-email="${escAttr(email)}"
            >
              <span>Restore</span>
            </button>

            <button
              class="settings-item danger settings-dashboard-user-action"
              type="button"
              title="Finalize the password rotation for ${escAttr(email)}"
              aria-label="Finalize the password rotation for ${escAttr(email)}"
              data-dashboard-action="finalize-dashboard-user-password"
              data-dashboard-user-email="${escAttr(email)}"
            >
              <span>Finalize</span>
            </button>
          ` : ""}

          <button
            class="settings-item settings-dashboard-user-action"
            type="button"
            title="${removeTitle}"
            aria-label="${removeTitle}"
            data-dashboard-action="remove-dashboard-user"
            data-dashboard-user-email="${escAttr(email)}"
            ${removeDisabled ? "disabled" : ""}
          >
            <span>Remove</span>
          </button>
        </div>

        <div class="settings-bluetooth-device-list" data-dashboard-user-services-panel="${escAttr(email)}" hidden>
          ${dashboardServiceSelectsHtml(user?.service_access || {}, `data-dashboard-change="dashboard-user-service" data-dashboard-user-email="${escAttr(email)}"`)}
          <a class="settings-item settings-dashboard-user-action" href="${escAttr(window.dashboardPortalAddUserUrl(user))}" target="_blank" rel="noopener noreferrer">
            <span>Create service accounts</span>
          </a>
        </div>
      </div>
    `;
  }).join("");
}

window.renderDashboardUsers = async function () {
  const list = document.getElementById("dashboardUserList");
  if (!list) return;

  try {
    const data = await listDashboardSecurityUsers();
    const currentEmail = String(
      window.dashboardCurrentUserEmail ||
      window.dashboardCurrentUserEmailFromStatus?.(window.dashboardSecurityStatus || {}) ||
      ""
    ).trim();

    list.innerHTML = renderDashboardUserRows(data.dashboard_users || [], currentEmail);
  } catch (err) {
    list.innerHTML = `<div class="settings-note">${esc(err?.message || "Failed to load dashboard users")}</div>`;
  }
};

function renderDashboardSessionRows(sessions = []) {
  if (!sessions.length) {
    return `<div class="settings-note">No dashboard sessions found.</div>`;
  }

  const orderedSessions = [...sessions].sort((a, b) => {
    const currentDelta =
      Number(Boolean(b?.current)) -
      Number(Boolean(a?.current));

    if (currentDelta) return currentDelta;

    return (
      Number(b?.last_seen_at || 0) -
      Number(a?.last_seen_at || 0)
    );
  });

  return orderedSessions.map(session => {
    const current = session?.current === true;
    const username = dashboardSessionText(
      session?.username,
      "Unknown user"
    );
    const sessionRef = String(
      session?.session_ref || ""
    ).trim();
    const browser = dashboardSessionText(
      session?.browser
    );
    const osName = dashboardSessionText(
      session?.os
    );
    const device = dashboardSessionText(
      session?.device
    );
    const clientKind = dashboardSessionText(
      session?.client_kind
    ).replaceAll("_", " ");

    return `
      <div class="settings-dashboard-session-row${current ? " current" : ""}">
        <span class="settings-dashboard-session-email">${esc(username)}</span>

        <span class="settings-dashboard-session-meta">
          <span>Client: ${esc(`${browser} · ${osName} · ${device} · ${clientKind}`)}</span>
          <span>Created: ${esc(dashboardSessionDateTime(session?.created_at))}</span>
          <span>Last seen: ${esc(dashboardSessionDateTime(session?.last_seen_at))}</span>
          <span>Expires: ${esc(dashboardSessionDateTime(session?.expires_at))}</span>
          <span>Created IP: ${esc(dashboardSessionText(session?.created_ip))}</span>
          <span>Last seen IP: ${esc(dashboardSessionText(session?.last_seen_ip))}</span>
        </span>

        ${
          current
            ? `<span class="settings-dashboard-session-current">Current</span>`
            : `
              <button
                class="settings-item settings-dashboard-user-action"
                type="button"
                data-dashboard-action="revoke-dashboard-session"
                data-dashboard-session-ref="${escAttr(sessionRef)}"
                ${sessionRef ? "" : "disabled"}
              >
                <span>Sign Out</span>
              </button>
            `
        }
      </div>
    `;
  }).join("");
}

window.renderDashboardSessions = async function () {
  const list = document.getElementById(
    "dashboardSessionList"
  );
  const signOutOthers = document.getElementById(
    "dashboardSignOutOtherSessions"
  );

  if (!list) return;

  try {
    const data = await listDashboardSecuritySessions();
    const sessions = Array.isArray(
      data.dashboard_sessions
    )
      ? data.dashboard_sessions
      : [];

    list.innerHTML = renderDashboardSessionRows(
      sessions
    );

    if (signOutOthers) {
      signOutOthers.disabled = !sessions.some(
        session => session?.current !== true
      );
    }
  } catch (err) {
    list.innerHTML = `
      <div class="settings-note">
        ${esc(err?.message || "Failed to load dashboard sessions")}
      </div>
    `;

    if (signOutOthers) {
      signOutOthers.disabled = true;
    }
  }
};
