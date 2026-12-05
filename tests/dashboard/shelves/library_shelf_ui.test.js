// Run with: node --test tests/dashboard/shelves/library_shelf_ui.test.js
// Executes the real card script (and the parts it borrows) against a minimal DOM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const read = name => fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js', name), 'utf8');
const scripts = ['dashboard-service-links.js', 'dashboard-card-search.js', 'dashboard-media-shelf.js', 'dashboard-library-shelf.js'].map(read);

class FakeNode {
  constructor(tag) {
    Object.assign(this, { tagName: tag, children: [], attrs: {}, dataset: {}, style: {},
      listeners: {}, hidden: false, className: '', textContent: '' });
    this.classList = { add: name => { this.className = `${this.className} ${name}`.trim(); } };
  }
  appendChild(child) { child.parent = this; this.children.push(child); return child; }
  append(...nodes) { nodes.forEach(n => this.appendChild(n)); }
  replaceChildren(...nodes) { this.children = []; nodes.forEach(n => this.appendChild(n)); }
  setAttribute(name, value) { this.attrs[name] = value; }
  addEventListener(type, fn) { this.listeners[type] = fn; }
  remove() {}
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
  context.window.location = context.location;
  vm.createContext(context);
  scripts.forEach(source => vm.runInContext(source, context));
  const settle = () => new Promise(resolve => setImmediate(resolve));
  const sync = async () => {
    context.window.syncDashboardHomeLibraryShelf({ querySelector: () => section });
    await settle();
  };
  return { section, calls, opened, sync, settle };
}

test('shows the current book, new covers and the count', async () => {
  const page = fixture([card()]);
  await page.sync();
  assert.equal(page.section.hidden, false);
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title')[0]), 'Dracula');
  assert.equal(button(page.section, 'Read').href, 'https://library.kotibot.lan/read/1/epub');
  assert.equal(all(page.section, 'dashboard-home-library-cover')[0].href, 'https://library.kotibot.lan/book/7');
  assert.match(text(page.section), /41 books/);
});

test('the pager steps through the Reading shelf', async () => {
  const page = fixture([card()]);
  await page.sync();
  all(page.section, 'dashboard-home-nowplaying-step')[1].listeners.click();
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title')[0]), 'Emma');
});

test('nothing being read leaves the Library head, covers and search, no buttons', async () => {
  const page = fixture([card({ reading: [] })]);
  await page.sync();
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title')[0]), 'Library');
  assert.equal(all(page.section, 'dashboard-home-light-btn').length, 0);
  assert.equal(all(page.section, 'dashboard-home-library-foot').length, 1);
});

test('Finished and Remove post for that book and reload the card', async () => {
  const page = fixture([card(), card({ reading: [book(2, 'Emma')] })]);
  await page.sync();
  button(page.section, 'Finished').listeners.click();
  await page.settle();
  await page.settle();
  assert.ok(page.calls.includes('POST /api/shelves/calibre/books/1/finished'));
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title')[0]), 'Emma');
  button(page.section, 'Remove').listeners.click();
  await page.settle();
  assert.ok(page.calls.includes('POST /api/shelves/calibre/books/2/remove'));
});

test('search opens the Library with the typed text', async () => {
  const page = fixture([card()]);
  await page.sync();
  const form = all(page.section, 'dashboard-home-card-search')[0];
  all(page.section, 'dashboard-home-card-search-btn')[0].listeners.click();
  all(form, 'dashboard-home-card-search-input')[0].value = 'time & tide';
  form.listeners.submit({ preventDefault() {} });
  assert.equal(page.opened[0][0], 'https://library.kotibot.lan/search?query=time%20%26%20tide');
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
