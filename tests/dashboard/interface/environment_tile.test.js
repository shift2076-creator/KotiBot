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
  const ctx = { S: { environmentState: snapshot }, window: { esc, escAttr: esc, dashboardIconHtml: (name, cls) => `<i class="${cls}" data-icon="${name}"></i>` } };
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(root, 'static/js/dashboard-card-header.js'), 'utf8'), ctx);
  vm.runInContext(code, ctx);
  return ctx;
}

// 2026-12-14 in America/New_York: sunrise 07:15, sunset 16:40.
const sun = { sunrise: 1797250500, sunset: 1797284400 };

const snapshot = {
  outdoor: {
    temperature_f: 46.2, temperature_text: '46°F', condition: 'Partly Cloudy', humidity_percent: 58, precip_chance_6h_percent: 20,
    cloud_cover_percent: 40, precip_chance_percent: 20, rain_next_6h_in: 0.05, wind_mph: 6,
    wind_direction: 'SW', forecast_name: 'This Afternoon', forecast_text: 'Mostly <sunny>.'
  },
  air_quality: { aqi: 38, label: 'Good' },
  indoor: { devices: [{ name: 'T310 A', zone_name: 'Living Room', temperature_f: 70.2, humidity_percent: 41 }] },
  sun
};

const gauges = html => [...html.matchAll(/data-environment-gauge="([a-z_]+)"/g)].map(m => m[1]);

test('the tile runs title, forecast, rooms, gauges', () => {
  const html = load(snapshot).dashboardHomeEnvironmentLoadingSection();
  const order = ['nowplaying-brand', 'environment-forecast', 'environment-rooms', 'environment-gauges']
    .map(name => html.indexOf(name));
  assert.ok(order.every((at, i) => at >= 0 && (i === 0 || at > order[i - 1])), String(order));
  assert.ok(!html.includes('environment-sky'));
  assert.match(html, /This Afternoon: Mostly &lt;sunny>\./);
});

test('the title row is the link and carries the settings button; the rest of the card is not a button', () => {
  const html = load(snapshot).dashboardHomeEnvironmentLoadingSection();
  assert.match(html, /^\s*<div class="dashboard-home-card dashboard-home-environment-section"/);
  assert.doesNotMatch(html.split('environment-head')[0], /role="button"|show-environment-modal/);
  assert.match(html, /<div role="button" tabindex="0" data-dashboard-action="show-environment-modal"[^>]*class="dashboard-home-nowplaying-brand">[\s\S]*<h2 class="dashboard-home-nowplaying-title">Weather<\/h2>/);
  assert.match(html, /environment-head[\s\S]*nowplaying-brand[\s\S]*data-dashboard-action="show-environment-settings"[\s\S]*koti-fa-ellipsis-vertical[\s\S]*environment-forecast/);
});

test('a zone turned off in the settings is left off the card', () => {
  const two = { ...snapshot, indoor: { devices: [
    { name: 'T310 A', zone_name: 'Living Room', temperature_f: 70, humidity_percent: 41 },
    { name: 'T310 B', zone_name: 'Garage', temperature_f: 50, humidity_percent: 60 }] } };
  const ctx = load(two);
  assert.match(ctx.dashboardHomeEnvironmentLoadingSection(), /Garage/);
  ctx.window.dashboardHomePrefs = { zoneShown: name => name !== 'Garage' };
  const html = ctx.dashboardHomeEnvironmentLoadingSection();
  assert.ok(html.includes('Living Room') && !html.includes('Garage'));
  ctx.window.dashboardHomePrefs = { zoneShown: () => false };
  assert.ok(!ctx.dashboardHomeEnvironmentLoadingSection().includes('environment-rooms'));
});

const noon = (sun.sunrise + sun.sunset) / 2;
const gaugesAt = (outdoor, now = noon, air = { aqi: 38, label: 'Good' }, fuzzy = false) =>
  load().dashboardHomeEnvironmentGaugesHtml({ outdoor, air_quality: air, sun }, now, fuzzy);

