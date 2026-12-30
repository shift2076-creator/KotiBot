// Run with: node --test tests/dashboard/shelves/library_shelf_ui.test.js
// Executes the real card script (and the parts it borrows) against a minimal DOM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const read = name => fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js', name), 'utf8');
const scripts = ['dashboard-service-links.js', 'dashboard-card-search.js', 'dashboard-home-prefs.js', 'dashboard-row.js', 'dashboard-card-header.js', 'dashboard-nowplaying.js', 'dashboard-home-sections.js', 'dashboard-media-shelf.js',
  'dashboard-library-shelf.js'].map(read);

let bodyWidth = 0;

class FakeNode {
  constructor(tag) {
    Object.assign(this, { tagName: tag, children: [], attrs: {}, dataset: {}, style: { setProperty(name, value) { this[name] = value; } },
      listeners: {}, hidden: false, className: '', textContent: '' });
    this.classList = { add: name => { this.className = `${this.className} ${name}`.trim(); } };
  }
  appendChild(child) { child.parent = this; this.children.push(child); return child; }
  append(...nodes) { nodes.forEach(n => this.appendChild(n)); }
  replaceChildren(...nodes) { this.children = []; nodes.forEach(n => this.appendChild(n)); }
  setAttribute(name, value) { this.attrs[name] = value; }
  addEventListener(type, fn) { this.listeners[type] = fn; }
  insertBefore(child, before) { child.parent = this; this.children.splice(Math.max(this.children.indexOf(before), 0), 0, child); return child; }
  get clientWidth() { return this.own ?? (String(this.className).includes('dashboard-home-library-body') ? bodyWidth : 0); }
  set clientWidth(value) { this.own = value; }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(child => child !== this); }
}

const all = (node, name, found = []) => {
  if (String(node.className).split(' ').includes(name)) found.push(node);
  node.children.forEach(child => all(child, name, found));
  return found;
};
const text = node => [node.textContent, ...node.children.map(text)].join('');
const button = (section, label) => all(section, 'dashboard-home-light-btn').find(n => text(n) === label);
const book = (id, title) => ({ id, title, author: 'Someone', format: 'epub', cover: `/api/shelves/calibre/cover/${id}` });
const card = (extra = {}) => ({ ok: true, available: true, count: 41,
  reading: [book(1, 'Dracula'), book(2, 'Emma')], added: [book(7, 'Walden')], ...extra });

function fixture(replies, boot) {
  const section = new FakeNode('section');
  section.hidden = true;
  const calls = [];
  const opened = [];
  const context = {
    window: { open: (...args) => opened.push(args), KOTIBOT_LIBRARY_BOOTSTRAP: boot },
    location: { protocol: 'https:', hostname: 'kotibot.lan' },
    document: { createElement: tag => new FakeNode(tag), querySelector: () => section },
    fetch: async (url, options = {}) => {
      calls.push(options.method ? `${options.method} ${url}` : url);
      if (options.method === 'POST') return { ok: true };
      const body = replies.length > 1 ? replies.shift() : replies[0];
      return { ok: true, json: async () => body };
    },
  };
  Object.assign(context, { setTimeout, clearTimeout });
  context.window.location = context.location;
  vm.createContext(context);
  scripts.forEach(source => vm.runInContext(source, context));
  const settle = () => new Promise(resolve => setImmediate(resolve));
  const sync = async () => {
    context.window.syncDashboardHomeLibraryShelf({ querySelector: () => section });
    await settle();
  };
  return { section, calls, opened, sync, settle, context };
}

test('shows the current book and new covers, with no label or count', async () => {
  const page = fixture([card()]);
  await page.sync();
  assert.equal(page.section.hidden, false);
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title').at(-1)), 'Dracula');
  assert.equal(button(page.section, 'Read').href, 'https://library.kotibot.lan/read/1/epub');
  assert.equal(all(page.section, 'dashboard-home-library-cover')[0].href, 'https://library.kotibot.lan/read/7/epub');
  assert.doesNotMatch(text(page.section), /\d+ books|Just added/);
});

test('the side chevrons loop through the Reading shelf', async () => {
  const page = fixture([card()]);
  await page.sync();
  const title = () => text(all(page.section, 'dashboard-home-nowplaying-title').at(-1));
  const chevrons = () => all(page.section, 'dashboard-home-pager');
  assert.equal(chevrons().length, 2);
  chevrons()[0].listeners.click();
  assert.equal(title(), 'Emma');
  chevrons()[1].listeners.click();
  assert.equal(title(), 'Dracula');
});

