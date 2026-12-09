const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const html = fs.readFileSync('dashboard.html', 'utf8');
const begin = html.indexOf('<script>') + '<script>'.length;
const source = html.slice(begin, html.indexOf('</script>', begin));
const nativeURL = 'http://127.0.0.1:8317/v0/resource/plugins/cpa-headroom/stats';
const hostedURL = 'https://dashboard.example/nested/api/v1/plugin-host/v0/resource/plugins/cpa-headroom/stats';
const key = 'synthetic-test-key';
const agent = 'test-browser';

function encode(version, page, overrides) {
  const url = new URL(page);
  // Management Center v1.29.5: v2 is host-bound; legacy v1 also used the user agent.
  const mask = new TextEncoder().encode('cli-proxy-api-webui::secure-storage|' + url.host + (version === 1 ? '|' + agent : ''));
  const data = new TextEncoder().encode(JSON.stringify({state: {managementKey: key, rememberPassword: true, apiBase: url.origin, ...overrides}}));
  return `enc::v${version}::` + btoa(String.fromCharCode(...data.map((byte, i) => byte ^ mask[i % mask.length])));
}

function page(href, storage = {}, status = 200) {
  const requests = [], elements = new Map(), listeners = {};
  const node = id => {
    if (!elements.has(id)) elements.set(id, {hidden: true, value: ''});
    return elements.get(id);
  };
  const ctx = vm.createContext({
    URL, TextDecoder, TextEncoder, atob, AbortSignal,
    location: {href}, navigator: {userAgent: agent},
    document: {getElementById: node, hidden: false},
    localStorage: {getItem: name => storage[name] || null},
    window: {addEventListener: (event, fn) => { listeners[event] = fn; }},
    setInterval() {},
    async fetch(path, options) {
      requests.push({path, options});
      return {status, ok: status === 200, json: async () => ({persistence: {error: ''}})};
    },
  });
  // Keep the full startup, login, and session-change code; stub only chart rendering.
  vm.runInContext(source.replace("\nload();\n", '\nrender = () => {}; renderService = () => {}; load();\n'), ctx);
  return {requests, node, listeners, flush: () => new Promise(resolve => setImmediate(resolve))};
}

(async () => {
  {
    const storage = {isLoggedIn: 'true', 'cli-proxy-auth': encode(2, nativeURL)};
    const native = page(nativeURL, storage);
    await native.flush();
    assert.equal(native.requests.length, 2);
    assert.equal(native.requests[0].options.headers.Authorization, 'Bearer ' + key);
    assert.equal(native.node('dashboard').hidden, false);
    delete storage.isLoggedIn;
    native.listeners.storage({key: 'isLoggedIn'});
    assert.equal(native.node('dashboard').hidden, true);
    assert.equal(native.node('login').hidden, false);
  }
  for (const saved of [encode(1, nativeURL), encode(2, nativeURL, {apiBase: 'https://wrong-origin.example'}),
                       encode(2, nativeURL, {rememberPassword: false})]) {
    const native = page(nativeURL, {isLoggedIn: 'true', 'cli-proxy-auth': saved});
    assert.equal(native.requests.length, 0);
    assert.equal(native.node('login').hidden, false);
    native.node('management-key').value = 'manual-test-key';
    native.node('login').onsubmit({preventDefault() {}});
    await native.flush();
    assert.equal(native.requests[0].options.headers.Authorization, 'Bearer manual-test-key');
    assert.equal(native.node('login').hidden, true);
  }
  const hosted = page(hostedURL, {isLoggedIn: 'true', 'cli-proxy-auth': encode(2, hostedURL)});
  await hosted.flush();
  assert.equal(hosted.requests.length, 2);
  for (const {options} of hosted.requests) {
    assert.equal(options.credentials, 'same-origin');
    assert.equal(options.headers.Authorization, undefined);
  }
  assert.equal(hosted.node('dashboard').hidden, false);
  assert.equal(hosted.node('login').hidden, true);
  const denied = page(hostedURL, {}, 401);
  await denied.flush();
  assert.equal(denied.node('login').hidden, true);
  assert.match(denied.node('notice').textContent, /Sign in to Oh My CPA again/);
  console.log('Verified native login reuse, manual fallback, logout, and no-key Oh My CPA sessions.');
})().catch(e => { console.error(e); process.exitCode = 1; });