test('usually five readings: weather, rain when likely, cloud, sun, moon', () => {
  const ids = gauges(load(snapshot).dashboardHomeEnvironmentLoadingSection());
  assert.deepEqual(ids, ['outdoor', 'precip', 'cloud', 'sun', 'moon']);
});

test('by day the sun reading is a sunset icon, at night stars', () => {
  const day = gaugesAt({ cloud_cover_percent: 0 });
  assert.match(day, /data-environment-gauge="sun"[\s\S]*?koti-icon-lighting-sundown[^"]* is-sunset/);
  assert.doesNotMatch(gaugesAt({ cloud_cover_percent: 0 }, sun.sunset + 3600), /is-sunset/);
});

test('rain shows only when it is likely, and a flood brings it back', () => {
  const rainy = outdoor => gauges(gaugesAt(outdoor)).includes('precip');
  assert.equal(rainy({ precip_chance_6h_percent: 19 }), false);
  assert.equal(rainy({}), false);
  assert.equal(rainy({ precip_chance_6h_percent: 20 }), true);
  assert.equal(rainy({ precip_chance_6h_percent: 0, flood_alert: true }), true);
  assert.equal(rainy({ forecast_text: 'Flood Watch in effect until 6 PM.' }), true);
});

test('wind shows from 15 mph and air quality above Good, exact or fuzzy', () => {
  for (const fuzzy of [false, true]) {
    const ids = (outdoor, air) => gauges(gaugesAt(outdoor, noon, air, fuzzy));
    assert.ok(!ids({ wind_mph: 14 }).includes('wind'));
    assert.ok(ids({ wind_mph: 15 }).includes('wind'));
    assert.ok(!ids({}).includes('wind'));
    assert.ok(!ids({}, { aqi: 50, label: 'Good' }).includes('air_quality'));
    assert.ok(ids({}, { aqi: 51, label: 'Moderate' }).includes('air_quality'));
    assert.ok(!ids({}, { label: 'Unavailable' }).includes('air_quality'));
  }
});

test('readings keep one order, ready for the templates to place', () => {
  const html = gaugesAt({ precip_chance_6h_percent: 50, wind_mph: 20 }, noon, { aqi: 80, label: 'Moderate' });
  assert.deepEqual(gauges(html), ['outdoor', 'precip', 'wind', 'air_quality', 'cloud', 'sun', 'moon']);
  assert.ok(!html.includes('gauges-column'));
});

test('temperature and humidity share one reading, like a room, with the sky icon', () => {
  const html = gaugesAt({ temperature_f: 46.2, humidity_percent: 58, condition: 'Partly Cloudy', cloud_cover_percent: 40 });
  const outdoor = html.slice(html.indexOf('data-environment-gauge="outdoor"'), html.indexOf('data-environment-gauge="sun"'));
  assert.match(outdoor, /class="dashboard-home-environment-icon dashboard-home-environment-glyph" data-icon="[a-z_]+"/);
  assert.match(outdoor, />46°<\/span>[\s\S]*gauge-humidity[\s\S]*koti-fa-droplet[\s\S]*58%/);
  assert.ok(!outdoor.includes('Humidity'));
  // Never fuzzy.
  assert.match(gaugesAt({ temperature_f: 46.2, humidity_percent: 58 }, noon, undefined, true), />46°<\/span>[\s\S]*58%/);
});

test('readings and rooms show their values', () => {
  const html = load(snapshot).dashboardHomeEnvironmentLoadingSection();
  for (const text of ['46°', '58%', '20% · 0.05 in', 'Rain, 6 h', 'Sun', 'Moon', 'Living Room', '70°', '41%']) {
    assert.ok(html.includes(text), text);
  }
  assert.ok(!/\d{1,2}:\d{2} – \d{1,2}:\d{2}/.test(html));
  assert.ok(!/\d:\d{2} [AP]M/i.test(html));
  assert.match(html, /koti-fa-earth-americas/);
  assert.match(html, /environment-umbrella-handle[\s\S]*environment-umbrella-canopy/);
  assert.match(html, /koti-fa-couch/);
});

const colourOf = (html, id) => (html.match(new RegExp(`data-environment-gauge="${id}" style="--gauge-color: (#[0-9A-F]{6}|var\\(--(?:subdued-control|tetrad-yellow|tetrad-red)\\))"`)) || [])[1];

test('the wind gauge goes subdued, yellow, red at 20 and 40 mph', () => {
  const at = mph => colourOf(gaugesAt({ wind_mph: mph }), 'wind');
  assert.equal(at(19), 'var(--subdued-control)');
  assert.equal(at(20), 'var(--tetrad-yellow)');
  assert.equal(at(39), 'var(--tetrad-yellow)');
  assert.equal(at(40), 'var(--tetrad-red)');
  assert.equal(colourOf(gaugesAt({}), 'wind'), undefined);
  // Full at 60 mph: the fill is a share of the arc.
  assert.match(gaugesAt({ wind_mph: 30 }), /data-environment-gauge="wind"[\s\S]*?stroke-dasharray="50\.00 100"/);
});

test('the rain gauge goes subdued, yellow, red by the amount, and red for a flood', () => {
  const at = outdoor => colourOf(gaugesAt({ precip_chance_6h_percent: 50, ...outdoor }), 'precip');
  assert.equal(at({ rain_next_6h_in: 0.1 }), 'var(--subdued-control)');
  assert.equal(at({ rain_next_6h_in: 0.25 }), 'var(--tetrad-yellow)');
  assert.equal(at({ rain_next_6h_in: 0.99 }), 'var(--tetrad-yellow)');
  assert.equal(at({ rain_next_6h_in: 1 }), 'var(--tetrad-red)');
  assert.equal(at({}), 'var(--subdued-control)');
  assert.equal(at({ rain_next_6h_in: 0.1, flood_alert: true }), 'var(--tetrad-red)');
  assert.equal(at({ rain_next_6h_in: 0.1, forecast_name: 'Flash Flood Warning' }), 'var(--tetrad-red)');
  assert.equal(at({ rain_next_6h_in: 0.1, forecast_text: 'A flood watch is in effect.' }), 'var(--tetrad-red)');
});

const values = (outdoor, fuzzy, air = { aqi: 38, label: 'Good' }) => {
  const html = load().dashboardHomeEnvironmentGaugesHtml({ outdoor, air_quality: air }, Date.UTC(2026, 11, 14, 17) / 1000, fuzzy);
  const by = {};
  for (const part of html.split('data-environment-gauge="').slice(1)) {
    const pair = part.match(/^([a-z_]+)"[\s\S]*?>([^<]*)<\/span>\s*<span class="dashboard-home-environment-gauge-label">([^<]*)</);
    if (pair) by[pair[1]] = { value: pair[2], label: pair[3] };
  }
  return by;
};

test('fuzzy words replace the figures and the label, in one short phrase', () => {
  const shown = values({ ...snapshot.outdoor, wind_mph: 16 }, true, { aqi: 80, label: 'Moderate' });
  const words = id => shown[id].value;
  assert.deepEqual(['precip', 'wind', 'air_quality', 'cloud'].map(words), ['Light rain possible', 'Breezy SW', 'Moderate air', 'Partly cloudy']);
  assert.equal(words('moon'), 'Waxing crescent');
  // Every reading says it all in the value, the sun included, so no gauge has a second line.
  assert.ok(Object.values(shown).every(gauge => gauge.label === ''));
});

test('fuzzy sun puts the event and its time on one line, like the other readings', () => {
  const html = (now) => gaugesAt({ cloud_cover_percent: 0 }, now, undefined, true);
  const sunPart = (now) => html(now).match(/data-environment-gauge="sun"[\s\S]*?>([^<]*)<\/span>\s*<span class="dashboard-home-environment-gauge-label">([^<]*)</);
  const clock = at => new Date(at * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }).replace(/\s?[AP]M$/i, '');
  const day = sunPart(sun.sunrise + 3600);
  assert.equal(day[1], `Sunset ${clock(sun.sunset)}`);
  assert.equal(day[2], '');
  const night = sunPart(sun.sunset + 3600);
  assert.equal(night[1], `Sunrise ${clock(sun.sunrise)}`);
  assert.equal(night[2], '');
});

test('the words step up with the readings', () => {
  const at = (id, outdoor) => values({ precip_chance_6h_percent: 50, wind_mph: 16, ...outdoor }, true, { aqi: 80, label: 'Moderate' })[id].value;
  assert.equal(at('cloud', { cloud_cover_percent: 0 }), 'Clear sky');
  assert.equal(at('cloud', { cloud_cover_percent: 100 }), 'Cloudy sky');
  assert.equal(at('precip', { precip_chance_6h_percent: 20, rain_next_6h_in: 0 }), 'Slight rain chance');
  assert.equal(at('precip', { precip_chance_6h_percent: 40, rain_next_6h_in: 0 }), 'Rain possible');
  assert.equal(at('precip', { precip_chance_6h_percent: 70, rain_next_6h_in: 0.5 }), 'Moderate rain likely');
  assert.equal(at('precip', { precip_chance_6h_percent: 90, rain_next_6h_in: 1.2 }), 'Heavy rain certain');
  assert.equal(at('wind', { wind_mph: 16, wind_direction: 'N' }), 'Breezy N');
  assert.equal(at('wind', { wind_mph: 34 }), 'Very windy');
});

test('the sun reads the next sunrise or sunset, and the sky is subdued by day and purple by night', () => {
  const sunText = now => gaugesAt({}, now).match(/data-environment-gauge="sun"[\s\S]*?>(\d{1,2}:\d{2})<\/span>/)[1];
  const clock = at => new Date(at * 1000).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' }).replace(/\s?[AP]M$/i, '');
  assert.equal(sunText(noon), clock(sun.sunset));
  assert.equal(sunText(sun.sunset + 3600), clock(sun.sunrise));
  assert.equal(sunText(sun.sunrise - 3600), clock(sun.sunrise));
  assert.match(gaugesAt({ cloud_cover_percent: 0 }, noon), /data-environment-gauge="cloud"[\s\S]*?environment-track is-day"/);
  assert.match(gaugesAt({ cloud_cover_percent: 0 }, sun.sunset + 3600), /data-environment-gauge="cloud"[\s\S]*?environment-track is-night"/);
  assert.match(gaugesAt({ cloud_cover_percent: 0 }, sun.sunrise - 3600), /data-environment-gauge="cloud"[\s\S]*?environment-track is-night"/);
});

test('the sun gauge is labelled with the event it counts down to', () => {
  const label = at => gaugesAt({ cloud_cover_percent: 0 }, at).match(/data-environment-gauge="sun"[\s\S]*?gauge-label">([^<]*)</)[1];
  assert.equal(label(sun.sunrise + 3600), 'Sunset');
  assert.equal(label(sun.sunset + 3600), 'Sunrise');
});

test('missing readings show a dash and draw no cloud, rain or rooms', () => {
  const ctx = load({});
  const html = ctx.dashboardHomeEnvironmentLoadingSection();
  assert.ok(html.includes('—'));
  assert.ok(!html.includes('environment-rooms'));
  assert.ok(!html.includes('stroke-dasharray'));
  const puffs = percent => (ctx.dashboardHomeEnvironmentCloudSvg(percent).match(/<circle/g) || []).length;
  assert.equal(puffs(null), 0);
  assert.equal(puffs(0), 0);
  assert.ok(puffs(80) > puffs(20));
});

test('the clouds drift as one pattern with a copy half a turn behind, clipped at the horizon', () => {
  const ctx = load({});
  const svg = ctx.dashboardHomeEnvironmentCloudSvg(60);
  const half = svg.split('rotate(-180 36 36)');
  assert.equal(half.length, 2);
  assert.ok(svg.includes('class="dashboard-home-environment-puffs dashboard-home-environment-drift"'));
  assert.ok(svg.includes('clip-path="url(#dashboard-home-environment-horizon)"'));
  const count = text => (text.match(/<circle/g) || []).length;
  assert.equal(count(half[1]), count(half[0].split('<g class="dashboard-home-environment-puffs')[1]));
  assert.ok(!ctx.dashboardHomeEnvironmentCloudSvg(0).includes('drift'));
});

test('the cloud is whiter or greyer, and in fewer or more patches, as the cover goes from 0 to 100', () => {
  const ctx = load({});
  const grey = percent => Number(ctx.dashboardHomeEnvironmentCloudSvg(percent).match(/--cloud-grey:([\d.]+)/)[1]);
  assert.equal(grey(1), 0);
  assert.equal(grey(50), 0);
  assert.equal(grey(75), 0.285);
  assert.equal(grey(100), 0.57);
  const at = (values, frac) => ctx.dashboardHomeEnvironmentAtCover(values, frac);
  assert.deepEqual([0, 0.5, 1].map(frac => at([1, 1.7, 2], frac)), [1, 1.7, 2]);
  assert.equal(ctx.dashboardHomeEnvironmentCloudSvg(0).includes('puffs'), false);
});

test('a rebuilt tile resumes the crossing where the clock has it', () => {
  const ctx = load({});
  const drift = { style: {} };
  const slot = { querySelector: selector => (selector === '.dashboard-home-environment-drift' ? drift : null) };
  ctx.dashboardHomeEnvironmentResumeDrift(slot, 1800000045.5);
  assert.equal(drift.style.animationDelay, '-' + (1800000045.5 % 120).toFixed(1) + 's');
  ctx.dashboardHomeEnvironmentResumeDrift({ querySelector: () => null }, 5);
});

test('the sun gauge reads day or night, on the next day too', () => {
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

test('the sun rides its arc by day and gives way to stars at night', () => {
  const sunGauge = now => gaugesAt({}, now).match(/data-environment-gauge="sun"[\s\S]*?data-environment-gauge="moon"/)[0];
  const day = sunGauge(noon);
  const [dx, dy] = day.match(/environment-sun-dot" cx="([\d.]+)" cy="([\d.]+)"/).slice(1).map(Number);
  assert.ok(Math.abs(dx - 36) < 1.5 && dy < 7, `${dx},${dy}`);
  assert.match(day, /koti-icon-lighting-sundown/);
  assert.ok(!day.includes('environment-stars'));
  const night = sunGauge(sun.sunset + 3600);
  assert.ok(!night.includes('environment-sun-dot'));
  // The dot keeps going from sunset (left) to the next sunrise (right).
  const nightDot = now => sunGauge(now).match(/environment-night-dot" cx="([\d.]+)" cy="([\d.]+)"/).slice(1).map(Number);
  assert.ok(nightDot(sun.sunset + 3600)[0] < 20);
  const [mx, my] = nightDot(sun.sunset + (86400 - (sun.sunset - sun.sunrise)) / 2);
  assert.ok(Math.abs(mx - 36) < 1.5 && my < 7, `${mx},${my}`);
  assert.ok(nightDot(sun.sunrise + 86400 - 3600)[0] > 52);
  assert.match(night, /environment-stars[\s\S]*koti-fa-star[\s\S]*koti-fa-star[\s\S]*koti-fa-star/);
  assert.ok(!night.includes('koti-fa-sun'));
  assert.ok(night.includes('Sun'));
});

test('the moon rides its arc by its age, new at the ends and full at the top', () => {
  const dot = now => gaugesAt({}, now).match(/environment-moon-dot" cx="([\d.]+)" cy="([\d.]+)"/).slice(1).map(Number);
  const [fullX, fullY] = dot(Date.UTC(2026, 11, 24, 1, 28) / 1000);
  assert.ok(Math.abs(fullX - 36) < 1.5 && fullY < 7, `${fullX},${fullY}`);
  const [newX, newY] = dot(Date.UTC(2026, 11, 9, 0, 52) / 1000);
  assert.ok((newX < 7 || newX > 65) && Math.abs(newY - 36) < 3, `${newX},${newY}`);
  assert.ok(dot(Date.UTC(2026, 11, 14, 17) / 1000)[0] < 36);
  assert.ok(dot(Date.UTC(2026, 11, 30) / 1000)[0] > 36);
});

test('the moon phase follows the mean cycle', () => {
  const moon = load().dashboardHomeEnvironmentMoon;
  // New moon 2026-12-09 00:52 UTC, full moon 2026-12-24 01:28 UTC.
  assert.ok(moon(Date.UTC(2026, 11, 9, 0, 52) / 1000).lit < 0.03);
  assert.ok(moon(Date.UTC(2026, 11, 24, 1, 28) / 1000).lit > 0.97);
  assert.equal(moon(Date.UTC(2026, 11, 14, 17) / 1000).label, 'Waxing');
  assert.equal(moon(Date.UTC(2026, 11, 30) / 1000).label, 'Waning');
});

test('a room shows its icon, then the temperature, then the humidity, and its name only as a title', () => {
  const html = load({ indoor: { devices: [{ name: 'T310', zone_name: 'Kitchen', temperature_f: 71, humidity_percent: 44 }] } })
    .dashboardHomeEnvironmentLoadingSection();
  const room = html.slice(html.indexOf('environment-room"'));
  const order = ['room-round', 'koti-fa-kitchen-set', 'room-temp">71°', 'room-humidity', '44%'].map(text => room.indexOf(text));
  assert.ok(order.every((at, i) => at >= 0 && (i === 0 || at > order[i - 1])), String(order));
  assert.ok(room.includes('title="Kitchen" aria-label="Kitchen"'));
  assert.ok(!html.includes('environment-room-name'));
});

test('a room is named by its zone, even when two sensors share it', () => {
  const room = (name, zone_name) => ({ name, zone_name, temperature_f: 70, humidity_percent: 40 });
  const html = load({ indoor: { devices: [
    room('T310 A', 'Living Room'), room('T310 B', 'Living Room'), room('T310 C', 'Unassigned')
  ] } }).dashboardHomeEnvironmentLoadingSection();
  const names = [...html.matchAll(/environment-room" role="group" title="([^"]*)"/g)].map(m => m[1]);
  assert.deepEqual(names, ['Living Room', 'Living Room', 'T310 C']);
});

test('the rooms and readings share one board, and at most six rooms show', () => {
  const names = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H'];
  const html = load({ indoor: { devices: names.map(n => ({ name: n, zone_name: n, temperature_f: 70, humidity_percent: 40 })) } })
    .dashboardHomeEnvironmentLoadingSection();
  assert.match(html, /environment-board">\s*<span class="dashboard-home-environment-rooms">[\s\S]*<span class="dashboard-home-environment-gauges">/);
  assert.equal([...html.matchAll(/environment-room" role="group"/g)].length, 6);
  assert.ok(!html.includes('title="G"'));
});

// The card's choice of template, with the real templates. Cells are 84 wide, 72 at their narrowest.
function places(counts, max) {
  const ctx = { window: {} };
  vm.createContext(ctx);
  for (const name of ['dashboard-honeycomb.js', 'dashboard-row.js']) {
    vm.runInContext(fs.readFileSync(path.join(root, 'static/js', name), 'utf8'), ctx);
  }
  const start = source.indexOf('function dashboardHomeWeatherPlaces(');
  vm.runInContext(source.slice(start, source.indexOf('window.layoutDashboardHomeWeather', start)), ctx);
  const result = ctx.dashboardHomeWeatherPlaces(counts, { width: 84, height: 100, narrow: 72, gap: 4, lineGap: 18, space: 12, max });
  // How many cells are on each line of each section, top to bottom.
  return JSON.parse(JSON.stringify(result.sections.map(points => {
    const lines = new Map();
    points.forEach(([, y]) => lines.set(y, (lines.get(y) || 0) + 1));
    return [...lines.keys()].sort((a, b) => a - b).map(y => lines.get(y));
  })));
}

test('stacked rooms and readings follow one rule', () => {
  for (const [count, lines] of [[1, [1]], [3, [3]], [4, [4]], [5, [3, 2]], [6, [3, 3]], [7, [4, 3]]]) {
    assert.deepEqual(places([count, 0], 342), [lines, []], `rooms ${count}`);
    assert.deepEqual(places([0, count], 342), [[], lines], `readings ${count}`);
  }
});

test('rooms and readings that fit side by side are both honeycombed', () => {
  assert.deepEqual(places([4, 5], 620), [[2, 2], [3, 2]]);
});
