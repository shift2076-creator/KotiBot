// Run with: node --test tests/dashboard/shelves/news_shelf.test.js
// Executes the real News card code against a minimal DOM with hostile feed text.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-news-shelf.js'), 'utf8');

const cardPager = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-card-pager.js'), 'utf8');
const headerTemplate = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-card-header.js'), 'utf8');
const rowTemplate = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-row.js'), 'utf8');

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
    this.style = { setProperty(name, value) { this[name] = value; } };
  }
  appendChild(child) { this.children.push(child); return child; }
  replaceChildren(...kids) { this.children = kids; }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  replaceWith(other) { this.replacedBy = other; }
  removeChild(child) { this.children = this.children.filter(c => c !== child); }
  insertBefore(node, ref) {
    this.children = this.children.filter(c => c !== node);
    this.children.splice(ref ? this.children.indexOf(ref) : this.children.length, 0, node);
  }
  focus() { this.focused = true; }
}

const walk = n => [n, ...n.children.flatMap(walk)];
const has = (n, name) => n.className.split(' ').includes(name);
const flush = (ms = 20) => new Promise(resolve => setTimeout(resolve, ms));

// routes: (url, options) => { ok?, body } ; the default serves the feed.
async function run(items, { routes, extra = {}, timers, bootstrap, early, pageRows = 5 } = {}) {
  const faded = [];
  // The rows to a page come from the person's pref; these tests default to five, the new tests pick their own.
  const window = { dashboardFadeIn: node => faded.push(node), dashboardHomePrefs: { feedRows: () => pageRows } };
  const tools = [];
  window.attachDashboardCardTools = (card, head, searchControl) => { tools.push(card); searchControl.attach(head); };

  if (bootstrap !== undefined) window.KOTIBOT_NEWS_BOOTSTRAP = bootstrap;

  const section = new Node('section');
  const home = { querySelector: () => section };
  section.closest = () => home;
  const calls = [];
  const created = [];
  // Answers /api/rss/items the way the server does: filter by q, then slice a page.
  const feedPage = url => {
    const arg = name => (url.match(new RegExp(`[?&]${name}=([^&]*)`)) || [])[1];
    const needle = decodeURIComponent(arg('q') || '').toLowerCase();
    const found = items.filter(i => !needle || `${i.title} ${i.feed}`.toLowerCase().includes(needle));
    const offset = Number(arg('offset') || 0);
    const limit = Number(arg('limit') || 10);
    return { ok: true, items: found.slice(offset, offset + limit), has_more: offset + limit < found.length,
      hidden_count: 0, saved_count: 0, folders: ['Read later'], ...extra };
  };
  const ctx = {
    window,
    document: { createElement: tag => { const node = new Node(tag); created.push(node); return node; }, querySelector: () => null },
    fetch: async (url, options = {}) => {
      calls.push({ url, method: options.method || 'GET', body: options.body ? JSON.parse(options.body) : undefined });
      const answer = (routes && routes(url, options))
        || (url.startsWith('/api/rss/items?limit') ? { body: feedPage(url) } : { body: { ok: true } });
      return { ok: answer.ok !== false, json: async () => answer.body };
    },
    Date, URL, JSON, Number, Math, Promise, String, Array, Set, Boolean, RegExp, encodeURIComponent, clearTimeout,
    setTimeout: timers ? (fn, ms) => timers.push({ fn, ms }) : setTimeout,
  };
  vm.createContext(ctx);
  vm.runInContext(cardSearch, ctx);
  vm.runInContext(headerTemplate, ctx);
  vm.runInContext(rowTemplate, ctx);
  vm.runInContext(cardPager, ctx);
  vm.runInContext(source, ctx);
  window.syncDashboardHomeNewsShelf(home);
  if (early) early(section);
  await flush();
  ctx.document.querySelector = () => section;
  window.syncDashboardHomeNewsShelf(home);
  return { section, window, calls, created, faded, tools };
}

let counter = 0;
const now = new Date().toISOString();
const item = (title, over = {}) => ({ id: `${(++counter).toString(16).padStart(16, '0')}`, title, link: 'https://e.test/1', feed: 'Feed', feed_id: 'a', kind: 'article', minutes: 0, published: now, folder: '', ...over });
const rows = section => walk(section).filter(n => has(n, 'dashboard-home-news-row'));
const titles = section => rows(section).map(r => r.children[0].children[1].children[0].textContent);
const subtitles = section => walk(section).filter(n => has(n, 'dashboard-home-subtitle')).map(n => n.textContent);
const searchBox = section => walk(section).find(n => n.tag === 'input' && has(n, 'dashboard-home-card-search-input'));

