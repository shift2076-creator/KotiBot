// Run with: node --test tests/dashboard/interface/layout_templates.test.js
// The honeycomb and row layout templates.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const window = {};
const context = vm.createContext({ window });
for (const name of ['dashboard-honeycomb.js', 'dashboard-row.js']) {
  vm.runInContext(fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js', name), 'utf8'), context);
}

const plain = value => JSON.parse(JSON.stringify(value));
const rows = (result, height, gap) => result.sections.map(points => points.map(([, y]) => y / (height + gap)));
const cell = { width: 98, height: 106, gap: 12, space: 12 };

test('a section zigzags half a step at a time from the top left', () => {
  const { sections } = window.dashboardHoneycomb([3], cell);

  assert.deepEqual(plain(sections[0]), [[0, 0], [55, 118], [110, 0]]);
});

test('each section starts in the row the last one did not end in, one space on', () => {
  const result = window.dashboardHoneycomb([1, 3, 3, 5], cell);

  assert.deepEqual(plain(rows(result, 106, 12)), [[0], [1, 0, 1], [0, 1, 0], [1, 0, 1, 0, 1]]);
  assert.equal(result.sections[1][0][0], 98 + 12);
  assert.equal(result.sections[2][0][0], result.sections[1][2][0] + 98 + 12);
  assert.equal(result.height, 224);
  assert.deepEqual(plain(rows(window.dashboardHoneycomb([1, 1, 3], cell), 106, 12)), [[0], [1], [0, 1, 0]]);
});

test('a section that does not fit drops to a new comb and keeps the rule', () => {
  const result = window.dashboardHoneycomb([3, 3], { ...cell, max: 300, rowGap: 20 });
  const [first, second] = result.sections;

  assert.ok(Math.min(...second.map(p => p[1])) >= 224 + 20);
  assert.equal(second[0][1] > second[1][1], true);
  assert.equal(first[0][0], second[0][0]);
  assert.ok(result.width <= 300);
});

test('one row when it fits, rows of even length when it does not', () => {
  const size = { width: 84, height: 100, gap: 4 };

  assert.equal(window.dashboardRow(6, { ...size, max: 600 }).height, 100);

  for (const max of [500, 460, 300]) {
    const { points, end } = window.dashboardRow(6, { ...size, max });

    assert.equal(points.filter(p => p[1] === 0).length, 3, String(max));
    assert.equal(end, 1);
  }
});

test('cells may narrow to stay on one line', () => {
  const result = window.dashboardRow(4, { width: 84, height: 100, gap: 4, max: 312, min: 72 });

  assert.equal(result.height, 100);
  assert.equal(result.cell, 75);
  assert.ok(result.width <= 312);
});
