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
    temperature_text: '46°F', condition: 'Partly Cloudy', humidity_percent: 58, dew_point_f: 32,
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

test('rain chance sits over rain amount and cloud over wind', () => {
  const ids = gauges(load(snapshot).dashboardHomeEnvironmentLoadingSection());
  assert.equal(ids.length, 8);
  assert.equal(ids.indexOf('rain_amount'), ids.indexOf('precip') + 4);
  assert.equal(ids.indexOf('wind'), ids.indexOf('cloud') + 4);
});

test('readings and rooms show their values', () => {
  const html = load(snapshot).dashboardHomeEnvironmentLoadingSection();
  for (const text of ['58%', '40%', '20%', '38', 'AQI good', '32°F', '6 SW', '0.05 in', 'Living Room', '70°', '41%']) {
    assert.ok(html.includes(text), text);
  }
  assert.match(html, /koti-fa-earth-americas/);
  assert.match(html, /koti-fa-couch/);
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

test('a rebuilt tile takes the cloud turn up where the clock has it', () => {
  const drift = { style: {} };
  load().dashboardHomeEnvironmentResumeDrift({ querySelector: () => drift }, 400);
  assert.equal(drift.style.animationDelay, '-40s');
});

test('a room is named by its zone, even when two sensors share it', () => {
  const room = (name, zone_name) => ({ name, zone_name, temperature_f: 70, humidity_percent: 40 });
  const html = load({ indoor: { devices: [
    room('T310 A', 'Living Room'), room('T310 B', 'Living Room'), room('T310 C', 'Unassigned')
  ] } }).dashboardHomeEnvironmentLoadingSection();
  const names = [...html.matchAll(/environment-room-name">([^<]*)</g)].map(m => m[1]);
  assert.deepEqual(names, ['Living Room', 'Living Room', 'T310 C']);
});
