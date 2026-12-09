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
  const grid = { innerHTML: '' };
  const applied = [];
  const context = {
    localStorage: {
      getItem: key => (store.has(key) ? store.get(key) : null),
      setItem: (key, value) => store.set(key, value),
      removeItem: key => store.delete(key)
    },
    document: {
      getElementById: id => ({ dashboardThemeToggleLabel: label, dashboardThemeGrid: grid })[id] || null,
      querySelector: () => null
    },
    esc: value => String(value),
    escAttr: value => String(value),
    dashboardIconHtml: name => `<i>${name}</i>`,
    resolveDashboardSystemTheme: () => 'light'
  };
  context.window = context;
  vm.createContext(context);
  const state = read('dashboard-state.js');
  const actions = read('dashboard-actions.js');
  vm.runInContext(slice(state, 'window.DASHBOARD_SHADES', 'window.loadDashboardThemeCss'), context);
  vm.runInContext(slice(state, 'window.dashboardThemeMode', 'window.bindDashboardSystemTheme'), context);
  context.loadDashboardThemeCss = theme => applied.push([theme, context.dashboardShade(theme)]);
  vm.runInContext(slice(actions, 'window.setDashboardTheme', 'window.showDashboardTheme'), context);
  vm.runInContext(slice(actions, 'window.syncDashboardThemeControls', '// Settings, Appearance, Smart Home:'), context);
  return { store, label, grid, applied, context };
}

test('the theme pop-up offers System and the six shades, and a choice beats the device', () => {
  const { store, label, applied, context } = setup();

  context.applyDashboardSystemTheme();
  const seen = [];
  for (const [theme, shade] of [
    ['dark', 'black'], ['dark', 'charcoal'], ['dark', 'graphite'], ['dark', 'grey'],
    ['light', 'white'], ['light', 'silver'], ['system', '']
  ]) {
    context.setDashboardTheme(theme, shade);
    seen.push([label.textContent, ...applied.at(-1)]);
  }

  assert.deepEqual(seen, [
    ['Black', 'dark', 'black'], ['Charcoal', 'dark', 'charcoal'], ['Graphite', 'dark', 'graphite'],
    ['Grey', 'dark', 'grey'], ['White', 'light', 'white'], ['Light Grey', 'light', 'silver'],
    ['System', 'light', 'white']
  ]);
  assert.equal(store.size, 0);
});

test('an unknown theme or shade is ignored', () => {
  const { store, context } = setup();
  context.setDashboardTheme('dark', 'purple');
  context.setDashboardTheme('neon', 'black');
  assert.equal(store.size, 0);
});

test('the grid lists seven cards in order and marks only the current one', () => {
  const { grid, context } = setup();
  context.setDashboardTheme('dark', 'grey');

  const cards = [...grid.innerHTML.matchAll(/data-swatch="(\w+)"[\s\S]*?aria-pressed="(\w+)"/g)];
  assert.deepEqual(cards.map(m => m[1]), ['system', 'black', 'charcoal', 'graphite', 'grey', 'white', 'silver']);
  assert.deepEqual(cards.filter(m => m[2] === 'true').map(m => m[1]), ['grey']);
});

test('System and choices saved before shades use Graphite or White', () => {
  const { store, context } = setup();
  assert.equal(context.dashboardShade('dark'), 'graphite');
  store.set('dashboardTheme', 'dark');
  assert.equal(context.dashboardShade('dark'), 'graphite');
  store.set('dashboardShade', 'silver');
  assert.equal(context.dashboardShade('dark'), 'graphite');
});
