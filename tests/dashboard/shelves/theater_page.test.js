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
  'dashboard-media-shelf.js', 'dashboard-theater-page.js'].map(read);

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
  quality: ['4K', 'Dolby Vision', 'Dolby Atmos', '7.1'], ...extra,
});
const film = (n, title, year, genres) => ({ id: id(String(n)), title, year, image: '', genres });
const FILMS = [
  film(1, 'Nosferatu', 1922, ['Horror']),
  film(2, 'Metropolis', 1927, ['Science Fiction', 'Drama']),
  film(3, 'The General', 1926, ['Comedy', 'Drama']),
  film(4, 'Mystery Reel', 1938, []),
  film(5, 'Undated', null, ['Drama']),
];

function fixture({ shelf, movies, store = {} } = {}) {
  const sectionTheater = new FakeNode('section');
  const header = new FakeNode('header');
  const title = new FakeNode('h1');
  header.querySelector = () => title;
  const calls = [];
  const ticks = [];
  const document = {
    body: { dataset: {} },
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
    },
    location: { protocol: 'https:', hostname: '192.168.4.90' },
    document,
    setInterval: fn => { ticks.push(fn); return { unref() {} }; },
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
  const rows = () => findAll(sectionTheater, 'dashboard-home-rows').filter(node => findAll(node, 'dashboard-home-nowplaying-title').length && node.children[0].tagName === 'h2');
  const names = () => rows().map(node => node.children[0].textContent);
  const filterButton = label => findAll(sectionTheater, 'dashboard-activity-filter').find(node => node.textContent === label);
  const open = () => context.window.showTheaterPage();
  return { sectionTheater, title, document, context, calls, ticks, store, rows, names, filterButton, open };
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
  const people = findAll(main, 'theater-group').find(node => text(node).includes('Runtime'));
  assert.ok(people.children.indexOf(findAll(people, 'dashboard-home-nowplaying-meta')[0]) > 2);
  const genreAt = words.indexOf('Drama');
  assert.ok(genreAt > words.indexOf('Blade') && genreAt < words.indexOf('Director'));
  assert.equal(findAll(main, 'dashboard-home-nowplaying-length').length, 0);
  assert.equal(findAll(main, 'dashboard-home-nowplaying-track')[0].attrs['aria-valuenow'], '38');
  assert.deepEqual(findAll(main, 'dashboard-home-light-btn').map(text), ['Resume', 'Restart', 'Remove']);
});

test('a film without details leaves out the rows it has nothing for', async () => {
  const bare = hero({ overview: '', runtime_minutes: null, genres: [], rating: '', score: null, directors: [], cast: [], quality: [] });
  const f = fixture({ shelf: available([bare]), movies: library([]) });
  await f.open();
  const [main] = findAll(f.sectionTheater, 'dashboard-home-nowplaying-main');
  assert.equal(findAll(main, 'videos-tag').length, 0);
  assert.equal(findAll(main, 'dashboard-home-nowplaying-overview').length, 0);
  assert.doesNotMatch(text(main), /Director|Cast|Runtime/);
});

const options = (f, label) => findAll(f.filterButton(label).parent, 'movies-filter-select')[0];
const optionNames = (f, label) => options(f, label).children.map(node => node.textContent);

test('one row shows at a time; Genre lists its categories alphabetically, the rest last, a film under each genre', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  assert.deepEqual(optionNames(f, 'Genre'), ['Comedy', 'Drama', 'Horror', 'Science Fiction', 'Other']);
  assert.equal(f.names().length, 1);
  options(f, 'Genre').value = 'Drama';
  options(f, 'Genre').listeners.change();
  assert.deepEqual(f.names(), ['Drama']);
  assert.deepEqual(findAll(f.rows()[0], 'dashboard-home-library-cover').map(node => node.attrs['aria-label']), [
    'Metropolis · 1927', 'The General · 1926', 'Undated']);
});

test('Decade lists decades oldest first with no year last, and its arrow switches to it', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  assert.deepEqual(optionNames(f, 'Decade'), ['1920s', '1930s', 'No year']);
  options(f, 'Decade').value = '1930s';
  options(f, 'Decade').listeners.change();
  assert.deepEqual(f.names(), ['1930s']);
  assert.match(f.filterButton('Decade').className, /\bactive\b/);
  assert.doesNotMatch(f.filterButton('Genre').className, /\bactive\b/);
  assert.equal(f.store['kotibot.theater.filter'], 'decade');
});

