#!/usr/bin/env python3
"""Test the packaged plugin with Combo Access on isolated native CPA."""
import hashlib
import http.server
import json
import os
import re
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = 'cpa-headroom'
VERSION = re.search(r'(?m)^\s*version\s*=\s*"([0-9.]+)"', (ROOT / 'plugin.go').read_text())[1]
COMBO = 'cpa-combo-access'
RESOURCE = f'/v0/resource/plugins/{PLUGIN}/stats'
MANAGEMENT = f'/v0/management/plugins/{PLUGIN}'
ORIGINAL = 'Synthetic long tool report. ' * 100
TRIMMED = 'Synthetic tool report.'


class Fixture(http.server.BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def send(self, status, data, mime='application/json'):
        value = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime)
        self.send_header('Content-Length', str(len(value)))
        self.end_headers()
        self.wfile.write(value)

    def do_GET(self):
        self.send(200, {'status': 'ok', 'version': 'fixture'})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        model = body['model']
        if self.path == '/v1/compress':
            self.server.compression.append(model)
            if self.server.fail_compression:
                return self.send(503, {'error': 'synthetic compressor unavailable'})
            messages = body['messages']
            for message in messages:
                message['content'] = TRIMMED
            return self.send(200, {'messages': messages, 'tokens_before': 80, 'tokens_after': 10})
        self.server.inference.append((model, body['messages'][0]['content'], body['messages'][-1]['content']))
        if model == 'trim-primary':
            return self.send(429, {'error': {'message': 'fixture rate limit', 'type': 'rate_limit_error'}})
        if body.get('stream'):
            event = {'id': 'fixture', 'object': 'chat.completion.chunk', 'created': 1, 'model': model,
                     'choices': [{'index': 0, 'delta': {'role': 'assistant', 'content': 'fixture answer'}, 'finish_reason': None}]}
            return self.send(200, b'data: ' + json.dumps(event).encode() + b'\n\ndata: [DONE]\n\n', 'text/event-stream')
        self.send(200, {'id': 'fixture', 'object': 'chat.completion', 'model': model,
                        'choices': [{'index': 0, 'message': {'role': 'assistant', 'content': 'fixture answer'}, 'finish_reason': 'stop'}]})


def available_port():
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        return sock.getsockname()[1]


