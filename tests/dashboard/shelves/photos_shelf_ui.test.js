// Run with: node --test tests/dashboard/shelves/photos_shelf_ui.test.js
// Executes the real card script (and the parts it borrows) against a minimal DOM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const read = name => fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js', name), 'utf8');
const scripts = ['dashboard-service-links.js', 'dashboard-card-search.js', 'dashboard-home-prefs.js', 'dashboard-row.js', 'dashboard-card-header.js', 'dashboard-nowplaying.js', 'dashboard-home-sections.js', 'dashboard-media-shelf.js',
  'dashboard-photos-shelf.js'].map(read);

class FakeNode {
  constructor(tag) {
    Object.assign(this, { tagName: tag, children: [], attrs: {}, dataset: {}, style: { setProperty(name, value) { this[name] = value; } },
      listeners: {}, hidden: false, className: '', textContent: '' });
    this.classList = { add: name => { this.className = `${this.className} ${name}`.trim(); } };
  }
  appendChild(child) { child.parent = this; this.children.push(child); return child; }
  append(...nodes) { nodes.forEach(n => this.appendChild(n)); }
  insertBefore(child, before) { child.parent = this; this.children.splice(Math.max(this.children.indexOf(before), 0), 0, child); return child; }
  replaceChildren(...nodes) { this.children = []; nodes.forEach(n => this.appendChild(n)); }
  setAttribute(name, value) { this.attrs[name] = value; }
  addEventListener(type, fn) { this.listeners[type] = fn; }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(child => child !== this); }
}

const all = (node, name, found = []) => {
  if (String(node.className).split(' ').includes(name)) found.push(node);
  node.children.forEach(child => all(child, name, found));
  return found;
};
const text = node => [node.textContent, ...node.children.map(text)].join('');
const photo = (id, extra = {}) => ({ id, title: '2007 12 Xmas', takenAt: '2007-12-10', ratio: 1.333,
  image: `/api/shelves/photos/image/${id}`, path: `/photos/gallery/alb1/${id}`, ...extra });
const card = (items, added = []) => ({ ok: true, available: true, items, added });
const many = count => Array.from({ length: count }, (unused, at) => photo(`p${at}`, { ratio: at % 2 ? 0.75 : 1.5 }));

async function shown(reply, prefs) {
  const section = new FakeNode('section');
  section.hidden = true;
  const context = {
    window: { KOTIBOT_HOME_PREFS: prefs },
    location: { protocol: 'https:', hostname: 'kotibot.lan' },
    document: { createElement: tag => new FakeNode(tag), querySelector: () => section },
    fetch: async () => ({ ok: true, json: async () => reply }),
  };
  Object.assign(context, { setTimeout, clearTimeout, Date });
  context.window.location = context.location;
  vm.createContext(context);
  scripts.forEach(source => vm.runInContext(source, context));
  context.window.syncDashboardHomePhotosShelf({ querySelector: () => section });
  await new Promise(resolve => setImmediate(resolve));
  await new Promise(resolve => setImmediate(resolve));
  return section;
}

const headings = node => all(node, 'dashboard-home-section-name').map(n => n.textContent);

test('one photo from this day is shown whole, with its link and no label', async () => {
  const section = await shown(card([photo('p1')]));
  assert.equal(section.hidden, false);
  assert.deepEqual(headings(section), ['On this day']);
  assert.equal(all(section, 'is-thin').length, 1);
  const [tile] = all(section, 'dashboard-home-album-photo');
  assert.equal(tile.href, 'https://photos.kotibot.lan/photos/gallery/alb1/p1');
  assert.equal(all(section, 'dashboard-home-album-name').length, 0, 'no labels on the photos');
});

test('three or more are fitted into three columns, in pages of up to six', async () => {
  const section = await shown(card(many(7)));
  assert.equal(all(section, 'dashboard-home-album-column').length, 3);
  assert.equal(all(section, 'dashboard-home-album-photo').length, 4);
  assert.equal(all(section, 'dashboard-home-pager').length, 2);
});

test('no photo from this day hides that section; the newest stay', async () => {
  const section = await shown(card([], [photo('n1')]));
  assert.deepEqual(headings(section), ['Recently added']);
  assert.equal(all(section, 'dashboard-home-recent').length, 1);
});

test('only "On this day" turned on and no photo from today hides the card', async () => {
  const onlyToday = { added_off: ['photos'] };
  assert.equal((await shown(card([], [photo('n1')]), onlyToday)).hidden, true);
  assert.equal((await shown(card([photo('p1')], [photo('n1')]), onlyToday)).hidden, false);
  assert.equal((await shown(card([], [photo('n1')]), { now_off: ['photos'] })).hidden, false);
});

test('nothing at all hides the card', async () => {
  assert.equal((await shown(card([], []))).hidden, true);
});

test('unexpected paths and pictures are never trusted', async () => {
  const section = await shown(card([photo('p1', { path: 'javascript:alert(1)', image: 'https://elsewhere/x.png' })]));
  assert.equal(all(section, 'dashboard-home-album-photo')[0].href, 'https://photos.kotibot.lan/photos/gallery');
  assert.equal(all(section, 'dashboard-home-media-image')[0].src, undefined);
});
