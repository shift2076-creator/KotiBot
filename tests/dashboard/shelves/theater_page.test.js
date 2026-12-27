// Run with: node --test tests/dashboard/shelves/theater_page.test.js
// Executes the real Theater page script (and the shelf parts it is built from) against a minimal DOM and a
// controlled fetch.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const read = name => fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js', name), 'utf8');
const scripts = ['dashboard-service-links.js', 'dashboard-card-search.js', 'dashboard-home-prefs.js',
  'dashboard-row.js', 'dashboard-card-header.js', 'dashboard-nowplaying.js', 'dashboard-home-sections.js', 'dashboard-media-shelf.js', 'dashboard-shelf-filters.js', 'dashboard-shelf-page.js', 'dashboard-theater-page.js'].map(read);

class FakeNode {
  constructor(tag) {
    this.tagName = tag;
    this.children = [];
    this.attrs = {};
    this.dataset = {};
    this.style = { setProperty() {} };
    this.listeners = {};
    this.hidden = false;
    this.className = '';
    this.textContent = '';
    this.clientWidth = 1000;
    this.offsetWidth = 10;
    this.offsetHeight = 254;
    this.classList = {
      add: name => { this.className = `${this.className} ${name}`.trim(); },
      remove: name => { this.className = this.className.split(' ').filter(c => c !== name).join(' '); }
    };
  }
  appendChild(child) { child.parent = this; this.children.push(child); return child; }
  append(...nodes) { nodes.forEach(n => this.appendChild(typeof n === 'string' ? Object.assign(new FakeNode('#text'), { textContent: n }) : n)); }
  replaceChildren(...nodes) { this.children = []; nodes.forEach(n => this.appendChild(n)); }
  setAttribute(name, value) { this.attrs[name] = value; }
  addEventListener(type, fn) { this.listeners[type] = fn; }
  remove() { if (this.parent) this.parent.children = this.parent.children.filter(c => c !== this); }
  querySelector() { return null; }
}

function findAll(node, className, found = []) {
  if (String(node.className).split(' ').includes(className)) found.push(node);
  node.children.forEach(child => findAll(child, className, found));
  return found;
}

const text = node => [node.textContent, ...node.children.map(text)].join('');
const id = ch => ch.repeat(32);

const hero = (extra = {}) => ({
  id: id('a'), title: 'Blade Runner 2049', subtitle: '2017', year: 2017, overview: 'A hunter finds a secret.',
  percent: 38, minutes_left: 100, runtime_minutes: 164, image: '', genres: ['Science Fiction', 'Drama'],
  rating: 'R', score: 8, directors: ['Denis Villeneuve'], cast: ['Ryan Gosling', 'Harrison Ford'],
  quality: ['4K', 'Dolby Vision', 'Dolby Atmos', '7.1'], sound: ['Dolby Atmos', '7.1'], ...extra,
});
const film = (n, title, year, genres) => ({ id: id(String(n)), title, year, image: '', genres });
const FILMS = [
  film(1, 'Nosferatu', 1922, ['Horror']),
  film(2, 'Metropolis', 1927, ['Science Fiction', 'Drama']),
  film(3, 'The General', 1926, ['Comedy', 'Drama']),
  film(4, 'Mystery Reel', 1938, []),
  film(5, 'Undated', null, ['Drama']),
];

function fixture({ shelf, movies, search, store = {}, hash = '', painted = true, timeouts = null } = {}) {
  const sectionTheater = new FakeNode('section');
  const header = new FakeNode('header');
  const title = new FakeNode('h1');
  header.querySelector = () => title;
  const calls = [];
  const ticks = [];
  const where = { pathname: '/', search: '?a=1', hash };
  const listeners = {};
  const document = {
    body: new FakeNode('body'),
    createElement: tag => new FakeNode(tag),
    getElementById: name => ({ sectionTheater, dashboardHeader: header }[name] || null),
    querySelector: () => null,
    addEventListener() {},
  };
  const context = {
    window: {
      scrollTo() {},
      localStorage: { getItem: key => store[key] ?? null, setItem: (key, value) => { store[key] = String(value); } },
      open() {},
      dashboardHeaderCrumbs: parts => parts.join(' > '),
      dashboardFadeIn() {},
      location: where,
      history: { replaceState: (_state, _title, url) => { where.hash = url.includes('#') ? url.slice(url.indexOf('#')) : ''; where.url = url; } },
      addEventListener: (type, fn) => { listeners[type] = fn; },
      dashboardInitialPaintDone: painted,
    },
    location: { protocol: 'https:', hostname: '192.168.4.90' },
    document,
    setInterval: fn => { ticks.push(fn); return { unref() {} }; },
    ...(timeouts ? { setTimeout: fn => { timeouts.push(fn); return 0; } } : {}),
    clearInterval: () => { ticks.length = 0; },
    fetch: async url => {
      calls.push(url);
      const body = url.includes('/movies') ? movies : url.includes('/search') ? search : shelf;
      return body === undefined ? { ok: false, json: async () => null } : { ok: true, json: async () => body };
    },
  };
  vm.createContext(context);
  vm.runInContext('Math.random = () => 0;', context);
  scripts.forEach(source => vm.runInContext(source, context));
  const rows = () => findAll(sectionTheater, 'shelf-row');
  // Every filter button and field carries a key: panel, search, flag-favorites, genre-Drama, era-Modern, chip-Drama.
  const keyed = (key, node = sectionTheater) => (node.dataset.key === key ? node
    : node.children.reduce((found, child) => found || keyed(key, child), null));
  const press = (...keys) => keys.forEach(key => keyed(key).listeners.click());
  // Opens the filter panel if it is shut, then presses.
  const choose = (...keys) => {
    if (!findAll(sectionTheater, 'shelf-panel').length) press('panel');
    press(...keys);
  };
  const titles = () => findAll(findAll(sectionTheater, 'shelf-row')[0] || sectionTheater, 'dashboard-home-library-cover')
    .map(node => node.attrs['aria-label']);
  const open = () => context.window.showTheaterPage();
  return { sectionTheater, title, document, context, calls, ticks, store, rows, titles, keyed, press, choose, open, where, listeners };
}

