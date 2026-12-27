// Run with: node --test tests/dashboard/interface/aside_layout.test.js
// The landscape footer: each group of links is one honeycomb section.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const window = { matchMedia: () => ({ matches: true }) };
const context = vm.createContext({
  window,
  getComputedStyle: el => el.computed || {}
});
for (const name of ['dashboard-honeycomb.js', 'dashboard-aside-layout.js']) {
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js', name), 'utf8'), context);
}

const properties = () => {
  const set = new Map();
  return { set, setProperty: (k, v) => set.set(k, v), removeProperty: k => set.delete(k) };
};
const link = (shown = true) => ({ offsetWidth: 98, offsetHeight: 106, getClientRects: () => (shown ? [1] : []), style: properties(), setAttribute(k, v) { this[k] = v; } });

function lay(counts, clientWidth = 2000) {
  const groups = counts.map(count => Array.from({ length: count }, () => link()));
  const nav = {
    computed: { columnGap: '6px', rowGap: '14px' },
    style: properties(),
    querySelectorAll: () => [...groups, [link(false)]].map(links => ({ querySelectorAll: () => links }))
  };
  window.layoutDashboardAside({ clientWidth, computed: {}, querySelector: () => nav });

  return { nav, groups, points: groups.map(links => links.map(l => ['--x', '--y'].map(k => parseFloat(l.style.set.get(k))))) };
}

test('the Dashboard starts top; each section starts in the other row, one section space on', () => {
  const { points } = lay([1, 3, 3, 5]);

  assert.deepEqual(points.map(group => group.map(([, y]) => y / 85)), [[0], [1, 0, 1], [0, 1, 0], [1, 0, 1, 0, 1]]);
  assert.equal(points[1][0][0], 98 + 14);
});

test('each tile is told its row, which decides which way its house points', () => {
  const { groups } = lay([1, 3]);

  assert.deepEqual(groups.map(links => links.map(l => l['data-row'])), [['0'], ['1', '0', '1']]);
});

test('a combined account keeps the same start for Smart Home', () => {
  const { points } = lay([1, 1, 3, 5]);

  assert.deepEqual(points[1], [[112, 85]]);
  assert.equal(points[2][0][1], 0);
});

test('a footer wider than the screen is scaled down to fit', () => {
  const { nav } = lay([1, 3, 3, 5], 500);

  assert.ok(Number(nav.style.set.get('--aside-scale')) < 1);
});
