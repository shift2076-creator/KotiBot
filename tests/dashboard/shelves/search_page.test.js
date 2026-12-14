// Run with: node --test tests/dashboard/shelves/search_page.test.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-search-page.js'), 'utf8');

class Node {
  constructor(tag) {
    Object.assign(this, { tag, children: [], dataset: {}, attributes: {}, listeners: {}, className: '', textContent: '' });
  }
  append(...nodes) { nodes.forEach(node => this.appendChild(node)); }
  appendChild(node) { this.children.push(node); return node; }
  replaceChildren(...nodes) { this.children = []; this.append(...nodes); }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  remove() {}
  querySelector() { return this.title; }
  all(className) {
    const own = this.className.split(' ').includes(className) ? [this] : [];
    return own.concat(...this.children.map(child => child.all(className)));
  }
  text() { return [this.textContent, ...this.children.map(child => child.text())].join(' '); }
}

function open(replies) {
  const root = new Node('section');
  const header = new Node('header');
  header.title = new Node('h1');
  const body = new Node('body');
  const listeners = {};
  const asked = [];
  const document = {
    body,
    createElement: tag => new Node(tag),
    getElementById: id => ({ sectionSearch: root, dashboardHeader: header }[id] || null),
    querySelector: () => null,
    addEventListener: (name, fn) => { listeners[name] = fn; },
  };
  const window = {
    scrollTo() {},
    showDashboardHome() {},
    dashboardHeaderCrumbs: trail => trail.join(' '),
    dashboardServiceUrl: (key, target) => `https://${key}.kotibot.lan${target}`,
    dashboardServiceOnKotibotDomain: () => true,
    dashboardShelfParts: {
      control: (tag, glyph, label) => Object.assign(new Node(tag), { textContent: label }),
    },
  };
  const fetch = address => {
    asked.push(address);
    const key = Object.keys(replies).find(part => address.includes(part));
    return Promise.resolve({ ok: true, json: () => Promise.resolve(key ? replies[key] : { items: [] }) });
  };
  vm.runInNewContext(source, {
    window, document, fetch, URL, AbortController, setTimeout, clearTimeout, encodeURIComponent,
  });
  return { window, root, header, body, listeners, asked, done: window.showSearchPage('moon & stars') };
}

test('parts with nothing in them are left out and the main column takes the whole width', async () => {
  const page = open({
    '/api/wiki/': { available: true, items: [{ title: 'Moon', path: '/wiki/content/one/A/Moon', snippet: 'A satellite' }] },
    '/calibre/': { available: true, books: [{ id: 3, title: 'To the Moon', format: 'epub', author: 'Verne', cover: '' }] },
    '/contacts/': { available: false },
  });
  await page.done;
  assert.equal(page.header.title.innerHTML, 'KotiBot Search');
  assert.equal(page.body.dataset.searchOpen, '1');
  assert.equal(page.root.all('search-columns')[0].className, 'search-columns is-single');
  assert.equal(page.root.all('search-side').length, 0);
  assert.equal(page.root.all('search-card').length, 1);
  assert.equal(page.root.all('search-panel').length, 1);
  assert.equal(page.root.all('search-row')[0].href, 'https://wiki.kotibot.lan/wiki/content/one/A/Moon');
  assert.equal(page.root.all('search-cover')[0].href, 'https://library.kotibot.lan/read/3/epub');
  assert.ok(page.asked.every(address => address.includes('q=moon%20%26%20stars')));
  assert.doesNotMatch(page.root.text(), /Top results|More results|My Stuff/i);
});

test('the person\'s own things sit in the side column', async () => {
  const page = open({
    '/api/rss/': { items: [{ title: 'Story', feed: 'News', link: 'javascript:alert(1)' }] },
    '/contacts/': { available: true, items: [{ name: 'Alex Moon', org: '', email: 'a@example.com', phone: '' }] },
    '/paperless/': { available: true, items: [{ id: 7, title: 'Moon notes', extension: 'pdf' }] },
  });
  await page.done;
  assert.equal(page.root.all('search-columns')[0].className, 'search-columns');
  assert.equal(page.root.all('search-contact').length, 1);
  assert.equal(page.root.all('search-paper')[0].href, 'https://documents.kotibot.lan/documents/7/details');
  // An address that is not a web page is shown, never linked.
  assert.equal(page.root.all('search-row')[0].href, undefined);
});

test('nothing found says so, and leaving empties the page', async () => {
  const page = open({});
  await page.done;
  assert.match(page.root.text(), /No matches/);
  page.listeners.click({ target: { closest: () => ({ dataset: { dashboardAction: 'aside-home' } }) } });
  assert.equal(page.root.hidden, true);
  assert.equal(page.body.dataset.searchOpen, undefined);
  assert.equal(page.root.children.length, 0);
});
