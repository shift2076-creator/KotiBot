"use strict";

// The Settings windows are shown as ordinary pages under the standard header. Their own show and hide
// functions are unchanged: this moves each window into #sectionSettings and follows its hidden state.
(function () {
  const ROOT = "settingsModal";
  // id: [crumb (empty: the window's own title), parent window, hide function]
  const PAGES = {
    settingsModal: ["Settings", "", "hideSettingsModal"],
    dashboardActivityModal: ["Activity", ROOT, "hideActivityModal"],
    dashboardInviteModal: ["Add User", ROOT, "hideDashboardInviteModal"],
    dashboardServicesModal: ["Services", ROOT, "hideDashboardServicesModal"],
    dashboardBluetoothSettingsModal: ["Bluetooth", ROOT, "hideBluetoothSettingsModal"],
    dashboardCertificateModal: ["Certificate", ROOT, "hideDashboardCertificateModal"],
    dashboardClientsModal: ["Clients", ROOT, "hideDashboardClientsModal"],
    dashboardContactsModal: ["Contacts", ROOT, "hideDashboardContactsModal"],
    dashboardDevicesModal: ["Apps", ROOT, "hideDashboardDevicesModal"],
    dashboardHomeCardsModal: ["Dashboard", ROOT, "hideDashboardHomeCardsModal"],
    dashboardHomeArmingModal: ["Security", ROOT, "hideDashboardHomeArmingSettings"],
    dashboardHomeArmingActionModal: ["", "dashboardHomeArmingModal", "hideDashboardHomeArmingActionPicker"],
    dashboardHomeLightingModal: ["Scenes", ROOT, "hideDashboardHomeLightingSettings"],
    dashboardHomeLightingAutomationModal: ["", "dashboardHomeLightingModal", "hideDashboardHomeLightingAutomationEditor"],
    dashboardJobsModal: ["Jobs", ROOT, "hideDashboardJobsModal"],
    matterEnvironmentSettingsModal: ["Weather", ROOT, "hideMatterEnvironmentSettings"],
    dashboardMatterSettingsModal: ["Matter", ROOT, "hideDashboardMatterSettingsModal"],
    dashboardMatterRecommissionModal: ["Recommission", "dashboardMatterSettingsModal", "hideDashboardMatterRecommissionModal"],
    dashboardNetworkModal: ["Network", ROOT, "hideDashboardNetworkModal"],
    dashboardNotificationsModal: ["Notifications", ROOT, "hideDashboardNotificationsModal"],
    dashboardRssModal: ["News Feeds", ROOT, "hideDashboardRssModal"],
    dashboardSessionsModal: ["Sessions", ROOT, "hideDashboardSessionsModal"],
    dashboardUsersSettingsModal: ["Accounts", ROOT, "hideDashboardUsersSettingsModal"]
  };

  const host = document.getElementById("sectionSettings");
  if (!host) return;

  const open = [];
  let shown = "";
  // The page Settings was opened from, so the X in the header can go back to it.
  let from = "";

  const element = id => document.getElementById(id);
  const popupOpen = () => document.querySelector(".modal:not(.settings-page):not([hidden])");

  function label(id) {
    const text = PAGES[id][0] || element(id)?.querySelector(".modal-title")?.textContent.trim() || "";
    return window.esc(text);
  }

  function writeCrumbs(id) {
    const ids = [];
    for (let at = id; at; at = PAGES[at][1]) ids.unshift(at);

    const title = document.querySelector("#dashboardHeader .dashboard-home-title");
    if (title) title.innerHTML = window.dashboardHeaderCrumbs(["KotiBot", ...ids.map(label)], ["", ...ids]);
  }

  function markAside() {
    document.querySelectorAll("#dashboardAside .active").forEach(el => el.classList.remove("active"));
    element("asideSettingsToggle")?.classList.add("active");
  }

  function leave() {
    shown = "";
    delete document.body.dataset.settingsPage;

    // The Videos page was opened from Settings and has already written its own header.
    if (document.body.dataset.videosOpen) return;

    const header = element("dashboardHeader");
    if (header) header.dataset.dashboardPage = "";
    const aside = element("dashboardAside");
    if (aside) aside.dataset.asideSignature = "";

    window.syncDashboardPageHeader?.();
    window.renderDashboardAside?.();
  }

  // The header's Settings button is an X while a settings page is open.
  function syncCloseButton() {
    const button = document.querySelector('#dashboardHeader .dashboard-header-tools [data-dashboard-action="aside-show-settings"]');
    if (!button) return;

    const closing = Boolean(document.body.dataset.settingsPage);
    const icon = button.querySelector(".koti-icon");
    const name = button.querySelector(".smart-home-filter-label");

    icon?.classList.toggle("koti-fa-xmark", closing);
    icon?.classList.toggle("koti-fa-gear", !closing);
    if (name) name.textContent = closing ? "Close" : "Settings";
    button.setAttribute("aria-label", closing ? "Close Settings" : "Settings");
  }

  // Keeps the open pages in the order they were shown. Read from the windows themselves, so it is right
  // whichever observer runs first.
  function track() {
    for (const id of Object.keys(PAGES)) {
      const page = element(id);
      const visible = Boolean(page?.classList.contains("settings-page")) && !page.hidden;
      const at = open.indexOf(id);
      if (visible && at < 0) open.push(id);
      if (!visible && at >= 0) open.splice(at, 1);
    }
  }

  function sync() {
    track();
    const id = open[open.length - 1] || "";

    if (!id) {
      // A pop-up opened from a page hides it and brings it back on closing; the page header waits for that.
      if (shown && !popupOpen()?.dataset.returnModalId) leave();
      return;
    }

    window.hideSearchPage?.();
    window.hideVideosPage?.();
    window.hideTheaterPage?.();
    document.body.dataset.settingsPage = id;
    writeCrumbs(id);
    markAside();
    if (!popupOpen() && document.body.classList.contains("modal-open")) {
      document.body.classList.remove("modal-open");
    }

    if (id !== shown) {
      shown = id;
      window.scrollTo(0, 0);
      document.querySelector(".app-main")?.scrollTo(0, 0);
      window.dashboardFadeIn?.(element(id));
    }
  }

  function adopt(node) {
    if (!(node instanceof HTMLElement) || !PAGES[node.id] || node.parentElement === host) return;

    node.classList.add("settings-page");
    node.querySelector(".modal-shell")?.setAttribute("role", "region");
    node.querySelector(".modal-shell")?.removeAttribute("aria-modal");
    host.append(node);

    new MutationObserver(sync).observe(node, { attributes: true, attributeFilter: ["hidden"] });
    if (!node.hidden) sync();
  }

  function closeAll() {
    track();
    const ids = [...open].reverse();

    // No page may bring its parent back while everything is being closed.
    Object.keys(PAGES).forEach(id => { if (element(id)) element(id).dataset.returnModalId = ""; });
    ids.forEach(id => window[PAGES[id][2]]?.());
  }

  // The X: closes every settings page and goes back to the page Settings was opened from.
  function close() {
    const back = from;

    from = "";
    closeAll();

    // After the dashboard has put its own header and footer back, which the closing pages trigger.
    if (back === "theater") Promise.resolve().then(() => window.showTheaterPage?.());
  }

  function goTo(target) {
    if (target === ROOT) {
      closeAll();
      window.ensureSettingsModal?.();
      window.showSettingsModal?.();
      return;
    }

    // A middle crumb: step back out of the current page, which returns to its parent.
    window[PAGES[open[open.length - 1]]?.[2]]?.();
    const parent = element(target);
    if (parent) parent.hidden = false;
  }

  // Runs before every other click handler, the Theater page's included, which closes itself on Settings.
  window.addEventListener("click", event => {
    const el = event.target.closest?.('[data-dashboard-action="aside-show-settings"]');
    if (!el) return;

    if (!document.body.dataset.settingsPage) {
      from = document.body.dataset.theaterOpen ? "theater" : "";
    } else if (el.closest(".dashboard-header-tools")) {
      event.preventDefault();
      event.stopPropagation();
      close();
    }
  }, true);

  // Runs before the dashboard's own click handling.
  document.addEventListener("click", event => {
    const el = event.target.closest?.("[data-dashboard-action]");
    if (!el) return;

    const action = el.dataset.dashboardAction;

    if (action === "settings-crumb") {
      window.hideVideosPage?.();
      goTo(el.dataset.settingsPageId);
    } else if (action.startsWith("aside-") && !el.closest(".settings-page")) {
      closeAll();
    }
  }, true);

  new MutationObserver(records => {
    records.forEach(record => record.addedNodes.forEach(adopt));
  }).observe(document.body, { childList: true });

  new MutationObserver(syncCloseButton).observe(document.body, { attributes: true, attributeFilter: ["data-settings-page"] });
  syncCloseButton();

  new MutationObserver(() => {
    if (shown) sync();
  }).observe(document.body, { attributes: true, attributeFilter: ["class"] });

  [...document.body.children].forEach(adopt);
})();
