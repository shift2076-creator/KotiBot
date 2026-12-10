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
  const device = { mode: 'light' };
  const store = new Map();
  const label = {};
  const picker = { innerHTML: '' };
  const applied = [];
  const context = {
    localStorage: {
      getItem: key => (store.has(key) ? store.get(key) : null),
      setItem: (key, value) => store.set(key, value),
      removeItem: key => store.delete(key)
    },
    document: {
      getElementById: id => ({ dashboardThemeToggleLabel: label, dashboardThemePicker: picker })[id] || null,
      querySelector: () => null
    },
    esc: value => String(value),
    escAttr: value => String(value),
    dashboardIconHtml: name => `<i>${name}</i>`,
    resolveDashboardSystemTheme: () => device.mode
  };
  context.KOTIBOT_THEMES = ['black', 'dark', 'subdued', 'light']
    .map(id => ({ id, name: id[0].toUpperCase() + id.slice(1), base: id === 'light' ? 'light' : 'dark' }));
  context.window = context;
  vm.createContext(context);
  const state = read('dashboard-state.js');
  const actions = read('dashboard-actions.js');
  vm.runInContext(slice(state, 'window.DASHBOARD_THEMES', 'window.loadDashboardThemeCss'), context);
  vm.runInContext(slice(state, 'window.applyDashboardSystemTheme', 'window.bindDashboardSystemTheme'), context);
  context.loadDashboardThemeCss = name => applied.push(name);
  vm.runInContext(slice(actions, 'window.setDashboardTheme', 'window.showDashboardTheme'), context);
  vm.runInContext(slice(actions, 'window.syncDashboardThemeControls', '// Settings, Appearance, Smart Home:'), context);
  return { store, label, picker, applied, context, device };
}

const pressed = html => [...html.matchAll(/data-pick-slot="(\w+)" data-pick-theme="(\w+)"\s+aria-pressed="true"/g)]
  .map(m => `${m[1]}:${m[2]}`);

test('Always one pins a theme whatever the device does', () => {
  const { label, applied, context, device } = setup();
  for (const name of ['black', 'dark', 'subdued', 'light']) {
    context.setDashboardTheme('fixed', name);
    assert.equal(applied.at(-1), name);
  }
  device.mode = 'dark';
  context.applyDashboardSystemTheme();
  assert.equal(applied.at(-1), 'light');
  assert.equal(label.textContent, 'Light');
});

test('Follow system uses the theme chosen for the device mode', () => {
  const { label, applied, context, device } = setup();
  context.applyDashboardSystemTheme();
  assert.equal(applied.at(-1), 'light');
  context.setDashboardTheme('light', 'subdued');
  context.setDashboardTheme('dark', 'black');
  assert.equal(applied.at(-1), 'subdued');
  device.mode = 'dark';
  context.applyDashboardSystemTheme();
  assert.equal(applied.at(-1), 'black');
  assert.equal(label.textContent, 'System');
});

test('switching modes keeps what is on screen and remembers the system choices', () => {
  const { picker, applied, context } = setup();
  context.setDashboardTheme('light', 'subdued');
  context.setDashboardTheme('mode', 'fixed');
  assert.deepEqual(pressed(picker.innerHTML), ['mode:fixed', 'fixed:subdued']);
  context.setDashboardTheme('mode', 'system');
  assert.equal(applied.at(-1), 'subdued');
  assert.deepEqual(pressed(picker.innerHTML), ['mode:system', 'dark:dark', 'light:subdued']);
});

test('themes saved before the four move to their nearest one', () => {
  for (const [stored, shade, expected] of [
    ['dark', 'black', 'black'], ['dark', 'charcoal', 'dark'], ['dark', 'graphite', 'dark'], ['dark', 'grey', 'subdued'],
    ['light', 'white', 'light'], ['light', 'silver', 'light'], ['dark', null, 'dark'], ['light', null, 'light']
  ]) {
    const { store, context } = setup();
    store.set('dashboardTheme', stored);
    if (shade) store.set('dashboardShade', shade);
    assert.equal(context.dashboardFixedTheme(), expected, `${stored} ${shade}`);
  }
});

test('an unknown slot or theme is ignored', () => {
  const { store, context } = setup();
  context.setDashboardTheme('fixed', 'purple');
  context.setDashboardTheme('dark', 'neon');
  context.setDashboardTheme('neon', 'black');
  assert.equal(store.size, 0);
});
