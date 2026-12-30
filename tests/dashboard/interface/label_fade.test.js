// Run with: node --test tests/dashboard/interface/label_fade.test.js
// Long labels fade out instead of ending in "…" (dashboard-row.js).
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js/dashboard-row.js'), 'utf8');

function node(sizes = {}) {
  const classes = new Set();

  return {
    ...sizes, dataset: {}, attributes: {}, children: [], textContent: '',
    classList: {
      add: name => classes.add(name), remove: name => classes.delete(name), contains: name => classes.has(name),
      toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)),
    },
    appendChild(child) { this.children.push(child); },
    replaceChildren(...children) { this.children = children; },
    setAttribute(name, value) { this.attributes[name] = value; },
  };
}

function load() {
  let seen;
  const window = {
    ResizeObserver: class {
      constructor(run) { seen = target => run([{ target }]); }
      observe() {}
    },
  };

  vm.runInNewContext(source, { window, document: { createElement: () => node() } });

  return { fade: window.dashboardRowTemplate.fade, resize: target => seen(target) };
}

test('a one-line label is faded only while it runs past its tile', () => {
  const { fade, resize } = load();
  const line = node({ scrollWidth: 120, clientWidth: 80 });

  fade(line);
  resize(line);
  assert.equal(line.classList.contains('is-clipped'), true);
  line.clientWidth = 130;
  resize(line);
  assert.equal(line.classList.contains('is-clipped'), false);
});

test('a name past two lines shows its start, then its end; one that fits is left whole', () => {
  const { fade, resize } = load();
  const name = node({ scrollHeight: 54, clientHeight: 36 });

  name.textContent = 'Receipt_scan_hardware_store_original_v2';
  fade(name, { lines: 2 });
  resize(name);

  const [head, tail] = name.children;

  assert.equal(head.textContent, 'Receipt_scan_hardware_store_original_v2');
  assert.equal(tail.children[0].textContent, head.textContent);
  assert.equal(tail.attributes['aria-hidden'], 'true');
  assert.equal(name.classList.contains('is-split'), true);

  name.scrollHeight = 36;
  resize(name);
  assert.equal(name.classList.contains('is-split'), false);
  assert.equal(name.textContent, 'Receipt_scan_hardware_store_original_v2');
});