test('feed text is shown as text and never as markup', async () => {
  const { section } = await run([item('<script>alert(1)</script>', { feed: '<img src=x onerror=alert(1)>' })]);
  const all = walk(section);
  assert.ok(all.some(n => n.textContent === '<script>alert(1)</script>'));
  assert.ok(all.some(n => n.textContent.startsWith('<img src=x onerror=alert(1)>')));
  assert.ok(all.every(n => !('innerHTML' in n)));
});

test('only http(s) headlines become links and they open safely', async () => {
  const { section } = await run([
    item('good'), item('bad', { link: 'javascript:alert(1)' }), item('none', { link: '' })]);
  const heads = rows(section).map(r => r.children[0]);
  assert.equal(heads[0].tag, 'a');
  assert.equal(heads[0].children[1].children[0].tag, 'span', 'the title is not a second link inside the story');
  assert.equal(heads[0].href, 'https://e.test/1');
  assert.equal(heads[0].rel, 'noopener noreferrer');
  assert.equal(heads[1].tag, 'div');
  assert.equal(heads[1].href, undefined);
  assert.equal(heads[2].tag, 'div');
});

test('the card hides itself when there is nothing to show', async () => {
  const { section } = await run([]);
  assert.equal(section.hidden, true);
});

test('each row ends with an icon for its kind and the subtitle names feed, length and age', async () => {
  const ago = ms => new Date(Date.now() - ms).toISOString();
  const { section } = await run([
    item('a', { feed: 'The Latest', published: ago(5 * 60000) }),
    item('b', { feed: 'Full Show', kind: 'video', minutes: 53, published: ago(3 * 3600000) }),
    item('c', { feed: 'Pod', kind: 'audio', minutes: 20, published: ago(2 * 86400000) })]);
  const lines = rows(section).map(r => r.children[0].children[1].children[1]);
  assert.deepEqual(lines.map(l => l.children[0].textContent.trim()), [
    'The Latest · 5m', 'Full Show · 53 min · 3h', 'Pod · 20 min · 2d']);
  assert.deepEqual(lines.map(l => l.children[1].className), [
    'koti-icon dashboard-home-news-kind koti-fa-file-lines', 'koti-icon dashboard-home-news-kind koti-fa-circle-play', 'koti-icon dashboard-home-news-kind koti-fa-music']);
  assert.deepEqual(lines.map(l => l.children[1].attributes['aria-label']), ['Article', 'Video', 'Audio']);
});

test('the only button on the card is the search', async () => {
  const many = Array.from({ length: 9 }, (_, i) => item(`n${i}`, { link: `https://e.test/${i}`, kind: i % 2 ? 'video' : 'article' }));
  const { section } = await run(many);
  const buttons = walk(section).filter(n => n.tag === 'button');
  assert.deepEqual(buttons.map(n => n.attributes['aria-label']), ['Search feed', 'Previous page', 'Next page']);
  assert.equal(rows(section).length, 5);
});

const manyItems = count => Array.from({ length: count }, (_, i) => item(`story ${i}`, { link: `https://e.test/s${i}`, feed: i % 2 ? 'Odd' : 'Even' }));
const chevrons = section => section.children.slice(2);
const shownChevrons = section => chevrons(section).map(b => !b.hidden);
const turn = async (section, side) => { chevrons(section)[side === 'next' ? 1 : 0].listeners.click(); await flush(); };
const feedCalls = calls => calls.filter(c => c.url.startsWith('/api/rss/items?limit'));
const range = (from, to) => Array.from({ length: to - from + 1 }, (_, i) => `story ${from + i}`);

test('a page is five stories and each chevron hides when there is nothing further that way', async () => {
  const { section } = await run(manyItems(12));
  assert.deepEqual(titles(section), range(0, 4));
  assert.deepEqual(shownChevrons(section), [false, true]);
  await turn(section, 'next');
  assert.deepEqual(titles(section), range(5, 9));
  assert.deepEqual(shownChevrons(section), [true, true]);
  await turn(section, 'next');
  assert.deepEqual(titles(section), range(10, 11));
  assert.deepEqual(shownChevrons(section), [true, false]);
  await turn(section, 'previous');
  assert.deepEqual(titles(section), range(5, 9));
});

test('the next batch is asked for as the last loaded page comes up, once, until the stream ends', async () => {
  const { section, calls } = await run(manyItems(25));
  assert.deepEqual(feedCalls(calls).map(c => c.url), ['/api/rss/items?limit=10&offset=0']);
  for (let i = 0; i < 4; i += 1) await turn(section, 'next');
  assert.deepEqual(feedCalls(calls).map(c => c.url.split('offset=')[1]), ['0', '10', '20']);
  assert.deepEqual(titles(section), range(20, 24));
  assert.deepEqual(shownChevrons(section), [true, false]);
});