test('Recently added is a filter, not a row heading, and lists the newest films without headings', async () => {
  const added = FILMS.map(item => ({ ...item, title: `New ${item.title}` }));
  const f = fixture({ shelf: available([hero()], added), movies: library(FILMS) });
  await f.open();
  f.filterButton('Recently added').listeners.click();
  assert.deepEqual(f.names(), []);
  assert.equal(findAll(f.sectionTheater, 'dashboard-home-library-cover').length, 5);
  assert.deepEqual(findAll(f.sectionTheater, 'dashboard-activity-filter').map(node => node.textContent),
    ['Recently added', 'Genre', 'Decade', 'Favorites']);
});

test('the filters are text only, at the title size', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  await f.open();
  const buttons = findAll(f.sectionTheater, 'dashboard-activity-filter');
  assert.equal(buttons.length, 4);
  buttons.forEach(node => {
    assert.match(node.className, /dashboard-home-nowplaying-title/);
    assert.equal(node.children.length, 0);
  });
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

test('Jellyfin being down shows a message and no rows', async () => {
  const f = fixture({ shelf: { available: false, items: [] } });
  await f.open();
  assert.match(text(f.sectionTheater), /not available/);
  assert.deepEqual(f.names(), []);
});

test('a missing films list still shows what is being watched', async () => {
  const f = fixture({ shelf: available() });
  await f.open();
  assert.equal(findAll(f.sectionTheater, 'dashboard-home-nowplaying').length, 1);
  assert.deepEqual(f.names(), []);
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

test('the hero shows a random genre and flows slowly through its films', async () => {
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

test('each opening picks the genre at random from the films', async () => {
  const f = fixture({ shelf: available(), movies: library(FILMS) });
  vm.runInContext('Math.random = () => 0.99;', f.context);
  await f.open();
  assert.match(text(findAll(f.sectionTheater, 'theater-hero')[0]), /Drama|Undated/);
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

test('the chosen filter is kept for the browser and the hero follows it on load', async () => {
  const movies = library([...DRAMAS, { ...film(400, 'Loved', 1990, ['Comedy']), favorite: true }]);
  const f = fixture({ shelf: available(), movies });
  await f.open();
  f.filterButton('Favorites').listeners.click();
  assert.equal(f.store['kotibot.theater.filter'], 'favorites');
  assert.equal(heroTitle(f), 'Loved');
  const again = fixture({ shelf: available(), movies, store: f.store });
  await again.open();
  assert.equal(heroTitle(again), 'Loved');
  assert.ok(again.filterButton('Favorites').className.includes('active'));
});

test('Recently added sends the hero through the newest films', async () => {
  const f = fixture({ shelf: available([hero()], DRAMAS), movies: library(FILMS), store: { 'kotibot.theater.filter': 'recent' } });
  await f.open();
  assert.equal(heroTitle(f), 'Drama 0');
});

test('the row follows the hero: at the end of a page it loads the next one, and after the last it is back to the first', async () => {
  const many = Array.from({ length: 7 }, (unused, n) => film(500 + n, `Film ${n}`, 1950, ['Drama']));
  const f = fixture({ shelf: available(), movies: library(many) });
  await f.open();
  const firstCover = () => findAll(f.sectionTheater, 'dashboard-home-library-cover')[0].attrs['aria-label'];
  const covers = () => findAll(f.sectionTheater, 'dashboard-home-library-cover').length;
  assert.equal(findAll(f.sectionTheater, 'theater-timeline').length, 1);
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

test('the timeline fills across the page while the hero shows a film', async () => {
  const many = Array.from({ length: 4 }, (unused, n) => film(600 + n, `Film ${n}`, 1950, ['Drama']));
  const f = fixture({ shelf: available(), movies: library(many) });
  await f.open();
  const [bar] = findAll(f.sectionTheater, 'theater-timeline');
  assert.equal(bar.children[0].style.width, '25%');
  f.ticks[0]();
  assert.equal(bar.children[0].style.width, '25%'.replace('25', '50'));
});
