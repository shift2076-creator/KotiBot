// Android Sync: one grid of apps. Tapping an app shows its version picker and, per phone,
// Sync, Enable/Disable and Rename. The grid is built once so its space is held and its
// icons never reload; only the text under each icon and the rows below change.
(function () {
  const APPS = [
    { key: "home", name: "KotiBot Monitor", icon: "kotibot", own: true },
    { key: "key", name: "KotiBot Key", icon: "kotibot", own: true },
    { key: "android", name: "Bitwarden", icon: "bitwarden" },
    { key: "fdroid", name: "F-Droid", icon: "fdroid" },
    { key: "adaway", name: "AdAway", icon: "adaway" },
    { key: "jellyfin", name: "Jellyfin", icon: "jellyfin" },
    { key: "organicmaps", name: "Organic Maps", icon: "organicmaps" },
    { key: "vibrdrome", name: "Vibrdrome", icon: "vibrdrome" }
  ];

  let data = null;
  let selected = "";
  let renaming = "";
  let ready = false;

  const byId = id => document.getElementById(id);
  const ownApk = app => dashboardLatestApk(app.key);
  const apkUrl = apk => String(apk?.url || apk?.download_url || "").trim();
  const clientRow = key => data?.clients.find(row => row.key === key);

  function summary(app) {
    if (app.own) {
      const apk = ownApk(app);
      if (!apkUrl(apk)) return "No APK on server";
      return String(apk.version || "").trim() || "Available";
    }

    const row = clientRow(app.key);
    if (!row) return " ";
    return row.available ? row.current : row.status;
  }

  function tileHtml(app) {
    return `
      <button class="dashboard-home-jukebox-item" type="button" data-dashboard-action="android-sync-select" data-app="${app.key}" aria-pressed="false">
        <span class="dashboard-home-jukebox-cover"><span class="android-sync-art" data-mark="${app.icon}" aria-hidden="true"></span></span>
        <span class="dashboard-home-jukebox-name">${esc(app.name)}</span>
        <span class="dashboard-home-jukebox-by"> </span>
      </button>`;
  }

  function ownRows(app) {
    const apk = ownApk(app);
    const href = apkUrl(apk);
    const download = href ? `<a class="settings-item settings-dashboard-user-action" href="${escAttr(href)}"><span>Download</span></a>` : "";

    return dashboardPivaultRow(app.name, href ? `Newest ${summary(app)}` : "No APK on the server", download);
  }

  function versionRow(app) {
    const row = clientRow(app.key);
    if (!row) return "";

    // Every phone's entry carries the same local copies and the same chosen one.
    const any = data.devices.flatMap(device => device.apps).find(entry => entry.client === app.key);
    const picker = any && any.versions.length
      ? `<select id="dashboardDeviceVersion-${app.key}" class="form-input settings-input" aria-label="${escAttr(app.name)} version">
           ${any.pinned ? "" : '<option value="" disabled selected>Choose</option>'}
           ${any.versions.map(v => `<option value="${escAttr(v.id)}"${v.id === any.pinned ? " selected" : ""}>${esc(v.version)}</option>`).join("")}
         </select>
         ${dashboardPivaultAction("Use", "pivault-device-version", { client: app.key })}`
      : "";

    return dashboardPivaultRow(app.name, `Offered ${row.current} · Newest ${row.latest} · ${row.status}`, picker);
  }

  function renameRow(device) {
    return `
      <div class="settings-bluetooth-device-row">
        <input id="dashboardDeviceName-${escAttr(device.id)}" class="form-input settings-input" type="text" maxlength="80" value="${escAttr(device.name)}" aria-label="Phone name" autocomplete="off" />
        <span class="settings-bluetooth-device-actions">${dashboardPivaultAction("Save", "pivault-device-rename", { "device-id": device.id })}</span>
      </div>`;
  }

  function phoneRow(device, app) {
    const entry = device.apps.find(item => item.client === app.key);
    if (!entry) return "";
    if (renaming === device.id) return renameRow(device);

    const state = entry.state === "enabled" ? "Synced" : (entry.state === "error" ? "Install failed" : "Not synced");
    const meta = [
      state,
      entry.on_phone ? `On phone ${entry.on_phone}` : "",
      `Android ${device.android_release || "unknown"}`,
      `Last seen ${device.last_seen ? new Date(device.last_seen).toLocaleDateString() : "never"}`
    ].filter(Boolean).join(" · ");
    const sync = `<button class="settings-item settings-dashboard-user-action" type="button" data-dashboard-action="pivault-device-sync" data-client="${app.key}"${ready ? "" : " disabled"}><span>${entry.state === "error" ? "Retry" : "Sync"}</span></button>`;

    return dashboardPivaultRow(device.name, meta,
      dashboardPivaultAction("Rename", "android-sync-rename", { "device-id": device.id })
      + sync
      + dashboardPivaultAction(entry.enabled ? "Disable" : "Enable", "pivault-device-toggle", { "device-id": device.id, client: app.key, enabled: entry.enabled ? "0" : "1" }));
  }

  function detailHtml() {
    const app = APPS.find(item => item.key === selected);
    if (!app) return "";
    if (app.own) return ownRows(app);
    if (!data) return "";

    const phones = data.devices.length
      ? data.devices.map(device => phoneRow(device, app)).join("")
      : dashboardPivaultRow("No phones yet", "Plug a phone into the sync computer and run the helper.");

    return versionRow(app) + phones;
  }

  function paint() {
    const grid = byId("dashboardDevicesApps");
    const detail = byId("dashboardDevicesApp");
    if (!grid || !detail) return;

    if (!grid.firstElementChild) grid.innerHTML = APPS.map(tileHtml).join("");

    for (const app of APPS) {
      const tile = grid.querySelector(`[data-app="${app.key}"]`);
      const line = tile.querySelector(".dashboard-home-jukebox-by");
      const text = summary(app);

      tile.setAttribute("aria-pressed", String(app.key === selected));
      if (line.textContent !== text) line.textContent = text;
    }

    const html = detailHtml();
    if (html === detail.androidSyncHtml) return;

    const appeared = !detail.androidSyncHtml && html;
    detail.innerHTML = html;
    detail.androidSyncHtml = html;
    detail.hidden = !html;
    if (appeared) window.dashboardFadeIn?.(detail);
  }

  window.dashboardAndroidSync = {
    show(reply) {
      data = reply;
      paint();
    },
    open() {
      selected = "";
      renaming = "";
      ready = false;
      paint();
    },
    helperReady(value) {
      ready = Boolean(value);
      paint();
    },
    select(key) {
      selected = selected === key ? "" : key;
      renaming = "";
      paint();
    },
    rename(id) {
      renaming = id;
      paint();
      byId(`dashboardDeviceName-${id}`)?.focus();
    },
    renamed() {
      renaming = "";
    }
  };

  // The KotiBot APK list arrives on its own request.
  window.syncDashboardOwnApps = paint;
})();