test('a batch that repeats stories already loaded does not duplicate them', async () => {
  const list = manyItems(12);
  const { section } = await run(list, { routes: url => (url.includes('offset=10')
    ? { body: { ok: true, items: [list[9], list[10], list[11]], has_more: false } } : null) });
  await turn(section, 'next');
  await turn(section, 'next');
  assert.deepEqual(titles(section), range(10, 11));
});

test('one story short of a second page shows no chevrons', async () => {
  const { section } = await run(manyItems(5));
  assert.deepEqual(shownChevrons(section), [false, false]);
});

test('searching asks the server, which searches the whole stream, and starts again from the top', async () => {
  const { section, calls } = await run(manyItems(40));
  const box = searchBox(section);
  box.value = 'story 3';
  box.listeners.input();
  box.value = 'story 39';
  box.listeners.input();
  await flush(320);
  const searches = feedCalls(calls).filter(c => c.url.includes('q='));
  assert.equal(searches.length, 1, 'typing is debounced into one request');
  assert.equal(searches[0].url, '/api/rss/items?limit=10&offset=0&q=story%2039');
  assert.deepEqual(titles(section), ['story 39']);
  assert.deepEqual(shownChevrons(section), [false, false]);
  box.value = 'zzz';
  box.listeners.input();
  await flush(320);
  assert.equal(section.hidden, false);
  assert.equal(walk(section).find(n => has(n, 'dashboard-home-news-empty')).textContent, 'No matches');
  box.value = '';
  box.listeners.input();
  await flush(320);
  assert.deepEqual(titles(section), range(0, 4));
});

test('a refresh reloads everything loaded and stays on the page showing', async () => {
  const { section, window, calls } = await run(manyItems(25));
  await turn(section, 'next');
  window.refreshDashboardHomeNewsShelf();
  await flush();
  assert.equal(feedCalls(calls).at(-1).url, '/api/rss/items?limit=20&offset=0');
  assert.deepEqual(titles(section), range(5, 9));
});

test('the card is the title row and the list, with nothing under it and no watermark', async () => {
  const { section } = await run([item('a', { folder: 'Climate' })]);
  assert.deepEqual(section.children.slice(2).map(n => n.className),
    ['dashboard-home-pager is-previous', 'dashboard-home-pager is-next']);
  assert.ok(has(section.children[1], 'dashboard-home-news-list'));
  assert.ok(!walk(section).some(n => has(n, 'dashboard-home-watermark') || has(n, 'dashboard-home-news-folder-tag')));
  assert.equal(searchBox(section).attributes['aria-label'], 'Search feed');
});

test('a card with only hidden or saved articles left is not shown', async () => {
  const { section } = await run([], { extra: { hidden_count: 3, saved_count: 2 } });
  assert.equal(section.hidden, true);
});

test('each row starts with the site favicon from KotiBot only, with a globe fallback', async () => {
  const { section } = await run([
    item('a', { icon: '/api/rss/icon/www.pbs.org' }),
    item('b', { icon: 'https://evil.test/x.png' }),
    item('c', { icon: 'javascript:alert(1)' }),
    item('d', { icon: '' }),
    item('e')]);
  const first = rows(section).map(r => r.children[0].children[0]);
  assert.equal(first[0].tag, 'img');
  assert.equal(first[0].src, '/api/rss/icon/www.pbs.org');
  assert.equal(first[0].alt, '');
  for (const node of first.slice(1)) {
    assert.equal(node.tag, 'span');
    assert.ok(has(node, 'is-fallback'));
  }
  first[0].listeners.error();
  assert.ok(has(first[0].replacedBy, 'is-fallback'));
});

const ICON = '/api/rss/icon/e.test';

test('a refresh keeps unchanged rows and their icons instead of rebuilding them', async () => {
  const list = [item('a', { icon: ICON }), item('b', { icon: ICON })];
  const { section, window } = await run(list);
  const before = rows(section);
  const iconOfB = before[1].children[0].children[0];

  list.unshift(item('fresh', { icon: ICON }));
  list[2] = { ...list[2], title: 'b, edited' };
  window.refreshDashboardHomeNewsShelf();
  await flush();

  const after = rows(section);

  assert.deepEqual(titles(section), ['fresh', 'a', 'b, edited']);
  assert.equal(after[1], before[0], 'the unchanged row is the same element');
  assert.notEqual(after[2], before[1], 'the edited row is rebuilt');
  assert.equal(after[2].children[0].children[0], iconOfB, 'the rebuilt row keeps its icon element');
});

test('a refresh with nothing new leaves every row in place', async () => {
  const { section, window } = await run([item('a', { icon: ICON }), item('b', { icon: ICON })]);
  const before = rows(section);

  window.refreshDashboardHomeNewsShelf();
  await flush();

  assert.deepEqual(rows(section).map((row, i) => row === before[i]), [true, true]);
});