const available = (items = [hero()], added = []) => ({ available: true, items, added });
const library = items => ({ ok: true, available: true, items });

test('opening the page sets the header, shows the section and reads both routes', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  assert.equal(f.document.body.dataset.shelfPage, 'theater');
  assert.equal(f.sectionTheater.hidden, false);
  assert.equal(f.title.innerHTML, 'KotiBot > Theater');
  assert.ok(f.calls.includes('/api/shelves/jellyfin/continue') && f.calls.includes('/api/shelves/jellyfin/movies'));
});

test('the page keeps itself in the address, so a refresh comes back to it, and clears it on leaving', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  assert.equal(f.where.hash, '#theater');
  assert.equal(f.where.url, '/?a=1#theater');
  f.context.window.hideTheaterPage();
  assert.equal(f.where.hash, '');
  assert.equal(f.where.url, '/?a=1');
});

test('a refresh with the page in the address opens it once the dashboard has drawn', async () => {
  const early = fixture({ shelf: available(), movies: library(FILMS), hash: '#theater', painted: false });
  assert.equal(early.document.body.dataset.shelfPage, undefined);
  early.listeners['dashboard:initial-paint']();
  assert.equal(early.document.body.dataset.shelfPage, 'theater');
  assert.equal(early.where.hash, '#theater');

  const late = fixture({ shelf: available(), movies: library(FILMS), hash: '#theater' });
  assert.equal(late.document.body.dataset.shelfPage, 'theater');

  const other = fixture({ shelf: available(), movies: library(FILMS) });
  assert.equal(other.document.body.dataset.shelfPage, undefined);
});

test('the film being watched shows its facts, quality, credits and progress, with the length once', async () => {
  const f = fixture({ shelf: available(), movies: library([]) });
  await f.open();
  const [main] = findAll(f.sectionTheater, 'dashboard-home-nowplaying-main');
  const words = text(main);
  assert.match(words, /Blade Runner 2049/);
  assert.match(words, /2017/);
  assert.match(words, /8\.0/);
  assert.match(words, /Science Fiction, Drama/);
  assert.equal(findAll(main, 'videos-tag').map(text).join('|'), 'R|4K|Dolby Vision|Dolby Atmos|7.1');
  assert.match(words, /Director\s*Denis Villeneuve/);
  assert.match(words, /Cast\s*Ryan Gosling, Harrison Ford/);
  // The length sits with the director and cast, once, and the bar comes after them.
  assert.match(words, /Runtime\s*2h 44m/);
  assert.equal((words.match(/2h 44m/g) || []).length, 1);
  const order = ['Director', 'Cast', 'Runtime'].map(label => words.indexOf(label));
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
  // The bar sits on the Runtime line, after the length.
  const runtimeLine = findAll(main, 'dashboard-home-nowplaying-line').find(node => text(node).includes('Runtime'));
  assert.equal(findAll(runtimeLine, 'dashboard-home-nowplaying-track').length, 1);
  assert.ok(runtimeLine.children.indexOf(findAll(runtimeLine, 'dashboard-home-nowplaying-track')[0]) > 1);
  // Title, genres, the overview straight after them, then the capsules, then the credits.
  const at = word => words.indexOf(word);
  assert.ok(at('Blade') < at('Drama') && at('Drama') < at('A hunter') && at('A hunter') < at('8.0') && at('8.0') < at('4K') && at('4K') < at('Director'));
  // The sound capsules carry a speaker; the picture ones do not.
  const speaker = tag => tag.children.some(child => child.className.includes('koti-fa-volume-high'));
  assert.deepEqual(findAll(main, 'videos-tag').map(tag => [text(tag), speaker(tag)]),
    [['R', false], ['4K', false], ['Dolby Vision', false], ['Dolby Atmos', true], ['7.1', true]]);
  assert.equal(findAll(main, 'dashboard-home-nowplaying-length').length, 0);
  assert.equal(findAll(main, 'dashboard-home-nowplaying-track')[0].attrs['aria-valuenow'], '38');
  assert.deepEqual(findAll(main, 'dashboard-home-light-btn').map(text), ['Resume', 'Restart', 'Remove']);
});

