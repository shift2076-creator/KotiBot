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

test('the presentation and list choices are applied at once, and Recently added keeps its older settings', async () => {
  const { prefs, sent } = load({ added_off: ['jukebox'], lists: { jukebox: { now: { view: 'grid', rows: 9 } } } });

  assert.equal(prefs.pres('jukebox'), 'now');
  assert.deepEqual({ ...prefs.list('jukebox', 'now') }, { on: false, view: 'rows', rows: 1, labels: false });
  prefs.set('jukebox', 'pres', 'added');
  prefs.set('jukebox', 'list.now.view', 'beehive');
  prefs.set('jukebox', 'list.added.on', true);
  const last = prefs.set('jukebox', 'list.added.rows', 3);
  assert.equal(prefs.pres('jukebox'), 'added');
  assert.equal(prefs.list('jukebox', 'now').view, 'beehive');
  assert.deepEqual([prefs.added('jukebox'), prefs.list('jukebox', 'added').rows], [true, 3]);
  await last;
  assert.equal(sent.length, 4);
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

test('a media card menu: the presentation, then one rows section with view, rows and names', () => {
  const node = (tag) => ({
    tag, children: [], attrs: {}, dataset: {}, listeners: {}, textContent: '', style: {},
    classList: { add() {}, toggle() {} },
    appendChild(child) { this.children.push(child); return child; },
    append(...items) { this.children.push(...items); },
    replaceChildren(...items) { this.children = items; },
    setAttribute(name, value) { this.attrs[name] = value; },
    addEventListener(type, run) { this.listeners[type] = this.listeners[type] || run; },
  });
  const window = { dashboardLayout: undefined, dashboardFetch: async () => ({ ok: false }) };
  const document = { createElement: node, querySelector: () => null, querySelectorAll: () => [], getElementById: () => null };
  vm.runInContext(source, vm.createContext({ window, document }));

  const head = node('div');
  const attached = [];
  window.attachDashboardCardTools('photos', head, { attach: row => attached.push(row) });

  const [more, menu] = head.children;
  assert.deepEqual(attached, [head]);
  assert.equal(more.popoverTargetElement, menu);
  assert.equal(menu.attrs.popover, 'auto');
  assert.deepEqual(menu.children.map(row => row.children[1].textContent), ['Presentation', 'Recently added']);

  const [shown, section] = menu.children;
  const chosen = shown.children[2];
  assert.deepEqual(chosen.children.map(option => option.textContent),
    ['On this day', 'Recently added', 'Highlighted', 'Albums']);
  assert.deepEqual([shown.dataset.on, section.dataset.on], ['true', 'true']);

  const prefs = window.dashboardHomePrefs;
  const press = row => row.listeners.click({ target: { closest: () => null } });
  const [what, view, count, labels] = section.children.slice(2);

  // Both sections draw, each with the drop-down at its subheader, so the menu's picks are put away.
  assert.deepEqual([chosen.hidden, what.hidden], [true, true]);

  // A click on the row turns it off and on; one on its own controls does not.
  section.listeners.click({ target: { closest: () => view } });
  assert.equal(prefs.shelf('photos').on, true);
  press(section);
  assert.equal(section.dataset.on, 'false');

  // A beehive has two rows or more, and picking a view turns the section on.
  assert.deepEqual(count.children.map(option => option.textContent), ['1 row', '2 rows', '3 rows', '4 rows', '5 rows']);
  view.value = 'beehive';
  view.listeners.change();
  assert.equal(prefs.shelf('photos').on, true);
  assert.deepEqual(count.children.map(option => option.textContent), ['2 rows', '3 rows', '4 rows', '5 rows']);
  assert.equal(count.value, '2');

  labels.listeners.click();
  assert.equal(labels.attrs['aria-pressed'], 'true');

  // The section keeps its view, rows and names when it shows something else.
  prefs.set('photos', 'shelf', 'albums');
  assert.deepEqual({ ...prefs.shelf('photos') },
    { on: true, view: 'beehive', rows: 1, labels: true, base: 'added', category: 'albums' });

  // A section with nothing to draw has no subheader, so the menu offers its pick.
  prefs.blank('photos', { pres: false, shelf: true });
  menu.listeners.beforetoggle({ newState: 'open' });
  assert.deepEqual([chosen.hidden, what.hidden], [true, false]);
  assert.equal(section.children[1].textContent, 'Albums');

  press(shown);
  assert.equal(prefs.now('photos'), false);
});

test('a card with no Recently added keeps its section off until it is turned on', () => {
  const { prefs } = load({});

  assert.deepEqual([prefs.shelf('steam').on, prefs.shelf('steam').category], [false, 'most']);
});

test('the Feed menu is one Rows pick of 3, 6, 9 and 12, with six showing', () => {
  const node = (tag) => ({
    tag, children: [], attrs: {}, dataset: {}, listeners: {}, textContent: '',
    classList: { add() {}, toggle() {} },
    appendChild(child) { this.children.push(child); return child; },
    append(...items) { this.children.push(...items); },
    setAttribute(name, value) { this.attrs[name] = value; },
    addEventListener(type, run) { this.listeners[type] = this.listeners[type] || run; },
  });
  const window = { dashboardLayout: undefined, dashboardFetch: async () => ({ ok: false }) };
  const document = { createElement: node, querySelector: () => null, querySelectorAll: () => [], getElementById: () => null };
  vm.runInContext(source, vm.createContext({ window, document }));

  const head = node('div');
  window.attachDashboardCardTools('feed', head, { attach() {} });

  const [, menu] = head.children;
  assert.deepEqual(menu.children.map(item => item.children[1].textContent), ['Rows']);
  const select = menu.children[0].children[2];
  assert.deepEqual(select.children.map(option => option.textContent), ['3 rows', '6 rows', '9 rows', '12 rows']);
  assert.equal(select.value, '6');
});

test('the Documents menu picks 1 to 5 rows, and nothing is chosen until then', async () => {
  const { prefs, sent } = load({}, [{ ok: true, prefs: { rows: { documents: 4 } } }]);

  assert.equal(prefs.documentRows(), 0);
  const saving = prefs.set('documents', 'rows', 4);
  assert.equal(prefs.documentRows(), 4);
  await saving;
  assert.equal(prefs.documentRows(), 4);
  assert.deepEqual(sent, [['/api/security/my-dashboard', { card: 'documents', part: 'rows', value: 4 }]]);
});

test('Documents is its grid until the beehive is picked', async () => {
  const { prefs, sent } = load({}, [{ ok: true, prefs: { docs_view: 'beehive' } }]);

  assert.equal(prefs.documentView(), 'rows');
  const saving = prefs.set('documents', 'view', 'beehive');
  assert.equal(prefs.documentView(), 'beehive');
  await saving;
  assert.equal(prefs.documentView(), 'beehive');
  assert.deepEqual(sent, [['/api/security/my-dashboard', { card: 'documents', part: 'view', value: 'beehive' }]]);
});

test('the Feed menu picks 3, 6, 9 or 12 rows, six until one is chosen', async () => {
  const { prefs, sent, window } = load({}, [{ ok: true, prefs: { rows: { feed: 12 } } }]);

  assert.equal(prefs.feedRows(), 6);
  const saving = prefs.set('feed', 'rows', 12);
  assert.equal(prefs.feedRows(), 12);
  await saving;
  assert.equal(prefs.feedRows(), 12);
  assert.deepEqual(sent, [['/api/security/my-dashboard', { card: 'feed', part: 'rows', value: 12 }]]);
  assert.equal(typeof window.attachDashboardCardTools, 'function');
});

test('a change the server did not save is taken back', async () => {
  const { prefs } = load({ hidden: ['feed'] });
  const saving = prefs.set('feed', 'card', true);

  assert.equal(prefs.shows('feed'), true);
  await saving;
  assert.equal(prefs.shows('feed'), false);
});

test('cards hidden before there was a layout stay marked on Home', () => {
  const { window } = load({ hidden: ['smarthome', 'theater'] });
  const blocks = new Map();
  const block = () => ({ marks: {}, toggleAttribute(name, on) { this.marks[name] = on; } });
  const home = {
    querySelector(selector) {
      if (!blocks.has(selector)) blocks.set(selector, block());
      return blocks.get(selector);
    },
  };

  window.applyDashboardHomeCards(home);
  assert.equal(blocks.get('[data-layout-card="smarthome"]').marks['data-home-off'], true);
  assert.equal(blocks.get('[data-layout-card="theater"]').marks['data-home-off'], true);
  assert.equal(blocks.get('[data-layout-card="weather"]').marks['data-home-off'], false);
});

test('the layout decides what is hidden once the shared script is there', () => {
  const window = { KOTIBOT_HOME_PREFS: { hidden: ['feed'] }, dashboardLayout: { hidden: () => ['weather'], onChange: () => {} } };

  vm.runInContext(source, vm.createContext({ window, document: {} }));
  assert.equal(window.dashboardHomePrefs.shows('weather'), false);
  assert.equal(window.dashboardHomePrefs.shows('feed'), true);
});

test('weather words are off until chosen, then applied and sent', async () => {
  const { prefs, sent } = load({}, [{ ok: true, prefs: { fuzzy: true } }]);

  assert.equal(prefs.fuzzy(), false);
  const saving = prefs.set('weather', 'fuzzy', true);
  assert.equal(prefs.fuzzy(), true);
  await saving;
  assert.deepEqual(sent, [['/api/security/my-dashboard', { card: 'weather', part: 'fuzzy', value: true }]]);
});

test('weather zones show until turned off, then are applied and sent', async () => {
  const { prefs, sent } = load({}, [{ ok: true, prefs: { zones_off: ['Garage'] } }]);

  assert.equal(prefs.zoneShown('Garage'), true);
  const saving = prefs.set('weather', 'zones_off', ['Garage']);
  assert.equal(prefs.zoneShown('Garage'), false);
  assert.deepEqual(prefs.zonesOff(), ['Garage']);
  await saving;
  assert.deepEqual(sent, [['/api/security/my-dashboard', { card: 'weather', part: 'zones_off', value: ['Garage'] }]]);
});

test('pins are read from the account, saved as one list, and copies are given out', async () => {
  const sent = [];
  const { window } = load({ pins: ['zone:Office', 5] });
  window.dashboardFetch = (url, options) => {
    sent.push(JSON.parse(options.body));
    return Promise.resolve({ ok: true, json: () => Promise.resolve({ prefs: { pins: JSON.parse(options.body).value } }) });
  };

  assert.deepEqual([...window.dashboardHomePrefs.pins()], ['zone:Office']);
  window.dashboardHomePrefs.pins().push('device:x');
  assert.equal(window.dashboardHomePrefs.pins().length, 1);
  await window.dashboardHomePrefs.set('smarthome', 'pins', ['zone:Office', 'device:tapo:1']);
  assert.deepEqual(sent, [{ card: 'smarthome', part: 'pins', value: ['zone:Office', 'device:tapo:1'] }]);
  assert.equal(window.dashboardHomePrefs.pins().length, 2);
});
