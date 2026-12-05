const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const read = name => fs.readFileSync(path.join(__dirname, '../../../static/js', name), 'utf8');

function slice(source, from, to) {
  return source.slice(source.indexOf(from), source.indexOf(to));
}

function setup() {
  const store = new Map();
  const label = {};
  const applied = [];
  const context = {
    localStorage: {
      getItem: key => (store.has(key) ? store.get(key) : null),
      setItem: (key, value) => store.set(key, value),
      removeItem: key => store.delete(key)
    },
    document: { getElementById: id => (id === 'dashboardThemeToggleLabel' ? label : null) },
    resolveDashboardSystemTheme: () => 'light'
  };
  context.window = context;
  vm.createContext(context);
  const state = read('dashboard-state.js');
  vm.runInContext(slice(state, 'window.DASHBOARD_SHADES', 'window.loadDashboardThemeCss'), context);
  vm.runInContext(slice(state, 'window.dashboardThemeMode', 'window.bindDashboardSystemTheme'), context);
  context.loadDashboardThemeCss = theme => applied.push([theme, context.dashboardShade(theme)]);
  vm.runInContext(slice(read('dashboard-actions.js'), 'window.cycleDashboardTheme', 'window.syncDashboardTextSizeControls = '), context);
  return { store, label, applied, context };
}

test('the theme button cycles System and the six shades, and a choice beats the device', () => {
  const { store, label, applied, context } = setup();

  context.applyDashboardSystemTheme();
  const seen = [];
  for (let i = 0; i < 7; i += 1) {
    context.cycleDashboardTheme();
    seen.push([label.textContent, ...applied.at(-1)]);
  }

  assert.deepEqual(seen, [
    ['Black', 'dark', 'black'], ['Charcoal', 'dark', 'charcoal'], ['Graphite', 'dark', 'graphite'],
    ['Grey', 'dark', 'grey'], ['White', 'light', 'white'], ['Light Grey', 'light', 'silver'],
    ['System', 'light', 'white']
  ]);
  assert.equal(store.size, 0);
});

test('System and choices saved before shades use Graphite or White', () => {
  const { store, context } = setup();
  assert.equal(context.dashboardShade('dark'), 'graphite');
  store.set('dashboardTheme', 'dark');
  assert.equal(context.dashboardShade('dark'), 'graphite');
  store.set('dashboardShade', 'silver');
  assert.equal(context.dashboardShade('dark'), 'graphite');
});
