'use strict';

const { test } = require('node:test');
const assert = require('node:assert');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');

const root = join(__dirname, '..', '..', '..');
const read = path => readFileSync(join(root, path), 'utf8');

function config() {
  let seen;
  const window = { createDashboardShelfPage: given => { seen = given; return { show() {}, hide() {} }; } };

  new Function('window', read('static/js/dashboard-music-page.js'))(window);

  return { seen, window };
}

test('the Music page is the library page template with its own settings', () => {
  const { seen, window } = config();
  const theater = read('static/js/dashboard-theater-page.js');

  assert.equal(seen.name, 'jukebox');
  assert.equal(seen.section, 'sectionJukebox');
  assert.equal(seen.coverRatio, 2 / 3);
  assert.ok(theater.includes('coverRatio: 2 / 3'));
  assert.deepEqual(seen.filters.eras, []);
  assert.deepEqual(seen.filters.flags.map(([key]) => key), ['favorites', 'recent', 'unwatched']);
  assert.equal(typeof window.showJukeboxPage, 'function');
  assert.equal(seen.detailUrl('al/1'), '/api/shelves/jukebox/album/al%2F1');
});

test('only our cover route is trusted for pictures', () => {
  const { seen } = config();

  assert.ok(seen.backdrop.test('/api/shelves/jukebox/cover/alA'));
  assert.ok(!seen.backdrop.test('https://example.com/a.jpg'));
  assert.ok(seen.filters.portraits.pattern.test('/api/shelves/jukebox/cover/ar-art1'));
});

test('a reply that is not available draws nothing', async () => {
  const { seen } = config();

  assert.equal(await seen.load(async () => ({ available: false })), null);
  assert.deepEqual(
    await seen.load(async () => ({ available: true, items: [] })),
    { watching: [], added: [], items: [], people: {} });
});

test('the page has a section, its script, and is opened from the card and the footer', () => {
  const index = read('templates/index.html');

  assert.ok(index.includes('id="sectionJukebox"'));
  assert.ok(index.indexOf('dashboard-shelf-page.js') < index.indexOf('dashboard-music-page.js'));
  assert.ok(read('static/js/dashboard-render.js').includes('action: "show-jukebox"'));
  assert.ok(read('static/js/dashboard-events.js').includes('"show-jukebox"'));
  assert.ok(read('static/js/dashboard-jukebox-shelf.js').includes('window.showJukeboxPage?.()'));
});