test('an icon the server could not give yet is asked for again and swapped in only once loaded', async () => {
  const timers = [];
  const { section, created } = await run([item('a', { icon: ICON })], { timers });
  const img = rows(section)[0].children[0].children[0];

  img.listeners.error();
  const tile = img.replacedBy;

  assert.ok(has(tile, 'is-fallback'));
  assert.equal(timers.at(-1).ms, 4000);
  timers.at(-1).fn();

  const retry = created.at(-1);

  assert.equal(retry.src, ICON);
  assert.equal(tile.replacedBy, undefined, 'nothing is swapped before the picture loads');
  retry.listeners.load();
  assert.equal(tile.replacedBy, retry);
});

test('a missing icon is retried a limited number of times, then the globe stays', async () => {
  const timers = [];
  const { section, created } = await run([item('a', { icon: ICON })], { timers });
  const img = rows(section)[0].children[0].children[0];

  img.listeners.error();
  timers.at(-1).fn();
  created.at(-1).listeners.error();
  assert.equal(timers.at(-1).ms, 20000);
  timers.at(-1).fn();
  const count = timers.length;
  created.at(-1).listeners.error();
  assert.equal(timers.length, count, 'no third retry');
});

const page = list => ({ ready: true, ok: true, items: list, has_more: false, hidden_count: 0, saved_count: 0, folders: ['Read later'] });
const feedFetches = calls => calls.filter(c => c.url.startsWith('/api/rss/items?limit'));

test('a page that came with the HTML draws the card at once, with no request and no fade', async () => {
  const list = [item('a', { icon: ICON }), item('b', { icon: ICON })];
  let early;
  const { section, calls, faded } = await run(list, { bootstrap: page(list), early: s => { early = { hidden: s.hidden, titles: titles(s) }; } });

  assert.equal(early.hidden, false);
  assert.deepEqual(early.titles, ['a', 'b'], 'the rows exist on the first frame');
  assert.deepEqual(feedFetches(calls), [], 'nothing is fetched');
  assert.deepEqual(faded.filter(n => rows(section).includes(n)), [], 'rows drawn from the HTML do not fade');
});

test('a page that came with the HTML and has nothing to show never reserves a card', async () => {
  let early;
  await run([], { bootstrap: page([]), early: s => { early = s.hidden; } });

  assert.equal(early, true);
});

test('without the first page the card is blocked out at full size, then the stories fade in', async () => {
  let early;
  const { section, faded } = await run([item('a'), item('b')], {
    early: s => {
      early = { hidden: s.hidden, rows: rows(s).length, list: Boolean(walk(s).find(n => has(n, 'dashboard-home-news-list'))) };
    },
  });

  assert.deepEqual(early, { hidden: false, rows: 0, list: true });
  assert.deepEqual(titles(section), ['a', 'b']);
  assert.ok(rows(section).every(r => faded.includes(r)), 'every row fades in');
});

test('a refresh fades in only the rows that are new', async () => {
  const list = [item('a'), item('b')];
  const { section, window, faded } = await run(list, { bootstrap: page(list) });
  const before = rows(section);

  list.unshift(item('fresh'));
  window.refreshDashboardHomeNewsShelf();
  await flush();

  const after = rows(section);

  assert.deepEqual(titles(section), ['fresh', 'a', 'b']);
  assert.ok(faded.includes(after[0]));
  assert.ok(!faded.includes(after[1]) && after[1] === before[0]);
  assert.ok(!faded.includes(after[2]) && after[2] === before[1]);
});

test('an icon that is not loaded yet starts transparent and is shown when it arrives', async () => {
  const { section } = await run([item('a', { icon: ICON })]);
  const img = rows(section)[0].children[0].children[0];

  assert.ok(has(img, 'is-pending'));
  img.listeners.load();
  assert.ok(!has(img, 'is-pending'));
});

test('the title row hands the card to the shared tools, which add the three dots menu after the search', async () => {
  const { tools } = await run(manyItems(3));
  assert.deepEqual(tools, ['feed']);
});

test('the rows to a page follow the pref: 12 rows show 12 stories and keep two pages ready', async () => {
  const { section, calls } = await run(manyItems(60), { pageRows: 12 });
  await flush();
  assert.equal(rows(section).length, 12);
  assert.deepEqual(titles(section), range(0, 11));
  assert.equal(section.children[1].style['--news-rows'], '12');
  assert.deepEqual(feedCalls(calls).map(c => c.url.split('offset=')[1]), ['0', '10', '20']);
});

test('three rows show three stories a page', async () => {
  const { section } = await run(manyItems(8), { pageRows: 3 });
  assert.deepEqual(titles(section), range(0, 2));
  await turn(section, 'next');
  assert.deepEqual(titles(section), range(3, 5));
});

test('without a pref the card shows six rows', async () => {
  const { section } = await run(manyItems(9), { pageRows: null });
  assert.equal(rows(section).length, 6);
});
