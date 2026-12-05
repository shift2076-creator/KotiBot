// Run with: node --test tests/dashboard/shelves/documents_shelf.test.js
// Executes the real Documents card code against a minimal DOM with hostile text.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-documents-shelf.js'), 'utf8');
const links = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-service-links.js'), 'utf8');

const cardSearch = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-card-search.js'), 'utf8');

class Node {
  constructor(tag) {
    this.tag = tag;
    this.children = [];
    this.dataset = {};
    this.attributes = {};
    this.className = '';
    this.textContent = '';
    this.hidden = false;
    this.value = '';
    this.listeners = {};
  }
  appendChild(child) { this.children.push(child); return child; }
  replaceChildren(...kids) { this.children = kids; }
  removeChild(child) { this.children = this.children.filter(c => c !== child); }
  insertBefore(node, ref) {
    this.children = this.children.filter(c => c !== node);
    this.children.splice(ref ? this.children.indexOf(ref) : this.children.length, 0, node);
  }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  focus() { this.focused = true; }
}

const walk = n => [n, ...n.children.flatMap(walk)];
const has = (n, name) => n.className.split(' ').includes(name);
const flush = (ms = 20) => new Promise(resolve => setTimeout(resolve, ms));

let counter = 0;
const now = new Date().toISOString();
const doc = (title, over = {}) => ({ id: ++counter, title, correspondent: 'Utility Co', type: 'Bill', extension: 'pdf', created: now, added: now, modified: now, ...over });
const page = (items, over = {}) => ({ ok: true, available: true, items, has_more: false, inbox_count: 0, ...over });
const rows = section => walk(section).filter(n => has(n, 'dashboard-home-docs-tile'));
const titles = section => rows(section).map(r => r.children[1].textContent);
const bar = section => walk(section).find(n => has(n, 'dashboard-home-news-bar'));

// answer: (url) => page object; the default serves `items` for the added tab.
async function run(items, { bootstrap, answer, early, hostname = 'kotibot.lan' } = {}) {
  const faded = [];
  const calls = [];
  const window = { dashboardFadeIn: node => faded.push(node), location: { hostname } };

  if (bootstrap !== undefined) window.KOTIBOT_DOCS_BOOTSTRAP = bootstrap;

  const section = new Node('section');
  const home = { querySelector: () => section };
  const ctx = {
    window,
    document: { createElement: tag => new Node(tag), querySelector: () => section },
    fetch: async url => {
      calls.push(url);
      const body = answer ? answer(url) : page(items);

      return { ok: body !== null, json: async () => body };
    },
    Date, JSON, Number, Math, Promise, String, Array, Set, Map, Boolean, RegExp, encodeURIComponent, clearTimeout, setTimeout,
  };

  vm.createContext(ctx);
  vm.runInContext(links, ctx);
  vm.runInContext(cardSearch, ctx);
  vm.runInContext(source, ctx);
  window.syncDashboardHomeDocumentsShelf(home);
  if (early) early(section);
  await flush();

  return { section, window, calls, faded, home };
}

test('the first page that came with the HTML is drawn at once, with no request and no fade', async () => {
  const list = [doc('Electric bill'), doc('Lease')];
  let early;
  const { section, calls, faded } = await run(list, { bootstrap: { ready: true, ...page(list, { inbox_count: 3 }) }, early: s => { early = titles(s); } });

  assert.deepEqual(early, ['Electric bill', 'Lease'], 'files exist on the first frame');
  assert.deepEqual(calls, []);
  assert.deepEqual(faded.filter(n => rows(section).includes(n)), []);
  assert.equal(walk(section).find(n => has(n, 'dashboard-home-news-toggle')).hidden, false);
});

test('someone with no Paperless access never gets a card or a request', async () => {
  let early;
  const { calls } = await run([], { bootstrap: { ready: true, available: false }, early: s => { early = s.hidden; } });

  assert.equal(early, true);
  assert.deepEqual(calls, []);
});

test('without the first page the card is blocked out at full size, then the files fade in', async () => {
  const list = [doc('A'), doc('B')];
  let early;
  const { section, faded } = await run(list, { early: s => { early = { hidden: s.hidden, rows: rows(s).length, pending: has(bar(s), 'is-pending') }; } });

  assert.deepEqual(early, { hidden: false, rows: 0, pending: true });
  assert.deepEqual(titles(section), ['A', 'B']);
  assert.ok(!has(bar(section), 'is-pending'));
  assert.ok(rows(section).every(r => faded.includes(r)));
  assert.ok(faded.includes(bar(section)));
});

test('a card that turns out to have no access hides itself', async () => {
  const { section } = await run([], { answer: () => ({ ok: true, available: false }) });

  assert.equal(section.hidden, true);
});

test('a file links to the document in Paperless by its number and shows its name and details', async () => {
  const d = doc('<img src=x onerror=alert(1)>');
  const { section } = await run([d], { bootstrap: { ready: true, ...page([d]) } });
  const file = rows(section)[0];

  assert.equal(file.children[1].textContent, '<img src=x onerror=alert(1)>');
  assert.equal(file.href, `https://paperless.kotibot.lan/documents/${d.id}/details`);
  assert.equal(file.rel, 'noopener noreferrer');
  assert.match(file.title, /Utility Co · Bill · just now$/);
});