test('new covers come four to a page with their own looping chevrons, centred when short', async () => {
  const added = [11, 12, 13, 14, 15].map(n => book(n, `Book ${n}`));
  const page = fixture([card({ reading: [book(1, 'Dracula')], added })]);
  await page.sync();
  const row = () => all(page.section, 'dashboard-home-library-covers')[0];
  const chevrons = () => all(page.section, 'dashboard-home-pager');
  assert.equal(chevrons().length, 2);
  assert.equal(row().children.length, 4);
  chevrons()[0].listeners.click();
  assert.equal(row().children.length, 1);
  assert.match(row().className, /is-short/);
  chevrons()[1].listeners.click();
  assert.equal(row().children.length, 4);
});

test('nothing being read leaves the Library head, covers and search, no buttons', async () => {
  const page = fixture([card({ reading: [] })]);
  await page.sync();
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title')[0]), 'Library');
  assert.equal(all(page.section, 'dashboard-home-light-btn').length, 0);
  assert.equal(all(page.section, 'dashboard-home-card-search').length, 1);
});

test('Remove posts for that book and reloads the card; there is no Finished button', async () => {
  const page = fixture([card(), card({ reading: [book(2, 'Emma')] })]);
  await page.sync();
  assert.equal(button(page.section, 'Finished'), undefined);
  button(page.section, 'Remove').listeners.click();
  await page.settle();
  await page.settle();
  assert.ok(page.calls.includes('POST /api/shelves/calibre/books/1/remove'));
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title').at(-1)), 'Emma');
});

test('the current book is laid out like Arcade: row, poster, main with name, line and buttons Read and Remove', async () => {
  const page = fixture([card()]);
  await page.sync();
  const [row] = all(page.section, 'dashboard-home-nowplaying');
  assert.deepEqual(row.children.map(n => n.className.split(' ')[0]), ['dashboard-home-nowplaying-poster', 'dashboard-home-nowplaying-main']);
  assert.deepEqual(row.children[1].children.map(n => n.className.split(' ')[0]),
    ['dashboard-home-nowplaying-line', 'dashboard-home-nowplaying-meta', 'dashboard-home-nowplaying-controls']);
  assert.deepEqual(all(row, 'dashboard-home-light-btn').map(text), ['Read', 'Remove']);
});

const openSearch = section => all(section, 'card-tool')
  .find(n => !n.className.includes('dashboard-home-card-tool')).listeners.click();
const type = (section, value) => {
  const input = all(section, 'dashboard-home-card-search-input')[0];
  input.value = value;
  input.listeners.input();
};
const pause = () => new Promise(resolve => setTimeout(resolve, 450));
const message = section => text(all(section, 'dashboard-home-news-empty')[0]);

test('search shows what Calibre-Web finds inside the card and opens nothing', async () => {
  const page = fixture([card(), { ok: true, available: true, books: [book(30, 'Time & Tide')] }]);
  await page.sync();
  openSearch(page.section);
  assert.equal(message(page.section), 'Type a title or author');
  type(page.section, 'time & tide');
  assert.equal(message(page.section), 'Searching…');
  await pause();
  assert.equal(page.calls.at(-1), '/api/shelves/calibre/search?q=time%20%26%20tide');
  assert.equal(text(all(page.section, 'dashboard-home-library-result-title')[0]), 'Time & Tide');
  assert.equal(all(page.section, 'dashboard-home-library-cover')[0].href, 'https://library.kotibot.lan/read/30/epub');
  assert.equal(button(page.section, 'Read'), undefined);
  assert.equal(page.opened.length, 0);
});

test('no matches and a failed search each say so; closing brings the card back', async () => {
  const page = fixture([card(), { ok: true, available: true, books: [] }, { ok: true, available: false }, card()]);
  await page.sync();
  openSearch(page.section);
  type(page.section, 'zzz');
  await pause();
  assert.equal(message(page.section), 'No matches');
  type(page.section, 'zzzz');
  await pause();
  assert.equal(message(page.section), 'Search is unavailable');
  openSearch(page.section);
  assert.equal(all(page.section, 'dashboard-home-library-results').length, 0);
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title').at(-1)), 'Dracula');
});

test('typing while a search is running sends only the latest text afterwards', async () => {
  const page = fixture([card(), { ok: true, available: true, books: [] }]);
  await page.sync();
  openSearch(page.section);
  const input = all(page.section, 'dashboard-home-card-search-input')[0];
  const enter = value => {
    input.value = value;
    input.listeners.input();
    all(page.section, 'dashboard-home-card-search')[0].listeners.submit({ preventDefault() {} });
  };
  enter('a');
  enter('ab');
  enter('abc');
  await page.settle();
  await page.settle();
  const searches = page.calls.filter(url => url.includes('/search?'));
  assert.deepEqual(searches.map(url => url.split('q=')[1]), ['a', 'abc']);
});

