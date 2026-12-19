// Run with: node --test tests/dashboard/interface/settings_close.test.js
// Executes the real settings-pages script against a minimal DOM: the header's Settings button turns into an X
// while a settings page is open, and the X returns to the page Settings was opened from.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js/dashboard-settings-pages.js'), 'utf8');

function fixture({ theater = false } = {}) {
  const classes = new Set(['koti-fa-gear']);
  const icon = { classList: { toggle: (name, on) => { on ? classes.add(name) : classes.delete(name); } } };
  const label = { textContent: 'Settings' };
  const attrs = {};
  const button = {
    querySelector: selector => (selector === '.koti-icon' ? icon : label),
    setAttribute: (name, value) => { attrs[name] = value; },
    closest: selector => (selector === '.dashboard-header-tools' ? {} : null),
  };
  const observers = [];
  const calls = [];
  const dataset = theater ? { theaterOpen: '1' } : {};
  const windowListeners = {};
  const context = {
    MutationObserver: class { constructor(fn) { this.fn = fn; observers.push(this); } observe() {} },
    HTMLElement: class {},
    document: {
      body: { dataset, children: [], classList: { contains: () => false, remove() {} }, addEventListener() {} },
      getElementById: id => (id === 'sectionSettings' ? {} : null),
      querySelector: selector => (selector.includes('dashboard-header-tools') ? button : null),
      querySelectorAll: () => [],
      addEventListener() {},
    },
  };
  context.window = {
    esc: text => text,
    showTheaterPage: () => calls.push('theater'),
    addEventListener: (type, fn) => { windowListeners[type] = fn; },
  };
  vm.createContext(context);
  vm.runInContext(source, context);

  const click = () => {
    const event = {
      target: { closest: () => button },
      prevented: false,
      stopped: false,
      preventDefault() { this.prevented = true; },
      stopPropagation() { this.stopped = true; },
    };
    windowListeners.click(event);
    return event;
  };
  const settingsPage = id => {
    if (id) dataset.settingsPage = id; else delete dataset.settingsPage;
    observers.forEach(observer => observer.fn([]));
  };

  return { classes, label, attrs, calls, click, settingsPage };
}

test('the header button is an X, named Close, only while a settings page is open', () => {
  const f = fixture();
  assert.ok(f.classes.has('koti-fa-gear') && !f.classes.has('koti-fa-xmark'));
  f.settingsPage('settingsModal');
  assert.ok(f.classes.has('koti-fa-xmark') && !f.classes.has('koti-fa-gear'));
  assert.equal(f.label.textContent, 'Close');
  assert.equal(f.attrs['aria-label'], 'Close Settings');
  f.settingsPage('');
  assert.ok(f.classes.has('koti-fa-gear') && !f.classes.has('koti-fa-xmark'));
  assert.equal(f.label.textContent, 'Settings');
});

test('the X goes back to the Theater page when Settings was opened from it', async () => {
  const f = fixture({ theater: true });
  assert.equal(f.click().stopped, false);
  f.settingsPage('settingsModal');
  const event = f.click();
  assert.ok(event.stopped && event.prevented);
  await Promise.resolve();
  await Promise.resolve();
  assert.deepEqual(f.calls, ['theater']);
});

test('the X from the dashboard just closes Settings', async () => {
  const f = fixture();
  f.click();
  f.settingsPage('settingsModal');
  assert.ok(f.click().stopped);
  await Promise.resolve();
  await Promise.resolve();
  assert.deepEqual(f.calls, []);
});
