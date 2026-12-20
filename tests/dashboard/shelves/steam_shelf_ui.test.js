// Run with: node --test tests/dashboard/shelves/steam_shelf_ui.test.js
// Executes the real Steam card script (and the parts it borrows) against a minimal DOM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const read = name => fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js', name), 'utf8');
const scripts = ['dashboard-service-links.js', 'dashboard-card-search.js', 'dashboard-home-prefs.js', 'dashboard-media-shelf.js',
  'dashboard-steam-shelf.js'].map(read);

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
  remove() {}
}

const all = (node, name, found = []) => {
  if (String(node.className).split(' ').includes(name)) found.push(node);
  node.children.forEach(child => all(child, name, found));
  return found;
};
const text = node => [node.textContent, ...node.children.map(text)].join('');
const button = (section, label) => all(section, 'dashboard-home-light-btn').find(n => text(n) === label);
const game = (extra = {}) => ({ appid: '1086940', title: "Baldur's Gate 3", minutes: 0, playing: true,
  cover: '/api/shelves/steam/cover/1086940', ...extra });
const card = (extra = {}) => ({ ok: true, available: true, name: 'Sam', playing: true, games: [game()], ...extra });

function fixture(replies) {
  const section = new FakeNode('section');
  section.hidden = true;
  const calls = [];
  const context = {
    window: {},
    location: { protocol: 'https:', hostname: 'kotibot.lan' },
    document: { createElement: tag => new FakeNode(tag), querySelector: () => section },
    fetch: async url => {
      calls.push(url);
      return { ok: true, json: async () => replies.length > 1 ? replies.shift() : replies[0] };
    },
  };
  Object.assign(context, { setTimeout, clearTimeout, Date });
  context.window.location = context.location;
  vm.createContext(context);
  scripts.forEach(source => vm.runInContext(source, context));
  const settle = () => new Promise(resolve => setImmediate(resolve));
  const sync = async () => {
    context.window.syncDashboardHomeSteamShelf({ querySelector: () => section });
    await settle();
    await settle();
  };
  return { section, calls, sync, window: context.window };
}

test('the title row says Steam; under it the game now being played with Open and Store', async () => {
  const page = fixture([card()]);
  await page.sync();
  assert.equal(page.section.hidden, false);
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title')[0]), 'Steam');
  assert.equal(text(all(page.section, 'dashboard-home-arcade-name')[0]), "Baldur's Gate 3");
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-meta')[0]), 'Playing now');
  assert.equal(button(page.section, 'Open').href, 'steam://rungameid/1086940');
  assert.equal(button(page.section, 'Store').href, 'https://store.steampowered.com/app/1086940/');
  assert.equal(all(page.section, 'dashboard-home-media-image')[0].src, '/api/shelves/steam/cover/1086940');
});

test('a game not being played says its time over the last two weeks', async () => {
  const page = fixture([card({ playing: false, games: [game({ playing: false, minutes: 720, title: 'Skyrim', appid: '72850' })] })]);
  await page.sync();
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-meta')[0]), '12 h in the last 2 weeks');
  const short = fixture([card({ games: [game({ playing: false, minutes: 40 })] })]);
  await short.sync();
  assert.equal(text(all(short.section, 'dashboard-home-nowplaying-meta')[0]), '40 min in the last 2 weeks');
});

test('an app id that is not digits never becomes a link, and a foreign cover address is not loaded', async () => {
  const bad = fixture([card({ games: [game({ appid: '1/../x' })] })]);
  await bad.sync();
  assert.equal(bad.section.hidden, true);
  const page = fixture([card({ games: [game({ cover: 'https://evil.example/c.jpg' })] })]);
  await page.sync();
  assert.equal(all(page.section, 'dashboard-home-media-image').length, 0);
  assert.equal(text(all(page.section, 'dashboard-home-media-initial')[0]), 'B');
});

test('no link, or nothing played, leaves the card hidden', async () => {
  for (const reply of [{ ok: true, available: false }, { ok: true, available: true, games: [] }]) {
    const page = fixture([reply]);
    await page.sync();
    assert.equal(page.section.hidden, true);
    assert.equal(page.section.children.length, 0);
  }
});

test('a failed refresh keeps the card; a reply that says there is no card clears it', async () => {
  const page = fixture([card(), { ok: true, available: false, reason: 'unavailable' }, { ok: true, available: false }]);
  await page.sync();
  const realNow = Date.now;
  try {
    Date.now = () => realNow() + 21000;
    await page.sync();
    assert.equal(page.section.hidden, false);
    Date.now = () => realNow() + 42000;
    await page.sync();
    assert.equal(page.section.hidden, true);
  } finally {
    Date.now = realNow;
  }
});

test('Steam is a Home card with a Now playing part and no Recently added rows', () => {
  const { window } = fixture([card()]);
  const prefs = window.dashboardHomePrefs;
  assert.equal(prefs.shows('steam'), true);
  assert.equal(prefs.now('steam'), true);
});