test('a film without details keeps every line in place, empty, so the hero does not move', async () => {
  const bare = hero({ overview: '', runtime_minutes: null, genres: [], rating: '', score: null, directors: [], cast: [], quality: [], percent: 0 });
  const full = fixture({ shelf: available(), movies: library([]) });
  const f = fixture({ shelf: available([bare]), movies: library([]) });
  await full.open();
  await f.open();
  const lines = fixture => findAll(findAll(fixture.sectionTheater, 'dashboard-home-nowplaying-main')[0], 'dashboard-home-nowplaying-line').length;
  const [main] = findAll(f.sectionTheater, 'dashboard-home-nowplaying-main');
  assert.equal(findAll(main, 'videos-tag').length, 0);
  assert.equal(findAll(main, 'dashboard-home-nowplaying-overview').length, 1);
  assert.equal(findAll(main, 'dashboard-home-nowplaying-track').length, 0);
  assert.match(text(main), /Director.*Cast.*Runtime/);
  assert.equal(lines(f), lines(full));
  assert.deepEqual(findAll(main, 'dashboard-home-light-btn').map(text), ['Play']);
});

test('the watched bar is on the Runtime line only for a film that has been watched', async () => {
  const f = fixture({ shelf: available([hero({ percent: 0 })]), movies: library([]) });
  await f.open();
  assert.equal(findAll(f.sectionTheater, 'dashboard-home-nowplaying-track').length, 0);
});

const chips = f => findAll(f.sectionTheater, 'shelf-chip').map(text);
const counts = f => findAll(f.sectionTheater, 'shelf-count').length;

test('the bar shows only filters: the panel and search buttons, three switches, with no count', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  assert.deepEqual(findAll(f.sectionTheater, 'dashboard-activity-filter').map(node => node.dataset.key),
    ['panel', 'flag-favorites', 'flag-recent', 'flag-unwatched']);
  assert.equal(text(f.keyed('panel')), 'Filter');
  // The library search is the card's corner button, at the far end of the bar.
  const [barBox] = findAll(f.sectionTheater, 'shelf-bar');
  assert.equal(barBox.children.at(-1).dataset.key, 'search');
  assert.ok(findAll(barBox, 'card-tool').includes(f.keyed('search')));
  assert.equal(counts(f), 0);
});

test('the panel stands where the hero was, stops the flow, and a picked cover brings the hero back', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  f.press('panel');
  const [heroBox] = findAll(f.sectionTheater, 'shelf-hero');
  assert.equal(findAll(heroBox, 'shelf-panel').length, 1);
  // The last hero stays under the panel, unseen, to hold its height.
  assert.match(findAll(heroBox, 'dashboard-home-nowplaying')[0].className, /\bshelf-sizer\b/);
  assert.equal(f.ticks.length, 0);
  findAll(f.rows()[0], 'dashboard-home-library-cover')[1].listeners.click({ preventDefault() {} });
  assert.equal(findAll(f.sectionTheater, 'shelf-panel').length, 0);
  assert.match(text(findAll(f.sectionTheater, 'shelf-hero')[0]), /Metropolis/);
});

test('genres, biggest first and Other last, widen each other; a chip removes one', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  f.press('panel');
  assert.deepEqual(findAll(f.sectionTheater, 'shelf-genre').map(node => node.dataset.key.slice(6)),
    ['Drama', 'Comedy', 'Horror', 'Science Fiction', 'Other']);
  f.choose('genre-Horror');
  assert.deepEqual(f.titles(), ['Nosferatu · 1922']);
  f.choose('genre-Comedy');
  assert.deepEqual(f.titles(), ['Nosferatu · 1922', 'The General · 1926']);
  assert.deepEqual(chips(f), ['Horror', 'Comedy']);
  f.press('chip-Horror');
  assert.deepEqual(f.titles(), ['The General · 1926']);
  f.press('clear');
  assert.equal(f.titles().length, 5);
  assert.equal(f.keyed('clear'), null);
});

test('an era or a decade narrows the years, and pressing it again lets them all back', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  f.choose('era-Golden Age');
  assert.deepEqual(f.titles(), ['Mystery Reel · 1938']);
  assert.match(f.keyed('era-Golden Age').className, /\bactive\b/);
  f.choose('decade-1920');
  assert.deepEqual(f.titles(), ['Nosferatu · 1922', 'Metropolis · 1927', 'The General · 1926']);
  f.choose('decade-1920');
  assert.equal(f.titles().length, 5);
});

