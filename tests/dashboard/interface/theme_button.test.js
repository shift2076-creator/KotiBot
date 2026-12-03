const { test } = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const read = name => fs.readFileSync(path.join(__dirname, '../../../static/js', name), 'utf8');

function slice(source, from, to) {
  return source.slice(source.indexOf(from), source.indexOf(to));
}

test('the theme button cycles System, Dark, Light and a choice beats the device', () => {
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
    resolveDashboardSystemTheme: () => 'light',
    loadDashboardThemeCss: theme => applied.push(theme)
  };
  context.window = context;
  vm.createContext(context);
  vm.runInContext(slice(read('dashboard-state.js'), 'window.dashboardThemeMode', 'window.bindDashboardSystemTheme'), context);
  vm.runInContext(slice(read('dashboard-actions.js'), 'window.cycleDashboardTheme', 'window.syncDashboardTextSizeControls = '), context);

  context.applyDashboardSystemTheme();
  const seen = [];
  for (let i = 0; i < 3; i += 1) {
    context.cycleDashboardTheme();
    seen.push([label.textContent, applied.at(-1)]);
  }

  assert.deepEqual(seen, [['Dark', 'dark'], ['Light', 'light'], ['System', 'light']]);
  assert.equal(applied[0], 'light');
  assert.equal(store.has('dashboardTheme'), false);
});
