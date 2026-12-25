// The Videos page (Settings, Videos): the catalog with uploads, duplicates and Jellyfin folders, and a Security
// view of camera recordings. It talks only to KotiBot's /api/videos routes. File, folder and camera names are
// untrusted, so every node is built with textContent. The page lives in #sectionVideos; while it is open,
// body[data-videos-open] hides the dashboard's other sections, and any dashboard navigation closes it.
(function () {
  const API = "/api/videos";
  const LIMIT = 200;
  const FOLDER_KEY = "kotibot.videos.folder";
  const REFRESH_KEY = "kotibot.videos.refresh";
  const POLL_MS = 3000;
  const ACCEPT = [".mp4", ".mkv", ".avi", ".mov", ".webm", ".m4v"];
  const ERRORS = {
    admin_required: "Only an Admin can do that.",
    bad_chunk: "The upload was refused.",
    delete_failed: "The file could not be deleted.",
    file_empty: "The file is empty.",
    file_exists: "A file with this name is already there.",
    file_type_not_supported: "This file type is not supported.",
    folder_exists: "Jellyfin already has a folder with this name.",
    folder_name_invalid: "Use letters, numbers, spaces, dots, dashes or brackets.",
    folder_not_writable: "KotiBot cannot write to that folder.",
    folders_not_set_up: "New folders are not set up on this server.",
    jellyfin_key_missing: "KotiBot has no Jellyfin API key.",
    jellyfin_unavailable: "Jellyfin did not answer.",
    not_enough_space: "Not enough free space.",
    not_your_upload: "Only an Admin can delete this video.",
    skip_list_not_writable: "Not deleted: the nightly job could not be told to skip it.",
    too_many_uploads: "Too many uploads at once.",
    video_not_found: "That video is no longer there.",
    syncthing_unavailable: "Syncthing did not answer.",
    bad_device: "That is not a Syncthing device ID.",
    bad_device_name: "That computer name is not allowed.",
    device_not_accepted: "Accept that computer first.",
    folder_not_shared: "That folder cannot be shared.",
    folder_not_found: "That folder is no longer there."
  };

  // "Save to" remembers the last pick in this browser.
  function savedFolder() {
    try { return window.localStorage.getItem(FOLDER_KEY) || ""; } catch (error) { return ""; }
  }

  // "Refresh metadata" starts on and remembers the last pick in this browser.
  function savedRefresh() {
    try { return window.localStorage.getItem(REFRESH_KEY) !== "off"; } catch (error) { return true; }
  }

  const state = {
    refresh: savedRefresh(), view: "theater", filter: "all", query: "", folder: savedFolder(), camera: "", limit: LIMIT,
    catalog: null, dupes: null, recordings: null, adding: false, kind: "movies", menu: false, sync: null
  };
  const PARALLEL = 3;
  const queue = [];
  let root = null;
  let ui = {};
  let sending = 0;
  let pollTimer = null;
  let syncTimer = null;

  const isOpen = () => document.body.dataset.videosOpen === "1";

  function node(tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  }

  function icon(name) {
    const holder = document.createElement("template");
    holder.innerHTML = window.dashboardIconHtml(name);
    return holder.content.firstElementChild;
  }

  function button(className, label, onClick, iconName) {
    const element = node("button", className);
    element.type = "button";
    if (iconName) element.append(icon(iconName));
    if (label) element.append(node("span", "", label));
    element.addEventListener("click", onClick);
    return element;
  }

  function circle(iconName, label, onClick) {
    const element = button("videos-circle", "", onClick, iconName);
    element.setAttribute("aria-label", label);
    element.title = label;
    return element;
  }

  function card(iconName, title) {
    const section = node("section", "videos-card");
    const head = node("div", "videos-head");
    const body = node("div", "videos-body");
    head.append(icon(iconName), node("h2", "", title));
    section.append(head, body);
    return { section, head, body };
  }

  function size(bytes) {
    const gigabytes = bytes / 1e9;
    if (gigabytes >= 1) return `${gigabytes.toFixed(gigabytes < 10 ? 1 : 0)} GB`;
    return `${Math.max(1, Math.round(bytes / 1e6))} MB`;
  }

  function dayName(seconds) {
    const date = new Date(seconds * 1000);
    const days = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(date).setHours(0, 0, 0, 0)) / 86400000);
    if (days === 0) return "Today";
    if (days === 1) return "Yesterday";
    return date.toLocaleDateString(undefined, { weekday: "long", month: "long", day: "numeric" });
  }

  function addedName(seconds) {
    const name = dayName(seconds);
    return name === "Today" || name === "Yesterday"
      ? name
      : new Date(seconds * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  }

  async function api(path, options = {}) {
    let response;

    try {
      response = await fetch(API + path, { credentials: "same-origin", cache: "no-store", ...options });
    } catch (error) {
      throw new Error("KotiBot did not answer.");
    }

    let data = null;
    try { data = await response.json(); } catch (error) { data = null; }

    if (!response.ok || !data || data.ok !== true) {
      throw new Error(ERRORS[data?.error] || "That did not work.");
    }

    return data;
  }

  const json = (method, body) => ({
    method, headers: { "Content-Type": "application/json" }, body: JSON.stringify(body)
  });

  // -- dialogs --------------------------------------------------------------

  async function dialog(title, fill) {
    await window.loadDashboardModalStyles?.();
    document.getElementById("videosModal")?.remove();

    const modal = node("div", "modal");
    const shell = node("div", "modal-shell");
    const head = node("div", "modal-head");
    const body = node("div", "modal-body");
    const section = node("div", "modal-section");
    const close = () => {
      modal.remove();
      document.body.classList.remove("modal-open");
    };
    const closeButton = button("modal-close", "", close, "close");

    modal.id = "videosModal";
    shell.setAttribute("role", "dialog");
    shell.setAttribute("aria-modal", "true");
    shell.setAttribute("aria-label", title);
    closeButton.setAttribute("aria-label", "Close");
    head.append(node("h1", "modal-title", title), closeButton);
    body.append(section);
    shell.append(head, body);
    modal.append(shell);
    fill(section, close);
    document.body.append(modal);
    document.body.classList.add("modal-open");
  }

  function confirmRemoval({ title, name, detail, warning, action, run }) {
    dialog(title, (section, close) => {
      const message = node("p", "", warning);
      const confirm = button("settings-item danger", action, async () => {
        confirm.disabled = true;

        try {
          await run();
          close();
        } catch (error) {
          message.textContent = error.message;
          confirm.disabled = false;
        }
      });
      const what = node("p");
      what.append(node("b", "", name), node("br"), node("span", "", detail));
      section.append(what, message, confirm, button("settings-item", "Cancel", close));
    });
  }

  function play(recording) {
    dialog(recording.zone, section => {
      const video = node("video", "videos-player");
      video.controls = true;
      video.autoplay = true;
      video.playsInline = true;
      video.src = recording.url;
      section.append(video);
    });
  }

  // -- loading --------------------------------------------------------------

  async function loadCatalog() {
    try {
      state.catalog = await api("");
      ui.message.textContent = "";
    } catch (error) {
      ui.message.textContent = error.message;
    }

    const folders = state.catalog?.folders || [];
    if (!folders.some(folder => folder.id === state.folder)) state.folder = folders[0]?.id || "";
    renderTheater();
  }

  async function loadDuplicates() {
    clearTimeout(pollTimer);

    try {
      state.dupes = await api("/duplicates");
    } catch (error) {
      state.dupes = null;
    }

    if (state.view !== "theater") return;
    renderList();

    if (state.dupes?.pending && isOpen()) pollTimer = setTimeout(loadDuplicates, POLL_MS);
  }

  async function loadRecordings() {
    try {
      state.recordings = await api("/recordings");
      ui.message.textContent = "";
    } catch (error) {
      ui.message.textContent = error.message;
    }

    renderSecurity();
  }

  const refreshTheater = () => loadCatalog().then(loadDuplicates);

  // -- uploads --------------------------------------------------------------

  function addFiles(files) {
    const folder = state.catalog?.folders.find(item => item.id === state.folder);
    if (!folder) return;

    for (const file of files) {
      const supported = ACCEPT.some(suffix => file.name.toLowerCase().endsWith(suffix));
      queue.push({ file, folder: folder.id, refresh: state.refresh, percent: 0, status: supported ? "Waiting" : "Not a video", done: !supported });
    }

    renderQueue();
    runQueue();
  }

  async function sendFile(item) {
    const upload = await api("/uploads", json("POST", { folder: item.folder, name: item.file.name, size: item.file.size, refresh: item.refresh }));
    item.id = upload.id;

    for (let offset = 0; offset < item.file.size; offset += upload.chunk) {
      if (item.cancelled) {
        await api(`/uploads/${upload.id}`, { method: "DELETE" });
        return;
      }

      await api(`/uploads/${upload.id}?offset=${offset}`, {
        method: "PUT",
        headers: { "Content-Type": "application/octet-stream" },
        body: item.file.slice(offset, offset + upload.chunk)
      });
      item.percent = Math.min(100, Math.round((offset + upload.chunk) / item.file.size * 100));
      item.status = `${item.percent}%`;
      renderQueue();
    }
  }

  // Up to PARALLEL files go at once (the server allows 4 per person; one is left free for a second tab).
  async function sendQueued(item) {
    try {
      await sendFile(item);
      item.status = item.cancelled ? "Cancelled" : "Added";
    } catch (error) {
      item.status = error.message;
      if (item.id) api(`/uploads/${item.id}`, { method: "DELETE" }).catch(() => {});
    }

    item.done = true;
    renderQueue();
    if (isOpen() && state.view === "theater") await refreshTheater();
  }

  function runQueue() {
    let item;

    while (sending < PARALLEL && (item = queue.find(entry => !entry.done && !entry.started))) {
      item.started = true;
      sending += 1;
      sendQueued(item).finally(() => {
        sending -= 1;
        runQueue();
      });
    }
  }

  function renderQueue() {
    if (!ui.queue) return;

    // Show the file being sent and the ones after it, so a long batch never hides what is happening now.
    const next = queue.findIndex(entry => !entry.done);
    const first = next < 0 ? Math.max(0, queue.length - 8) : next;
    const finished = queue.filter(entry => entry.done).length;
    const summary = queue.length > 8
      ? [node("div", "videos-muted", `${finished} of ${queue.length} done`)]
      : [];

    ui.queue.replaceChildren(...summary, ...queue.slice(first, first + 8).map(item => {
      const row = node("div", "videos-upload");
      const line = node("div", "videos-upload-line");
      const bar = node("div", "videos-bar");
      const fill = node("i");
      fill.style.inlineSize = `${item.percent}%`;
      bar.append(fill);
      line.append(node("span", "videos-upload-name", item.file.name), node("span", "videos-muted", item.status));

      if (!item.done) {
        line.append(circle("close", "Cancel upload", () => {
          item.cancelled = true;
          if (item.status === "Waiting") {
            item.done = true;
            item.status = "Cancelled";
          }
          renderQueue();
        }));
      }

      row.append(line, bar);
      return row;
    }));
  }

  // -- naming -----------------------------------------------------------------

  const NAMES = [
    ["Title (Year).mkv", "Film"],
    ["Title (Year) - part a.mkv", "Split disc"],
    ["Title (Year)-extra.mkv", "Extra"]
  ];
  const MORE_EXTRAS = [
    ["Title (Year)-behindthescenes.mkv", "Behind the scenes"],
    ["Title (Year)-deleted.mkv", "Deleted scene"],
    ["Title (Year)-deletedscene.mkv", "Deleted scene"],
    ["Title (Year)-featurette.mkv", "Featurette"],
    ["Title (Year)-interview.mkv", "Interview"],
    ["Title (Year)-scene.mkv", "Scene"],
    ["Title (Year)-clip.mkv", "Clip"],
    ["Title (Year)-short.mkv", "Short"],
    ["Title (Year)-trailer.mkv", "Trailer"],
    ["Title (Year)-sample.mkv", "Sample"],
    ["Title (Year)-other.mkv", "Other"]
  ];

  function nameRow(pattern, kind) {
    const row = node("div", "videos-option");

    row.append(node("span", "", pattern), node("span", "videos-muted", kind));
    return row;
  }

  // The popup opens with the common names; "More extras" shows the rest under the Extra row, all left-aligned.
  function openNaming() {
    dialog("Video naming for metadata", section => {
      const more = node("div", "videos-names-more");
      const toggle = node("button", "service-button");
      const head = node("div", "videos-option");
      const chevron = icon("koti-fa-chevron-down");

      section.classList.add("videos-names");
      more.hidden = true;
      more.append(...MORE_EXTRAS.map(([pattern, kind]) => nameRow(pattern, kind)));
      toggle.type = "button";
      toggle.setAttribute("aria-expanded", "false");
      toggle.setAttribute("aria-label", "Show more extras");
      toggle.append(chevron);
      toggle.addEventListener("click", () => {
        more.hidden = !more.hidden;
        toggle.setAttribute("aria-expanded", String(!more.hidden));
        toggle.setAttribute("aria-label", more.hidden ? "Show more extras" : "Hide more extras");
        chevron.className = `koti-icon koti-fa-chevron-${more.hidden ? "down" : "up"}`;
      });
      head.append(node("span", "", "More extras"), toggle);
      section.append(...NAMES.map(([pattern, kind]) => nameRow(pattern, kind)), head, more);
    });
  }

  // -- Theater view ---------------------------------------------------------

  function buildTheater() {
    const win = node("section", "videos-card");
    const head = node("div", "videos-head");
    const body = node("div", "videos-body");
    const input = node("input");
    const search = node("input", "videos-search");
    const searchRow = node("div", "videos-pills");

    // One window across the page; the whole window takes dropped files.
    win.style.gridColumn = "1 / -1";
    win.style.overflow = "hidden";
    input.type = "file";
    input.multiple = true;
    input.accept = ACCEPT.join(",");
    input.hidden = true;
    input.addEventListener("change", () => {
      addFiles(Array.from(input.files));
      input.value = "";
    });
    win.addEventListener("dragover", event => {
      event.preventDefault();
      win.classList.add("is-over");
    });
    win.addEventListener("dragleave", event => {
      if (!win.contains(event.relatedTarget)) win.classList.remove("is-over");
    });
    win.addEventListener("drop", event => {
      event.preventDefault();
      win.classList.remove("is-over");
      addFiles(Array.from(event.dataTransfer?.files || []));
    });

    ui.pick = button("videos-pill videos-pill-path", "", () => {
      state.menu = !state.menu;
      renderMenu();
    });
    ui.pick.setAttribute("aria-haspopup", "true");
    const upload = button("videos-pill", "Upload videos", () => input.click());

    upload.setAttribute("aria-pressed", "true");
    head.append(ui.pick, upload, input,
      circle("koti-fa-circle-info", "Video naming for metadata", openNaming));

    ui.menu = node("div", "videos-names-more");
    ui.menu.hidden = true;
    ui.queue = node("div", "videos-queue");
    const refresh = node("button", "service-switch");

    refresh.type = "button";
    refresh.setAttribute("role", "switch");
    refresh.setAttribute("aria-label", "Refresh metadata");
    refresh.setAttribute("aria-checked", String(state.refresh));
    refresh.append(node("span"));
    refresh.addEventListener("click", () => {
      state.refresh = !state.refresh;
      refresh.setAttribute("aria-checked", String(state.refresh));
      try { window.localStorage.setItem(REFRESH_KEY, state.refresh ? "on" : "off"); } catch (error) { /* not remembered */ }
    });
    const option = node("div", "videos-option");
    const tile = (title, note, extra) => {
      const text = node("span", "videos-pill-label");
      text.append(node("b", "", title), node("span", "videos-muted", note));
      return text;
    };
    option.append(tile("Refresh metadata", "After each upload"), refresh);

    // Sync to folder (Admin): one row, its status, and a button for the Syncthing steps.
    ui.syncOption = node("div", "videos-option");
    ui.syncOption.hidden = true;
    ui.syncStatus = node("span", "videos-muted");
    const syncText = node("span", "videos-pill-label");
    syncText.append(node("b", "", "Sync to folder"), ui.syncStatus);
    ui.syncOption.append(syncText, button("videos-pill", "Set up", openSync));
    const options = node("div", "videos-pills");

    options.style.cssText = "display:grid;grid-template-columns:repeat(2,minmax(0,1fr))";
    for (const tileNode of [option, ui.syncOption]) {
      tileNode.style.cssText = "background:var(--item-bg);border-radius:var(--inner-space);padding:.75rem 1rem";
    }
    options.append(option, ui.syncOption);
    body.append(ui.menu, options, ui.queue);

    search.type = "search";
    search.placeholder = "Search titles, years, files";
    search.setAttribute("aria-label", "Search videos");
    search.value = state.query;
    search.addEventListener("input", () => {
      state.query = search.value;
      state.limit = LIMIT;
      renderList();
    });
    search.style.flex = "1";
    searchRow.style.flexWrap = "nowrap";
    searchRow.append(icon("koti-fa-magnifying-glass"), search);
    ui.filters = node("div", "videos-filters");
    ui.list = node("div", "videos-list");
    ui.list.append(node("p", "videos-muted", "Loading…"));
    ui.band = node("div", "videos-body videos-band");
    ui.band.style.setProperty("--cover-inset", "var(--outer-space)");
    ui.band.append(searchRow, ui.filters, ui.list);

    win.append(head, body, ui.band);
    root.append(win);
    renderQueue();
  }

  const pickLabel = folder => {
    const label = node("span", "videos-pill-label");
    const name = node("span", "", folder ? folder.name : "No folder");

    name.style.cssText = "font-size:1.25rem;font-weight:var(--dashboard-title-weight)";
    label.append(name, node("span", "videos-pill-sub", folder?.path || ""));
    return label;
  };

  function renderTheater() {
    if (state.view !== "theater" || !state.catalog) return;

    const current = state.catalog.folders.find(folder => folder.id === state.folder);

    ui.pick.replaceChildren(icon("koti-fa-folder"), pickLabel(current), icon("koti-fa-chevron-down"));
    renderMenu();
    renderSyncStatus();
    renderList();
  }

  // The title is a menu: pick another video folder, or add one (Admin, with a Jellyfin key).
  function renderMenu() {
    if (!ui.menu || !state.catalog) return;

    ui.menu.hidden = !state.menu;
    ui.pick.setAttribute("aria-expanded", String(state.menu));
    if (!state.menu) return;

    const editing = state.catalog.folder_editing;
    const rows = state.catalog.folders.map(folder => {
      const row = node("div", "videos-option");
      const pick = button("videos-pill videos-pill-path", "", () => {
        state.folder = folder.id;
        state.menu = false;
        try { window.localStorage.setItem(FOLDER_KEY, folder.id); } catch (error) { /* not remembered */ }
        state.sync = null;
        renderTheater();
        loadSyncthing();
      }, "koti-fa-folder");

      pick.append(pickLabel(folder));
      pick.setAttribute("aria-pressed", String(folder.id === state.folder));
      row.append(pick, node("span", "videos-muted", `${folder.count} ${folder.count === 1 ? "video" : "videos"}`));

      if (folder.removable && editing) {
        row.append(circle("close", `Remove ${folder.name}`, () => confirmRemoval({
          title: "Remove folder?", name: folder.name, detail: folder.path,
          warning: "Jellyfin stops showing it. The files are kept.", action: "Remove folder",
          run: async () => {
            await api(`/folders/${folder.id}`, { method: "DELETE" });
            await refreshTheater();
          }
        })));
      }

      return row;
    });
    const extra = [];

    if (editing) {
      extra.push(button("videos-pill", "Add directory", () => {
        state.adding = !state.adding;
        renderMenu();
      }, "koti-fa-plus"));
      if (state.adding) extra.push(ui.menu.querySelector(".videos-folder-form") || folderForm());
    } else if (state.catalog.admin) {
      extra.push(node("p", "videos-muted", "Adding folders needs a Jellyfin API key."));
    }

    ui.menu.replaceChildren(...rows, ...extra);
  }

  // -- sync to folder (Admin) -----------------------------------------------
  // Syncthing does the copying; KotiBot sets it up and shows how it is going (/api/videos/syncthing).

  async function loadSyncthing() {
    clearTimeout(syncTimer);
    if (state.view !== "theater" || !state.catalog?.admin || !state.folder) return;

    try {
      state.sync = (await api(`/syncthing?folder=${encodeURIComponent(state.folder)}`)).syncthing;
    } catch (error) {
      state.sync = null;
    }

    renderSyncStatus();
    renderSync();
    if (ui.syncBody?.isConnected) syncTimer = setTimeout(loadSyncthing, 5000);
  }

  function renderSyncStatus() {
    if (!ui.syncOption) return;

    const admin = Boolean(state.catalog?.admin);
    const folder = state.sync?.folder;
    ui.syncOption.hidden = !admin;
    ui.syncStatus.textContent = !state.sync?.ready ? "Not set up"
      : !folder?.linked ? "Not linked"
      : folder.needFiles ? `${folder.needFiles} ${folder.needFiles === 1 ? "file" : "files"} left` : "In sync";
  }

  async function syncAct(work) {
    try {
      await work();
      ui.message.textContent = "";
    } catch (error) {
      ui.message.textContent = error.message;
    }

    await loadSyncthing();
  }

  function renderSync() {
    if (!ui.syncBody?.isConnected) return;

    const info = state.sync;
    const rows = [];

    if (!info?.ready) {
      rows.push(node("p", "videos-muted", "Syncthing is not set up on this server."));
      ui.syncBody.replaceChildren(...rows);
      return;
    }

    const folder = info.folder;
    const mine = node("div", "videos-option");
    const copy = button("videos-pill", "Copy", async () => {
      try { await navigator.clipboard.writeText(info.deviceID); copy.querySelector("span").textContent = "Copied"; }
      catch (error) { ui.message.textContent = "Select the ID and copy it by hand."; }
    });
    mine.append(node("span", "videos-muted", info.deviceID), copy);
    rows.push(node("b", "", "This server's ID"), mine);

    for (const device of info.pending) {
      const row = node("div", "videos-option");
      row.append(node("span", "", device.name || device.id),
        button("videos-pill", "Accept", () => syncAct(() => api("/syncthing/devices", json("POST", { id: device.id, name: device.name })))));
      rows.push(row);
    }

    for (const device of info.devices) {
      const row = node("div", "videos-option");
      const shared = folder.linked && folder.devices.includes(device.id);
      row.append(node("span", "", device.name || device.id),
        node("span", "videos-muted", device.connected ? "Connected" : "Not connected"));

      if (!folder.linked) {
        row.append(button("videos-pill", "Share this folder", () => syncAct(
          () => api(`/syncthing/folders/${state.folder}`, json("POST", { device: device.id })))));
      } else if (shared) {
        row.append(node("span", "videos-keep", "Sharing"));
      }

      rows.push(row);
    }

    if (folder.linked) {
      const line = node("div", "videos-option");
      line.append(node("span", "", folder.state ? `${folder.state[0].toUpperCase()}${folder.state.slice(1)}` : "Waiting"),
        node("span", "videos-muted", folder.needFiles ? `${folder.needFiles} files, ${size(folder.needBytes || 0)} left` : "Up to date"),
        button("videos-pill", "Stop syncing", () => syncAct(() => api(`/syncthing/folders/${state.folder}`, { method: "DELETE" }))));
      rows.push(line);
    }

    rows.push(node("p", "videos-muted", "On the other computer: accept the folder, then set File Versioning to Trash Can."));
    ui.syncBody.replaceChildren(...rows);
  }

  function openSync() {
    dialog("Sync to folder", section => {
      section.classList.add("videos-names");
      ui.syncBody = section;
      renderSync();
    });
    loadSyncthing();
  }

  function folderForm() {
    const form = node("form", "videos-folder-form");
    const name = node("input", "videos-search");
    const types = node("div", "videos-pills");
    const message = node("p", "videos-muted");

    name.placeholder = "Folder name";
    name.maxLength = 60;
    name.required = true;
    name.setAttribute("aria-label", "Folder name");

    for (const [kind, label] of [["movies", "Movies"], ["homevideos", "Home videos"]]) {
      const pill = button("videos-pill", label, () => {
        state.kind = kind;
        for (const other of types.children) other.setAttribute("aria-pressed", String(other === pill));
      });
      pill.setAttribute("aria-pressed", String(state.kind === kind));
      types.append(pill);
    }

    const submit = node("button", "videos-pill", "Add folder");
    submit.type = "submit";
    form.append(name, types, submit, message);
    form.addEventListener("submit", async event => {
      event.preventDefault();
      submit.disabled = true;

      try {
        await api("/folders", json("POST", { name: name.value, type: state.kind }));
        state.adding = false;
        state.menu = false;
        await refreshTheater();
      } catch (error) {
        message.textContent = error.message;
        submit.disabled = false;
      }
    });
    return form;
  }

  function videoRow(video, { duplicate = false, keep = false } = {}) {
    const row = node("div", "videos-row");
    const art = node("span", "videos-art");
    const name = node("div", "videos-name");
    const detail = duplicate ? video.folder : [video.year, state.catalog.folders.length > 1 ? video.folder : ""]
      .filter(Boolean).join(" · ");

    art.append(icon("koti-fa-clapperboard"));
    name.append(node("b", "", duplicate ? video.file : video.title), node("span", "videos-muted", detail));
    row.append(art, name, node("span", "videos-size", size(video.size)),
      node("span", "videos-res", video.height ? `${video.height}p` : "—"),
      node("span", keep ? "videos-keep" : "videos-muted videos-when", keep ? "Keep" : addedName(video.added)));

    if (video.can_delete) {
      row.append(circle("delete", `Delete ${video.file}`, () => confirmRemoval({
        title: "Delete video?", name: video.file, detail: `${size(video.size)} · ${video.folder}`,
        warning: "This removes the file for everyone and cannot be undone.", action: "Delete video",
        run: async () => {
          await api(`/${video.id}`, { method: "DELETE" });
          await refreshTheater();
        }
      })));
    } else {
      row.append(node("span", "videos-circle-space"));
    }

    return row;
  }

  function matches(text) {
    const words = state.query.toLowerCase().split(/\s+/).filter(Boolean);
    const haystack = text.toLowerCase();
    return words.every(word => haystack.includes(word));
  }

  const videoText = video => `${video.title} ${video.year || ""} ${video.file} ${video.folder}`;

  function more(total, render) {
    return total > state.limit
      ? [button("videos-pill", "Show more", () => {
        state.limit += LIMIT;
        render();
      })]
      : [];
  }

  function renderList() {
    if (state.view !== "theater" || !state.catalog) return;

    const { videos, used, free } = state.catalog;
    const groups = state.dupes?.groups || [];
    const byId = new Map(videos.map(video => [video.id, video]));
    const filters = [["all", `All ${videos.length}`], ["dupes", `Duplicates ${groups.length}`]].map(([key, label]) => {
      const pill = button("videos-pill", label, () => {
        state.filter = key;
        renderList();
        if (key === "dupes") loadDuplicates();
      });
      pill.setAttribute("aria-pressed", String(state.filter === key));
      return pill;
    });
    const summary = state.filter === "dupes"
      ? (state.dupes?.pending ? "Comparing files…" : `${size(state.dupes?.wasted || 0)} in identical copies`)
      : `${size(used)} used${free === null ? "" : ` · ${size(free)} free`}`;
    ui.filters.replaceChildren(...filters, node("span", "videos-muted videos-summary", summary));

    if (state.filter === "dupes") {
      const found = groups.map(group => {
        const members = group.ids.map(id => byId.get(id)).filter(Boolean);
        if (members.length < 2 || !members.some(video => matches(videoText(video)))) return null;

        const box = node("div", "videos-group");
        const head = node("div", "videos-group-head");
        const identical = group.kind === "identical";
        const first = members.find(video => video.year) || members[0];
        head.append(node("b", "", first.year ? `${first.title} (${first.year})` : first.title),
          node("span", identical ? "videos-tag videos-keep" : "videos-tag videos-warn",
            identical ? "Identical files" : "Same title, check first"));
        box.append(head, ...members.map(video => videoRow(video, { duplicate: true, keep: video.id === group.keep })));
        return box;
      }).filter(Boolean);

      ui.list.replaceChildren(...(found.length ? found : [node("p", "videos-muted", "No duplicates found.")]));
      return;
    }

    const shown = videos.filter(video => matches(videoText(video)));
    const rows = shown.slice(0, state.limit).map(video => videoRow(video));
    ui.list.replaceChildren(...(rows.length ? rows : [node("p", "videos-muted", "No videos found.")]),
      ...more(shown.length, renderList));
  }

  // -- Security view --------------------------------------------------------

  function buildSecurity() {
    const column = node("div", "videos-column");
    const cameras = card("videocam", "Cameras");
    const list = card("videocam", "Recordings");
    const search = node("input", "videos-search");

    search.type = "search";
    search.placeholder = "Search camera, zone, date";
    search.setAttribute("aria-label", "Search recordings");
    search.addEventListener("input", () => {
      state.query = search.value;
      state.limit = LIMIT;
      renderSecurity();
    });
    list.head.append(search);
    ui.cameras = cameras.body;
    ui.list = list.body;
    ui.list.append(node("p", "videos-muted", "Loading…"));
    column.append(cameras.section);
    root.append(column, list.section);
  }

  function renderSecurity() {
    if (state.view !== "security" || !state.recordings) return;

    const { recordings, used, admin } = state.recordings;
    const zones = [...new Set(recordings.map(item => item.zone))].sort();
    if (state.camera && !zones.includes(state.camera)) state.camera = "";

    const pills = node("div", "videos-pills");
    for (const [value, label] of [["", "All cameras"], ...zones.map(zone => [zone, zone])]) {
      const pill = button("videos-pill", label, () => {
        state.camera = value;
        state.limit = LIMIT;
        renderSecurity();
      });
      pill.setAttribute("aria-pressed", String(state.camera === value));
      pills.append(pill);
    }
    ui.cameras.replaceChildren(pills,
      node("p", "videos-muted", `${recordings.length} ${recordings.length === 1 ? "recording" : "recordings"} · ${size(used)} used`));

    const shown = recordings.filter(item => (!state.camera || item.zone === state.camera)
      && matches(`${item.zone} ${item.camera} ${dayName(item.when)} ${new Date(item.when * 1000).toLocaleDateString()}`));
    const rows = [];
    let day = "";

    for (const item of shown.slice(0, state.limit)) {
      if (dayName(item.when) !== day) {
        day = dayName(item.when);
        rows.push(node("h3", "videos-day", day));
      }

      const row = node("div", "videos-row videos-recording");
      const art = node("span", "videos-art");
      const name = node("div", "videos-name");
      const time = new Date(item.when * 1000).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

      art.append(icon("videocam"));
      name.append(node("b", "", item.zone), node("span", "videos-muted", item.camera));
      row.append(art, name, node("span", "videos-when", time), node("span", "videos-size", size(item.size)),
        circle("koti-fa-circle-play", `Play ${item.zone} ${time}`, () => play(item)));
      row.append(admin
        ? circle("delete", `Delete ${item.zone} ${time}`, () => confirmRemoval({
          title: "Delete recording?", name: item.zone, detail: `${day} ${time} · ${size(item.size)}`,
          warning: "This removes the recording and cannot be undone.", action: "Delete recording",
          run: async () => {
            await api(`/recordings/${item.id}`, { method: "DELETE" });
            await loadRecordings();
          }
        }))
        : node("span", "videos-circle-space"));
      rows.push(row);
    }

    ui.list.replaceChildren(...(rows.length ? rows : [node("p", "videos-muted", "No recordings found.")]),
      ...more(shown.length, renderSecurity));
  }

  // -- page -----------------------------------------------------------------

  function headerSwitch() {
    const slot = document.querySelector("#dashboardHeader [data-dashboard-header-nav]");
    if (!slot) return;

    document.getElementById("videosSwitch")?.remove();
    if (document.body.hasAttribute("data-no-monitor")) return;

    const row = node("div", "smart-home-filter");
    row.id = "videosSwitch";
    row.setAttribute("role", "group");
    row.setAttribute("aria-label", "Show videos");

    for (const [key, label, iconName] of [["theater", "Theater", "koti-fa-clapperboard"], ["security", "Security", "videocam"]]) {
      const item = node("button", "smart-home-filter-btn");
      const ring = node("span", "smart-home-filter-circle");
      item.type = "button";
      item.setAttribute("aria-pressed", String(state.view === key));
      ring.append(icon(iconName));
      item.append(ring, node("span", "smart-home-filter-label", label));
      item.addEventListener("click", () => show(key));
      row.append(item);
    }

    slot.prepend(row);
  }

  function show(view) {
    clearTimeout(pollTimer);
    clearTimeout(syncTimer);
    state.view = view;
    state.query = "";
    state.limit = LIMIT;
    ui = { message: node("p", "videos-message") };
    ui.message.setAttribute("role", "status");
    root.replaceChildren(ui.message);
    headerSwitch();

    if (view === "security") {
      buildSecurity();
      renderSecurity();
      loadRecordings();
    } else {
      buildTheater();
      renderTheater();
      refreshTheater().then(loadSyncthing);
    }

    window.dashboardFadeIn?.(root);
  }

  window.showVideosPage = function () {
    root = document.getElementById("sectionVideos");
    if (!root) return;

    window.hideTheaterPage?.();
    window.showDashboardHome?.();
    document.body.dataset.videosOpen = "1";
    root.hidden = false;

    const title = document.querySelector("#dashboardHeader .dashboard-home-title");
    if (title) title.innerHTML = window.dashboardHeaderCrumbs(["KotiBot", "Settings", "Videos"], ["", "settingsModal"]);

    document.getElementById("asideHomeLogoToggle")?.classList.remove("active");
    document.getElementById("asideSettingsToggle")?.classList.add("active");
    window.scrollTo(0, 0);
    show("theater");
  };

  window.hideVideosPage = function () {
    if (!isOpen()) return;

    clearTimeout(pollTimer);
    clearTimeout(syncTimer);
    delete document.body.dataset.videosOpen;
    root.hidden = true;
    root.replaceChildren();
    ui = {};
    document.getElementById("videosSwitch")?.remove();
    document.getElementById("asideSettingsToggle")?.classList.remove("active");

    const header = document.getElementById("dashboardHeader");
    if (header) header.dataset.dashboardPage = "";
    const aside = document.getElementById("dashboardAside");
    if (aside) aside.dataset.asideSignature = "";
  };

  // Runs before the dashboard's own click handling, so the page it opens renders normally.
  document.addEventListener("click", event => {
    const action = event.target.closest?.("[data-dashboard-action]")?.dataset.dashboardAction || "";
    if (action === "aside-home" || action.startsWith("aside-render")) window.hideVideosPage();
  }, true);

  // A file dropped beside the drop area must not replace the dashboard with the file.
  for (const type of ["dragover", "drop"]) {
    window.addEventListener(type, event => {
      if (isOpen()) event.preventDefault();
    });
  }

  window.addEventListener("beforeunload", event => {
    if (sending) event.preventDefault();
  });
})();
