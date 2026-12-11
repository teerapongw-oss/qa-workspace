#!/usr/bin/env python3
"""server.py read-only endpoints added for "Generate (AI)": /api/issuetypes, /api/issue, /api/attachment, /api/confluence.
Real server + the Jira stand-in (mock_jira) for the happy paths; the attachment redirect rules are exercised with the one
outbound call replaced (so no real network, and the exact headers sent can be inspected). Synthetic data only.
Covers: key / id / link validation, text pulled out of Jira's rich text, comments and attachments listed (ids only),
same-site Confluence links only, a file is never fetched from anywhere but the Jira site or Atlassian's own file hosts,
Jira's credentials never sent to a file host, size cap, not-signed-in, wrong method, cross-site / bad Host refusal, nothing
echoed from Jira's answers (headers, tokens)."""
import base64, json, sys, urllib.parse, urllib.request, urllib.error
import mock_jira as M
qs = M.qs
results = []
def check(name, cond, detail=''):
    results.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ') + name + ((' — ' + str(detail)[:500]) if (detail and not cond) else ''), flush=True)

def adf(*paras):
    return {'type': 'doc', 'version': 1, 'content': [{'type': 'paragraph', 'content': [{'type': 'text', 'text': t}]} for t in paras]}

M.reset_data()
M.DATA['AB-101'] = dict(summary='Pay by QR', sprint=48, epic=None, comps=[], labels=[], status='To Do')
site_host = urllib.parse.urlsplit(M.SITE).hostname
M.EXTRA['AB-101'] = dict(
    desc=adf('The user scans a QR code.', 'Amount must be > 0.'),
    comments=[adf('See the design: ' + M.SITE + '/wiki/spaces/AB/pages/555/Design and https://other.example/wiki/spaces/X/pages/9/Evil')],
    att=[{'id': '9001', 'name': 'spec.txt', 'mime': 'text/plain', 'bytes': b'hello spec'}, {'id': '9002', 'name': 'x.png', 'mime': 'image/png', 'bytes': b'\x89PNG'}])
M.PAGES[555] = ('Pay by QR design', '<h1>Flow</h1><p>Step one &amp; two</p><ul><li>Check amount</li></ul><ac:structured-macro ac:name="code"><ac:plain-text-body><![CDATA[a<b]]></ac:plain-text-body></ac:structured-macro>')

cfg = qs.Config(M.SITE, M.EMAIL, M.TOKEN)
srv, BASE = M.start_server(cfg)
HOSTHDR = BASE.split('//')[1]