test('each file gets the icon for its type, and an unknown type gets the blank page', async () => {
  const list = [doc('a'), doc('b', { extension: 'txt' }), doc('c', { extension: '../x' }), doc('d', { extension: '' })];
  const { section } = await run(list, { bootstrap: { ready: true, ...page(list) } });
  const pictures = rows(section).map(r => r.children[0]);

  assert.deepEqual(pictures.map(p => p.src), ['pdf', 'txt', 'blank', 'blank'].map(n => `/static/img/file-icons/${n}.svg`));

  for (const p of pictures) assert.ok(fs.existsSync(path.resolve(__dirname, '../../..', p.src.slice(1))), p.src);
});

test('every listed file type has its icon in the repository', () => {
  const listed = source.match(/const ICONS = new Set\(\[([^\]]+)\]/)[1].match(/[a-z0-9]+/g);

  for (const name of [...listed, 'blank']) assert.ok(fs.existsSync(path.resolve(__dirname, '../../..', `static/img/file-icons/${name}.svg`)), name);
});

test('links follow the domain the page was opened on, whatever public address the server sent', async () => {
  const d = doc('Lease');
  const href = s => rows(s)[0].href;
  const boot = over => ({ bootstrap: { ready: true, ...page([d], over) } });
  const sent = { link_base: 'https://paperless.kotibot.lan/' };

  assert.equal(href((await run([d], { ...boot(sent), hostname: 'kotibot.lan' })).section), `https://paperless.kotibot.lan/documents/${d.id}/details`);
  assert.equal(href((await run([d], { ...boot(sent), hostname: 'kotibot.app' })).section), `https://paperless.kotibot.app/documents/${d.id}/details`);
});

test('off the kotibot domains the server public address is used, and anything not http(s) is ignored', async () => {
  const d = doc('Lease');
  const href = s => rows(s)[0].href;
  const boot = over => ({ bootstrap: { ready: true, ...page([d], over) }, hostname: '192.168.4.90' });
  const good = await run([d], boot({ link_base: 'https://paperless.kotibot.lan/' }));
  const bad = await run([d], boot({ link_base: 'javascript:alert(1)' }));

  assert.equal(href(good.section), `https://paperless.kotibot.lan/documents/${d.id}/details`);
  assert.equal(href(bad.section), `https://192.168.4.90:8085/documents/${d.id}/details`);
});

test('there are no tabs: one list is asked for', async () => {
  const { section, calls } = await run([doc('A')]);

  assert.deepEqual(walk(section).filter(n => n.tag === 'button' && !has(n, 'dashboard-home-card-search-btn')), []);
  assert.ok(calls.every(u => !u.includes('tab=')));
});

test('the first request asks for enough files to fill the rows of a wide card', async () => {
  const { calls } = await run([doc('A')]);

  assert.match(calls[0], /limit=50&offset=0/);
});

test('the card shows two rows, and three by three when narrow', () => {
  const css = fs.readFileSync(path.resolve(__dirname, '../../..', 'static/css/style.css'), 'utf8');

  assert.ok(css.includes('var(--docs-rows, 2)'));
  assert.match(css, /@container home-docs \(width < 28rem\) \{\s+\.dashboard-home-docs-grid \{\s+--docs-rows: 3;\s+grid-template-columns: repeat\(3, var\(--docs-tile-width\)\);/);
});

test('the card carries the Paperless mark in the same circle as the Jellyfin one', async () => {
  const { section } = await run([doc('A')]);
  const [brand, title] = section.children[0].children;

  assert.equal(title.textContent, 'Documents');
  assert.equal(brand.tag, 'a');
  assert.equal(brand.href, 'https://paperless.kotibot.lan/documents');

  assert.equal(brand.className, 'ui-icon-circle dashboard-home-mode-circle dashboard-home-nowplaying-brand');
  assert.equal(brand.children[0].src, '/static/img/paperless-icon.svg');
});

test('searching asks the server after a short pause', async () => {
  const { section, calls } = await run([doc('A')], { bootstrap: { ready: true, ...page([doc('A')]) } });
  const input = walk(section).find(n => n.tag === 'input');

  input.value = 'lease';
  input.listeners.input();
  await flush(350);

  assert.ok(calls.some(u => u.includes('q=lease')));
});

test('an empty list says so, and a failed refresh keeps what is showing', async () => {
  const list = [doc('Keep me')];
  const { section, window, home } = await run(list, { bootstrap: { ready: true, ...page(list) }, answer: () => null });

  window.syncDashboardHomeDocumentsShelf(home);
  await flush();
  assert.deepEqual(titles(section), ['Keep me']);

  const empty = await run([], { answer: () => page([]) });

  assert.equal(walk(empty.section).find(n => has(n, 'dashboard-home-news-empty')).textContent, 'No documents yet');
});

test('the inbox count shows only when something is waiting', async () => {
  const none = await run([], { bootstrap: { ready: true, ...page([doc('A')], { inbox_count: 0 }) } });
  const some = await run([], { bootstrap: { ready: true, ...page([doc('A')], { inbox_count: 7 }) } });
  const link = s => walk(s).find(n => has(n, 'dashboard-home-news-toggle'));

  assert.equal(link(none.section).hidden, true);
  assert.equal(link(some.section).hidden, false);
  assert.equal(link(some.section).children[1].textContent, '7');
});

test('the card never builds its page with innerHTML', () => {
  assert.ok(!source.includes('innerHTML'));
});
