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

test('row template builds a page in aligned columns with chevrons', () => {
  const node = tag => ({
    tag, className: '', children: [], listeners: {}, style: { setProperty() {} },
    append(...items) { this.children.push(...items); }, appendChild(item) { this.children.push(item); },
    setAttribute() {}, addEventListener(type, run) { this.listeners[type] = run; }
  });
  const context = { window: {}, document: { createElement: node } };
  require('node:vm').runInNewContext(require('node:fs').readFileSync(
    require('node:path').resolve(__dirname, '../../..', 'static/js/dashboard-row.js'), 'utf8'), context);
  const { grid, paged } = context.window.dashboardRowTemplate;
  const tile = () => node('a');

  // Seven where five fit: the second row lines up under the columns, padded with blanks.
  const stack = grid({ list: [1, 2, 3, 4, 5, 6, 7], page: 0, per: 5, rows: 2, rowClass: 'r', itemClass: 'i', tile });
  assert.equal(stack.children.length, 2);
  assert.equal(stack.children[1].children.length, 5);
  assert.equal(stack.children[1].children.filter(c => c.className === 'i is-blank').length, 3);

  const turns = [];
  const box = paged(node('div'), 2, ['Back', 'On'], delta => turns.push(delta));
  assert.deepEqual(box.children.slice(1).map(c => c.className),
    ['dashboard-home-pager is-previous', 'dashboard-home-pager is-next']);
  box.children[1].listeners.click();
  box.children[2].listeners.click();
  assert.deepEqual(turns, [-1, 1]);
  assert.equal(paged(node('div'), 1, ['Back', 'On'], () => {}).children.length, 1);
});

test('card header template gives every card the same title row', () => {
  const node = tag => ({
    tag, className: '', children: [], attributes: {},
    appendChild(item) { this.children.push(item); }, setAttribute(name, value) { this.attributes[name] = value; }
  });
  const context = { window: {}, document: { createElement: node } };
  require('node:vm').runInNewContext(require('node:fs').readFileSync(
    require('node:path').resolve(__dirname, '../../..', 'static/js/dashboard-card-header.js'), 'utf8'), context);

  const { row, brand } = context.window.dashboardCardHeader({ title: 'Arcade', icon: 'koti-icon-joystick', linked: true });
  assert.equal(row.className, 'dashboard-home-nowplaying-head');
  assert.equal(brand.tag, 'a');
  assert.equal(brand.children[0].className, 'koti-icon koti-icon-joystick dashboard-home-mode-icon');
  assert.equal(brand.children[1].textContent, 'Arcade');
  assert.equal(context.window.dashboardCardHeader({ title: 'Feed', icon: 'x' }).brand.tag, 'div');
  assert.equal(context.window.dashboardCardHeader({ title: 'Feed' }).brand.children.length, 1);

  const html = context.window.dashboardCardHeaderHtml({ title: 'Smart Home', icon: '<i></i>', rowClass: 'r', tools: '<button></button>' });
  assert.match(html, /^<div class="dashboard-home-nowplaying-head r">/);
  assert.match(html, /<div class="dashboard-home-nowplaying-brand"><i><\/i><h2 class="dashboard-home-nowplaying-title">Smart Home<\/h2><\/div><button><\/button>/);
});

test('zone and device headers come from the header template', () => {
  const context = { window: {} };
  require('node:vm').runInNewContext(require('node:fs').readFileSync(
    require('node:path').resolve(__dirname, '../../..', 'static/js/dashboard-card-header.js'), 'utf8'), context);
  const tight = html => html.replace(/>\s+</g, '><');

  assert.equal(tight(context.window.dashboardZoneHeaderHtml({ title: 'Den', icon: '<i></i>' })),
    '<div class="room-head"><div class="room-title-wrap"><span class="ui-icon-circle dashboard-zone-icon" aria-hidden="true"><i></i></span>'
    + '<h3 class="modal-section-title room-title dashboard-zone-drag-handle" title="Drag to reorder" data-dashboard-zone-drag-handle>Den</h3>'
    + '<span class="room-environment" data-room-environment hidden></span></div><div class="room-actions" data-room-actions></div></div>');
  assert.doesNotMatch(context.window.dashboardZoneHeaderHtml({ title: 'Den' }), /dashboard-zone-icon/);
  assert.equal(tight(context.window.dashboardDeviceHeaderHtml({ title: 'Lamp', subtitle: 'L530', icon: '<i></i>', actions: '<button></button>' })),
    '<div class="card-head lone"><div class="status-area"><i></i><div class="card-title-group"><div class="card-title">Lamp</div>'
    + '<div class="card-type-label">L530</div></div></div><div class="card-actions"><button></button></div></div>');
});

test('now playing template puts the cover on the side the card asks for', () => {
  const node = tag => ({ tag, className: '', textContent: '', children: [], appendChild(item) { this.children.push(item); } });
  const context = { window: {}, document: { createElement: node } };
  require('node:vm').runInNewContext(require('node:fs').readFileSync(
    require('node:path').resolve(__dirname, '../../..', 'static/js/dashboard-nowplaying.js'), 'utf8'), context);
  const art = node('img'), meta = node('div'), play = node('a');

  const right = context.window.dashboardNowPlaying({ art, title: 'Film', after: '1927', body: [meta], controls: [play] });
  assert.equal(right.root.className, 'dashboard-home-nowplaying');
  assert.deepEqual(right.root.children, [right.main, art]);
  assert.deepEqual(right.line.children.map(item => item.textContent), ['Film', '1927']);
  assert.equal(right.main.children[0], right.line);
  assert.equal(right.main.children[1], meta);
  assert.deepEqual(right.main.children[2].children, [play]);

  const left = context.window.dashboardNowPlaying({ art, thumb: 'left', title: 'Game' });
  assert.equal(left.root.className, 'dashboard-home-nowplaying is-thumb-left');
  assert.deepEqual(left.root.children, [art, left.main]);
});