test('the timeline menu hides silent films from everything but a typed search, and remembers it', async () => {
  const store = {};
  const search = { available: true, items: [film(1, 'Nosferatu', 1922, ['Horror'])] };
  const f = fixture({ shelf: available(), movies: library(FILMS), store, search });
  await f.open();
  f.choose('era-Silent');
  f.press('silent');
  // The silent choice goes with its button, and the films with it: list, genre tiles and count.
  assert.equal(f.keyed('era-Silent'), null);
  assert.equal(f.keyed('decade-1920'), null);
  // The timeline starts at the first film left: 1938.
  assert.equal(findAll(f.sectionTheater, 'shelf-year').length, 1);
  assert.deepEqual(f.titles(), ['Mystery Reel · 1938', 'Undated']);
  assert.equal(f.keyed('genre-Horror'), null);
  assert.equal(JSON.parse(store['kotibot.theater.filters']).hideSilent, true);
  f.choose('era-Golden Age');
  f.press('clear');
  assert.equal(f.keyed('era-Silent'), null);
  f.press('search');
  const field = f.keyed('search-field');
  field.value = 'nosferatu';
  field.listeners.input();
  await new Promise(resolve => setImmediate(resolve));
  assert.deepEqual(f.titles(), ['Nosferatu · 1922']);
  f.press('search');
  f.choose('silent');
  assert.ok(f.keyed('era-Silent'));
  assert.equal(f.titles().length, 5);
});

test('groups and switches narrow each other, and a choice that would leave nothing is faded', async () => {
  const movies = library([
    { ...film(1, 'Old Drama', 1925, ['Drama']), directors: ['Al Gordon'], unwatched: true },
    { ...film(2, 'Old Comedy', 1926, ['Comedy']), shelves: ['Heists'] },
    { ...film(3, 'New Drama', 2015, ['Drama']), favorite: true, directors: ['Bea Cole'], cast: ['Al Gordon'] },
  ]);
  const f = fixture({ shelf: available([hero()], [film(3, 'New Drama', 2015, ['Drama'])]), movies });
  await f.open();
  f.press('flag-favorites');
  assert.equal(f.keyed('flag-unwatched').disabled, true);
  f.press('panel');
  assert.equal(f.keyed('genre-Comedy').disabled, true);
  assert.equal(f.keyed('genre-Drama').disabled, false);
  f.press('flag-favorites', 'group-director', 'director-Al Gordon');
  assert.deepEqual(f.titles(), ['Old Drama · 1925']);
  f.press('director-Al Gordon', 'group-cast', 'cast-Al Gordon');
  assert.deepEqual(f.titles(), ['New Drama · 2015, favorite']);
  // Shelves are not offered among the people.
  assert.equal(f.keyed('group-shelf'), null);
  f.press('clear', 'flag-recent');
  assert.deepEqual(f.titles(), ['New Drama · 2015, favorite']);
});

test('the portraits are a row of the row template', async () => {
  const movies = library([{ ...film(1, 'One', 1990, ['Drama']), directors: ['Al Gordon'] }]);
  const f = fixture({ shelf: available(), movies });
  await f.open();
  f.press('panel');
  const [row] = findAll(f.sectionTheater, 'shelf-faces');
  assert.match(row.className, /\bdashboard-home-row\b/);
  assert.equal(row.children.length, 1);
});

test('the name box finds whole words only', async () => {
  const movies = library([{ ...film(1, 'One', 1990, ['Drama']), directors: ['Al Gordon'] },
    { ...film(2, 'Two', 1991, ['Drama']), directors: ['Alan Parker'] }]);
  const f = fixture({ shelf: available(), movies });
  await f.open();
  f.choose('group-director');
  const [field] = findAll(f.sectionTheater, 'dashboard-home-card-search-input');
  assert.equal(field.placeholder, 'Search directors, cast...');
  field.value = 'al';
  field.listeners.input();
  assert.ok(f.keyed('director-Al Gordon'));
  assert.equal(f.keyed('director-Alan Parker'), null);
});

test('search asks KotiBot once for the typed words and lists what it found, series too', async () => {
  const series = film(9, 'Clown Town', 2001, ['Comedy']);
  const f = fixture({ shelf: available(), movies: library(FILMS), search: { available: true, items: [FILMS[0], series] } });
  await f.open();
  f.press('search');
  const field = f.keyed('search-field');
  field.value = 'clown';
  field.listeners.input();
  await settle();
  assert.ok(f.calls.includes('/api/shelves/jellyfin/search?q=clown'));
  assert.deepEqual(f.titles(), ['Nosferatu · 1922', 'Clown Town · 2001']);
  assert.equal(f.keyed('search-field'), field);
  f.press('search');
  assert.equal(f.titles().length, 5);
});

