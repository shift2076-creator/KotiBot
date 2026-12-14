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
  return { listeners, value: '', focused: 0, focus() { this.focused += 1; },
    addEventListener(name, fn) { listeners[name] = fn; } };
}

function run() {
  const opened = [];
  const searched = [];
  const window = { open: (...args) => opened.push(args), showSearchPage: query => searched.push(query) };
  const input = node();
  const web = node();
  const form = node();
  form.querySelector = selector => (selector === '[data-search-web]' ? web : input);
  vm.runInNewContext(source, { window, document: { getElementById: () => form }, encodeURIComponent });
  return { opened, searched, input, web: () => web.listeners.click(),
    submit: () => form.listeners.submit({ preventDefault() {} }) };
}

test('Enter searches KotiBot and keeps what was typed', () => {
  const { opened, searched, input, submit } = run();
  input.value = 'moon';
  submit();
  assert.deepEqual(searched, ['moon']);
  assert.equal(input.value, 'moon');
  assert.equal(opened.length, 0);
});

test('an empty Enter only returns to the box', () => {
  const { searched, input, submit } = run();
  input.value = '   ';
  submit();
  assert.equal(searched.length, 0);
  assert.equal(input.focused, 1);
});

test('the web button opens SearXNG in a new tab, with the query encoded when there is one', () => {
  const { opened, input, web } = run();
  web();
  input.value = '  cats & "dogs" #1 ';
  web();
  assert.deepEqual(opened, [
    ['https://search.kotibot.lan/', '_blank', 'noopener'],
    ['https://search.kotibot.lan/search?q=cats%20%26%20%22dogs%22%20%231', '_blank', 'noopener'],
  ]);
});
