// Run with: node --test tests/dashboard/interface/aside_layout.test.js
// The landscape footer: one honeycomb, groups packed by a gap ratio of 1.75 to 3.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js/dashboard-aside-layout.js'), 'utf8');
const window = {};
vm.runInContext(source, vm.createContext({ window, getComputedStyle: () => ({}) }));

const { dashboardAsideLattice: lattice, dashboardAsideFitRatio: fit } = window;
const SIZE = 44;
const GAP = 14.4;
const STEP = SIZE + GAP;
const CENTRED = [true, false, false, false, true]; // Home and Settings
const close = (a, b, message) => assert.ok(Math.abs(a - b) < 0.02, `${message}: ${a} vs ${b}`);
const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);

function nearest(points, others) {
  return Math.min(...points.flatMap(p => others.map(o => dist(p, o))));
}

test('inside a group neighbours are one circle plus one gap apart; between groups, ratio times the gap', () => {
  for (const ratio of [1.75, 2, 3]) {
    const { groups } = lattice([1, 3, 3, 5, 1], ratio, SIZE, GAP, CENTRED);

    groups.forEach(group => {
      if (group.points.length > 1) {
        close(nearest([group.points[0]], group.points.slice(1)), STEP, 'inside');
      }
    });

    for (let i = 1; i < groups.length; i += 1) {
      const before = groups.slice(0, i).flatMap(g => g.points);

      close(nearest(groups[i].points, before), SIZE + ratio * GAP, `ratio ${ratio} group ${i}`);
    }
  }
});

test('a three is an A, then a V; a five is a W after an A and an M after a V; a one is centred', () => {
  const { groups } = lattice([1, 3, 3, 5, 1], 2, SIZE, GAP, CENTRED);
  const ys = group => group.points.map(p => Math.round(p[1]));
  const [home, a, v, five, settings] = groups;
  const top = Math.min(...a.points.map(p => p[1]));
  const bottom = Math.max(...a.points.map(p => p[1]));

  assert.equal(ys(a).filter(y => y === Math.round(top)).length, 1, 'A has one on top');
  assert.equal(ys(v).filter(y => y === Math.round(top)).length, 2, 'V has two on top');
  assert.equal(ys(five).filter(y => y === Math.round(top)).length, 2, 'M after a V: two on top, three below');
  close(home.points[0][1], (top + bottom) / 2, 'home centred');
  close(settings.points[0][1], (top + bottom) / 2, 'settings centred');

  const afterA = lattice([3, 5], 2, SIZE, GAP).groups[1];

  assert.equal(afterA.points.filter(p => Math.abs(p[1] - top) < 1).length, 3, 'W after an A: three on top');
});

test('two and four icons are a zigzag on the same lattice', () => {
  const { groups } = lattice([3, 2, 4], 2, SIZE, GAP);

  groups.slice(1).forEach(group => {
    const rows = new Set(group.points.map(p => Math.round(p[1])));

    assert.equal(rows.size, 2);
    close(dist(group.points[0], group.points[1]), STEP, 'zigzag neighbours');
  });
});

test('the ratio fills the width it is given, between 1.75 and 3, and scales only below the minimum', () => {
  const counts = [1, 3, 3, 5, 1];
  const wide = lattice(counts, 3, SIZE, GAP, CENTRED).width;
  const narrow = lattice(counts, 1.75, SIZE, GAP, CENTRED).width;

  const roomy = fit(counts, wide + 500, SIZE, GAP, CENTRED);

  assert.equal(roomy.ratio, 3);
  assert.equal(roomy.scale, 1);

  const middle = fit(counts, (wide + narrow) / 2, SIZE, GAP, CENTRED);

  assert.ok(middle.ratio > 1.75 && middle.ratio < 3 && middle.scale === 1);
  close(lattice(counts, middle.ratio, SIZE, GAP, CENTRED).width, (wide + narrow) / 2, 'fills');

  const tight = fit(counts, narrow / 2, SIZE, GAP, CENTRED);

  assert.equal(tight.ratio, 1.75);
  close(tight.scale, 0.5, 'scale');
});

test('groups with no icons drop out and the rest close up', () => {
  const full = lattice([1, 3, 3, 5, 1], 2, SIZE, GAP, CENTRED);
  const noOffice = lattice([1, 3, 5, 1], 2, SIZE, GAP);

  assert.ok(noOffice.width < full.width);
  assert.equal(noOffice.groups.length, 4);
});

test('a category with one icon sits on the honeycomb; only Home and Settings are centred', () => {
  const { groups } = lattice([1, 3, 1, 1, 1], 2, SIZE, GAP, [true, false, false, false, true]);
  const [home, smart, office, media, settings] = groups;
  const ys = smart.points.map(p => p[1]);
  const rows = [Math.min(...ys), Math.max(...ys)];
  const middle = (rows[0] + rows[1]) / 2;

  for (const single of [office, media]) {
    const y = single.points[0][1];

    assert.ok(Math.abs(y - rows[0]) < 0.01 || Math.abs(y - rows[1]) < 0.01, 'on a row of the lattice');
  }

  close(home.points[0][1], middle, 'home centred');
  close(settings.points[0][1], middle, 'settings centred');
  close(nearest(office.points, [...home.points, ...smart.points]), SIZE + 2 * GAP, 'gap');
  close(nearest(media.points, [...home.points, ...smart.points, ...office.points]), SIZE + 2 * GAP, 'gap');
});
