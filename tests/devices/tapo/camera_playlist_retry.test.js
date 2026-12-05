// Run with: node --test tests/devices/tapo/camera_playlist_retry.test.js
// A camera whose playlist is not ready yet is asked for again, not left blank.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const { test } = require('node:test');

const root = path.resolve(__dirname, '../../..');
const source = fs.readFileSync(path.join(root, 'subsystems/client-tapo/static/js/tapo-actions.js'), 'utf8');
const start = source.indexOf('window.initTapoCameraVideo = async function');
const code = source.slice(start, source.indexOf('window.tapoCameraViewportObserver = ', start));

async function attach() {
  const timers = [];
  const calls = [];
  const handlers = {};

  class Hls {
    static isSupported() { return true; }
    on(name, handler) { handlers[name] = handler; }
    loadSource(src) { calls.push(['loadSource', src]); }
    startLoad() { calls.push(['startLoad']); }
    attachMedia() {}
  }
  Hls.Events = { MEDIA_ATTACHED: 'attached', MANIFEST_PARSED: 'parsed', ERROR: 'error' };
  Hls.ErrorTypes = { NETWORK_ERROR: 'network', MEDIA_ERROR: 'media' };

  const window = {
    tapoHlsPlayers: new Map(),
    tapoHlsPlayerElements: new Set(),
    loadTapoHls: async () => Hls,
    setTimeout: (callback, delay) => timers.push({ callback, delay })
  };

  vm.runInNewContext(code, {
    window,
    console,
    destroyTapoCameraVideoPlayer: () => {},
    playTapoCameraVideo: () => {}
  });

  const video = { dataset: { hlsSrc: '/s/index.m3u8' }, style: {}, isConnected: true, canPlayType: () => '' };

  await window.initTapoCameraVideo(video);

  const fail = () => handlers.error('error', { fatal: true, type: 'network' });

  return { window, video, timers, calls, handlers, fail };
}

test('a playlist that is not there yet is loaded again, waiting longer each time', async () => {
  const camera = await attach();

  camera.fail();
  camera.timers[0].callback();
  camera.fail();

  assert.deepEqual(camera.calls.map(call => call[0]), ['loadSource', 'loadSource']);
  assert.deepEqual(camera.timers.map(timer => timer.delay), [1000, 2000]);
});

test('a replaced player is not loaded again', async () => {
  const camera = await attach();

  camera.fail();
  camera.window.tapoHlsPlayers.delete(camera.video);
  camera.timers[0].callback();

  assert.equal(camera.calls.length, 1);
});

test('a stream that already played only resumes loading', async () => {
  const camera = await attach();

  camera.handlers.parsed();
  camera.fail();

  assert.deepEqual(camera.calls.map(call => call[0]), ['loadSource', 'startLoad']);
  assert.equal(camera.timers.length, 0);
});
