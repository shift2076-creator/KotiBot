// Run with: node --test tests/dashboard/shelves/arcade_shelf_ui.test.js
// Executes the real card script (and the parts it borrows) against a minimal DOM.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const read = name => fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js', name), 'utf8');
const scripts = ['dashboard-service-links.js', 'dashboard-media-shelf.js', 'dashboard-arcade-shelf.js'].map(read);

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
const minutesAgo = minutes => new Date(Date.now() - minutes * 60000).toISOString();
const game = (extra = {}) => ({ id: 'rom1', title: 'Missile Command', platform: 'Atari 5200',
  playedAt: minutesAgo(125), cover: '/api/shelves/arcade/cover/rom1',
  path: '/library/platform/atari5200/rom/Missile%20Command.bin', ...extra });
const card = (extra = {}) => ({ ok: true, available: true, games: [game()], seed: 'a1b2c3d4', ...extra });

function fixture(replies, boot) {
  const section = new FakeNode('section');
  section.hidden = true;
  const calls = [];
  const context = {
    window: { KOTIBOT_ARCADE_BOOTSTRAP: boot },
    location: { protocol: 'https:', hostname: 'kotibot.lan' },
    document: { createElement: tag => new FakeNode(tag), querySelector: () => section },
    fetch: async url => {
      calls.push(url);
      const body = replies.length > 1 ? replies.shift() : replies[0];
      return { ok: true, json: async () => body };
    },
  };
  // The page script shares this Date, so a test can move the clock on.
  Object.assign(context, { setTimeout, clearTimeout, Date });
  context.window.location = context.location;
  vm.createContext(context);
  scripts.forEach(source => vm.runInContext(source, context));
  const settle = () => new Promise(resolve => setImmediate(resolve));
  const sync = async () => {
    context.window.syncDashboardHomeArcadeShelf({ querySelector: () => section });
    await settle();
    await settle();
  };
  return { section, calls, sync, settle, window: context.window };
}

test('the title row says Arcade; under it the last game with its console and a Play link', async () => {
  const page = fixture([card()]);
  await page.sync();
  assert.equal(page.section.hidden, false);
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-title')[0]), 'Arcade');
  assert.equal(text(all(page.section, 'dashboard-home-arcade-name')[0]), 'Missile Command');
  assert.equal(text(all(page.section, 'dashboard-home-nowplaying-meta')[0]), 'Atari 5200');
  assert.equal(button(page.section, 'Play').href,
    'https://arcade.kotibot.lan/library/platform/atari5200/rom/Missile%20Command.bin');
  assert.equal(all(page.section, 'dashboard-home-media-image')[0].src, '/api/shelves/arcade/cover/rom1');
  assert.equal(all(page.section, 'dashboard-home-nowplaying-brand')[0].href, 'https://arcade.kotibot.lan/');
});

test('a game path that is not a RetroAssembly game page falls back to the Arcade home', async () => {
  const page = fixture([card({ games: [game({ path: 'https://evil.example/x' })] })]);
  await page.sync();
  assert.equal(button(page.section, 'Play').href, 'https://arcade.kotibot.lan/');
});

test('a game with no cover shows its initial and no picture', async () => {
  const page = fixture([card({ games: [game({ cover: '' })] })]);
  await page.sync();
  assert.equal(all(page.section, 'dashboard-home-media-image').length, 0);
  assert.equal(text(all(page.section, 'dashboard-home-media-initial')[0]), 'M');
});

test('nothing played yet, or no sign-in, leaves the card hidden', async () => {
  for (const reply of [{ ok: true, available: true, games: [] }, { ok: true, available: false }]) {
    const page = fixture([reply]);
    await page.sync();
    assert.equal(page.section.hidden, true);
    assert.equal(page.section.children.length, 0);
  }
});

test('a failed refresh keeps the card showing; a reply that says nothing played clears it', async () => {
  const page = fixture([card(), { ok: true, available: false, reason: 'unavailable' },
    { ok: true, available: true, games: [] }]);
  await page.sync();
  const again = () => page.sync();
  // Each sync inside the refresh window reuses the first reply, so move the clock on.
  const realNow = Date.now;
  try {
    Date.now = () => realNow() + 31000;
    await again();
    assert.equal(page.section.hidden, false);
    Date.now = () => realNow() + 62000;
    await again();
    assert.equal(page.section.hidden, true);
  } finally {
    Date.now = realNow;
  }
});

