"""Capture non-secret production metadata and refuse unexpected resource changes."""
import json
import os
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

ACCOUNT = '18503a03d3ee1fd75ac41f76c8d155b4'
WORKER = 'bordeaux'
URL = 'https://board.apphub.work'
VARS = {
    'BORDEAUX_URL': URL,
    'BORDEAUX_GITHUB_ORG': 'InteraAI',
    'GITHUB_CLIENT_ID': 'Iv23liMPk6VLxLaNdFzC',
}
SECRETS = {'GITHUB_APP_ID', 'GITHUB_INSTALLATION_ID', 'GITHUB_PRIVATE_KEY', 'GITHUB_CLIENT_SECRET'}
OBJECTS = {'BOARD': 'BoardDO', 'DIRECTORY': 'DirectoryDO', 'TAIL': 'TailDO'}


def api(path):
    request = Request(
        f'https://api.cloudflare.com/client/v4/accounts/{ACCOUNT}/{path}',
        headers={'Authorization': 'Bearer ' + os.environ['CLOUDFLARE_API_TOKEN']},
    )
    try:
        with urlopen(request, timeout=60) as response:
            data = json.load(response)
    except HTTPError as error:
        # Do not echo API responses, request headers, or credentials.
        raise RuntimeError(f'Cloudflare metadata request failed: {path} HTTP {error.code}') from None
    assert data.get('success'), f'Cloudflare metadata request refused: {path}'
    return data['result']


def snapshot():
    settings = api(f'workers/scripts/{WORKER}/settings')
    bindings = {}
    for binding in settings['bindings']:
        name, kind = binding['name'], binding['type']
        if kind == 'secret_text':
            bindings[name] = {'name': name, 'type': kind}
        else:
            assert name in {*VARS, *OBJECTS, 'FILES', 'ASSETS', 'CF_VERSION_METADATA'}, f'Unreviewed production binding: {name}'
            bindings[name] = binding
    for name, value in VARS.items():
        assert bindings[name]['text'] == value, f'Production variable differs: {name}'
    assert {name for name, binding in bindings.items() if binding['type'] == 'secret_text'} == SECRETS, 'Production secret names differ'
    for name, class_name in OBJECTS.items():
        assert bindings[name]['class_name'] == class_name, f'Durable Object class differs: {name}'
        assert bindings[name].get('namespace_id'), f'Durable Object namespace is missing: {name}'
    assert bindings['FILES']['bucket_name'] == 'bordeaux-files', 'R2 binding differs'
    schedules = api(f'workers/scripts/{WORKER}/schedules')
    crons = sorted(item['cron'] for item in schedules['schedules'])
    assert crons == sorted(['*/15 * * * *', '0 4 * * *']), 'Production schedules differ'
    domains = [item for item in api('workers/domains') if item['service'] == WORKER]
    assert [item['hostname'] for item in domains] == ['board.apphub.work'], 'Production domains differ'
    return {
        'source_sha': os.environ['GITHUB_SHA'],
        'worker': WORKER,
        'bindings': bindings,
        'domains': domains,
        'crons': crons,
        'r2': api('r2/buckets/bordeaux-files'),
        'deployments': api(f'workers/scripts/{WORKER}/deployments'),
    }


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def public_checks():
    evidence = {}
    for path in ['/', '/.well-known/board', '/inspect/login']:
        # Cloudflare rejects urllib's default User-Agent with edge error 1010.
        request = Request(URL + path, headers={
            'User-Agent': 'bordeaux-production-check/1.0 (+https://github.com/wujianguo/bordeaux)',
        })
        try:
            response = build_opener(NoRedirect).open(request, timeout=30)
        except HTTPError as error:
            response = error
        with response:
            body = response.read().decode()
            status = response.status
            if path == '/inspect/login':
                assert status == 302, 'Inspector sign-in did not redirect'
                location = urlparse(response.headers['Location'])
                query = parse_qs(location.query)
                assert location.hostname == 'github.com', 'Inspector sign-in target differs'
                assert query['client_id'] == [VARS['GITHUB_CLIENT_ID']], 'GitHub App client differs'
                assert query['redirect_uri'] == [URL + '/inspect/callback'], 'Inspector callback differs'
                # OAuth state is intentionally excluded from the evidence.
                evidence[path] = {'status': status, 'target': location.hostname, 'client_id': query['client_id'], 'redirect_uri': query['redirect_uri']}
            else:
                assert status == 200, f'Public entry point failed: {path} HTTP {status}'
                discovery = json.loads(body)
                package = json.loads(Path('packages/bordeaux/package.json').read_text())
                assert discovery['version'] == package['dependencies']['@vercel/board'], 'Public protocol version is stale'
                assert discovery['url'] == URL and discovery['audience'] == URL, 'Discovery URL differs'
                evidence[path] = {'status': status, 'body': discovery}
    return evidence


phase, destination = sys.argv[1:]
assert phase in ['before', 'after']
assert os.environ['CLOUDFLARE_ACCOUNT_ID'] == ACCOUNT, 'Unexpected Cloudflare account'
directory = Path(destination)
directory.mkdir(parents=True, exist_ok=True)
current = snapshot()
(directory / f'{phase}.json').write_text(json.dumps(current, indent=2) + '\n')
if phase == 'before':
    print('Saved existing production deployment IDs and resource metadata for rollback.')
else:
    previous = json.loads((directory / 'before.json').read_text())
    for field in ['bindings', 'domains', 'crons', 'r2']:
        assert current[field] == previous[field], f'Production {field} changed; inspect saved evidence before continuing'
    (directory / 'public.json').write_text(json.dumps(public_checks(), indent=2) + '\n')
    print('Production resource identities, secret names, schedules, discovery, and sign-in redirect verified.')
    print('Active deployment:', json.dumps(current['deployments']))
