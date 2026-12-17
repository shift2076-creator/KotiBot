// Run with: node --test tests/dashboard/shelves/search_box.test.js
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(
  path.resolve(__dirname, '../../..', 'static/js/dashboard-search-box.js'), 'utf8');

function node() {
  const listeners = {};
  return { listeners, value: '', focused: 0, dataset: {}, attrs: {}, focus() { this.focused += 1; },
    setAttribute(name, value) { this.attrs[name] = value; },
    addEventListener(name, fn) { listeners[name] = fn; } };
}

function run(stored) {
  const opened = [];
  const searched = [];
  const saved = {};
  const localStorage = { getItem: key => (key in saved ? saved[key] : stored || null), setItem: (key, value) => { saved[key] = value; } };
  const window = { open: (...args) => opened.push(args), showSearchPage: query => searched.push(query),
    dashboardServiceUrl: () => 'https://search.kotibot.lan/', localStorage };
  const input = node();
  const toggle = node();
  const form = node();
  form.querySelector = selector => (selector === '[data-search-scope]' ? toggle : input);
  vm.runInNewContext(source, { window, document: { getElementById: () => form }, encodeURIComponent });
  return { opened, searched, input, toggle, saved, flip: () => toggle.listeners.click(),
    submit: () => form.listeners.submit({ preventDefault() {} }) };
}

test('it searches KotiBot first, and Enter keeps what was typed', () => {
  const { opened, searched, input, toggle, submit } = run();
  assert.equal(toggle.dataset.scope, 'kotibot');
  input.value = 'moon';
  submit();
  assert.deepEqual(searched, ['moon']);
  assert.equal(input.value, 'moon');
  assert.equal(opened.length, 0);
});

test('an empty Enter only returns to the box', () => {
  const { searched, opened, input, flip, submit } = run();
  input.value = '   ';
  submit();
  flip();
  submit();
  assert.equal(searched.length + opened.length, 0);
  assert.equal(input.focused, 3);
});

test('the one button switches to the web, where Enter opens SearXNG in a new tab with the query encoded', () => {
  const { opened, searched, input, toggle, saved, flip, submit } = run();
  flip();
  assert.equal(toggle.dataset.scope, 'web');
  assert.equal(toggle.attrs['aria-label'], 'Searching the web. Switch to KotiBot');
  assert.equal(saved['kotibot.headerSearchScope'], 'web');
  input.value = '  cats & "dogs" #1 ';
  submit();
  assert.deepEqual(opened, [['https://search.kotibot.lan/search?q=cats%20%26%20%22dogs%22%20%231', '_blank', 'noopener']]);
  assert.equal(searched.length, 0);
  flip();
  assert.equal(toggle.dataset.scope, 'kotibot');
  submit();
  assert.deepEqual(searched, ['  cats & "dogs" #1 ']);
});

test('the choice is kept in this browser, and a browser that refuses storage still works', () => {
  assert.equal(run('web').toggle.dataset.scope, 'web');
  const window = { dashboardServiceUrl: () => '', showSearchPage() {}, get localStorage() { throw new Error('denied'); } };
  const toggle = node();
  const form = node();
  form.querySelector = selector => (selector === '[data-search-scope]' ? toggle : node());
  vm.runInNewContext(source, { window, document: { getElementById: () => form }, encodeURIComponent });
  toggle.listeners.click();
  assert.equal(toggle.dataset.scope, 'web');
});