test('the card from the HTML is drawn without a request; no sign-in keeps it hidden', async () => {
  const warm = fixture([card()], { ready: true, ...card() });
  await warm.sync();
  assert.equal(warm.section.hidden, false);
  assert.equal(warm.calls.length, 0);
  const none = fixture([{ ok: true, available: false }]);
  await none.sync();
  assert.equal(none.section.hidden, true);
});

test('opening a new cover adds it to Reading and shows it as the current book', async () => {
  const after = card({ reading: [book(7, 'Walden'), book(1, 'Dracula'), book(2, 'Emma')] });
  const page = fixture([card(), after]);
  await page.sync();
  all(page.section, 'dashboard-home-library-cover')[0].listeners.click();
  for (let turn = 0; turn < 4; turn += 1) await page.settle();
  assert.ok(page.calls.includes('POST /api/shelves/calibre/books/7/reading'));
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title').at(-1)), 'Walden');
});

test('the title row is first and says Library, with the search; covers are never inside it', async () => {
  const page = fixture([card()]);
  await page.sync();
  const [body] = all(page.section, 'dashboard-home-library-body');
  const head = body.children[0];
  assert.equal(head.className.split(' ')[0], 'dashboard-home-nowplaying-head');
  assert.equal(text(all(head, 'dashboard-home-nowplaying-title')[0]), 'Library');
  assert.equal(all(head, 'card-tool').length > 0, true);
  assert.equal(all(page.section, 'dashboard-home-nowplaying-head').length, 1);
  assert.equal(all(head, 'dashboard-home-nowplaying-poster').length, 0);
  assert.deepEqual(all(page.section, 'dashboard-home-nowplaying-title').map(text).slice(1), ['Dracula']);
  assert.deepEqual(all(page.section, 'dashboard-home-section').map(node => node.attrs['aria-label']), ['Now playing', 'Recently added']);
});

test('with no new books there is no Recently added section', async () => {
  const page = fixture([card({ added: [] })]);
  await page.sync();
  assert.deepEqual(all(page.section, 'dashboard-home-nowplaying-title').map(text).slice(1), ['Dracula']);
  assert.equal(all(page.section, 'dashboard-home-recent').length, 0);
});

test('Recently added has its own band, with or without a current book', async () => {
  const both = fixture([card({ reading: [book(1, 'Dracula')], added: [book(11, 'A')] })]);
  await both.sync();
  assert.equal(all(both.section, 'dashboard-home-recent').length, 1);
  const none = fixture([card({ reading: [], added: [book(11, 'A')] })]);
  await none.sync();
  assert.equal(all(none.section, 'dashboard-home-recent').length, 1);
});

test('the Library card has no watermark and its Read button carries an open book', async () => {
  const page = fixture([card({ reading: [book(1, 'Dracula')], added: [book(20, 'New')] })]);
  await page.sync();
  assert.equal(all(page.section, 'dashboard-home-watermark-area').length, 0);
  assert.equal(all(page.section, 'dashboard-home-watermark').length, 0);
  assert.equal(all(page.section, 'dashboard-home-marks').length, 0);
  const [read] = all(page.section, 'is-primary');
  assert.equal(all(read, 'koti-fa-book-open').length, 1);
  assert.equal(all(read, 'koti-fa-play').length, 0);
});

test('as many new covers fit as the row holds, never fewer than four, and the count follows the width', async () => {
  const added = Array.from({ length: 12 }, (_, n) => book(20 + n, `Book ${n}`));
  const count = async width => {
    bodyWidth = width;
    const page = fixture([card({ reading: [book(1, 'Dracula')], added })]);
    await page.sync();
    return all(page.section, 'dashboard-home-library-covers')[0];
  };
  assert.equal((await count(308)).children.length, 4);
  assert.equal((await count(200)).children.length, 4);
  assert.equal((await count(483)).children.length, 5);
  assert.equal((await count(483)).style['--cover-count'], '5');
  assert.equal((await count(0)).children.length, 4);
  bodyWidth = 0;
});

test('a shelf opens its own page and is not added to Reading', async () => {
  const page = fixture([{ ok: true, available: true, reading: [], added: [], more: { shelves: [
    { kind: 'shelf', id: 6, title: 'Sea stories', author: '', format: '', cover: '' }] } }]);
  vm.runInContext(`window.dashboardHomePrefs = {
    categories: () => [['now'], ['added'], ['shelves']], pres: () => 'now', now: () => false,
    shelf: () => ({ on: true, view: 'rows', rows: 1, labels: false, base: 'added', category: 'shelves' }),
    blank: () => {}, placeMenu: () => {} };`, page.context);
  await page.sync();
  const tile = all(page.section, 'dashboard-home-library-cover')[0];
  assert.equal(tile.href, 'https://library.kotibot.lan/shelf/6');
  assert.equal(tile.listeners.click, undefined);
  assert.deepEqual(page.calls, ['/api/shelves/calibre/card?lists=shelves']);
});
