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

const cardPager = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-card-pager.js'), 'utf8');
const headerTemplate = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-card-header.js'), 'utf8');
const rowTemplate = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-row.js'), 'utf8');

const cardSections = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-home-sections.js'), 'utf8');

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
const page = (items, over = {}) => ({ ok: true, available: true, items, has_more: false, ...over });
const rows = section => walk(section).filter(n => has(n, 'dashboard-home-docs-tile'));
const titles = section => rows(section).map(r => r.children[1].textContent);

// answer: (url) => page object; the default serves `items` for the added tab.
async function run(items, { bootstrap, answer, early, prefs, hostname = 'kotibot.lan' } = {}) {
  const faded = [];
  const calls = [];
  const window = { dashboardFadeIn: node => faded.push(node), location: { hostname } };

  if (bootstrap !== undefined) window.KOTIBOT_DOCS_BOOTSTRAP = bootstrap;
  if (prefs) window.dashboardHomePrefs = prefs;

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
  vm.runInContext(headerTemplate, ctx);
  vm.runInContext(rowTemplate, ctx);
  vm.runInContext(cardPager, ctx);
  vm.runInContext(cardSections, ctx);
  vm.runInContext(source, ctx);
  window.syncDashboardHomeDocumentsShelf(home);
  if (early) early(section);
  await flush();

  return { section, window, calls, faded, home };
}

test('the first page that came with the HTML is drawn at once, with no request and no fade', async () => {
  const list = [doc('Electric bill'), doc('Lease')];
  let early;
  const { section, calls, faded } = await run(list, { bootstrap: { ready: true, ...page(list) }, early: s => { early = titles(s); } });

  assert.deepEqual(early, ['Electric bill', 'Lease'], 'files exist on the first frame');
  assert.deepEqual(calls, []);
  assert.deepEqual(faded.filter(n => rows(section).includes(n)), []);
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
  const { section, faded } = await run(list, { early: s => { early = { hidden: s.hidden, rows: rows(s).length }; } });

  assert.deepEqual(early, { hidden: false, rows: 0 });
  assert.deepEqual(titles(section), ['A', 'B']);
  assert.ok(rows(section).every(r => faded.includes(r)));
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
  const list = ['pdf', 'docx', 'csv', 'jpg', '../x', '', 'constructor'].map((extension, i) => doc(`d${i}`, { extension }));
  const { section } = await run(list, { bootstrap: { ready: true, ...page(list) } });
  const pictures = rows(section).map(r => r.children[0]);
  const names = ['file-pdf', 'file-word', 'file-csv', 'file-image', 'file', 'file', 'file'];

  assert.deepEqual(pictures.map(p => p.className), names.map(n => `koti-icon koti-fa-${n} dashboard-home-docs-icon`));
  assert.deepEqual(pictures.map(p => p.attributes['aria-label']).slice(3, 5), ['JPG file', 'File']);
});

test('every file icon is registered, in the repository, and coloured by kind', () => {
  const read = file => fs.readFileSync(path.resolve(__dirname, '../../..', file), 'utf8');
  const listed = [...source.match(/Object\.entries\(\{([^}]+)\}/)[1].matchAll(/"(file[a-z-]*)":/g)].map(m => m[1]);
  const registry = read('static/css/kotibot-icons.css');
  const style = read('static/css/style.css');

  assert.equal(listed.length, 9);

  for (const name of [...listed, 'file', 'file-pdf-letters', 'file-csv-letters']) {
    assert.ok(registry.includes(`.koti-fa-${name} { --koti-icon-url: url("../img/dashboard-icons/fas__${name}.svg"); }`), name);
    assert.ok(read(`static/img/dashboard-icons/fas__${name}.svg`).includes('<path'), name);
  }

  for (const name of ['pdf', 'word', 'excel', 'csv', 'powerpoint', 'image', 'zipper']) assert.ok(style.includes(`.koti-fa-file-${name}`), name);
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

  assert.deepEqual(walk(section).filter(n => n.tag === 'button' && !has(n, 'card-tool') && !has(n, 'dashboard-home-pager')), []);
  assert.ok(calls.every(u => !u.includes('tab=')));
});

test('the first request asks for enough files to fill the rows of a wide card', async () => {
  const { calls } = await run([doc('A')]);

  assert.match(calls[0], /limit=50&offset=0/);
});