test('a search that cannot be run says so', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  f.press('search');
  f.keyed('search-field').value = 'x';
  f.keyed('search-field').listeners.input();
  await settle();
  assert.equal(f.titles().length, 0);
  assert.match(text(f.sectionTheater), /Search is unavailable/);
});

test('as many covers fit a row as the cover size allows, and a longer row pages', async () => {
  const many = Array.from({ length: 13 }, (unused, n) => film(100 + n, `Film ${n}`, 1950, ['Drama']));
  const f = fixture({ shelf: available(), movies: library(many) });
  await f.open();
  // 1000px wide, covers 254px high (169px wide) and a 10px gap: five fit.
  assert.equal(findAll(f.rows()[0], 'dashboard-home-library-cover').length, 5);
  const next = findAll(f.rows()[0], 'dashboard-home-pager').find(node => node.className.includes('is-next'));
  next.listeners.click();
  assert.equal(findAll(f.rows()[0], 'dashboard-home-library-cover')[0].attrs['aria-label'], 'Film 5 · 1950');
});

test('a row never holds more than twelve covers, however wide the page', async () => {
  const many = Array.from({ length: 30 }, (unused, n) => film(100 + n, `Film ${n}`, 1950, ['Drama']));
  const f = fixture({ shelf: available(), movies: library(many) });
  await f.open();
  findAll(f.sectionTheater, 'dashboard-home-library-body')[0].clientWidth = 5000;
  f.choose('era-Golden Age');
  assert.equal(findAll(f.rows()[0], 'dashboard-home-library-cover').length, 12);
});

const backdrop = n => `/api/shelves/jellyfin/backdrop/${id('1')}?tag=t${n}&index=${n}`;
// A continue-watching title is the hero when there is no film list, and carries its backdrops.
const watching = backdrops => fixture({ shelf: available([hero({ backdrops })]), movies: library([]) });

test('a film’s backdrops take turns across the page, drift from a random spot, and leave with it', async () => {
  const urls = [backdrop(0), backdrop(1), backdrop(2)];
  const f = watching(urls);
  await f.open();
  const [strip] = findAll(f.document.body, 'shelf-glass-strip');
  // Two identical halves, so drifting by one of them comes back to the start without a seam.
  const order = strip.children.map(img => urls.indexOf(img.src));
  assert.equal(order.length, 18);
  assert.deepEqual(order.slice(0, 9), [0, 1, 2, 0, 1, 2, 0, 1, 2]);
  assert.deepEqual(order.slice(9), order.slice(0, 9));
  vm.runInContext('Math.random = () => 0.5;', f.context);
  [...strip.children].forEach(img => img.listeners.load());
  assert.equal(strip.style.animationDuration, '900s');
  assert.equal(strip.style.animationDelay, '-450s');
  assert.match(strip.className, /is-on/);
  f.context.window.hideTheaterPage();
  assert.equal(findAll(f.document.body, 'shelf-glass').length, 0);
});

test('the backdrop is clear behind the hero and hidden when either side is under 18rem', async () => {
  const f = watching([backdrop(0)]);
  let resized = null;
  f.context.ResizeObserver = class { constructor(fn) { resized = fn; } observe() {} };
  f.context.window.getComputedStyle = () => ({ fontSize: '16px' });
  f.document.documentElement = new FakeNode('html');
  await f.open();
  const [glass] = findAll(f.document.body, 'shelf-glass');
  const [heroBox] = findAll(f.sectionTheater, 'shelf-hero');
  const [hero] = findAll(heroBox, 'dashboard-home-nowplaying');
  const vars = {};
  let width = 1920;
  f.document.getElementById('dashboardHeader').getBoundingClientRect = () => ({ bottom: 95 });
  findAll(f.sectionTheater, 'dashboard-home-recent')[0].getBoundingClientRect = () => ({ top: 555 });
  heroBox.querySelector = () => hero;
  glass.style.setProperty = (name, value) => { vars[name] = value; };
  glass.getBoundingClientRect = () => ({ left: 0, width });
  hero.children.forEach((node, n) => {
    node.getBoundingClientRect = () => (n ? { left: 1200, right: 1430, width: 230 } : { left: 450, right: 1150, width: 700 });
  });
  resized();
  assert.equal(glass.hidden, false);
  assert.deepEqual(vars, { '--wrap-start': '450px', '--wrap-end': '1430px' });
  width = 1600;
  resized();
  assert.equal(glass.hidden, true);

  // The filter panel has no backdrop, however much room there is; closing it measures the hero again.
  width = 1920;
  resized();
  f.press('panel');
  assert.equal(glass.hidden, true);
  f.press('panel');
  const [again] = findAll(f.sectionTheater, 'shelf-hero');
  const [shown] = findAll(again, 'dashboard-home-nowplaying');
  findAll(f.sectionTheater, 'dashboard-home-recent')[0].getBoundingClientRect = () => ({ top: 555 });
  again.querySelector = () => shown;
  shown.children.forEach(node => { node.getBoundingClientRect = () => ({ left: 450, right: 1430, width: 980 }); });
  resized();
  assert.equal(glass.hidden, false);
});

