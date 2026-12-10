// Run with: node --test tests/dashboard/shelves/home_prefs.test.js
// What each person shows on Home: the choices, and how a change is saved.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js/dashboard-home-prefs.js'), 'utf8');

function load(saved, replies = []) {
  const sent = [];
  const window = {
    KOTIBOT_HOME_PREFS: saved,
    dashboardFetch: async (url, options) => {
      sent.push([url, JSON.parse(options.body)]);
      const reply = replies.shift();
      return reply ? { ok: true, json: async () => reply } : { ok: false };
    },
  };
  const document = { querySelector: () => null, getElementById: () => null, querySelectorAll: () => [] };

  vm.runInContext(source, vm.createContext({ window, document }));

  return { window, sent, prefs: window.dashboardHomePrefs };
}

test('with nothing saved every card and section shows, one row each', () => {
  const { prefs } = load({});

  assert.equal(prefs.shows('arcade'), true);
  assert.equal(prefs.now('library'), true);
  assert.equal(prefs.added('theater'), true);
  assert.equal(prefs.rows('jukebox_now'), 1);
});

test('a rows choice is applied at once and sent; 0 hides and keeps the row count', async () => {
  const reply = { ok: true, prefs: { rows: { jukebox_added: 3 } } };
  const hidden = { ok: true, prefs: { added_off: ['jukebox'], rows: { jukebox_added: 3 } } };
  const { prefs, sent } = load({}, [reply, hidden]);

  await prefs.set('jukebox', 'added_rows', 3);
  assert.equal(prefs.rows('jukebox_added'), 3);
  const second = prefs.set('jukebox', 'added_rows', 0);
  assert.equal(prefs.added('jukebox'), false);
  await second;
  assert.equal(prefs.rows('jukebox_added'), 3);
  assert.deepEqual(sent, [
    ['/api/security/my-dashboard', { card: 'jukebox', part: 'added_rows', value: 3 }],
    ['/api/security/my-dashboard', { card: 'jukebox', part: 'added_rows', value: 0 }],
  ]);
});

test('a change the server did not save is taken back', async () => {
  const { prefs } = load({ hidden: ['feed'] });
  const saving = prefs.set('feed', 'card', true);

  assert.equal(prefs.shows('feed'), true);
  await saving;
  assert.equal(prefs.shows('feed'), false);
});

test('hidden cards are marked on Home, and the Scenes and Security pair only when both are', () => {
  const { window } = load({ hidden: ['scenes', 'theater'] });
  const block = () => ({ marks: {}, toggleAttribute(name, on) { this.marks[name] = on; } });
  const blocks = new Map();
  const pair = block();
  const home = {
    querySelector(selector) {
      if (selector === '.dashboard-home-pair') return pair;
      if (!blocks.has(selector)) blocks.set(selector, block());
      return { parentNode: blocks.get(selector) };
    },
  };

  window.applyDashboardHomeCards(home);
  assert.equal(blocks.get('.dashboard-home-light-section').marks['data-home-off'], true);
  assert.equal(blocks.get('[data-home-media-shelf]').marks['data-home-off'], true);
  assert.equal(blocks.get('.dashboard-home-arm-section').marks['data-home-off'], false);
  assert.equal(pair.marks['data-home-off'], false);
});