def run(host, artifact, combo_library, tmp, fixture):
    port = available_port()
    origin = f'http://127.0.0.1:{port}'
    mock = f'http://127.0.0.1:{fixture.server_port}'
    client, admin = secrets.token_hex(20), secrets.token_hex(20)
    alias, cid = 'trim-combo', '1' * 32
    scope = hashlib.sha256(('cli-proxy-api:caller-scope:v1\0' + client).encode()).hexdigest()
    platform = os.environ.get('CPA_TEST_PLATFORM', 'linux/amd64')
    plugins = tmp / 'plugins' / platform
    plugins.mkdir(parents=True)
    (tmp / 'auths').mkdir()
    shutil.copy2(artifact, plugins)
    shutil.copy2(combo_library, plugins)
    combos = tmp / 'combos.json'
    combos.write_text(json.dumps({'version': 1, 'combos': [{'id': cid, 'name': alias, 'enabled': True,
                    'models': ['trim-primary', 'trim-backup']}],
                    'keys': {scope: {'combos': [cid], 'direct_models': ['trim-backup']}}}))
    stats = tmp / 'trim-stats.json'
    config = {'config-version': 8, 'server': {'host': '127.0.0.1', 'port': port},
              'oauth': {'auth-dir': str(tmp / 'auths')}, 'access': {'api-keys': [client]},
              'management': {'secret-key': admin, 'disable-control-panel': True},
              'routing': {'retry': {'request-retry': 0}, 'cooldown': {'disable-cooling': True}},
              'api-keys': {'openai-compatibility': [{'name': 'trim-fixture', 'base-url': mock + '/v1',
                           'keys': [{'api-key': 'synthetic-provider-key'}],
                           'models': [{'name': m, 'alias': m} for m in ('trim-primary', 'trim-backup')]}]},
              'plugins': {'enabled': True, 'dir': str(tmp / 'plugins'), 'configs': {
                  PLUGIN: {'enabled': True, 'priority': 10, 'endpoint': mock + '/v1/compress', 'stats_path': str(stats)},
                  COMBO: {'enabled': True, 'state_file': str(combos)},
              }}}
    config_file = tmp / 'config.yaml'
    config_file.write_text(json.dumps(config))
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def request(path, key=None, body=None, extra=None):
        headers = {'Content-Type': 'application/json', **(extra or {})}
        if key:
            headers['Authorization'] = 'Bearer ' + key
        req = urllib.request.Request(origin + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers=headers)
        try:
            with opener.open(req, timeout=8) as response:
                return response.status, response.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()

    def ready(process):
        for _ in range(75):
            assert process.poll() is None, 'CPA exited early'
            try:
                status, body = request(MANAGEMENT + '/stats', admin)
                if status == 200:
                    return json.loads(body)
            except OSError:
                pass
            time.sleep(.1)
        raise AssertionError('CPA Headroom did not become ready')

    def check(model, stream, fails=False, extra=None, responses=False):
        fixture.compression.clear()
        fixture.inference.clear()
        fixture.fail_compression = fails
        messages = [{'role': 'system', 'content': 'Keep instructions intact'}, {'role': 'user', 'content': ORIGINAL}]
        route = '/v1/responses' if responses else '/v1/chat/completions'
        status, answer = request(route, client, {'model': model, 'stream': stream,
                                 'input' if responses else 'messages': messages}, extra)
        assert status == 200 and b'fixture answer' in answer, (status, answer[:500])
        assert fixture.compression == [model], fixture.compression
        expected = [('trim-primary', 'Keep instructions intact', ORIGINAL if fails else TRIMMED)] if model == alias else []
        expected += [('trim-backup', 'Keep instructions intact', ORIGINAL if fails else TRIMMED)]
        assert fixture.inference == expected, fixture.inference

    for cycle in range(2):
        log = tmp / f'cpa-{cycle}.log'
        with log.open('w') as capture:
            p = subprocess.Popen([str(host), '-config', str(config_file)], cwd=tmp, stdout=capture, stderr=capture)
            try:
                start = ready(p)
                if cycle:
                    assert start['totals']['attempts'] == 5 and start['totals']['failures'] == 1, start['totals']
                    break
                assert start['version'] == VERSION, start['version']
                status, page = request(RESOURCE)
                assert status == 200 and b'<title>Headroom</title>' in page
                assert b'/v0/management/plugins/cpa-headroom/stats' in page
                assert request('/v0/resource/plugins/headroom/stats')[0] == 404
                assert request(MANAGEMENT + '/stats')[0] in (401, 403)
                assert request(MANAGEMENT + '/service-stats')[0] in (401, 403)
                status, plugins_json = request('/v8/management/plugins', admin)
                listing = json.loads(plugins_json)['plugins']
                trim = next(item for item in listing if item['id'] == PLUGIN)
                assert status == 200 and trim['registered'] and trim['metadata']['version'] == VERSION, trim
                assert any(menu['menu'] == 'Headroom' for menu in trim['menus']), trim['menus']
                check(alias, False)
                check(alias, True)
                check(alias, True, responses=True)
                check(alias, True, fails=True)
                check('trim-backup', True, extra={'X-Source': 'plugin_host_model_callback'})
                status, stats_body = request(MANAGEMENT + '/stats', admin)
                totals = json.loads(stats_body)['totals']
                assert status == 200 and totals['attempts'] == 5 and totals['failures'] == 1, totals
                assert ORIGINAL.encode() not in stats_body and TRIMMED.encode() not in stats_body
                assert request(MANAGEMENT + '/service-stats', admin)[0] == 200
            except Exception:
                lines = log.read_text().splitlines()
                print('\n'.join(lines[:35] + lines[-25:]))
                raise
            finally:
                p.terminate()
                p.wait(timeout=10)
    print('Native CPA: renamed plugin and dashboard, authenticated stats, one compression pass per combo, rate-limit fallback, fail-open, direct compression and restart persistence passed.')


if __name__ == '__main__':
    host = Path(os.environ['CPA_TEST_HOST']).resolve(strict=True)
    combo = Path(os.environ['CPA_TEST_COMBO_ARTIFACT']).resolve(strict=True)
    artifact = Path(os.environ.get('CPA_TEST_ARTIFACT', ROOT / 'dist/cpa-headroom.so')).resolve(strict=True)
    with tempfile.TemporaryDirectory(prefix='cpa-headroom-') as tmp, http.server.ThreadingHTTPServer(('127.0.0.1', 0), Fixture) as fixture:
        fixture.compression, fixture.inference, fixture.fail_compression = [], [], False
        threading.Thread(target=fixture.serve_forever, daemon=True).start()
        try:
            run(host, artifact, combo, Path(tmp), fixture)
        finally:
            fixture.shutdown()