test('an address that is not KotiBot’s backdrop route is never loaded', async () => {
  const f = watching(['https://example.com/a.jpg']);
  await f.open();
  assert.equal(findAll(f.document.body, 'shelf-glass').length, 0);
});

test('a row with more than one page is marked, so its panel keeps a full page’s width', async () => {
  const many = Array.from({ length: 30 }, (unused, n) => film(100 + n, `Film ${n}`, 1950, ['Drama']));
  const f = fixture({ shelf: available(), movies: library(many) });
  await f.open();
  assert.equal(findAll(f.rows()[0], 'dashboard-home-library-covers').length, 1);
  assert.match(findAll(f.rows()[0], 'dashboard-home-library-covers')[0].className, /is-paged/);
});

test('Jellyfin being down shows a message and no rows', async () => {
  const f = fixture({ shelf: { available: false, items: [] } });
  await f.open();
  assert.match(text(f.sectionTheater), /not available/);
  assert.equal(f.rows().length, 0);
});

test('a missing films list still shows what is being watched', async () => {
  const f = fixture({ shelf: available() });
  await f.open();
  assert.equal(findAll(f.sectionTheater, 'dashboard-home-nowplaying').length, 1);
  assert.equal(f.titles().length, 0);
});

test('leaving the page clears it and a late answer is ignored', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  const pending = f.open();
  f.context.window.hideTheaterPage();
  await pending;
  assert.equal(f.document.body.dataset.shelfPage, undefined);
  assert.equal(f.sectionTheater.hidden, true);
  assert.equal(f.sectionTheater.children.length, 0);
});

const heroTitle = f => text(findAll(f.sectionTheater, 'dashboard-home-nowplaying-title')[0]);
const settle = () => new Promise(resolve => setImmediate(resolve));
const DRAMAS = Array.from({ length: 3 }, (unused, n) => film(200 + n, `Drama ${n}`, 1950, ['Drama']));

test('the hero flows slowly through the films that pass the filters', async () => {
  const f = fixture({ shelf: available(), movies: library(DRAMAS) });
  await f.open();
  assert.equal(heroTitle(f), 'Drama 0');
  assert.equal(f.ticks.length, 1);
  f.ticks[0]();
  assert.equal(heroTitle(f), 'Drama 1');
  f.ticks[0]();
  f.ticks[0]();
  assert.equal(heroTitle(f), 'Drama 0');
});

test('each opening starts the hero at a random film', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  vm.runInContext('Math.random = () => 0.99;', f.context);
  await f.open();
  assert.match(text(findAll(f.sectionTheater, 'shelf-hero')[0]), /^Undated/);
  assert.equal(findAll(f.sectionTheater, 'shelf-hero').length, 1);
});

test('a cover carries a heart or a tick, and how far a part-watched film has got', async () => {
  const marked = [
    { ...film(1, 'Faved', 1922, ['Horror']), favorite: true, unwatched: false, percent: 0 },
    { ...film(2, 'Seen', 1927, ['Drama']), unwatched: false },
    { ...film(3, 'Halfway', 1926, ['Drama']), unwatched: true, percent: 40 },
    { ...film(4, 'New', 1931, ['Drama']), unwatched: true, percent: 0 },
  ];
  const f = fixture({ shelf: available([]), movies: library(marked) });
  await f.open();
  const covers = findAll(f.sectionTheater, 'dashboard-home-library-cover').slice(0, 4);
  const icons = covers.map(c => findAll(c, 'shelf-cover-badge').map(b => b.children[0].className).join());
  assert.match(icons[0], /koti-fa-heart/);
  assert.match(icons[1], /koti-fa-check/);
  assert.deepEqual(icons.slice(2), ['', '']);
  assert.deepEqual(covers.map(c => findAll(c, 'shelf-cover-progress').length), [0, 0, 1, 0]);
  assert.equal(findAll(covers[2], 'shelf-cover-progress')[0].children[0].style.width, '40%');
});

test('a picked cover takes the hero and stops the flow', async () => {
  const f = fixture({ shelf: available(), movies: library(DRAMAS) });
  await f.open();
  let prevented = false;
  const cover = findAll(f.rows()[0], 'dashboard-home-library-cover')[2];
  cover.listeners.click({ preventDefault() { prevented = true; } });
  await settle();
  assert.ok(prevented);
  assert.equal(heroTitle(f), 'Drama 2');
  assert.equal(f.ticks.length, 0);
  assert.equal(findAll(f.sectionTheater, 'shelf-cover-flow').filter(node => !node.hidden).length, 0);
  assert.ok(f.calls.some(url => url.endsWith('/movie/' + id('2').replace(/^2/, '2'))) || f.calls.some(url => url.includes('/movie/')));
});

