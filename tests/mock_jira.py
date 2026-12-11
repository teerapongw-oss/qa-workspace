"""A mock Jira Cloud (plain HTTP on 127.0.0.1) and server.py started without credentials, for the browser suites.
Synthetic data only. CFG switches let a test make the account inactive, see no Project, or make Jira fail."""
import base64, http.server, json, re, sys, threading, urllib.error, urllib.parse, urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parent; WEB = HERE.parent; sys.path.insert(0, str(WEB))
import server as qs  # noqa: E402
qs.ALLOW_HTTP_FOR_TESTS = True

EMAIL, TOKEN = 'tester@example.com', 'TOKEN-SECRET-98765'
GOOD = 'Basic ' + base64.b64encode(f'{EMAIL}:{TOKEN}'.encode()).decode()
CFG = {'active': True, 'projects': True, 'fail': None, 'name': 'Test User'}
def sprint(i, name, state): return {'id': i, 'name': name, 'state': state, 'boardId': 7, 'startDate': '2026-11-%02dT06:00:00.000Z' % (i - 30), 'endDate': '2026-11-%02dT06:00:00.000Z' % (i - 28)}
SPR = {48: sprint(48, 'Sprint 48', 'active'), 49: sprint(49, 'Sprint 49', 'future'), 47: sprint(47, 'Sprint 47', 'closed')}
EPICS = {'AB-1': 'Payments', 'AB-2': 'Accounts'}
VERS = {301: {'id': '301', 'name': 'Release 1.9', 'released': True, 'releaseDate': '2026-11-30'}, 302: {'id': '302', 'name': 'Release 1.10', 'released': False, 'releaseDate': '2026-12-15'},
        303: {'id': '303', 'name': 'Backlog bucket', 'released': False}}   # an issue may carry 'vers': [ids] and 'type': 'Task' (an issue with no 'type' matches any issue type, as before)
DATA = {}
EXTRA = {}   # key -> dict(desc=<ADF>, comments=[<ADF>], att=[{'id','name','mime','bytes'}])   (read by /rest/api/3/issue/<key>)
PAGES = {}   # Confluence page id -> (title, storage XHTML)
REMOTE = {}  # key -> the issue's remote links (Confluence pages / web links), as /rest/api/3/issue/<key>/remotelink gives them
def reset_data():
    EXTRA.clear(); PAGES.clear(); REMOTE.clear(); DATA.clear(); CFG.update({'active': True, 'projects': True, 'fail': None, 'name': 'Test User'})
    DATA.update({
        'AB-101': dict(summary='Pay by QR', sprint=48, epic='AB-1', comps=['Payment API'], labels=['mobile'], status='In Progress'),
        'AB-102': dict(summary='Refund a payment', sprint=48, epic='AB-1', comps=['Payment API'], labels=[], status='To Do'),
        'AB-103': dict(summary='Show receipt', sprint=48, epic='AB-1', comps=['Receipt'], labels=['mobile', 'web'], status='To Do'),
        'AB-104': dict(summary='Open account', sprint=48, epic='AB-2', comps=[], labels=['web'], status='Done'),
        'AB-90': dict(summary='Old story', sprint=47, epic=None, comps=[], labels=[], status='Done'),
        'AB-105': dict(summary='Close account', sprint=49, epic='AB-2', comps=[], labels=[], status='To Do'),
    })
reset_data()
SEARCHES = []
def spr_ids(d): return [] if d['sprint'] is None else list(d['sprint']) if isinstance(d['sprint'], (list, tuple)) else [d['sprint']]   # None = in no Sprint any more
def issue(k, fields):
    d = DATA[k]; f = {}
    if 'summary' in fields or '*all' in fields: f['summary'] = d['summary']
    if 'issuetype' in fields: f['issuetype'] = {'name': 'Story'} if 'type' not in d else {'name': d['type'], 'subtask': d['type'] == 'Sub-task', 'hierarchyLevel': -1 if d['type'] == 'Sub-task' else 1 if d['type'] == 'Epic' else 0}
    if 'fixVersions' in fields: f['fixVersions'] = [dict(VERS[v]) for v in d.get('vers', [])]
    if 'status' in fields: f['status'] = {'name': d['status']}
    if 'parent' in fields and d['epic']: f['parent'] = {'key': d['epic'], 'fields': {'summary': EPICS[d['epic']], 'issuetype': {'name': 'Epic', 'hierarchyLevel': 1}}}
    if 'components' in fields: f['components'] = [{'name': c} for c in d['comps']]
    if 'labels' in fields: f['labels'] = list(d['labels'])
    if 'customfield_10020' in fields or '*all' in fields: f['customfield_10020'] = [SPR[x] for x in spr_ids(d)]  # a Story carried over has every Sprint it was in
    return {'id': '1', 'key': k, 'fields': f}
