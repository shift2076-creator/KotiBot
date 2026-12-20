// Run with: node --test tests/dashboard/interface/steam_services.test.js
// Runs the real Services script with the page's helpers stubbed, to check the Steam card.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const source = fs.readFileSync(path.resolve(__dirname, '../../..', 'static/js/dashboard-services.js'), 'utf8');

function page(replies, search = '') {
  const host = { innerHTML: '', querySelectorAll: () => [] };
  const fields = { steamKey: { value: '' } };
  const posts = [];
  const said = [];
  const assigned = [];
  const replaced = [];
  const window = {
    location: { origin: 'https://kotibot.lan', search, pathname: '/', hash: '', assign: url => assigned.push(url) },
    history: { replaceState: (a, b, url) => replaced.push(url) },
    addEventListener() {},
    dashboardServiceUrl: key => `https://${key}.kotibot.lan/`,
  };
  const context = {
    window, URLSearchParams, setTimeout: () => 0,
    document: { getElementById: id => (id === 'dashboardServicesList' ? host : fields[id] || null) },
    esc: text => String(text).replace(/&/g, '&amp;').replace(/</g, '&lt;'),
    escAttr: text => String(text).replace(/"/g, '&quot;'),
    dashboardPivaultSay: (id, text, kind) => said.push([text, kind]),
    dashboardPivaultOpenModal: () => ({}),
    dashboardPivaultCloseModal() {},
    dashboardPivaultJson: async (url, body) => {
      if (body !== undefined) posts.push([url, body]);
      const reply = { '/api/services': { ok: true, services: [] }, '/api/app-sign-ins': { ok: true, apps: [], shared: [] }, ...replies }[url];
      const data = typeof reply === 'function' ? reply(body) : reply || {};
      return { ok: data.ok !== false, data };
    },
  };
  vm.createContext(context);
  vm.runInContext(source, context);
  return { host, fields, posts, said, assigned, replaced, window, context };
}

const as = (extra = {}) => ({ '/api/steam': { ok: true, ready: true, linked: false, name: '', ...extra } });
const open = async p => { await p.window.runDashboardServiceAction('service-expand', 'steam'); };

test('not linked and set up: the card says so and offers Link Steam account, with no key box for an ordinary person', async () => {
  const p = page(as());
  await p.window.showDashboardServicesModal?.();
  assert.match(p.host.innerHTML, /Link Steam account/);
  assert.match(p.host.innerHTML, /data-service="steam"/);
  assert.match(p.host.innerHTML, /Not linked/);
  assert.match(p.host.innerHTML, /Link Steam account/);
  assert.doesNotMatch(p.host.innerHTML, /Web API key/);
});

test('an Admin sees the key box with the key never filled in, then the Public note', async () => {
  const p = page(as({ key_saved: true }));
  await p.window.showDashboardServicesModal?.();
  assert.match(p.host.innerHTML, /Web API key/);
  assert.match(p.host.innerHTML, /placeholder="Web API key \(saved\)"/);
  assert.doesNotMatch(p.host.innerHTML, /<span>Web API key<\/span>/);
  assert.match(p.host.innerHTML, /type="password"/);
  assert.match(p.host.innerHTML, /key box|autocomplete="new-password"[^]*?Your Steam profile and game details must be set to Public\./);
});

test('without a key an ordinary person sees Not set up and no button, and no message', async () => {
  const p = page(as({ ready: false }));
  await p.window.showDashboardServicesModal?.();
  assert.match(p.host.innerHTML, /Not set up/);
  assert.doesNotMatch(p.host.innerHTML, /Link Steam account|Admin needs|service-note/);
});

test('linking sends only the origin and goes to Steam, and nowhere else', async () => {
  const good = page({ ...as(), '/api/steam/start': { ok: true, url: 'https://steamcommunity.com/openid/login?openid.mode=checkid_setup' } });
  await good.window.showDashboardServicesModal();
  await good.window.runDashboardServiceAction('service-save', 'steam');
  assert.equal(JSON.stringify(good.posts), JSON.stringify([['/api/steam/start', { origin: 'https://kotibot.lan' }]]));
  assert.equal(good.assigned.length, 1);
  assert.ok(good.assigned[0].startsWith('https://steamcommunity.com/openid/login?'));

  const bad = page({ ...as(), '/api/steam/start': { ok: true, url: 'https://evil.example/openid/login?x=1' } });
  await bad.window.showDashboardServicesModal();
  await bad.window.runDashboardServiceAction('service-save', 'steam');
  assert.equal(JSON.stringify(bad.assigned), JSON.stringify([]));
});

test('linked: the name shows, public-profile advice shows when Steam hides the games, and Unlink calls the server', async () => {
  const p = page({ ...as({ linked: true, name: 'Sam', profile_public: true, games_visible: false }),
    '/api/steam/unlink': { ok: true, ready: true, linked: false, name: '' } });
  await p.window.showDashboardServicesModal?.();
  assert.doesNotMatch(p.host.innerHTML, /Signed in as|Playing|Now/);
  assert.match(p.host.innerHTML, /Sam/);
  assert.match(p.host.innerHTML, /Game details/);
  assert.match(p.host.innerHTML, /service-field is-inline/);
  await p.window.runDashboardServiceAction('service-disconnect', 'steam');
  assert.equal(JSON.stringify(p.posts), JSON.stringify([['/api/steam/unlink', {}]]));
  assert.match(p.host.innerHTML, /Not linked/);
});

test('saving the key sends it once, clears the box, and an empty box sends nothing', async () => {
  const p = page({ ...as({ key_saved: false }), '/api/steam/key': { ok: true, ready: true, linked: false, name: '', key_saved: true } });
  await p.window.showDashboardServicesModal?.();
  await p.window.runDashboardServiceAction('service-shared-save', 'steam');
  assert.equal(JSON.stringify(p.posts), JSON.stringify([]));
  p.fields.steamKey.value = '0123456789ABCDEF0123456789ABCDEF';
  await p.window.runDashboardServiceAction('service-shared-save', 'steam');
  assert.equal(JSON.stringify(p.posts), JSON.stringify([['/api/steam/key', { key: '0123456789ABCDEF0123456789ABCDEF' }]]));
  assert.equal(p.fields.steamKey.value, '');
  assert.doesNotMatch(p.host.innerHTML, /0123456789ABCDEF/);
});

test('an Admin with no key saved sees the key box and Save key, and no Link button until it is saved', async () => {
  const p = page(as({ ready: false, key_saved: false }));
  await p.window.showDashboardServicesModal?.();
  assert.match(p.host.innerHTML, /Not set up/);
  assert.match(p.host.innerHTML, /Save key/);
  assert.doesNotMatch(p.host.innerHTML, /Link Steam account|role="status"/);
  const saved = page(as({ ready: true, key_saved: true }));
  await saved.window.showDashboardServicesModal?.();
  assert.match(saved.host.innerHTML, /Link Steam account/);
});

test('an Admin gets Get a key, a plain text button to the page where Steam gives out the key', async () => {
  const p = page(as({ key_saved: false, ready: false }));
  await p.window.showDashboardServicesModal?.();
  assert.match(p.host.innerHTML, /class="service-text-button" href="https:\/\/steamcommunity\.com\/dev\/apikey" target="_blank" rel="noopener noreferrer"/);
  const person = page(as());
  await person.window.showDashboardServicesModal?.();
  assert.doesNotMatch(person.host.innerHTML, /dev\/apikey/);
});

test('the services are listed A to Z, Steam among them', async () => {
  const p = page(as());
  await p.window.showDashboardServicesModal();
  const order = [...p.host.innerHTML.matchAll(/<section class="service-card" data-service="([a-z]+)"/g)].map(m => m[1]);
  assert.equal(order.join(','), 'arcade,documents,jukebox,library,passwords,photos,search,steam,theater,wiki');
});

test('a service message sits in that service box and never in the status line at the top of the page', async () => {
  const p = page({ ...as(), '/api/app-sign-ins/arcade': { ok: false, error: 'sign_in_refused' } });
  p.fields['ownSecret-arcade'] = { value: 'x' };
  p.fields['ownUser-arcade'] = { value: 'u' };
  await p.window.showDashboardServicesModal();
  p.said.length = 0;
  await p.window.runDashboardServiceAction('service-save', 'arcade');
  const box = p.host.innerHTML.split('<section class="service-card" data-service="arcade"')[1].split('</section>')[0];
  assert.match(box, /The app refused that sign-in\./);
  assert.equal(p.said.filter(([text]) => text).length, 0);
  // and not in the next service's box
  assert.doesNotMatch(p.host.innerHTML.split('<section class="service-card" data-service="documents"')[1].split('</section>')[0], /refused/);
});
