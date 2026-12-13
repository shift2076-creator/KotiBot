// Run with: node --test tests/dashboard/shelves/search_box.test.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-search-box.js'), 'utf8');

class Node {
  constructor(dataset = {}) {
    this.dataset = dataset;
    this.attributes = { 'aria-pressed': 'true' };
    this.listeners = {};
    this.value = '';
    this.placeholder = 'Search everything';
  }
  setAttribute(name, value) { this.attributes[name] = value; }
  getAttribute(name) { return this.attributes[name]; }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  click() { this.listeners.click(); }
}

function run() {
  const opened = [];
  const window = { open: (...args) => opened.push(args) };
  const input = new Node();
  const scopes = ['Web', 'Feed', 'Wiki'].map(label => new Node({ searchScope: label.toLowerCase(), searchLabel: label }));
  const all = new Node();
  const form = new Node();
  form.querySelector = selector => (selector === '[data-search-all]' ? all : input);
  form.querySelectorAll = () => scopes;
  vm.runInNewContext(source, { window, document: { getElementById: () => form }, encodeURIComponent });
  const submit = () => form.listeners.submit({ preventDefault() {} });
  const pressed = () => scopes.map(button => button.getAttribute('aria-pressed'));
  return { opened, input, scopes, all, submit, pressed };
}

test('Enter searches the web in a new tab with the query encoded', () => {
  const { opened, input, submit } = run();
  input.value = '  cats & "dogs" #1 ';
  submit();
  assert.deepEqual(opened, [['https://search.kotibot.lan/search?q=cats%20%26%20%22dogs%22%20%231', '_blank', 'noopener']]);
  assert.equal(input.value, '');
});

test('nothing opens for an empty search or with Web off', () => {
  const { opened, input, scopes, submit } = run();
  input.value = '   ';
  submit();
  scopes[0].click();
  input.value = 'cats';
  submit();
  assert.equal(opened.length, 0);
  assert.equal(input.value, 'cats');
});

test('each button turns its place on and off and the box says what is picked', () => {
  const { input, scopes, all, pressed } = run();
  scopes[2].click();
  assert.deepEqual(pressed(), ['true', 'true', 'false']);
  assert.equal(input.placeholder, 'Search Web, Feed');
  assert.equal(all.getAttribute('aria-pressed'), 'false');
  assert.equal(all.getAttribute('aria-label'), 'Select all');
});

test('the all button clears everything, or picks the rest', () => {
  const { input, scopes, all, pressed } = run();
  all.click();
  assert.deepEqual(pressed(), ['false', 'false', 'false']);
  assert.equal(input.placeholder, 'Turn on a place to search');
  scopes[1].click();
  all.click();
  assert.deepEqual(pressed(), ['true', 'true', 'true']);
  assert.equal(input.placeholder, 'Search everything');
  assert.equal(all.getAttribute('aria-label'), 'Deselect all');
});