def run_jql(j):
    keys = sorted(DATA, key=lambda k: int(k.split('-')[1]))
    if not re.search(r'project = "AB"', j): return []
    if 'issuetype = Epic' in j: return [('EPIC', k) for k in EPICS]
    m = re.search(r'sprint = (\d+)', j);  keys = [k for k in keys if int(m.group(1)) in spr_ids(DATA[k])] if m else keys
    m = re.search(r'parent = "([^"]+)"', j); keys = [k for k in keys if DATA[k]['epic'] == m.group(1)] if m else keys
    def jq(m): return re.sub(r'\\(.)', r'\1', m.group(1))   # a JQL string literal: \" and \\ are escapes
    m = re.search(r'component = "((?:[^"\\]|\\.)*)"', j); keys = [k for k in keys if jq(m) in DATA[k]['comps']] if m else keys
    m = re.search(r'labels = "((?:[^"\\]|\\.)*)"', j); keys = [k for k in keys if jq(m) in DATA[k]['labels']] if m else keys
    m = re.search(r'fixVersion = (\d+)', j); keys = [k for k in keys if int(m.group(1)) in DATA[k].get('vers', [])] if m else keys
    if 'fixVersion is not EMPTY' in j: keys = [k for k in keys if DATA[k].get('vers')]
    m = re.search(r'issuetype = "((?:[^"\\]|\\.)*)"', j)
    if m: keys = [k for k in keys if 'type' not in DATA[k] or DATA[k]['type'].lower() == jq(m).lower()]
    m = re.search(r'issuetype in \(([^)]*)\)', j)
    if m: names = [x.strip().strip('"').lower() for x in m.group(1).split(',')]; keys = [k for k in keys if 'type' not in DATA[k] or DATA[k]['type'].lower() in names]
    if 'component is not EMPTY' in j: keys = [k for k in keys if DATA[k]['comps']]
    if 'labels is not EMPTY' in j: keys = [k for k in keys if DATA[k]['labels']]
    return [('S', k) for k in keys]
class Mock(http.server.BaseHTTPRequestHandler):
    def _j(self, code, obj):
        b = json.dumps(obj).encode(); self.send_response(code); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path); q = urllib.parse.parse_qs(u.query)
        m = re.match(r'^/media/(\d+)$', u.path)   # Atlassian's file host: the address holds its own token, no credentials needed
        if m:
            for e in EXTRA.values():
                for a in e.get('att', []):
                    if a['id'] == m.group(1):
                        self.send_response(200); self.send_header('Content-Type', a.get('mime', 'application/octet-stream')); self.send_header('Content-Length', str(len(a['bytes']))); self.end_headers(); self.wfile.write(a['bytes']); return
            return self._j(404, {})
        if self.headers.get('Authorization') != GOOD: return self._j(401, {'message': 'bad creds'})
        if u.path == '/rest/api/3/myself': return self._j(200, {'accountId': 'a1', 'displayName': CFG['name'], 'active': CFG['active'], 'emailAddress': EMAIL})
        if CFG['fail'] and u.path in CFG['fail']: return self._j(500, {'errorMessages': ['boom']})
        if u.path == '/rest/api/3/project/search':
            vals = [{'key': 'AB', 'name': 'Alpha'}] if CFG['projects'] else []
            return self._j(200, {'values': vals, 'total': len(vals), 'isLast': True})
        if u.path == '/rest/api/3/project/AB':
            return self._j(200, {'key': 'AB', 'issueTypes': [{'name': 'Story', 'subtask': False, 'hierarchyLevel': 0}, {'name': 'Task', 'subtask': False, 'hierarchyLevel': 0}, {'name': 'Bug', 'subtask': False, 'hierarchyLevel': 0}, {'name': 'Epic', 'subtask': False, 'hierarchyLevel': 1}, {'name': 'Sub-task', 'subtask': True, 'hierarchyLevel': -1}]})
        if u.path.startswith('/rest/api/3/project/') and not u.path.endswith('/search'): return self._j(404, {'errorMessages': ['No project could be found']})
        m = re.match(r'^/rest/api/3/issue/([A-Z][A-Z0-9_]*-\d+)$', u.path)
        if m:
            k = m.group(1)
            if k not in DATA: return self._j(404, {'errorMessages': ['Issue does not exist or you do not have permission to see it.']})
            e = EXTRA.get(k, {}); f = {'summary': DATA[k]['summary'], 'issuetype': {'name': DATA[k].get('type', 'Story')}}
            f['description'] = e.get('desc')
            f['comment'] = {'comments': [{'body': c} for c in e.get('comments', [])]}
            f['attachment'] = [{'id': a['id'], 'filename': a['name'], 'size': len(a['bytes']), 'mimeType': a.get('mime', 'application/octet-stream')} for a in e.get('att', [])]
            return self._j(200, {'id': '1', 'key': k, 'fields': f})
        m = re.match(r'^/rest/api/3/issue/([A-Z][A-Z0-9_]*-\d+)/remotelink$', u.path)
        if m:
            if m.group(1) not in DATA: return self._j(404, {'errorMessages': ['Issue does not exist or you do not have permission to see it.']})
            return self._j(200, REMOTE.get(m.group(1), []))
        m = re.match(r'^/rest/api/3/attachment/content/(\d+)$', u.path)
        if m:
            self.send_response(303); self.send_header('Location', 'http://' + self.headers['Host'] + '/media/' + m.group(1)); self.send_header('Content-Length', '0'); self.end_headers(); return
        m = re.match(r'^/wiki/api/v2/pages/(\d+)$', u.path)
        if m:
            pg = PAGES.get(int(m.group(1)))
            if not pg: return self._j(404, {})
            return self._j(200, {'id': m.group(1), 'title': pg[0], 'body': {'storage': {'value': pg[1], 'representation': 'storage'}}})
        if u.path == '/rest/api/3/search/jql':
            j = q.get('jql', [''])[0]; fields = q.get('fields', [''])[0].split(','); SEARCHES.append(j)
            iss = [{'id': '9', 'key': k, 'fields': {'summary': EPICS[k], 'status': {'name': 'In Progress'}}} if t == 'EPIC' else issue(k, fields) for t, k in run_jql(j)]
            return self._j(200, {'issues': iss, 'isLast': True})
        return self._j(404, {})
    def log_message(self, *a): pass
