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
  'dashboard-row.js', 'dashboard-card-header.js', 'dashboard-nowplaying.js', 'dashboard-home-sections.js', 'dashboard-media-shelf.js', 'dashboard-theater-page.js'].map(read);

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

function fixture({ shelf, movies, store = {}, hash = '', painted = true, timeouts = null } = {}) {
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
      const body = url.includes('/movies') ? movies : shelf;
      return body === undefined ? { ok: false, json: async () => null } : { ok: true, json: async () => body };
    },
  };
  vm.createContext(context);
  vm.runInContext('Math.random = () => 0;', context);
  scripts.forEach(source => vm.runInContext(source, context));
  const rows = () => findAll(sectionTheater, 'theater-row');
  // The four filters, in order: New, Genre, Era, Favorites.
  const FILTER_ORDER = ['New', 'Genre', 'Era', 'Favorites'];
  const filterButton = label => findAll(sectionTheater, 'dashboard-activity-filter')[FILTER_ORDER.indexOf(label)];
  const titles = () => findAll(findAll(sectionTheater, 'theater-row')[0] || sectionTheater, 'dashboard-home-library-cover')
    .map(node => node.attrs['aria-label']);
  const open = () => context.window.showTheaterPage();
  return { sectionTheater, title, document, context, calls, ticks, store, rows, titles, filterButton, open, where, listeners };
}

const available = (items = [hero()], added = []) => ({ available: true, items, added });
const library = items => ({ ok: true, available: true, items });

test('opening the page sets the header, shows the section and reads both routes', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  assert.equal(f.document.body.dataset.theaterOpen, '1');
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
  assert.equal(early.document.body.dataset.theaterOpen, undefined);
  early.listeners['dashboard:initial-paint']();
  assert.equal(early.document.body.dataset.theaterOpen, '1');
  assert.equal(early.where.hash, '#theater');

  const late = fixture({ shelf: available(), movies: library(FILMS), hash: '#theater' });
  assert.equal(late.document.body.dataset.theaterOpen, '1');

  const other = fixture({ shelf: available(), movies: library(FILMS) });
  assert.equal(other.document.body.dataset.theaterOpen, undefined);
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

const options = (f, label) => findAll(f.filterButton(label).parent, 'movies-filter-select')[0];
const optionNames = (f, label) => options(f, label).children.map(node => node.textContent);

test('Genre lists All first, its categories alphabetically, the rest last; a film is under each of its genres', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  assert.deepEqual(optionNames(f, 'Genre'), ['All', 'Comedy', 'Drama', 'Horror', 'Science Fiction', 'Other']);
  assert.equal(f.rows().length, 1);
  assert.equal(f.titles().length, 5);
  options(f, 'Genre').value = 'Drama';
  options(f, 'Genre').listeners.change();
  assert.deepEqual(f.titles(), ['Metropolis · 1927', 'The General · 1926', 'Undated']);
  options(f, 'Genre').value = '';
  options(f, 'Genre').listeners.change();
  assert.equal(f.titles().length, 5);
});

test('Era lists All first, eras oldest first with no year last, and picking one narrows the list', async () => {
  const f = fixture({ shelf: available(), movies: library([...FILMS, film(6, 'Seven', 1995, ['Thriller']), film(7, 'Dune', 2021, ['Science Fiction'])]) });
  await f.open();
  assert.deepEqual(optionNames(f, 'Era'), ['All', 'Silent', 'Golden Age', 'Modern', 'No year']);
  options(f, 'Era').value = 'Golden Age';
  options(f, 'Era').listeners.change();
  assert.deepEqual(f.titles(), ['Mystery Reel · 1938']);
  assert.match(f.filterButton('Era').className, /\bactive\b/);
  assert.doesNotMatch(f.filterButton('Genre').className, /\bactive\b/);
  assert.deepEqual(JSON.parse(f.store['kotibot.theater.filters']), { recent: false, genre: '', decade: 'Golden Age', favorites: false });
});

test('New narrows the list to the recently added films, and the filters keep to the title row', async () => {
  const added = FILMS.slice(0, 2).map(item => ({ ...item, title: `New ${item.title}` }));
  const f = fixture({ shelf: available([hero()], added), movies: library(FILMS) });
  await f.open();
  f.filterButton('New').listeners.click();
  assert.deepEqual(f.titles(), ['Nosferatu · 1922', 'Metropolis · 1927']);
  assert.deepEqual(findAll(f.sectionTheater, 'dashboard-activity-filter').map(text), ['New', 'All', 'All', 'Favorites']);
});

