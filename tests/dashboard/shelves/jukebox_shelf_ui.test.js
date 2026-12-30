// Run with: node --test tests/dashboard/shelves/jukebox_shelf_ui.test.js
// Executes the real card script (and the parts it borrows) against a minimal DOM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const read = name => fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js', name), 'utf8');
const scripts = ['dashboard-service-links.js', 'dashboard-card-search.js', 'dashboard-home-prefs.js', 'dashboard-row.js', 'dashboard-card-header.js', 'dashboard-nowplaying.js', 'dashboard-home-sections.js', 'dashboard-media-shelf.js',
  'dashboard-jukebox-shelf.js'].map(read);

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
const item = (extra = {}) => ({ kind: 'album', id: 'al1', title: 'The Nutcracker', subtitle: 'Tchaikovsky', albumId: 'al1',
  playedAt: '2026-12-06T11:00:00Z', cover: '/api/shelves/jukebox/cover/al1', path: '/music/app/#/album/al1/show', ...extra });
const card = items => ({ ok: true, available: true, items, seed: 'a1b2c3d4' });

// Now playing as a row of named covers in the band, with the presentation off.
const LISTED = { now_off: ['jukebox'], shelf: { jukebox: 'now' }, lists: { jukebox: { added: { labels: true } } } };

function fixture(replies, boot, prefs = LISTED) {
  const section = new FakeNode('section');
  section.hidden = true;
  const asked = [];
  const context = {
    window: { KOTIBOT_JUKEBOX_BOOTSTRAP: boot, KOTIBOT_HOME_PREFS: prefs },
    location: { protocol: 'https:', hostname: 'kotibot.lan' },
    document: { createElement: tag => new FakeNode(tag), querySelector: () => section },
    fetch: async url => (asked.push(url), { ok: true, json: async () => (replies.length > 1 ? replies.shift() : replies[0]) }),
  };
  Object.assign(context, { setTimeout, clearTimeout, Date });
  context.window.location = context.location;
  vm.createContext(context);
  scripts.forEach(source => vm.runInContext(source, context));
  const settle = () => new Promise(resolve => setImmediate(resolve));
  const sync = async () => {
    context.window.syncDashboardHomeJukeboxShelf({ querySelector: () => section });
    await settle();
    await settle();
  };
  return { section, sync, asked };
}

test('the title row says Jukebox; under it each album or song with its cover, name and artist', async () => {
  const page = fixture([card([item(), item({ kind: 'song', id: 's2', title: 'Maple Leaf Rag', subtitle: 'Joplin · Rags',
    albumId: 'al2', cover: '/api/shelves/jukebox/cover/al2', path: '/music/app/#/album/al2/show' })])]);
  await page.sync();
  assert.equal(page.section.hidden, false);
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title')[0]), 'Jukebox');
  assert.equal(all(page.section, 'dashboard-home-nowplaying-brand')[0].href, '#jukebox');
  assert.equal(all(page.section, 'dashboard-home-jukebox-item').length, 2);
  assert.deepEqual(all(page.section, 'dashboard-home-jukebox-name').map(text), ['The Nutcracker', 'Maple Leaf Rag']);
  assert.deepEqual(all(page.section, 'dashboard-home-jukebox-by').map(text), ['Tchaikovsky', 'Joplin · Rags']);
  assert.equal(all(page.section, 'dashboard-home-jukebox-item')[0].href,
    'https://music.kotibot.lan/music/app/#/album/al1/show');
  assert.equal(all(page.section, 'dashboard-home-media-image')[0].src, '/api/shelves/jukebox/cover/al1');
});

test('the card comes from the page when cached, without asking the server', async () => {
  const page = fixture([{ ok: true, available: false }], { ready: true, ...card([item()]) });
  await page.sync();
  assert.equal(page.section.hidden, false);
  assert.equal(all(page.section, 'dashboard-home-jukebox-item').length, 1);
});

test('the card hides when there is nothing to show', async () => {
  const page = fixture([{ ok: true, available: false }]);
  await page.sync();
  assert.equal(page.section.hidden, true);
  assert.equal(page.section.children.length, 0);
});

