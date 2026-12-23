// Run with: node --test tests/dashboard/interface/aside_layout.test.js
// The landscape footer: named tiles, each group at most two rows.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js/dashboard-aside-layout.js'), 'utf8');
const window = {};
vm.runInContext(source, vm.createContext({ window, getComputedStyle: () => ({}) }));

const tiles = window.dashboardAsideTiles;
const FOOTER = [
  { kind: 'smart', count: 1, after: 20 },
  { kind: 'smart', count: 3 },
  { kind: 'office', count: 3 },
  { kind: 'media', count: 5 }
];
const plain = value => JSON.parse(JSON.stringify(value));
const top = points => points.map((p, i) => [p[1], i]).filter(([y]) => y === 0).map(([, i]) => i);

test('one over two, two over one, two over three', () => {
  const { groups, width, height } = tiles(FOOTER, 98, 106, 12);

  assert.deepEqual(plain(groups.slice(1).map(top)), [[0], [0, 1], [1, 3]]);
  assert.equal(height, 224);
  assert.equal(width, 888);
});

test('a lone tile is centred between the rows, with extra room after the Dashboard', () => {
  const { groups } = tiles(FOOTER, 98, 106, 12);

  assert.deepEqual(plain(groups[0]), [[0, 59]]);
  assert.equal(Math.min(...groups[1].map(p => p[0])), 98 + 12 + 20);
});

test('no two tiles overlap, whatever an account hides', () => {
  for (let smart = 1; smart <= 3; smart += 1) {
    for (let media = 1; media <= 5; media += 1) {
      const all = tiles([FOOTER[0], { kind: 'smart', count: smart }, FOOTER[2], { kind: 'media', count: media }], 98, 106, 12)
        .groups.flat();

      all.forEach((a, i) => all.slice(i + 1).forEach(b => {
        assert.ok(Math.abs(a[0] - b[0]) >= 98 || Math.abs(a[1] - b[1]) >= 106, `${smart}/${media}`);
      }));
    }
  }
});
