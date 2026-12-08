const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");

const source = fs.readFileSync(path.join(__dirname, "../../../static/js/dashboard-android-sync.js"), "utf8");

function page(apk = null) {
  const lines = {};
  const tiles = {};
  const grid = {
    firstElementChild: null,
    set innerHTML(html) { this.firstElementChild = {}; this.html = html; },
    querySelector(selector) {
      const key = selector.match(/data-app="(.+)"/)[1];
      lines[key] ||= { textContent: "" };
      tiles[key] ||= { attrs: {}, setAttribute(name, value) { this.attrs[name] = value; }, querySelector: () => lines[key] };
      return tiles[key];
    }
  };
  const detail = { hidden: true, innerHTML: "" };
  const elements = { dashboardDevicesApps: grid, dashboardDevicesApp: detail };
  const window = {};

  vm.runInNewContext(source, {
    window,
    document: { getElementById: id => elements[id] || null },
    esc: String,
    escAttr: String,
    dashboardLatestApk: kind => (kind === "key" ? apk : null),
    dashboardPivaultRow: (name, meta, actions) => `<row>${name}|${meta}|${actions || ""}</row>`,
    dashboardPivaultAction: (label, action) => `<${action}>${label}`
  });

  return { sync: window.dashboardAndroidSync, grid, detail, lines, tiles };
}

const reply = {
  clients: [{ key: "jellyfin", current: "2.7.3", latest: "2.7.3", status: "Up to date", available: true },
    { key: "adaway", current: "—", latest: "—", status: "Not downloaded", available: false }],
  devices: [{
    id: "p1", name: "Pixel", android_release: "14", last_seen: null,
    apps: [{ client: "jellyfin", state: "enabled", on_phone: "2.7.3", enabled: true, pinned: "r1", versions: [{ id: "r1", version: "2.7.3" }] }]
  }]
};

test("the grid holds every app before any data arrives, with nothing selected", () => {
  const { sync, grid, detail } = page();
  sync.open();
  assert.strictEqual(grid.html.match(/android-sync-select/g).length, 8);
  assert.doesNotMatch(grid.html, /Firefox|DAVx/);
  assert.strictEqual(detail.hidden, true);
});

test("each tile shows its version, and a tap shows the version picker and the phone's controls", () => {
  const { sync, detail, lines, tiles } = page();
  sync.open();
  sync.show(reply);
  assert.strictEqual(lines.jellyfin.textContent, "2.7.3");
  assert.strictEqual(lines.adaway.textContent, "Not downloaded");
  assert.strictEqual(lines.key.textContent, "No APK on server");

  sync.select("jellyfin");
  assert.strictEqual(tiles.jellyfin.attrs["aria-pressed"], "true");
  assert.strictEqual(detail.hidden, false);
  assert.match(detail.innerHTML, /Offered 2\.7\.3 · Newest 2\.7\.3 · Up to date/);
  assert.match(detail.innerHTML, /pivault-device-version/);
  assert.match(detail.innerHTML, /Pixel\|Synced · On phone 2\.7\.3 · Android 14 · Last seen never/);
  assert.match(detail.innerHTML, /data-client="jellyfin" disabled/);
  assert.match(detail.innerHTML, /android-sync-rename>Rename/);
  assert.match(detail.innerHTML, /pivault-device-toggle>Disable/);

  sync.helperReady(true);
  assert.doesNotMatch(detail.innerHTML, / disabled><span>Sync/);
  sync.rename("p1");
  assert.match(detail.innerHTML, /id="dashboardDeviceName-p1"/);

  sync.select("jellyfin");
  assert.strictEqual(detail.hidden, true);
});

test("a KotiBot app offers its APK download", () => {
  const { sync, detail, lines } = page({ url: "/apk/key.apk", version: "1.4" });
  sync.open();
  sync.show(reply);
  sync.select("key");
  assert.strictEqual(lines.key.textContent, "1.4");
  assert.match(detail.innerHTML, /href="\/apk\/key\.apk"/);
});