test('hostile text and unexpected paths or covers are never trusted', async () => {
  const hostile = '<img src=x onerror=alert(1)>';
  const page = fixture([card([item({ title: hostile, subtitle: hostile, path: 'javascript:alert(1)', cover: 'https://evil.example/x.png' })])]);
  await page.sync();
  assert.equal(text(all(page.section, 'dashboard-home-jukebox-name')[0]), hostile);
  assert.equal(all(page.section, 'dashboard-home-jukebox-item')[0].href, 'https://music.kotibot.lan/music/');
  assert.equal(all(page.section, 'dashboard-home-media-image').length, 0);
});

test('the Jukebox carries no watermark', async () => {
  const page = fixture([card([item()])]);
  await page.sync();
  for (const name of ['dashboard-home-scatter', 'dashboard-home-marks', 'dashboard-home-watermark']) {
    assert.equal(all(page.section, name).length, 0);
  }
});

test('four to a page; the chevrons loop, and a page with room to spare is centred', async () => {
  const items = [1, 2, 3, 4, 5].map(n => item({ id: `al${n}`, title: `Album ${n}` }));
  const page = fixture([card(items)]);
  await page.sync();
  const names = () => all(page.section, 'dashboard-home-jukebox-name').map(text);
  const chevrons = () => all(page.section, 'dashboard-home-pager');
  const short = () => all(page.section, 'dashboard-home-jukebox-row')[0].className.includes('is-short');
  assert.deepEqual(names(), ['Album 1', 'Album 2', 'Album 3', 'Album 4']);
  assert.equal(short(), false);
  chevrons()[0].listeners.click();
  assert.deepEqual(names(), ['Album 5']);
  assert.equal(short(), true);
  chevrons()[1].listeners.click();
  assert.deepEqual(names(), ['Album 1', 'Album 2', 'Album 3', 'Album 4']);
});

test('a single page has no chevrons', async () => {
  const page = fixture([card([item(), item({ id: 'al2' })])]);
  await page.sync();
  assert.equal(all(page.section, 'dashboard-home-pager').length, 0);
  assert.equal(all(page.section, 'dashboard-home-jukebox-row')[0].className.includes('is-short'), true);
});

test('Recently added shows covers only, with its own chevrons in its own band', async () => {
  const added = [1, 2, 3, 4, 5].map(n => item({ id: `new${n}`, title: `New ${n}`, albumId: `new${n}` }));
  const page = fixture([{ ...card([item()]), added }], undefined, { now_off: ['jukebox'] });
  await page.sync();
  const covers = () => all(page.section, 'dashboard-home-jukebox-item');
  assert.equal(all(page.section, 'dashboard-home-recent').length, 1);
  assert.deepEqual(covers().map(node => node.attrs['aria-label']), ['New 1 · Tchaikovsky', 'New 2 · Tchaikovsky', 'New 3 · Tchaikovsky', 'New 4 · Tchaikovsky']);
  assert.deepEqual(all(page.section, 'dashboard-home-jukebox-name'), []);
  all(page.section, 'dashboard-home-pager')[0].listeners.click();
  assert.deepEqual(covers().map(node => node.title), ['New 5 · Tchaikovsky']);
});

test('with nothing played yet the card still shows what is new', async () => {
  const page = fixture([{ ...card([]), added: [item()] }], undefined, {});
  await page.sync();
  assert.equal(page.section.hidden, false);
  assert.equal(all(page.section, 'dashboard-home-jukebox-item').length, 1);
  assert.equal(all(page.section, 'dashboard-home-recent').length, 1);
});

test('two rows hold twice as many, with the short row padded to line up', async () => {
  const added = [1, 2, 3, 4, 5, 6, 7].map(n => item({ id: `new${n}`, title: `New ${n}`, albumId: `new${n}` }));
  const page = fixture([{ ...card([]), added }], undefined, { rows: { jukebox_added: 2 } });
  await page.sync();
  const rows = all(page.section, 'dashboard-home-jukebox-row');
  assert.equal(rows.length, 2);
  assert.deepEqual(rows.map(row => row.children.length), [4, 4]);
  assert.equal(all(rows[1], 'is-blank').length, 1);
  assert.equal(all(page.section, 'dashboard-home-pager').length, 0);
});