test('picking a category sends the hero through its films', async () => {
  const f = fixture({ shelf: available(), movies: library([...DRAMAS, film(300, 'Scream', 1996, ['Horror']), film(301, 'It', 2017, ['Horror'])]) });
  await f.open();
  f.choose('genre-Horror');
  f.press('panel');
  assert.equal(heroTitle(f), 'Scream');
  assert.equal(f.ticks.length, 1);
  f.ticks[0]();
  assert.equal(heroTitle(f), 'It');
});

test('the chosen filters are kept for the browser and the hero follows them on load', async () => {
  const movies = library([...DRAMAS, { ...film(400, 'Loved', 1990, ['Comedy']), favorite: true }]);
  const f = fixture({ shelf: available(), movies });
  await f.open();
  f.press('flag-favorites');
  assert.equal(JSON.parse(f.store['kotibot.theater.filters']).favorites, true);
  assert.equal(heroTitle(f), 'Loved');
  const again = fixture({ shelf: available(), movies, store: f.store });
  await again.open();
  assert.equal(heroTitle(again), 'Loved');
  assert.ok(again.keyed('flag-favorites').className.includes('active'));
});

test('a genre and era saved by the earlier filters carry over', async () => {
  const store = { 'kotibot.theater.filters': JSON.stringify({ genre: 'Drama', decade: 'Silent' }) };
  const f = fixture({ shelf: available(), movies: library(FILMS), store });
  await f.open();
  assert.deepEqual(f.titles(), ['Metropolis · 1927', 'The General · 1926']);
});

test('Recently added sends the hero through the newest films', async () => {
  const store = { 'kotibot.theater.filters': JSON.stringify({ recent: true }) };
  const f = fixture({ shelf: available([hero()], DRAMAS), movies: library(FILMS), store });
  await f.open();
  assert.equal(heroTitle(f), 'Drama 0');
});

test('a damaged saved filter is ignored', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS), store: { 'kotibot.theater.filters': '{not json' } });
  await f.open();
  assert.equal(f.titles().length, 5);
});

test('the row follows the hero: at the end of a page it loads the next one, and after the last it is back to the first', async () => {
  const many = Array.from({ length: 7 }, (unused, n) => film(500 + n, `Film ${n}`, 1950, ['Drama']));
  const f = fixture({ shelf: available(), movies: library(many) });
  await f.open();
  const firstCover = () => findAll(f.sectionTheater, 'dashboard-home-library-cover')[0].attrs['aria-label'];
  const covers = () => findAll(f.sectionTheater, 'dashboard-home-library-cover').length;
  assert.equal(findAll(f.sectionTheater, 'shelf-cover-flow').length, 5);
  assert.equal(firstCover(), 'Film 0 · 1950');
  assert.equal(covers(), 5);
  for (let n = 0; n < 5; n += 1) f.ticks[0]();
  assert.equal(heroTitle(f), 'Film 5');
  assert.equal(firstCover(), 'Film 5 · 1950');
  assert.equal(covers(), 2);
  for (let n = 0; n < 2; n += 1) f.ticks[0]();
  assert.equal(heroTitle(f), 'Film 0');
  assert.equal(firstCover(), 'Film 0 · 1950');
});

test('the flow fills along the foot of the cover the hero shows, and no other', async () => {
  const many = Array.from({ length: 4 }, (unused, n) => film(600 + n, `Film ${n}`, 1950, ['Drama']));
  const f = fixture({ shelf: available(), movies: library(many) });
  await f.open();
  const shown = () => findAll(f.sectionTheater, 'dashboard-home-library-cover')
    .map(cover => findAll(cover, 'shelf-cover-flow')[0]).map(flow => !flow.hidden);
  assert.deepEqual(shown(), [true, false, false, false]);
  assert.equal(findAll(f.sectionTheater, 'shelf-cover-flow')[0].children[0].style.width, '100%');
  f.ticks[0]();
  assert.deepEqual(shown(), [false, true, false, false]);
});

test('a cover click stops the flow and shows no bar; a filter turns it back on', async () => {
  const f = fixture({ shelf: available(), movies: library(DRAMAS) });
  await f.open();
  findAll(f.rows()[0], 'dashboard-home-library-cover')[1].listeners.click({ preventDefault() {} });
  assert.equal(f.ticks.length, 0);
  assert.equal(findAll(f.sectionTheater, 'shelf-cover-flow').filter(node => !node.hidden).length, 0);
  // A filter change after a cover was picked sends the hero through the films again.
  f.choose('genre-Drama');
  f.press('panel');
  assert.equal(f.ticks.length, 1);
  assert.equal(findAll(f.sectionTheater, 'shelf-cover-flow').filter(node => !node.hidden).length, 1);
});