test('the filters are the title row: an icon at the left of each, at the title size, an arrow on Genre and Era', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  const buttons = findAll(f.sectionTheater, 'dashboard-activity-filter');
  assert.equal(buttons.length, 4);
  assert.deepEqual(buttons.map(node => node.children[0].className.match(/koti-fa-[a-z-]+/)[0]),
    ['koti-fa-calendar-plus', 'koti-fa-masks-theater', 'koti-fa-calendar-days', 'koti-fa-star']);
  assert.deepEqual(buttons.map(node => node.children.length), [2, 3, 3, 2]);
  assert.match(buttons[1].children[2].className, /koti-fa-chevron-down/);
  buttons.forEach(node => assert.match(node.className, /dashboard-home-nowplaying-title/));
  assert.equal(findAll(f.sectionTheater, 'dashboard-home-rows').filter(node => node.children[0] && node.children[0].tagName === 'h2').length, 0);
});

test('Genre and Era show All, or the chosen category in place of their name', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  assert.equal(text(f.filterButton('Genre')), 'All');
  assert.doesNotMatch(f.filterButton('Genre').className, /\bactive\b/);
  options(f, 'Genre').value = 'Horror';
  options(f, 'Genre').listeners.change();
  assert.equal(text(f.filterButton('Genre')), 'Horror');
  assert.match(f.filterButton('Genre').className, /\bactive\b/);
  assert.equal(text(f.filterButton('Era')), 'All');
});

test('the filters work in conjunction, and a choice nothing passes is not offered', async () => {
  const movies = library([
    film(1, 'Old Drama', 1925, ['Drama']), film(2, 'Old Comedy', 1926, ['Comedy']),
    { ...film(3, 'New Drama', 2015, ['Drama']), favorite: true }, film(4, 'New Comedy', 2016, ['Comedy']),
  ]);
  const f = fixture({ shelf: available([hero()], [film(3, 'New Drama', 2015, ['Drama']), film(2, 'Old Comedy', 1926, ['Comedy'])]), movies });
  await f.open();
  options(f, 'Genre').value = 'Drama';
  options(f, 'Genre').listeners.change();
  assert.deepEqual(f.titles(), ['Old Drama · 1925', 'New Drama · 2015']);
  options(f, 'Era').value = 'Modern';
  options(f, 'Era').listeners.change();
  assert.deepEqual(f.titles(), ['New Drama · 2015']);
  // Modern holds a comedy too, so Genre still offers it; with Favorites on as well, no comedy passes.
  const disabled = label => options(f, label).children.filter(node => node.disabled).map(node => node.textContent);
  assert.deepEqual(disabled('Genre'), []);
  f.filterButton('Favorites').listeners.click();
  assert.deepEqual(f.titles(), ['New Drama · 2015']);
  assert.deepEqual(disabled('Genre'), ['Comedy']);
  f.filterButton('New').listeners.click();
  assert.deepEqual(f.titles(), ['New Drama · 2015']);
  options(f, 'Era').value = '';
  options(f, 'Era').listeners.change();
  assert.deepEqual(f.titles(), ['New Drama · 2015']);
  options(f, 'Genre').value = 'Comedy';
  options(f, 'Genre').listeners.change();
  assert.deepEqual(f.titles(), []);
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
  options(f, 'Era').value = 'Golden Age';
  options(f, 'Era').listeners.change();
  assert.equal(findAll(f.rows()[0], 'dashboard-home-library-cover').length, 12);
});

const backdrop = n => `/api/shelves/jellyfin/backdrop/${id('1')}?tag=t${n}&index=${n}`;
// A continue-watching title is the hero when there is no film list, and carries its backdrops.
const watching = backdrops => fixture({ shelf: available([hero({ backdrops })]), movies: library([]) });

test('a film’s backdrops take turns across the page, the first in the middle, and leaving takes them away', async () => {
  const urls = [backdrop(0), backdrop(1), backdrop(2)];
  const f = watching(urls);
  await f.open();
  const [strip] = findAll(f.document.body, 'theater-glass-strip');
  assert.deepEqual(strip.children.map(img => urls.indexOf(img.src)), [2, 0, 1, 2, 0, 1, 2, 0, 1]);
  [...strip.children].forEach(img => img.listeners.load());
  assert.match(strip.className, /is-on/);
  f.context.window.hideTheaterPage();
  assert.equal(findAll(f.document.body, 'theater-glass').length, 0);
});

test('the backdrop is clear behind the hero and hidden when either side is under 18rem', async () => {
  const f = watching([backdrop(0)]);
  let resized = null;
  f.context.ResizeObserver = class { constructor(fn) { resized = fn; } observe() {} };
  f.context.window.getComputedStyle = () => ({ fontSize: '16px' });
  f.document.documentElement = new FakeNode('html');
  await f.open();
  const [glass] = findAll(f.document.body, 'theater-glass');
  const [heroBox] = findAll(f.sectionTheater, 'theater-hero');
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
});