test('a part turned off is left out', async () => {
  const page = fixture([{ ...card([item()]), added: [item({ id: 'n1' })] }], undefined, { added_off: ['jukebox'] });
  await page.sync();
  assert.deepEqual(all(page.section, 'dashboard-home-section').map(node => node.attrs['aria-label']), ['Now playing']);
  assert.equal(all(page.section, 'dashboard-home-recent').length, 0);
});

test('by default the latest album is shown large under its subheader, and Recently added under its own', async () => {
  const page = fixture([{ ...card([item(), item({ id: 'al2', title: 'Second' })]), added: [item({ id: 'n1' })] }], undefined, {});
  await page.sync();
  assert.deepEqual(all(page.section, 'dashboard-home-section-name').map(text), ['Now playing', 'Recently added']);
  assert.deepEqual(all(page.section, 'dashboard-home-nowplaying-title').map(text).slice(1), ['The Nutcracker']);
  all(page.section, 'dashboard-home-pager')[1].listeners.click();
  assert.deepEqual(all(page.section, 'dashboard-home-nowplaying-title').map(text).slice(1), ['Second']);
});

test('a beehive holds a full row and a short one, centred, a page at a time', async () => {
  const added = [1, 2, 3, 4, 5, 6, 7, 8].map(n => item({ id: `n${n}`, title: `New ${n}` }));
  const page = fixture([{ ...card([item()]), added }], undefined,
    { now_off: ['jukebox'], lists: { jukebox: { added: { view: 'beehive' } } } });
  await page.sync();
  const rows = () => all(page.section, 'dashboard-home-jukebox-row');
  assert.deepEqual(rows().map(row => row.children.length), [4, 3]);
  assert.match(rows()[1].className, /is-short/);
  const shapes = row => row.children.map(cell => cell.children[0].className.replace('dashboard-home-hive-tile ', ''));
  assert.deepEqual(shapes(rows()[0]), Array(4).fill('is-down'), 'the first row points down');
  assert.deepEqual(shapes(rows()[1]), Array(3).fill('is-up'), 'the row nested into it points up');
  all(page.section, 'dashboard-home-pager')[1].listeners.click();
  assert.deepEqual(rows().map(row => row.children.length), [1]);
});

test('a beehive house keeps both name lines, and blanks hold a short second row in place', async () => {
  const added = [1, 2, 3, 4, 5].map(n => item({ id: `n${n}`, title: `New ${n}`, subtitle: '' }));
  const page = fixture([{ ...card([item()]), added }], undefined,
    { now_off: ['jukebox'], lists: { jukebox: { added: { view: 'beehive', labels: true } } } });
  await page.sync();
  const [first, second] = all(page.section, 'dashboard-home-jukebox-row');
  assert.equal(all(first, 'dashboard-home-jukebox-name').length, 4);
  assert.equal(all(first, 'dashboard-home-jukebox-by').length, 4, 'an empty second line is still there');
  assert.deepEqual(second.children.map(cell => [cell.className, cell.children[0].className]), [
    ['dashboard-home-hive', 'dashboard-home-hive-tile is-up'],
    ['dashboard-home-hive is-blank', 'dashboard-home-hive-tile'], ['dashboard-home-hive is-blank', 'dashboard-home-hive-tile']]);
});

test('a category turned on is asked for by name and listed under its subheader', async () => {
  const page = fixture([{ ...card([item()]), more: { playlists: [item({ id: 'p1', title: 'Sunday',
    path: '/music/app/#/playlist/p1/show', cover: '/api/shelves/jukebox/cover/pl-p1' })] } }], undefined,
    { now_off: ['jukebox'], shelf: { jukebox: 'playlists' } });
  await page.sync();
  assert.deepEqual(page.asked, ['/api/shelves/jukebox/card?lists=playlists']);
  assert.deepEqual(all(page.section, 'dashboard-home-section-name').map(text), ['Playlists']);
  assert.equal(all(page.section, 'dashboard-home-jukebox-item')[0].href,
    'https://music.kotibot.lan/music/app/#/playlist/p1/show');
});
