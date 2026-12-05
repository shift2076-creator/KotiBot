// Run with: node --test tests/dashboard/shelves/card_search.test.js
// The title-row search control shared by the Feed, Documents and Library cards.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js/dashboard-card-search.js'), 'utf8');

class Node {
  constructor(tag) {
    Object.assign(this, { tag, children: [], attrs: {}, listeners: {}, className: '', value: '', hidden: false });
  }
  appendChild(child) { this.children.push(child); return child; }
  setAttribute(name, value) { this.attrs[name] = value; }
  addEventListener(name, fn) { this.listeners[name] = fn; }
  focus() { this.focused = (this.focused || 0) + 1; this.listeners.focus?.(); }
}

function fixture() {
  const heard = [];
  const sent = [];
  const context = { window: {}, document: { createElement: tag => new Node(tag) }, setTimeout };
  vm.createContext(context);
  vm.runInContext(source, context);
  const control = context.window.createDashboardCardSearch({
    label: 'Search feed', onInput: text => heard.push(text), onSubmit: text => sent.push(text),
  });
  const head = new Node('div');
  control.attach(head);
  const [form, button] = head.children;
  return { control, head, form, button, input: form.children[0], heard, sent };
}

const key = name => ({ key: name, preventDefault() {} });

test('closed: only a magnifying glass, the field hidden', () => {
  const { head, form, button } = fixture();
  assert.equal(form.hidden, true);
  assert.equal(button.attrs['aria-label'], 'Search feed');
  assert.equal(button.attrs['aria-expanded'], 'false');
  assert.match(button.children[0].className, /koti-fa-magnifying-glass/);
  assert.doesNotMatch(head.className, /is-searching/);
});

test('a click opens the field in the title row and focuses it', () => {
  const { head, form, button, input } = fixture();
  button.listeners.click();
  assert.equal(form.hidden, false);
  assert.match(head.className, /is-searching/);
  assert.match(button.children[0].className, /koti-fa-xmark/);
  assert.equal(input.focused, 1);
});

test('the X and Esc both close the field and clear what was typed', () => {
  for (const close of [f => f.button.listeners.click(), f => f.input.listeners.keydown(key('Escape'))]) {
    const f = fixture();
    f.button.listeners.click();
    f.input.value = 'lease';
    f.input.listeners.input();
    close(f);
    assert.equal(f.form.hidden, true);
    assert.equal(f.input.value, '');
    assert.deepEqual(f.heard, ['lease', '']);
  }
});

test('Enter hands over trimmed text, and nothing when empty', () => {
  const f = fixture();
  f.button.listeners.click();
  f.form.listeners.submit({ preventDefault() {} });
  f.input.value = '  emma ';
  f.form.listeners.submit({ preventDefault() {} });
  assert.deepEqual(f.sent, ['emma']);
});

test('a rebuilt title row gets the same open field, text and focus', async () => {
  const f = fixture();
  f.button.listeners.click();
  f.input.value = 'emma';
  const next = new Node('div');
  f.control.attach(next);
  await new Promise(resolve => setTimeout(resolve, 5));
  assert.equal(next.children[0], f.form);
  assert.equal(f.input.value, 'emma');
  assert.match(next.className, /is-searching/);
  assert.equal(f.input.focused, 2);
});
