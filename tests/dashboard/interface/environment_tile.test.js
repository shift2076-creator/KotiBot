// Run with: node --test tests/dashboard/interface/environment_tile.test.js
// What the Home weather tile shows for a given set of readings.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const root = path.resolve(__dirname, '../../..');
const source = fs.readFileSync(path.join(root, 'static/js/dashboard-render.js'), 'utf8');
const code = source.slice(
  source.indexOf('function dashboardHomeEnvironmentSnapshot()'),
  source.indexOf('window.dashboardHomeEnvironmentTileHtml = dashboardHomeEnvironmentLoadingSection;'));

function load(snapshot = {}) {
  const esc = value => String(value ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/"/g, '&quot;');
  const ctx = { S: { environmentState: snapshot }, window: { esc, escAttr: esc, dashboardIconHtml: () => '' } };
  vm.createContext(ctx);
  vm.runInContext(code, ctx);
  return ctx;
}

// 2026-12-14 in America/New_York: sunrise 07:15, sunset 16:40.
const sun = { sunrise: 1797250500, sunset: 1797284400 };

const snapshot = {
  outdoor: {
    temperature_text: '46°F', condition: 'Partly Cloudy', humidity_percent: 58, precip_chance_6h_percent: 20,
    cloud_cover_percent: 40, precip_chance_percent: 20, rain_next_6h_in: 0.05, wind_mph: 6,
    wind_direction: 'SW', forecast_name: 'This Afternoon', forecast_text: 'Mostly <sunny>.'
  },
  air_quality: { aqi: 38, label: 'Good' },
  indoor: { devices: [{ name: 'T310 A', zone_name: 'Living Room', temperature_f: 70.2, humidity_percent: 41 }] },
  sun
};

const gauges = html => [...html.matchAll(/data-environment-gauge="([a-z_]+)"/g)].map(m => m[1]);

test('the tile runs hero, forecast, gauges, arc, rooms', () => {
  const html = load(snapshot).dashboardHomeEnvironmentLoadingSection();
  const order = ['metric-hero', 'environment-forecast', 'environment-gauges', 'environment-sky', 'environment-rooms']
    .map(name => html.indexOf(name));
  assert.ok(order.every((at, i) => at >= 0 && (i === 0 || at > order[i - 1])), String(order));
  assert.match(html, /This Afternoon: Mostly &lt;sunny>\./);
});

test('six gauges, humidity to moon', () => {
  const ids = gauges(load(snapshot).dashboardHomeEnvironmentLoadingSection());
  assert.deepEqual(ids, ['outdoor_humidity', 'cloud', 'precip', 'air_quality', 'wind', 'moon']);
});

test('readings and rooms show their values', () => {
  const html = load(snapshot).dashboardHomeEnvironmentLoadingSection();
  for (const text of ['58%', '40%', '20% · 0.05 in', 'Rain, 6 h', '38', '6 SW', 'Living Room', '70°', '41%']) {
    assert.ok(html.includes(text), text);
  }
  assert.match(html, /koti-fa-earth-americas/);
  assert.match(html, /environment-umbrella-handle[\s\S]*environment-umbrella-canopy/);
  assert.match(html, /koti-fa-couch/);
});

const values = (outdoor, fuzzy, air = { aqi: 38, label: 'Good' }) => {
  const html = load().dashboardHomeEnvironmentGaugesHtml({ outdoor, air_quality: air }, Date.UTC(2026, 11, 14, 17) / 1000, fuzzy);
  const pairs = [...html.matchAll(/>([^<]*)<\/span>\s*<span class="dashboard-home-environment-gauge-label">([^<]*)</g)];
  return { values: pairs.map(m => m[1]), labels: pairs.map(m => m[2]) };
};

test('fuzzy words replace every figure on the six gauges', () => {
  const shown = values(snapshot.outdoor, true, { aqi: 38, label: 'Good' });
  assert.deepEqual(shown.values.slice(0, 5), ['Comfortable', 'Partly cloudy', 'Slight, light', 'Good', 'Gentle SW']);
  assert.equal(shown.values[5], 'Crescent');
  assert.deepEqual(shown.labels, ['Humidity', 'Sky', 'Rain', 'Air', 'Wind', 'Waxing']);
});

test('the words step up with the readings', () => {
  const at = (outdoor) => values(outdoor, true).values;
  assert.equal(at({ humidity_percent: 29 })[0], 'Dry');
  assert.equal(at({ humidity_percent: 61 })[0], 'Humid');
  assert.equal(at({ cloud_cover_percent: 0 })[1], 'Clear');
  assert.equal(at({ cloud_cover_percent: 100 })[1], 'Cloudy');
  assert.equal(at({ precip_chance_6h_percent: 10, rain_next_6h_in: 0 })[2], 'Unlikely');
  assert.equal(at({ precip_chance_6h_percent: 70, rain_next_6h_in: 0.5 })[2], 'Likely, moderate');
  assert.equal(at({ precip_chance_6h_percent: 90, rain_next_6h_in: 1.2 })[2], 'Certain, heavy');
  assert.equal(at({ wind_mph: 3, wind_direction: 'N' })[4], 'Light N');
  assert.equal(at({ wind_mph: 34 })[4], 'Very windy');
  assert.deepEqual(at({}).slice(0, 5), ['—', '—', '—', 'Good', '—']);
});

test('missing readings show a dash and draw no cloud, rain or rooms', () => {
  const ctx = load({});
  const html = ctx.dashboardHomeEnvironmentLoadingSection();
  assert.ok(html.includes('—'));
  assert.ok(!html.includes('environment-rooms'));
  assert.ok(!ctx.dashboardHomeEnvironmentCloudSvg(null).includes('<circle cx="' + '22" cy="3'));
  assert.equal((ctx.dashboardHomeEnvironmentCloudSvg(0).match(/<circle/g) || []).length, 1);
  assert.ok((ctx.dashboardHomeEnvironmentCloudSvg(80).match(/<circle/g) || []).length
    > (ctx.dashboardHomeEnvironmentCloudSvg(20).match(/<circle/g) || []).length);
});

test('the arc carries the sun by day and the moon by night, on the next day too', () => {
  const sky = load().dashboardHomeEnvironmentSky;
  const noon = (sun.sunrise + sun.sunset) / 2;
  assert.equal(sky(sun, noon).night, false);
  assert.ok(Math.abs(sky(sun, noon).t - 0.5) < 0.02);
  assert.equal(sky(sun, sun.sunset + 3600).night, true);
  assert.equal(sky(sun, sun.sunrise - 3600).night, true);
  assert.equal(sky(sun, noon + 86400).night, false);
  assert.equal(sky({}, noon), null);
  assert.equal(sky(sun, noon).t, sky(sun, noon + 60).t);
});

test('the moon phase follows the mean cycle', () => {
  const moon = load().dashboardHomeEnvironmentMoon;
  // New moon 2026-12-09 00:52 UTC, full moon 2026-12-24 01:28 UTC.
  assert.ok(moon(Date.UTC(2026, 11, 9, 0, 52) / 1000).lit < 0.03);
  assert.ok(moon(Date.UTC(2026, 11, 24, 1, 28) / 1000).lit > 0.97);
  assert.equal(moon(Date.UTC(2026, 11, 14, 17) / 1000).label, 'Waxing');
  assert.equal(moon(Date.UTC(2026, 11, 30) / 1000).label, 'Waning');
});

test('a room is named by its zone, even when two sensors share it', () => {
  const room = (name, zone_name) => ({ name, zone_name, temperature_f: 70, humidity_percent: 40 });
  const html = load({ indoor: { devices: [
    room('T310 A', 'Living Room'), room('T310 B', 'Living Room'), room('T310 C', 'Unassigned')
  ] } }).dashboardHomeEnvironmentLoadingSection();
  const names = [...html.matchAll(/environment-room-name">([^<]*)</g)].map(m => m[1]);
  assert.deepEqual(names, ['Living Room', 'Living Room', 'T310 C']);
});