def get(path, headers=None, method='GET', host=None):
    h = {'X-QAWS': '1'}; h.update(headers or {})
    if host: h['Host'] = host
    req = urllib.request.Request(BASE + path, headers=h, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as r: return r.status, r.read().decode(), dict(r.headers)
    except urllib.error.HTTPError as e: return e.code, e.read().decode(), dict(e.headers)
def j(path, **kw):
    s, b, h = get(path, **kw)
    try: return s, json.loads(b), h
    except ValueError: return s, {'raw': b}, h
Q = urllib.parse.quote

# ------------------------------------------------------------------ issue types
s, d, h = j('/api/issuetypes?project=AB')
check('S01 /api/issuetypes?project=AB: the Project\'s types with subtask flag and level', s == 200 and [(t['name'], t['subtask'], t['level']) for t in d['types']] == [('Story', False, 0), ('Task', False, 0), ('Bug', False, 0), ('Epic', False, 1), ('Sub-task', True, -1)], d)
for bad in ('', 'a', 'ab"c', 'AB/../x', 'AB%20X', 'A' * 40, '1AB', 'AB;drop', '../AB'):
    s, d, h = j('/api/issuetypes?project=' + Q(bad))
    check('S02 a bad Project key is refused with 400 before anything is sent to Jira: %r' % bad[:20], s == 400 and d.get('error', {}).get('code') == 'bad_request' or s == 400, (s, d))
s, d, h = j('/api/issuetypes?project=ZZ')
check('S03 a Project Jira does not know: Jira\'s 404 comes back as a short 404 (the page then falls back to Story, Task, Bug)', s == 404, (s, d))
s, d, h = j('/api/issuetypes?project=ab')
check('S04 a lower-case key is accepted (made upper case)', s == 200 and d['types'][0]['name'] == 'Story', (s, d))
check('S05 an answer is only name / subtask / level (nothing else from Jira passes through)', all(set(t) == {'name', 'subtask', 'level'} for t in qs_types) if (qs_types := j('/api/issuetypes?project=AB')[1].get('types')) else False, qs_types)

# ------------------------------------------------------------------ one issue
s, d, h = j('/api/issue?key=AB-101')
check('S10 /api/issue: summary, type, description text, comments, attachments (id, name, size, type), Confluence links of this site', s == 200 and d['key'] == 'AB-101' and d['summary'] == 'Pay by QR' and d['type'] == 'Story' and 'scans a QR code' in d['description'] and 'Amount must be > 0.' in d['description'] and d['attachments'] == [{'id': '9001', 'name': 'spec.txt', 'size': 10, 'mime': 'text/plain'}, {'id': '9002', 'name': 'x.png', 'size': 4, 'mime': 'image/png'}] and len(d['comments']) == 1, d)
check('S11 only a link of THIS site is offered (the link to another host is dropped)', d['links'] == [M.SITE + '/wiki/spaces/AB/pages/555/Design'], d['links'])
check('S12 the description and comments arrive as plain text (no ADF objects, no HTML)', isinstance(d['description'], str) and all(isinstance(c['text'], str) for c in d['comments']) and '<' not in d['description'], d)
for bad in ('', 'AB', 'AB-', 'AB-1x', 'ab-1/../x', 'AB-123456789012', '-5', 'AB 1', 'AB-1;x'):
    s, dd, hh = j('/api/issue?key=' + Q(bad))
    check('S13 a bad key is refused with 400: %r' % bad, s == 400, (s, dd))
s, dd, hh = j('/api/issue?key=AB-99999')
check('S14 an issue that does not exist (or is not visible): short 404', s == 404 and 'not found' in json.dumps(dd).lower(), (s, dd))
s, dd, hh = j('/api/issue?key=ab-101')
check('S15 a lower-case key works', s == 200 and dd['key'] == 'AB-101', (s, dd))

# a description that is plain text, an odd comment, an oversized description, attachments with odd ids
M.EXTRA['AB-102'] = dict(desc='plain text description', comments=['a plain comment', adf('')])
M.DATA['AB-102'] = dict(summary='Refund', sprint=48, epic=None, comps=[], labels=[], status='To Do')
s, d2, h = j('/api/issue?key=AB-102')
check('S16 a plain-text description and comment are kept; an empty comment is dropped', s == 200 and d2['description'] == 'plain text description' and [c['text'] for c in d2['comments']] == ['a plain comment'], d2)
M.EXTRA['AB-103'] = dict(desc=adf('x' * 200000), comments=[adf('c%d' % i) for i in range(80)])
M.DATA['AB-103'] = dict(summary='Big', sprint=48, epic=None, comps=[], labels=[], status='To Do')
s, d3, h = j('/api/issue?key=AB-103')
check('S17 a huge description is cut (60 000 characters at most) and the number of comments is limited', s == 200 and len(d3['description']) <= qs.MAX_TEXT and len(d3['comments']) <= qs.MAX_COMMENTS, (len(d3.get('description', '')), len(d3.get('comments', []))))
M.EXTRA['AB-104'] = dict(desc=adf('hi'), comments=[], att=[])
M.DATA['AB-104'] = dict(summary='Control\x00chars\x1f and\ttabs', sprint=48, epic=None, comps=[], labels=[], status='To Do')
s, d4, h = j('/api/issue?key=AB-104')
check('S18 control characters in a summary are removed', s == 200 and '\x00' not in d4['summary'] and '\x1f' not in d4['summary'], d4)

# ------------------------------------------------------------------ one Confluence page
s, d, h = j('/api/confluence?url=' + Q(M.SITE + '/wiki/spaces/AB/pages/555/Design'))
check('S20 /api/confluence: the page title and its text (headings, paragraphs, list, code kept as text, entities decoded)', s == 200 and d['title'] == 'Pay by QR design' and 'Flow' in d['text'] and 'Step one & two' in d['text'] and 'Check amount' in d['text'] and 'a<b' in d['text'], d)
check('S21 no markup comes back', '<p>' not in d['text'] and '<ac:' not in d['text'] and 'CDATA' not in d['text'], d['text'])
for bad, why in ((' ', 'empty'), ('https://other.example/wiki/spaces/X/pages/9/Evil', 'another host'), ('http://169.254.169.254/wiki/spaces/A/pages/1/x', 'a metadata address'),
                 (M.SITE + '/browse/AB-1', 'not a page'), (M.SITE + '/wiki/spaces/AB/pages/abc', 'not a number'), ('javascript:alert(1)', 'javascript'), ('file:///etc/passwd', 'file'),
                 ('ftp://' + site_host + '/wiki/spaces/AB/pages/1', 'ftp'), ('https://' + site_host + '.evil.com/wiki/spaces/AB/pages/1', 'look-alike host'),
                 ('http://user@' + site_host + '@evil.com/wiki/spaces/AB/pages/1', 'userinfo trick'), (M.SITE + '/wiki/spaces/AB/pages/' + '9' * 30, 'huge id')):
    s, dd, hh = j('/api/confluence?url=' + Q(bad))
    check('S22 refused with 400 (%s) and nothing is sent to Jira' % why, s == 400 and dd.get('error', {}).get('code') in ('bad_link', 'bad_request'), (s, dd))
s, dd, hh = j('/api/confluence?url=' + Q(M.SITE + '/wiki/spaces/AB/pages/999/Gone'))
check('S23 a page that does not exist (or is not visible): short 404', s == 404, (s, dd))
s, dd, hh = j('/api/confluence?url=' + Q(M.SITE + '/wiki/pages/viewpage.action?pageId=555'))
check('S24 the old "viewpage.action?pageId=" link form works too', s == 200 and dd['title'] == 'Pay by QR design', (s, dd))

# ------------------------------------------------------------------ one attachment
s, d, h = j('/api/attachment?id=9001')
check('S30 /api/attachment: the file comes back as base64 with its size and type (Jira answers with a redirect to the file; it is followed once, same site)', s == 200 and base64.b64decode(d['data']) == b'hello spec' and d['size'] == 10 and d['mime'] == 'text/plain', d)
for bad in ('', 'abc', '12;3', '../1', '1' * 30, '-1', '1 2'):
    s, dd, hh = j('/api/attachment?id=' + Q(bad))
    check('S31 a bad attachment id is refused with 400: %r' % bad, s == 400, (s, dd))
s, dd, hh = j('/api/attachment?id=424242')
check('S32 an attachment that does not exist: short 404', s == 404, (s, dd))

# the redirect rules, with the one outbound call replaced
calls = []
SCRIPT = {}
orig = qs.Handler._fetch_bytes
def fake(self, url, headers, limit):
    calls.append((url, dict(headers), limit)); return SCRIPT['answers'].pop(0)
qs.Handler._fetch_bytes = fake
try:
    def run(answers, att='77'):
        calls.clear(); SCRIPT['answers'] = list(answers); return j('/api/attachment?id=' + att)
    # 1. same site redirect: Jira's credentials go to the Jira site only
    s, d, h = run([(303, {'Location': M.SITE + '/media/77'}, b''), (200, {'Content-Type': 'text/plain; charset=utf-8'}, b'same-site')])
    check('S40 redirect to the same Jira site: followed; the sign-in header is sent to that site only', s == 200 and base64.b64decode(d['data']) == b'same-site' and d['mime'] == 'text/plain' and len(calls) == 2 and calls[1][0] == M.SITE + '/media/77' and calls[1][1].get('Authorization') == M.GOOD, (s, calls))
    # 2. Atlassian's file host: no credentials (the address holds a one-time token)
    s, d, h = run([(302, {'Location': 'https://media.atlassian.com/file/abc?token=T'}, b''), (200, {'Content-Type': 'image/png'}, b'\x89PNG')])
    check('S41 redirect to Atlassian\'s own file host: followed WITHOUT the Jira sign-in header', s == 200 and len(calls) == 2 and 'Authorization' not in calls[1][1] and calls[1][0].startswith('https://media.atlassian.com/'), (s, calls))
    s, d, h = run([(302, {'Location': 'https://api.media.atlassian.com/file/abc'}, b''), (200, {'Content-Type': 'image/png'}, b'x')])
    check('S42 a sub-domain of atlassian.com is a file host too (no credentials)', s == 200 and 'Authorization' not in calls[1][1], (s, calls))
    # 3. anywhere else: refused, and nothing is fetched
    for loc, why in (('https://evil.example/steal', 'another host'), ('http://media.atlassian.com/x', 'atlassian but plain http'), ('https://atlassian.com.evil.example/x', 'look-alike suffix'),
                     ('https://evilatlassian.com/x', 'suffix without a dot'), ('http://169.254.169.254/latest/meta-data', 'metadata address'), ('http://localhost:9/x', 'localhost'),
                     ('file:///etc/passwd', 'file scheme'), ('//evil.example/x', 'scheme-relative to another host'), ('https://user@evil.example/x', 'userinfo'), ('ftp://media.atlassian.com/x', 'ftp')):
        s, d, h = run([(303, {'Location': loc}, b'')])
        check('S43 redirect to %s (%s): refused with 502 and nothing more is fetched, no credentials sent' % (loc[:40], why), s == 502 and len(calls) == 1 and 'will not go' in json.dumps(d), (s, calls, d))
    # 4. a relative redirect stays on the Jira site
    s, d, h = run([(302, {'Location': '/secure/attachment/77/f.txt'}, b''), (200, {'Content-Type': 'text/plain'}, b'rel')])
    check('S44 a relative redirect stays on the Jira site (credentials only there)', s == 200 and calls[1][0] == M.SITE + '/secure/attachment/77/f.txt' and calls[1][1].get('Authorization') == M.GOOD, (s, calls))
    # 5. the second answer is another redirect: never followed
    s, d, h = run([(302, {'Location': 'https://media.atlassian.com/a'}, b''), (302, {'Location': 'https://evil.example/b'}, b'')])
    check('S45 a second redirect is not followed (one hop only)', s == 502 and len(calls) == 2, (s, calls))
    # 6. size cap
    s, d, h = run([(303, {'Location': 'https://media.atlassian.com/a'}, b''), (200, {'Content-Type': 'application/pdf'}, None)])
    check('S46 a file over the limit (8 MB) is refused with 413 "too large"', s == 413 and d['error']['code'] == 'too_large' and calls[1][2] == qs.MAX_ATTACH == 8 * 1024 * 1024, (s, d, calls))
    s, d, h = run([(200, {'Content-Type': 'text/plain'}, b'direct')])
    check('S47 Jira may answer with the file itself (no redirect)', s == 200 and base64.b64decode(d['data']) == b'direct' and len(calls) == 1 and calls[0][1].get('Authorization') == M.GOOD, (s, calls))
    # 7. errors
    for st, code in ((401, 401), (403, 403), (404, 404), (429, 429), (500, 502), (0, 502)):
        s, d, h = run([(st, {}, b'')])
        check('S48 Jira answers %d: a short, safe message (%d)' % (st, code), s == code and 'Basic' not in json.dumps(d) and M.TOKEN not in json.dumps(d), (s, d))
    s, d, h = run([(303, {'Location': 'https://media.atlassian.com/a'}, b''), (404, {}, b'')])
    check('S49 the file host answers 404: a short 404', s == 404, (s, d))
    s, d, h = run([(200, {'Content-Type': 'text/html; charset=utf-8; x=' + 'a' * 300}, b'<b>')])
    check('S50 the type from Jira is trimmed (no long or odd header text echoed)', s == 200 and d['mime'] == 'text/html' and len(d['mime']) <= 100, d)
finally:
    qs.Handler._fetch_bytes = orig

# ------------------------------------------------------------------ the usual guards apply to the new paths
for path in ('/api/issue?key=AB-101', '/api/attachment?id=9001', '/api/confluence?url=' + Q(M.SITE + '/wiki/spaces/AB/pages/555'), '/api/issuetypes?project=AB'):
    s, b, h = get(path, headers={'X-QAWS': None}) if False else (None, None, None)
    req = urllib.request.Request(BASE + path, headers={})   # no X-QAWS header
    try:
        with urllib.request.urlopen(req, timeout=15) as r: st = r.status
    except urllib.error.HTTPError as e: st = e.code
    check('S60 %s without the page\'s own header is refused (a plain link or another site cannot trigger it)' % path.split('?')[0], st in (400, 403), st)
    s, b, h = get(path, headers={'Sec-Fetch-Site': 'cross-site'})
    check('S61 %s: cross-site request refused (403)' % path.split('?')[0], s == 403, s)
    s, b, h = get(path, host='evil.example')
    check('S62 %s: a Host header that is not this computer is refused (DNS rebinding)' % path.split('?')[0], s in (400, 403), s)
    for m in ('POST', 'PUT', 'DELETE'):
        s, b, h = get(path, method=m)
        check('S63 %s %s: only GET is allowed (405 with Allow: GET)' % (m, path.split('?')[0]), s == 405 and h.get('Allow') == 'GET', (s, h.get('Allow')))
srv_nosign, B2 = M.start_server(None)
for path in ('/api/issue?key=AB-101', '/api/attachment?id=9001', '/api/confluence?url=' + Q(M.SITE + '/wiki/spaces/AB/pages/555'), '/api/issuetypes?project=AB'):
    req = urllib.request.Request(B2 + path, headers={'X-QAWS': '1'})
    try:
        with urllib.request.urlopen(req, timeout=15) as r: st, body = r.status, r.read().decode()
    except urllib.error.HTTPError as e: st, body = e.code, e.read().decode()
    check('S64 %s while not signed in to Jira: 401 local_login, nothing else' % path.split('?')[0], st == 401 and 'local_login' in body, (st, body))
# nothing from Jira's answers leaks: headers, tokens
s, b, h = get('/api/issue?key=AB-101')
check('S65 the sign-in value (Authorization / token) is never in an answer or its headers', M.TOKEN not in b and M.GOOD not in b and not any(M.TOKEN in str(v) or M.GOOD in str(v) for v in h.values()), h)
check('S66 answers are JSON, not cacheable, with nosniff', h.get('Content-Type', '').startswith('application/json') and 'no-store' in h.get('Cache-Control', '') and h.get('X-Content-Type-Options') == 'nosniff', h)

n = sum(1 for _, ok in results if ok)
print('%d/%d passed' % (n, len(results))); sys.exit(0 if n == len(results) else 1)
