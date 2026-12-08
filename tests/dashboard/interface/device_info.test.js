// Run with: node --test tests/dashboard/interface/device_info.test.js
// Executes the real device info row builders with controlled fixtures.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const read = file => fs.readFileSync(path.resolve(__dirname, '../../..', file), 'utf8');
const render = read('static/js/dashboard-render.js');
const between = (start, end) => render.slice(render.indexOf(start), render.indexOf(end));
const code = between('function dashboardDebugText', 'function dashboardCardListItemID');

function context(clients) {
  const ctx = {
    S: { currentClients: clients },
    dashboardExpandTapoExtenderClients: list => list,
    window: {},
    document: { querySelectorAll: () => [] },
    esc: value => String(value),
    formatLastUpdateText: value => String(value || '—'),
    hasClientRole: (c, role) => (c.roles || []).includes(role),
    dashboardBool: value => (value === true || value === false ? value : null),
  };
  vm.createContext(ctx);
  vm.runInContext(code, ctx);
  return ctx;
}

const labels = rows => rows.map(([label]) => label);
const value = (rows, label) => rows.find(row => row[0] === label)?.[1];

test('a Tapo plug shows its state, zone, last update and ID', () => {
  const ctx = context([{ deviceID: 'tapo:a', roles: ['TAPO'], tapo_kind: 'plug', tapo_is_on: true,
    tapo_control_ready: true, zone_name: 'Office', last_update: 'now', ip: '192.0.2.1' }]);
  const rows = ctx.dashboardDeviceInfoRows('tapo:a');

  assert.deepEqual([...labels(rows)], ['Status', 'Power', 'Control', 'Zone', 'Last Update', 'ID']);
  assert.equal(value(rows, 'Power'), 'On');
  assert.equal(value(rows, 'Control'), 'Ready');
});

test('an Android camera shows battery and versions, and no IP', () => {
  const ctx = context([{ deviceID: 'a1', roles: ['CAM'], frame_live: false, battery: 84,
    brand: 'sample', androidVersion: '14', version: '1.0', ip: '192.0.2.2' }]);
  const rows = ctx.dashboardDeviceInfoRows('a1');

  assert.deepEqual([...labels(rows)],
    ['Status', 'Battery', 'Zone', 'Last Update', 'Brand', 'Android Ver', 'Client Ver', 'ID']);
  assert.equal(value(rows, 'Status'), 'No Feed');
  assert.equal(value(rows, 'Battery'), '84%');
});

test('an unknown device has no rows', () => {
  assert.equal(context([]).dashboardDeviceInfoRows('gone').length, 0);
});

test('every device settings window carries a device info section', () => {
  assert.match(read('static/js/dashboard-actions.js'), /isProvisioned \? `<div class="modal-section" data-device-info=/);
  const tapo = read('subsystems/client-tapo/static/js/tapo-actions.js');
  assert.match(tapo, /id="tapoLightInfoSection"[^>]*data-device-info/);
  assert.match(tapo, /id="tapoCameraInfoSection"[^>]*data-device-info/);
  assert.match(read('subsystems/matter/static/js/matter-render.js'), /data-device-info-title="Matter Sensor"/);
});

test('a live tapo update runs without the removed card info rows', () => {
  const source = read('subsystems/client-tapo/static/js/tapo-actions.js');
  const start = source.indexOf('function updateTapoCardState(');
  const body = source.slice(start, source.indexOf('\n}\n', start));
  assert.doesNotMatch(body, /\bbrightness\.textContent|\bstatus\.textContent/);
});