test('the card shows two rows, and three rows of four when narrow', () => {
  const css = fs.readFileSync(path.resolve(__dirname, '../../..', 'static/css/style.css'), 'utf8');

  assert.ok(css.includes('block-size: calc(var(--cell-height) * var(--cell-rows));'), 'rows touch');
  assert.ok(css.includes('--cell-rows: var(--docs-rows, 2);'));
  assert.ok(css.includes('gap: 0 calc(var(--inner-space) * .5);'), 'no space between rows');
  assert.ok(css.includes('2.6em + (var(--inner-space) * 2.7) + 2px);'), 'room for both name lines');
  assert.match(css, /@container home-docs \(width < 28rem\) \{\s+\.dashboard-home-docs-grid \{\s+--docs-rows: 3;\s+grid-template-columns: repeat\(4, minmax\(0, var\(--cell-width\)\)\);/);
});

test('the card title is the name alone, linking to Paperless', async () => {
  const { section } = await run([doc('A')]);
  const [brand] = section.children[0].children;
  const [title] = brand.children;

  assert.equal(title.textContent, 'Documents');
  assert.equal(brand.tag, 'a');
  assert.equal(brand.href, 'https://paperless.kotibot.lan/documents');

  assert.equal(brand.className, 'dashboard-home-nowplaying-brand');
  assert.equal(brand.children.length, 1);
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

test('the card is the title row and the files, with nothing under them', async () => {
  const { section } = await run([doc('A')]);

  assert.deepEqual(section.children.slice(2).map(n => n.className),
    ['dashboard-home-pager is-previous', 'dashboard-home-pager is-next']);
  assert.ok(has(section.children[1], 'dashboard-home-docs-grid'));
});

test('the chevrons turn the files a page at a time and hide at either end', async () => {
  const list = Array.from({ length: 14 }, (_, i) => doc(`f${i}`));
  const { section } = await run(list, { bootstrap: { ready: true, ...page(list) } });
  const [previous, next] = section.children.slice(2);

  assert.equal(rows(section).length, 12);
  assert.deepEqual([previous.hidden, next.hidden], [true, false]);
  next.listeners.click();
  assert.deepEqual(titles(section), ['f12', 'f13']);
  assert.deepEqual([previous.hidden, next.hidden], [false, true]);
  previous.listeners.click();
  assert.equal(titles(section)[0], 'f0');
});

test('every kind draws its symbol over a white page, and each symbol file exists', () => {
  const root = path.resolve(__dirname, '../../..');
  const style = fs.readFileSync(path.join(root, 'static/css/style.css'), 'utf8');

  for (const name of ['pdf', 'word', 'excel', 'csv', 'powerpoint', 'image', 'zipper', 'lines', 'code']) {
    const rule = style.match(new RegExp(`\\.dashboard-home-docs-icon\\.koti-fa-file-${name} \\{[^}]*--symbol: url\\("\\.\\./([^"]+)"\\)`));

    assert.ok(rule, name);
    assert.ok(fs.readFileSync(path.join(root, 'static', rule[1]), 'utf8').includes('<path'), name);
  }

  assert.match(style, /\.dashboard-home-docs-icon::after \{[^}]*background: var\(--symbol-color, var\(--paper-grey\)\);/);
});

test('the card never builds its page with innerHTML', () => {
  assert.ok(!source.includes('innerHTML'));
});

test('the card asks for the row menu, and a picked count sets the grid rows', async () => {
  const list = [doc('A')];
  const { section, window, home } = await run(list);
  const grid = () => section.children[1];
  const set = [];
  grid().style = { setProperty: (name, value) => set.push([name, value]), removeProperty: name => set.push([name]) };

  window.dashboardHomePrefs = { documentRows: () => 4 };
  window.syncDashboardHomeDocumentsShelf(home);
  assert.deepEqual(set.at(-1), ['--docs-rows', '4']);
  assert.match(source, /attachDashboardCardTools\("documents", head, search, rowsShown\)/);
});

test('the beehive draws the same files as houses, a row down and a row up', async () => {
  const list = [1, 2, 3, 4, 5].map(n => doc(`File ${n}`));
  const { section } = await run(list, { prefs: { documentView: () => 'beehive', documentRows: () => 2 } });
  const lines = walk(section).filter(n => has(n, 'dashboard-home-row'));

  assert.deepEqual(lines.map(line => line.children.length), [4, 3]);
  const houses = lines.flatMap(line => line.children).filter(n => !has(n, 'is-blank')).map(cell => cell.children[0]);
  assert.deepEqual(houses.map(house => house.children[1].textContent), list.map(d => d.title));
  assert.deepEqual(houses.map(house => has(house.children[0], 'dashboard-home-docs-cover')), Array(5).fill(true));
  assert.deepEqual(lines[1].children.map(n => has(n, 'is-blank')), [false, true, true]);
});
