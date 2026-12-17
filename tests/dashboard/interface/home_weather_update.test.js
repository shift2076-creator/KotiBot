// Run with: node --test tests/dashboard/interface/home_weather_update.test.js
// A new weather reading replaces the weather tile only, never the other Home cards.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const root = path.resolve(__dirname, '../../..');
const source = fs.readFileSync(path.join(root, 'static/js/dashboard-render.js'), 'utf8');
const start = source.indexOf('window.renderDashboardHome = function () {');
const code = source.slice(start, source.indexOf('window.renderSensorRow = ', start));

// An element that counts how often its contents are replaced.
function element(extra = {}) {
  let html = '';
  return {
    writes: 0,
    get innerHTML() { return html; },
    set innerHTML(value) { html = value; this.writes += 1; },
    classList: { add() {}, remove() {} },
    removeAttribute() {},
    querySelector: () => null,
    ...extra
  };
}

function page() {
  const weather = element();
  const columns = element({ querySelector: selector => (selector === '[data-home-weather]' ? weather : null) });
  const hero = element();
  const home = element({
    firstElementChild: hero,
    querySelector: selector => (selector.includes('hero') ? hero : columns)
  });
  const container = element({ children: [home], querySelector: () => home });
  let reading = '70°F';
  const window = {
    dashboardIconHtml: () => '',
    renderDashboardHomeEnvironmentSection: () => `<button>${reading}</button>`
  };

  vm.runInNewContext(code, {
    window,
    S: {},
    document: { getElementById: id => (id === 'clientCards' ? container : null) },
    setTimeout: () => 0,
    syncDashboardHomeFoundSection: () => true,
    syncDashboardPageHeader: () => null,
    dashboardSyncHomeModeButtons: () => {},
    dashboardHomeEnvironmentLoadingSection: () => '',
    dashboardHomeEnvironmentResumeDrift: () => {},
    dashboardHomeEnvironmentFitRooms: () => {},
    dashboardHomeEnvironmentWatchRooms: () => {},
  });

  return { weather, columns, render: window.renderDashboardHome, set: value => { reading = value; } };
}

test('a new reading replaces only the weather tile', () => {
  const home = page();

  home.render();
  home.set('71°F');
  home.render();

  assert.equal(home.columns.writes, 1);
  assert.equal(home.weather.writes, 2);
  assert.match(home.weather.innerHTML, /71°F/);
});

test('an unchanged reading replaces nothing', () => {
  const home = page();

  home.render();
  home.render();

  assert.equal(home.columns.writes, 1);
  assert.equal(home.weather.writes, 1);
});
