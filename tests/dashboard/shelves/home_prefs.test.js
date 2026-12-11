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
  assert.equal(prefs.rows('jukebox_added'), 1);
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

test('a media card has one menu: Recently added, Now playing, then the settings page', () => {
  const node = (tag) => ({
    tag, children: [], attrs: {}, dataset: {}, listeners: {}, textContent: '',
    appendChild(child) { this.children.push(child); return child; },
    append(...items) { this.children.push(...items); },
    setAttribute(name, value) { this.attrs[name] = value; },
    addEventListener(type, run) { this.listeners[type] = run; },
  });
  const window = { dashboardLayout: undefined };
  const document = { createElement: node };
  vm.runInContext(source, vm.createContext({ window, document }));

  const head = node('div');
  const attached = [];
  window.attachDashboardCardTools('photos', head, { attach: row => attached.push(row) });

  const [more, menu] = head.children;
  assert.deepEqual(attached, [head]);
  assert.equal(more.popoverTargetElement, menu);
  assert.equal(menu.attrs.popover, 'auto');
  assert.deepEqual(menu.children.map(item => item.children[1].textContent), ['Recently added', 'On this day', 'Dashboard settings']);
  assert.deepEqual(menu.children.map(item => item.dataset.homeTool), ['photos:added', 'photos:now', undefined]);
  assert.equal(menu.children[2].dataset.dashboardAction, 'show-dashboard-home-cards');
});

test('a change the server did not save is taken back', async () => {
  const { prefs } = load({ hidden: ['feed'] });
  const saving = prefs.set('feed', 'card', true);

  assert.equal(prefs.shows('feed'), true);
  await saving;
  assert.equal(prefs.shows('feed'), false);
});

test('cards hidden before there was a layout stay marked on Home', () => {
  const { window } = load({ hidden: ['scenes', 'theater'] });
  const blocks = new Map();
  const block = () => ({ marks: {}, toggleAttribute(name, on) { this.marks[name] = on; } });
  const home = {
    querySelector(selector) {
      if (!blocks.has(selector)) blocks.set(selector, block());
      return blocks.get(selector);
    },
  };

  window.applyDashboardHomeCards(home);
  assert.equal(blocks.get('[data-layout-card="scenes"]').marks['data-home-off'], true);
  assert.equal(blocks.get('[data-layout-card="theater"]').marks['data-home-off'], true);
  assert.equal(blocks.get('[data-layout-card="weather"]').marks['data-home-off'], false);
});

test('the layout decides what is hidden once the shared script is there', () => {
  const window = { KOTIBOT_HOME_PREFS: { hidden: ['feed'] }, dashboardLayout: { hidden: () => ['weather'], onChange: () => {} } };

  vm.runInContext(source, vm.createContext({ window, document: {} }));
  assert.equal(window.dashboardHomePrefs.shows('weather'), false);
  assert.equal(window.dashboardHomePrefs.shows('feed'), true);
});