test('an address that is not KotiBot’s backdrop route is never loaded', async () => {
  const f = watching(['https://example.com/a.jpg']);
  await f.open();
  assert.equal(findAll(f.document.body, 'theater-glass').length, 0);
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
  assert.equal(f.document.body.dataset.theaterOpen, undefined);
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
  assert.match(text(findAll(f.sectionTheater, 'theater-hero')[0]), /^Undated/);
  assert.equal(findAll(f.sectionTheater, 'theater-hero').length, 1);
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
  assert.equal(findAll(f.sectionTheater, 'theater-cover-flow').filter(node => !node.hidden).length, 0);
  assert.ok(f.calls.some(url => url.endsWith('/movie/' + id('2').replace(/^2/, '2'))) || f.calls.some(url => url.includes('/movie/')));
});

test('picking a category sends the hero through its films', async () => {
  const f = fixture({ shelf: available(), movies: library([...DRAMAS, film(300, 'Scream', 1996, ['Horror']), film(301, 'It', 2017, ['Horror'])]) });
  await f.open();
  options(f, 'Genre').value = 'Horror';
  options(f, 'Genre').listeners.change();
  assert.equal(heroTitle(f), 'Scream');
  assert.equal(f.ticks.length, 1);
  f.ticks[0]();
  assert.equal(heroTitle(f), 'It');
});

test('the chosen filters are kept for the browser and the hero follows them on load', async () => {
  const movies = library([...DRAMAS, { ...film(400, 'Loved', 1990, ['Comedy']), favorite: true }]);
  const f = fixture({ shelf: available(), movies });
  await f.open();
  f.filterButton('Favorites').listeners.click();
  assert.deepEqual(JSON.parse(f.store['kotibot.theater.filters']), { recent: false, genre: '', decade: '', favorites: true });
  assert.equal(heroTitle(f), 'Loved');
  const again = fixture({ shelf: available(), movies, store: f.store });
  await again.open();
  assert.equal(heroTitle(again), 'Loved');
  assert.ok(again.filterButton('Favorites').className.includes('active'));
});

test('New sends the hero through the newest films', async () => {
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
  assert.equal(findAll(f.sectionTheater, 'theater-cover-flow').length, 5);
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
    .map(cover => findAll(cover, 'theater-cover-flow')[0]).map(flow => !flow.hidden);
  assert.deepEqual(shown(), [true, false, false, false]);
  assert.equal(findAll(f.sectionTheater, 'theater-cover-flow')[0].children[0].style.width, '100%');
  f.ticks[0]();
  assert.deepEqual(shown(), [false, true, false, false]);
});

test('a cover click stops the flow and shows no bar; a filter turns it back on', async () => {
  const f = fixture({ shelf: available(), movies: library(DRAMAS) });
  await f.open();
  findAll(f.rows()[0], 'dashboard-home-library-cover')[1].listeners.click({ preventDefault() {} });
  assert.equal(f.ticks.length, 0);
  assert.equal(findAll(f.sectionTheater, 'theater-cover-flow').filter(node => !node.hidden).length, 0);
  // A filter change after a cover was picked sends the hero through the films again.
  options(f, 'Genre').value = 'Drama';
  options(f, 'Genre').listeners.change();
  assert.equal(f.ticks.length, 1);
  assert.equal(findAll(f.sectionTheater, 'theater-cover-flow').filter(node => !node.hidden).length, 1);
});

test('the hero has no arrows of its own, and its buttons wait for the film\'s details', async () => {
  const f = fixture({ shelf: available(), movies: library(DRAMAS) });
  await f.open();
  const [heroBox] = findAll(f.sectionTheater, 'theater-hero');
  assert.equal(findAll(heroBox, 'dashboard-home-pager').length, 0);
  assert.match(findAll(heroBox, 'dashboard-home-light-btn')[0].className, /is-pending/);
  await settle();
  assert.doesNotMatch(findAll(findAll(f.sectionTheater, 'theater-hero')[0], 'dashboard-home-light-btn')[0].className, /is-pending/);
});

test('a film with progress shows Resume, Restart and Remove once its details arrive', async () => {
  const f = fixture({ shelf: available(), movies: library(DRAMAS) });
  const base = f.context.fetch;
  f.context.fetch = async url => (url.includes('/movie/')
    ? { ok: true, json: async () => ({ available: true, item: hero({ id: id('2'), title: 'Drama 0', percent: 40 }) }) }
    : base(url));
  await f.open();
  await settle();
  assert.deepEqual(findAll(findAll(f.sectionTheater, 'theater-hero')[0], 'dashboard-home-light-btn').map(text), ['Resume', 'Restart', 'Remove']);
});

test('turning to a new page of films changes the hero too, and leaves neither it nor the row faded out', async () => {
  const timeouts = [];
  const many = Array.from({ length: 12 }, (_, n) => film(n + 1, `Comedy ${n + 1}`, 1990 + n, ['Comedy']));
  const f = fixture({ shelf: available(), movies: library(many), timeouts });
  await f.open();
  const settle = () => { while (timeouts.length) timeouts.shift()(); };
  const hero = () => findAll(f.sectionTheater, 'theater-hero')[0];
  const row = () => findAll(f.sectionTheater, 'theater-row')[0];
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
  assert.equal(findAll(f.sectionTheater, 'theater-tags').length, 1);
});
