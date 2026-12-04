// Run with: node --test tests/dashboard/shelves/search_box.test.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-search-box.js'), 'utf8');

class Node {
  constructor(tag) { this.tag = tag; this.children = []; this.attributes = {}; this.listeners = {}; this.className = ''; this.value = ''; this.parentNode = null; }
  appendChild(child) { child.parentNode = this; this.children.push(child); return child; }
  replaceChildren(...kids) { kids.forEach(k => { k.parentNode = this; }); this.children = kids; }
  setAttribute(name, value) { this.attributes[name] = value; }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  focus() { this.focused = true; }
}

function run() {
  const opened = [];
  const window = { open: (...args) => opened.push(args) };
  vm.runInNewContext(source, { window, document: { createElement: t => new Node(t) }, encodeURIComponent, setTimeout });
  const section = new Node('section');
  window.syncDashboardHomeSearch({ querySelector: () => section });
  const [brand, form] = section.children[0].children;
  return { window, opened, section, brand, form, input: form.children[0] };
}

const submit = form => form.listeners.submit({ preventDefault() {} });

test('a search opens SearXNG in a new tab with the query encoded', () => {
  const { opened, form, input, brand } = run();
  input.value = '  cats & "dogs" #1 ';
  submit(form);
  assert.deepEqual(opened, [['https://search.kotibot.lan/search?q=cats%20%26%20%22dogs%22%20%231', '_blank', 'noopener']]);
  assert.equal(input.value, '');
  assert.equal(brand.href, 'https://search.kotibot.lan/');
});

test('an empty search opens nothing', () => {
  const { opened, form, input } = run();
  input.value = '   ';
  submit(form);
  assert.equal(opened.length, 0);
});

test('a rebuilt card gets the same box, so typed text survives', () => {
  const { window, input, section } = run();
  input.value = 'half typed';
  const next = new Node('section');
  window.syncDashboardHomeSearch({ querySelector: () => next });
  assert.equal(next.children[0], section.children[0]);
  assert.equal(next.children[0].children[1].children[0].value, 'half typed');
});
