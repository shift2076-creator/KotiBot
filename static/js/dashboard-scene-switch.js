/* Settings → Scenes: the automatic Day and Evening switch card. */
(function () {
  const ROWS = [
    { mode: "day", label: "Day", sun: "Sunrise", event: "sunrise", icon: "morning" },
    { mode: "evening", label: "Evening", sun: "Sunset", event: "sunset", icon: "evening" }
  ];
  const state = {
    config: {
      overrideNight: false,
      day: { source: "off", time: "07:00" },
      evening: { source: "off", time: "18:00" }
    },
    sun: {},
    loaded: false,
    error: ""
  };
  let saving = Promise.resolve();

  function apply(data) {
    state.config = { overrideNight: data.overrideNight === true, day: data.day, evening: data.evening };
    state.sun = data.sun || {};
    state.loaded = true;
    state.error = "";
  }

  async function request(options) {
    const res = await window.dashboardFetch("/api/automations/scene-switch", options);
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.ok !== true) throw new Error(data.error || `Request failed (HTTP ${res.status}).`);
    return data;
  }

  function clockText(value) {
    const [hour, minute] = String(value || "").split(":").map(Number);
    if (!Number.isInteger(hour) || !Number.isInteger(minute)) return "";
    return `${hour % 12 || 12}:${String(minute).padStart(2, "0")} ${hour < 12 ? "AM" : "PM"}`;
  }

  function button({ mode, action, value, icon, label, active, disabled }) {
    return `
      <button class="settings-item dashboard-home-light-btn dashboard-home-arming-state-btn ${active ? "active" : ""}"
        type="button" data-dashboard-action="${action}" data-mode="${mode}" data-row="${mode}" data-value="${value}"
        aria-pressed="${active}" ${disabled ? "disabled" : ""}>
        <span class="ui-icon-circle dashboard-home-mode-circle">${window.dashboardIconHtml(icon, "dashboard-home-mode-icon")}</span>
        <span>${label}</span>
      </button>`;
  }

  function detail(row) {
    const item = state.config[row.mode];

    if (item.source === "time") {
      return `<input class="dashboard-scene-switch-time" type="time" required value="${window.escAttr(item.time)}"
        aria-label="${row.label} switch time" data-dashboard-change="set-scene-switch-time" data-row="${row.mode}"
        ${state.loaded ? "" : "disabled"}>`;
    }

    if (item.source === "sun") {
      const today = clockText(state.sun[row.event]);
      return `<span>${today ? `Today ${today}` : `No ${row.event} time yet. Check the weather ZIP code.`}</span>`;
    }

    return "<span>Manual only</span>";
  }

  function line(row) {
    const source = state.config[row.mode].source;
    const choice = (value, icon, label) => button({
      mode: row.mode, action: "set-scene-switch", value, icon, label,
      active: state.loaded && source === value, disabled: !state.loaded
    });
    // Evening keeps an empty fourth cell so both rows line up.
    const override = row.mode !== "day" ? "<span></span>" : button({
      mode: "night", action: "toggle-scene-override", value: "", icon: "bedtime", label: "Override Night",
      active: state.config.overrideNight && source !== "off", disabled: !state.loaded || source === "off"
    });

    return `
      <div class="dashboard-scene-switch-line">
        <span class="dashboard-scene-switch-name">${row.label}</span>
        <div class="dashboard-scene-switch-row dashboard-home-arming-state-tabs">
          ${choice("off", "block", "Off")}${choice("time", "schedule", "Time")}${choice("sun", row.icon, row.sun)}${override}
        </div>
        <div class="dashboard-scene-switch-detail">${detail(row)}</div>
      </div>`;
  }

  function cardBody() {
    return `
      <h2 class="modal-section-title">Automatic switch</h2>
      ${ROWS.map(line).join("")}
      ${state.error ? `<div class="dashboard-scene-switch-error" role="alert">${window.esc(state.error)}</div>` : ""}`;
  }

  function redraw() {
    const card = document.getElementById("dashboardSceneSwitch");
    if (card) card.innerHTML = cardBody();
  }

  window.dashboardSceneSwitchHtml = () =>
    `<section class="modal-section dashboard-scene-switch" id="dashboardSceneSwitch">${cardBody()}</section>`;

  window.loadDashboardSceneSwitch = async function () {
    try {
      await saving;
      apply(await request());
    } catch (error) {
      state.error = `Automatic switch could not be loaded. ${error.message}`;
    }
    redraw();
  };

  // Saves run one at a time, each sending the newest choices.
  function save() {
    redraw();
    saving = saving.then(async () => {
      try {
        apply(await request({
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(state.config)
        }));
      } catch (error) {
        state.error = `Not saved. ${error.message}`;
        try {
          const message = state.error;
          apply(await request());
          state.error = message;
        } catch (reloadError) {
          console.warn("[scene-switch] reload failed", reloadError);
        }
      }
      redraw();
    });
    return saving;
  }

  window.setDashboardSceneSwitch = function (mode, source) {
    state.config[mode] = { ...state.config[mode], source };
    return save();
  };

  window.setDashboardSceneSwitchTime = function (mode, time) {
    if (!time) return saving;
    state.config[mode] = { ...state.config[mode], time };
    return save();
  };

  window.toggleDashboardSceneOverride = function () {
    state.config.overrideNight = !state.config.overrideNight;
    return save();
  };
})();