test('the hero has no arrows of its own, and its buttons wait for the film\'s details', async () => {
  const f = fixture({ shelf: available(), movies: library(DRAMAS) });
  await f.open();
  const [heroBox] = findAll(f.sectionTheater, 'shelf-hero');
  assert.equal(findAll(heroBox, 'dashboard-home-pager').length, 0);
  assert.match(findAll(heroBox, 'dashboard-home-light-btn')[0].className, /is-pending/);
  await settle();
  assert.doesNotMatch(findAll(findAll(f.sectionTheater, 'shelf-hero')[0], 'dashboard-home-light-btn')[0].className, /is-pending/);
});

test('a film with progress shows Resume, Restart and Remove once its details arrive', async () => {
  const f = fixture({ shelf: available(), movies: library(DRAMAS) });
  const base = f.context.fetch;
  f.context.fetch = async url => (url.includes('/movie/')
    ? { ok: true, json: async () => ({ available: true, item: hero({ id: id('2'), title: 'Drama 0', percent: 40 }) }) }
    : base(url));
  await f.open();
  await settle();
  assert.deepEqual(findAll(findAll(f.sectionTheater, 'shelf-hero')[0], 'dashboard-home-light-btn').map(text), ['Resume', 'Restart', 'Remove']);
});

test('turning to a new page of films changes the hero too, and leaves neither it nor the row faded out', async () => {
  const timeouts = [];
  const many = Array.from({ length: 12 }, (_, n) => film(n + 1, `Comedy ${n + 1}`, 1990 + n, ['Comedy']));
  const f = fixture({ shelf: available(), movies: library(many), timeouts });
  await f.open();
  const settle = () => { while (timeouts.length) timeouts.shift()(); };
  const hero = () => findAll(f.sectionTheater, 'shelf-hero')[0];
  const row = () => findAll(f.sectionTheater, 'shelf-row')[0];
  const covers = () => findAll(row(), 'dashboard-home-library-cover').map(node => node.attrs['aria-label']);

  // The hero's title is followed by the year, so both name the film.
  const shows = n => text(hero()).startsWith(`Comedy ${n}${1989 + n}`);
  assert.ok(shows(1));
  const first = covers();

  // The flow steps one film at a time; the sixth film is the first of the second page.
  for (let step = 0; step < first.length; step += 1) {
    f.ticks[0]();
    settle();
  }

  assert.ok(shows(first.length + 1));
  assert.notDeepEqual(covers(), first);
  assert.doesNotMatch(hero().className, /is-leaving/);
  assert.doesNotMatch(row().className, /is-leaving/);
});

test('the line of capsules keeps its height whether or not the film has capsules', async () => {
  const f = fixture({ shelf: available([hero({ rating: '', score: null, quality: [], sound: [] })]), movies: library([]) });
  await f.open();
  assert.equal(findAll(f.sectionTheater, 'shelf-tags').length, 1);
});

test('the timeline marks where each decade starts, and keeps the marks while a range is shown', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  f.press('panel');
  const marked = () => findAll(f.sectionTheater, 'is-decade').map(node => node.title);
  const years = findAll(f.sectionTheater, 'shelf-year').map(node => Number(node.title));
  const starts = years.filter(year => year % 10 === 0 && year > years[0]).map(String);
  assert.ok(starts.length);
  assert.deepEqual(marked(), starts);
  f.press(findAll(f.sectionTheater, 'shelf-era')[0].dataset.key);
  assert.deepEqual(marked(), starts);
});

test('a director, cast name or genre in the hero filters by it, stays on that film, and lets go again', async () => {
  const films = [
    { ...film(1, 'Alien', 1979, ['Horror']), directors: ['Ridley Scott'], cast: ['Sigourney Weaver'] },
    { ...film(2, 'Aliens', 1986, ['Action']), directors: ['James Cameron'], cast: ['Sigourney Weaver'] },
    { ...film(3, 'Heat', 1995, ['Crime']), directors: ['Michael Mann'], cast: ['Al Pacino'] },
  ];
  const f = fixture({ shelf: available([]), movies: library(films) });
  await f.open();
  await new Promise(resolve => setImmediate(resolve));
  const hero = () => text(findAll(f.sectionTheater, 'shelf-hero')[0]);
  f.press('credit-director-Ridley Scott');
  assert.deepEqual(f.titles(), ['Alien · 1979']);
  assert.match(f.keyed('chip-Ridley Scott').attrs['aria-label'], /Remove Ridley Scott/);
  assert.equal(f.keyed('credit-director-Ridley Scott').attrs['aria-pressed'], 'true');
  f.press('credit-director-Ridley Scott');
  assert.equal(f.keyed('chip-Ridley Scott'), null);
  assert.equal(f.titles().length, 3);
  assert.match(hero(), /Alien/);
  f.press('credit-genre-Horror');
  assert.deepEqual(f.titles(), ['Alien · 1979']);
  assert.ok(f.keyed('chip-Horror'));
});