mock = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Mock); threading.Thread(target=mock.serve_forever, daemon=True).start()
SITE = f'http://127.0.0.1:{mock.server_address[1]}'
def start_server(cfg=None):
    srv = qs.make_server(cfg, 0); threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f'http://127.0.0.1:{srv.server_address[1]}'
def raw(base, method, path, body=None, headers=None):
    h = {'X-QAWS': '1', 'Content-Type': 'application/json'}; h.update(headers or {})
    data = body if isinstance(body, bytes) else (json.dumps(body).encode() if body is not None else None)
    req = urllib.request.Request(base + path, data=data, method=method, headers={k: v for k, v in h.items() if v is not None})
    try:
        with urllib.request.urlopen(req) as r: return r.status, json.loads(r.read() or b'{}'), dict(r.headers)
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b'{}'), dict(e.headers)
SAVE_MOCK = '''() => { window.__saved = null; window.__pickerName = null; window.showSaveFilePicker = async (o) => { window.__pickerName = o.suggestedName; return { name: o.suggestedName, createWritable: async () => { const parts = []; return { write: async (b) => parts.push(b), close: async () => { const n = parts.reduce((a, b) => a + b.length, 0), u = new Uint8Array(n); let q = 0; parts.forEach((b) => { u.set(b, q); q += b.length; }); window.__saved = Array.from(u); } }; } }; }; }'''
def sign_in(pg, base, token=TOKEN, enter=True, job='new'):
    pg.goto(base + '/'); pg.wait_for_selector('#lgSite:visible')
    pg.fill('#lgSite', SITE); pg.fill('#lgEmail', EMAIL); pg.fill('#lgToken', token); pg.click('#btnLogin')
    if enter: pg.wait_for_selector('#goNew:visible'); pg.click({'new': '#goNew', 'update': '#goUpd', 'sum': '#goSum', 'merge': '#goMerge', 'ai': '#goAi'}[job])
    if enter and job in ('new', 'ai'): pg.wait_for_selector('#projList .opt')
def reenter(pg, job='new'):
    """After a reload / new page on a server that remembers the sign-in: the page asks what to do — pick it."""
    pg.wait_for_selector('#goNew:visible', timeout=20000); pg.click({'new': '#goNew', 'update': '#goUpd', 'sum': '#goSum', 'merge': '#goMerge', 'ai': '#goAi'}[job])
    if job in ('new', 'ai'): pg.wait_for_selector('#projList .opt', timeout=20000)
def pull_sprint(pg, sid='48'):
    pg.click('#projList .opt[data-key="AB"]'); pg.wait_for_function("document.querySelectorAll('#sprintSel option').length > 1")
    pg.select_option('#sprintSel', value=sid); pg.click('#btnStories'); pg.wait_for_selector('#blocks table'); pg.wait_for_timeout(250)
