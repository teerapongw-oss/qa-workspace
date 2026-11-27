#!/usr/bin/env python3
"""QA Workspace - local server.

Serves index.html on http://localhost:8080 and lets the page READ Jira with YOUR OWN
Jira account. Standard library only - nothing to install.

    python3 server.py

It asks for your Jira site, email and API token when it starts (or reads JIRA_BASE_URL,
JIRA_EMAIL, JIRA_API_TOKEN from the environment). The token is kept in memory only: it is
never written to a file, never sent to the browser page and never printed.

What it will and will not do
  * listens on 127.0.0.1 only (this computer), never on the network
  * answers GET only, and only 4 fixed paths for Jira: sign-in check, Project list, issue
    search, and the page itself - it is not a general proxy
  * talks only to the Jira site you gave, over https, and never follows a redirect
  * has no write call to Jira at all; Jira's own permissions and Issue Security decide what
    you see, and a 403 is shown as Access Denied (nothing tries to get around it)
  * refuses requests whose Host or Origin is not this server (DNS-rebinding / other websites)
"""
import base64
import getpass
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX = HERE / 'index.html'
CLOUD_SUFFIXES = ('.atlassian.net', '.jira.com')
FIELDS_RE = re.compile(r'^[A-Za-z0-9_*.,-]{1,400}$')
PAGE_TOKEN_RE = re.compile(r'^[A-Za-z0-9+/=_.:~-]{1,2000}$')
UPSTREAM_TIMEOUT = 40
MAX_BODY = 20 * 1024 * 1024


