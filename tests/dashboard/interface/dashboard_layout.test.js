// Run with: node --test tests/dashboard/interface/dashboard_layout.test.js
// Where a person put a page's cards: fitting a saved layout to today's cards, and saving a change.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const file = path.resolve(__dirname, '../../..', 'static/js/dashboard-layout.js');
const { fit } = require(file);
const source = fs.readFileSync(file, 'utf8');

const spec = {
  page: 'rooms',
  cards: ['a', 'b', 'c', 'd'].map(id => ({ id, size: id === 'a' ? 4 : 1 })),
  defaults: [['a'], ['b'], ['c', 'd']],
};

function load(saved, { portrait = false, width = 1920, reply } = {}) {
  const sent = [];
  const window = {
    KOTIBOT_LAYOUTS: saved,
    innerWidth: width,
    screen: { width, height: 800 },
    matchMedia: () => ({ matches: portrait }),
    dashboardFetch: async (url, options) => {
      sent.push([url, JSON.parse(options.body)]);
      return reply ? { ok: true, json: async () => reply } : { ok: false };
    },
  };

  vm.runInContext(source, vm.createContext({ window }));

  return { layout: window.dashboardLayout, sent };
}

const plain = value => JSON.parse(JSON.stringify(value));

test('a saved layout drops gone and hidden cards and places new ones', () => {
  assert.deepEqual(fit(spec, [['d', 'gone'], ['a', 'a'], []], ['c'], 3), [['d'], ['a', 'b'], []]);
});

test('columns follow the orientation and what the device can show', () => {
  assert.equal(load({}).layout.columns('landscape'), 3);
  assert.equal(load({}, { width: 1000 }).layout.columns('landscape'), 2);
  assert.equal(load({}).layout.columns('portrait'), 1);
});

test('with no two-column layout the three columns are levelled', () => {
  const { layout } = load({});

  assert.deepEqual(plain(layout.get(spec, 'landscape', 2).cols), [['a'], ['b', 'c', 'd']]);
});

test('each orientation keeps its own hidden cards, starting from the old choice', () => {
  const { layout } = load({ rooms: { portrait: { hidden: ['b'], columns: {} } } });
  const page = { ...spec, hidden: ['d'] };

  assert.deepEqual(plain(layout.hidden(page, 'portrait')), ['b']);
  assert.deepEqual(plain(layout.hidden(page, 'landscape')), ['d']);
});

test('a change is applied at once, sent, and taken back when it is not saved', async () => {
  const { layout, sent } = load({});
  const saving = layout.save(spec, 'portrait', 1, { cols: [['d', 'c', 'b']], hidden: ['a'] });

  assert.deepEqual(plain(layout.get(spec, 'portrait', 1)), { cols: [['d', 'c', 'b']], hidden: ['a'] });
  await saving;
  assert.deepEqual(sent, [['/api/security/my-layout',
    { page: 'rooms', orientation: 'portrait', columns: 1, cols: [['d', 'c', 'b']], hidden: ['a'] }]]);
  assert.deepEqual(plain(layout.hidden(spec, 'portrait')), []);
});

test('a renamed card takes the place the old ones had', () => {
  const home = {
    cards: [{ id: 'smarthome' }, { id: 'documents' }],
    defaults: [['smarthome'], ['documents'], []],
    renamed: { scenes: 'smarthome', security: 'smarthome' },
  };

  assert.deepEqual(fit(home, [['documents'], ['scenes', 'security'], []], [], 3), [['documents'], ['smarthome'], []]);
});