test('the card in the page HTML shows at once and makes no request until it is due', async () => {
  const page = fixture([card()], { ready: true, ...card() });
  page.window.syncDashboardHomeArcadeShelf({ querySelector: () => page.section });
  assert.equal(page.section.hidden, false);
  assert.deepEqual(page.calls, []);
  assert.equal(page.window.KOTIBOT_ARCADE_BOOTSTRAP, null);
});

const ICONS = ['gamepad', 'coins', 'dice', 'puzzle-piece', 'trophy', 'ghost', 'robot', 'hat-wizard'];

test('the watermark icons sit in free space: never on content, never overlapping, at most a third off the card', async () => {
  const { window } = fixture([card()]);
  const blocks = [{ x0: 20, y0: 20, x1: 120, y1: 160 }, { x0: 140, y0: 20, x1: 300, y1: 60 }, { x0: 140, y0: 120, x1: 260, y1: 160 }];
  const spots = window.dashboardShelfParts.freeLayout(ICONS, 'a1b2c3d4', 420, 180, blocks);
  assert.ok(spots.length >= 4);
  for (const a of spots) {
    for (const b of spots) {
      if (a !== b) assert.ok(Math.hypot(a.x - b.x, a.y - b.y) > a.reach + b.reach, `${a.name} overlaps ${b.name}`);
    }
    for (const r of blocks) {
      const dx = Math.max(r.x0 - a.x, 0, a.x - r.x1);
      const dy = Math.max(r.y0 - a.y, 0, a.y - r.y1);
      assert.ok(Math.hypot(dx, dy) > a.reach, `${a.name} touches content`);
    }
    assert.ok(a.x - a.size / 2 >= -a.size * 0.33 - 0.001 && a.x + a.size / 2 <= 420 + a.size * 0.33 + 0.001);
    assert.ok(a.y - a.size / 2 >= -a.size * 0.33 - 0.001 && a.y + a.size / 2 <= 180 + a.size * 0.33 + 0.001);
    assert.ok(a.size >= 24 && a.size <= 40 && Math.abs(a.turn) <= 20);
  }
  assert.deepEqual(window.dashboardShelfParts.freeLayout(ICONS, 'a1b2c3d4', 420, 180, blocks), spots);
  assert.notDeepEqual(window.dashboardShelfParts.freeLayout(ICONS, '00ff00ff', 420, 180, blocks), spots);
});

test('a card with no free space gets no watermark icons', async () => {
  const { window } = fixture([card()]);
  const full = [{ x0: -100, y0: -100, x1: 600, y1: 400 }];
  assert.equal(window.dashboardShelfParts.freeLayout(ICONS, 'a1b2c3d4', 420, 180, full).length, 0);
});

test('the card gets its watermark layer, behind the content, once it has a size', async () => {
  const { section, sync } = fixture([card()]);
  Object.assign(section, { clientWidth: 400, clientHeight: 260, getBoundingClientRect: () => ({ left: 0, top: 0, width: 400, height: 260 }) });
  await sync();
  const [mark] = all(section, 'dashboard-home-marks');
  assert.equal(mark.attrs['aria-hidden'], 'true');
  assert.ok(mark.children.length > 0);
  assert.ok(mark.children.every(n => ICONS.map(i => `koti-fa-${i}`).some(c => n.className.includes(c))));
  assert.equal(section.children[0], mark);
});

test('Play sits under the game name and console inside the text column', async () => {
  const { section, sync } = fixture([card()]);
  await sync();
  const [main] = all(section, 'dashboard-home-nowplaying-main');
  assert.deepEqual(main.children.map(n => n.className.split(' ')[0]),
    ['dashboard-home-arcade-name', 'dashboard-home-nowplaying-meta', 'dashboard-home-nowplaying-controls']);
});

test('one game to a page, newest first, and the chevrons loop round', async () => {
  const { section, sync } = fixture([card({ games: [game(), game({ id: 'rom2', title: 'Joust' })] })]);
  await sync();
  const name = () => text(all(section, 'dashboard-home-arcade-name')[0]);
  const chevrons = () => all(section, 'dashboard-home-pager');
  assert.equal(name(), 'Missile Command');
  chevrons()[0].listeners.click();
  assert.equal(name(), 'Joust');
  chevrons()[1].listeners.click();
  assert.equal(name(), 'Missile Command');
});

test('a single game has no chevrons', async () => {
  const { section, sync } = fixture([card()]);
  await sync();
  assert.equal(all(section, 'dashboard-home-pager').length, 0);
});