class Config:
    """base: https://<site>.atlassian.net   auth: value of the Authorization header (kept private)."""

    def __init__(self, base, email, token):
        self.base = base.rstrip('/')
        self.auth = 'Basic ' + base64.b64encode(f'{email}:{token}'.encode('utf-8')).decode('ascii')
        self.host = urllib.parse.urlsplit(self.base).hostname or ''


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect could carry the Authorization header to another host - never follow one."""

    def redirect_request(self, *a, **k):
        return None


def _opener():
    return urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))


def _clamp(value, lo, hi, default):
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


def _err(status, code, message):
    return status, {'error': {'status': status, 'code': code, 'message': message}}


def _upstream_error(status, data):
    """Turn a Jira answer into a short, safe message. Never echoes headers, tokens or the request."""
    if status == 0:
        return _err(502, 'upstream_error', 'Could not reach Jira')
    if status == 401:
        return _err(401, 'local_auth', 'Jira rejected the sign-in')
    if status == 403:
        return _err(403, 'forbidden', '403 Forbidden: you do not have permission')
    if status == 404:
        return _err(404, 'not_found', 'Jira says not found (404) - the item may not exist or you may not be allowed to see it')
    if status == 429:
        return _err(429, 'local_rate', 'Jira asked to slow down (429)')
    if status == 400:
        msgs = data.get('errorMessages') if isinstance(data, dict) else None
        text = ' '.join(str(m) for m in (msgs or []))[:300] or 'Jira did not accept the request (400)'
        return _err(400, 'bad_request', text)
    return _err(502, 'upstream_error', f'Jira answered with status {status}')


class Handler(BaseHTTPRequestHandler):
    server_version = 'qaws'
    sys_version = ''
    cfg = None            # set by make_server
    allowed_hosts = ()    # set by make_server (after the port is known)
    opener = None

    # ---- logging: method, path (no query string, which may hold JQL) and status only ----
    def log_request(self, code='-', size='-'):
        path = urllib.parse.urlsplit(self.path).path
        sys.stderr.write(f'{self.command} {path} {code}\n')

    def log_error(self, *args):
        pass

    # ---- plumbing ----
    def _send(self, status, body, ctype, extra=None):
        self.send_response(status)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'DENY')
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status, obj, extra=None):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8', extra)

    def _origin_ok(self):
        origin = self.headers.get('Origin')
        if origin is not None and origin not in {f'http://{h}' for h in self.allowed_hosts}:
            return False
        site = self.headers.get('Sec-Fetch-Site')
        return site in (None, 'same-origin', 'none')

    # ---- methods ----
    def do_GET(self):
        if (self.headers.get('Host') or '').lower() not in self.allowed_hosts:
            return self._json(*_err(403, 'forbidden_host', 'This server only answers requests addressed to localhost'))
        u = urllib.parse.urlsplit(self.path)
        if u.path in ('/', '/index.html'):
            try:
                body = INDEX.read_bytes()
            except OSError:
                return self._json(*_err(500, 'no_index', 'index.html is missing next to server.py'))
            return self._send(200, body, 'text/html; charset=utf-8')
        if u.path.startswith('/api/'):
            if self.headers.get('X-QAWS') != '1' or not self._origin_ok():
                return self._json(*_err(403, 'forbidden_origin', 'Request refused'))
            try:
                q = urllib.parse.parse_qs(u.query, keep_blank_values=True, max_num_fields=20)
            except ValueError:
                return self._json(*_err(400, 'bad_request', 'Bad query'))
            status, obj = self._api(u.path, q)
            return self._json(status, obj)
        return self._json(*_err(404, 'not_found', 'Not found'))

    def _refuse_method(self):
        self._json(*_err(405, 'method_not_allowed', 'Read-only server: GET only'), extra={'Allow': 'GET'})

    do_POST = do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = _refuse_method

    # ---- the four fixed Jira reads ----
    def _jira(self, path, params):
        url = self.cfg.base + path + ('?' + urllib.parse.urlencode(params) if params else '')
        req = urllib.request.Request(url, method='GET', headers={
            'Authorization': self.cfg.auth, 'Accept': 'application/json', 'User-Agent': 'qa-workspace-local'})
        try:
            with self.opener.open(req, timeout=UPSTREAM_TIMEOUT) as r:
                body = r.read(MAX_BODY + 1)
                if len(body) > MAX_BODY:
                    return 502, {}
                return r.status, json.loads(body)
        except urllib.error.HTTPError as e:
            try:
                return e.code, json.loads(e.read(65536))
            except (ValueError, OSError):
                return e.code, {}
        except (urllib.error.URLError, OSError, ValueError):
            return 0, {}

    def _api(self, path, q):
        one = lambda k, d='': (q.get(k) or [d])[0]
        if path == '/api/ping':
            return 200, {'qaws': 1}
        if path == '/api/site':
            # checks the sign-in; nothing from Jira's answer is passed on
            status, data = self._jira('/rest/api/3/myself', None)
            if status != 200:
                return _upstream_error(status, data)
            return 200, [{'id': 'local', 'name': self.cfg.host, 'url': self.cfg.base}]
        if path == '/api/projects':
            params = {'query': one('q')[:100], 'maxResults': _clamp(one('max'), 1, 100, 50), 'action': 'browse', 'orderBy': 'key'}
            status, data = self._jira('/rest/api/3/project/search', params)
            if status != 200:
                return _upstream_error(status, data)
            values = [{'key': p.get('key'), 'name': p.get('name')} for p in (data.get('values') or []) if isinstance(p, dict)]
            return 200, {'values': values, 'total': data.get('total', len(values)), 'isLast': bool(data.get('isLast', True))}
        if path == '/api/search':
            jql = one('jql')
            fields = one('fields', 'summary')
            token = one('token')
            if not jql or len(jql) > 2000 or re.search(r'[\x00-\x08\x0b\x0c\x0e-\x1f]', jql):
                return _err(400, 'bad_request', 'jql is missing or too long')
            if not FIELDS_RE.match(fields):
                return _err(400, 'bad_request', 'fields not accepted')
            if token and not PAGE_TOKEN_RE.match(token):
                return _err(400, 'bad_request', 'page token not accepted')
            params = {'jql': jql, 'fields': fields, 'maxResults': _clamp(one('max'), 1, 100, 100)}
            if token:
                params['nextPageToken'] = token
            status, data = self._jira('/rest/api/3/search/jql', params)
            if status != 200:
                return _upstream_error(status, data)
            nxt = data.get('nextPageToken') or None
            return 200, {'issues': data.get('issues') or [], 'nextPageToken': nxt, 'isLast': not nxt}
        return _err(404, 'not_found', 'Not found')


def make_server(cfg, port=8080):
    """Bind 127.0.0.1 only. port=0 picks a free port (used by the tests)."""
    handler = type('H', (Handler,), {'cfg': cfg, 'opener': _opener()})
    srv = ThreadingHTTPServer(('127.0.0.1', port), handler)
    srv.daemon_threads = True
    p = srv.server_address[1]
    handler.allowed_hosts = (f'127.0.0.1:{p}', f'localhost:{p}')
    return srv


def load_config():
    interactive = sys.stdin.isatty()

    def need(name, prompt, secret=False):
        v = os.environ.get(name, '').strip()
        if v:
            return v
        if not interactive:
            sys.exit(f'{name} is not set and there is no terminal to ask. Set it, or run this in a terminal.')
        return (getpass.getpass(prompt) if secret else input(prompt)).strip()

    base = need('JIRA_BASE_URL', 'Jira site (for example https://yourcompany.atlassian.net): ').rstrip('/')
    u = urllib.parse.urlsplit(base)
    if u.scheme != 'https' or not u.hostname or u.username or u.password:
        sys.exit('JIRA_BASE_URL must look like https://yourcompany.atlassian.net (https, no login inside it)')
    # a pasted board / issue link is fine: only the site part (scheme + host) is kept
    if not u.hostname.endswith(CLOUD_SUFFIXES) and os.environ.get('JIRA_ALLOW_ANY_HOST') != '1':
        sys.exit('JIRA_BASE_URL is not an Atlassian Cloud address (*.atlassian.net). If you are sure it is yours, set JIRA_ALLOW_ANY_HOST=1')
    email = need('JIRA_EMAIL', 'Your Jira email: ')
    token = need('JIRA_API_TOKEN', 'Your Jira API token (typing is hidden): ', secret=True)
    if not email or not token:
        sys.exit('Email and API token are both required')
    return Config(f'{u.scheme}://{u.netloc}', email, token)


def main():
    port = _clamp(os.environ.get('PORT'), 1024, 65535, 8080)
    if not INDEX.exists():
        sys.exit('index.html must be in the same folder as server.py')
    cfg = load_config()
    try:
        srv = make_server(cfg, port)
    except OSError as e:
        sys.exit(f'Cannot listen on 127.0.0.1:{port} ({e.strerror}). Close the other program or set PORT=8081')
    print(f'\nReady - open http://localhost:{port}/  (this computer only; Ctrl+C to stop)\nRead-only: the server never writes to Jira.\n', flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')


if __name__ == '__main__':
    main()
