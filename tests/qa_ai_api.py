#!/usr/bin/env python3
"""server.py — the one-click AI connection, which is now only the company's AI (a gateway in the Anthropic format):
personal Claude / ChatGPT API keys are refused (the free ways are copy and paste, or this page in claude.ai), a personal
key remembered by an earlier version is not used, and the /api/ai/* routes keep their safety and error rules.
The https gateway stand-in of mock_ai runs in this process (its test CA is given to server.py); no real key, no real AI.
(Connecting, models, remembering and the page card of the company's AI: qa_ai_company.py.)"""
import base64, io, json, re, socket, sys, tempfile, time
from pathlib import Path
import mock_jira as M, mock_ai as A
qs = M.qs
results = []
def check(name, cond, detail=''):
    results.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ') + name + ((' — ' + str(detail)[:500]) if (detail and not cond) else ''), flush=True)

CK = 'sk-ant-api03-' + 'A' * 40 + 'wxyz'          # a Claude-looking key
OK = 'sk-proj-' + 'B' * 40 + 'mnop'               # a ChatGPT-looking key
GBASE = A.company(qs)

# a stand-in for /usr/bin/security that keeps one secret per (service, account)
TMP = Path(tempfile.mkdtemp(prefix='qaws-ai-')); STORE = TMP / 'kc.json'
FAKE = TMP / 'security'
FAKE.write_text('''#!/usr/bin/env python3
import json, shlex, sys
from pathlib import Path
S = Path(%r)
db = json.loads(S.read_text()) if S.exists() else {}
def arg(a, f): return a[a.index(f) + 1] if f in a else None
def run(a):
    if a[:1] == ['find-certificate']: return 44
    svc, acct = arg(a, '-s'), arg(a, '-a')
    hits = [k for k in db if k.split('\\t')[0] == svc and (acct is None or k.split('\\t')[1] == acct)]
    if a[:1] == ['find-generic-password']:
        if not hits: print('security: The specified item could not be found in the keychain.', file=sys.stderr); return 44
        if '-w' in a: print(db[hits[0]]); return 0
        print('keychain: "/Users/x/Library/Keychains/login.keychain-db"'); print('    "acct"<blob>="%%s"' %% hits[0].split('\\t')[1]); return 0
    if a[:1] == ['delete-generic-password']:
        if not hits: return 44
        db.pop(hits[0]); S.write_text(json.dumps(db)); return 0
    if a[:1] == ['add-generic-password']:
        db[svc + '\\t' + acct] = arg(a, '-w'); S.write_text(json.dumps(db)); return 0
    return 1
if sys.argv[1:] == ['-i']:
    for line in sys.stdin:
        line = line.strip()
        if line == 'quit': break
        if line: run(shlex.split(line))
    sys.exit(0)
sys.exit(run(sys.argv[1:]))
''' % str(STORE))
FAKE.chmod(0o755)
def kc(): return json.loads(STORE.read_text()) if STORE.exists() else {}

qs.KEYCHAIN_TOOL = None; qs.DPAPI = None
srv, BASE = M.start_server(None)
R = lambda method, path, body=None, headers=None, base=None: M.raw(base or BASE, method, path, body, headers)
def posts(): return [x for x in A.SEEN if x['method'] == 'POST']
def chat(): return R('POST', '/api/ai/chat', {'system': 's', 'prompt': 'p'})

# ---------------- connect: only the company's AI ----------------
st, d, _ = R('GET', '/api/ai/status')
check('P00 before anything: not connected, says where a key could be remembered', st == 200 and d.get('connected') is False and 'canRemember' in d, d)
A.reset(); n0 = len(A.SEEN)
bad = [R('POST', '/api/ai/connect', {'provider': 'claude', 'key': CK})[:2], R('POST', '/api/ai/connect', {'provider': 'chatgpt', 'key': OK})[:2]]
check('P01 a personal Claude or ChatGPT API key is refused (400 ai_input): the message points to the free ways and to the company’s AI; nothing is sent anywhere',
      [(s, b.get('error', {}).get('code')) for s, b in bad] == [(400, 'ai_input')] * 2 and all('free' in b['error']['message'] and 'company' in b['error']['message'] for _, b in bad) and len(A.SEEN) == n0, bad)
bad = [R('POST', '/api/ai/connect', {'provider': 'gemini', 'key': OK})[:2], R('POST', '/api/ai/connect', {'provider': 'company', 'key': ''})[:2]]
check('P01b another AI, or no key: refused (ai_input), nothing sent', [(s, b.get('error', {}).get('code')) for s, b in bad] == [(400, 'ai_input')] * 2 and len(A.SEEN) == n0, bad)
st, d, _ = R('POST', '/api/ai/connect', A.co_body())
check('P02 the company’s AI connects; the page gets the address, the model and the last 4 characters of the key, never the key', st == 200 and d.get('connected') and d.get('provider') == 'company' and d.get('model') == A.CO_MODEL and d.get('last4') == A.GK[-4:] and A.GK not in json.dumps(d), d)
st, d, _ = R('POST', '/api/ai/connect', dict(A.co_body(), key='abc def ghi jkl'))
check('P03 a key with a space inside: refused here (ai_key_format), the connection that works stays', (st, d.get('error', {}).get('code')) == (400, 'ai_key_format') and R('GET', '/api/ai/status')[1].get('provider') == 'company', d)

# ---------------- chat ----------------
A.reset(); A.MODE['cases'] = 'junk'
st, d, _ = R('POST', '/api/ai/chat', {'system': 'You are a QA.', 'prompt': 'Write cases'}); p = posts()[-1]
check('P05 a chat: POST <address>/v1/messages, system at the top, one user message, max_tokens 16000, no temperature; the text and usage come back',
      st == 200 and p['path'] == '/anthropic/v1/messages' and p['body'] == {'model': A.CO_MODEL, 'max_tokens': 16000, 'system': 'You are a QA.', 'messages': [{'role': 'user', 'content': 'Write cases'}]}
      and d == {'text': 'Sorry, I cannot help with that.', 'truncated': False, 'usage': {'input': 1000, 'output': 500}, 'model': A.CO_MODEL}, (st, d, p['body']))
A.MODE['cases'] = 'cut'; st, d, _ = chat(); A.MODE['cases'] = 'ok'
check('P07 an answer cut by the output limit → truncated: true', st == 200 and d.get('truncated') is True, d)
errs = {}
A.MODE['rate_once'] = 1; errs['429'] = chat(); A.MODE['rate_once'] = 0
for m in ('credit', 'down', 'html', 'reset'):
    A.MODE['cases'] = m; errs[m] = chat()
A.MODE['cases'] = 'ok'
keep = list(A.GW['models_list']); A.GW['models_list'] = ['other-model']; errs['404'] = chat(); A.GW['models_list'] = keep
A.GW['auth'] = 'bearer'; errs['401'] = chat(); A.GW['auth'] = 'x-api-key'
errs = {k: (v[0], (v[1].get('error') or {}).get('code')) for k, v in errs.items()}
check('P08 errors are named: 429 (too many requests) → ai_slow, "credit balance is too low" → ai_quota, 529 → ai_busy, a model it does not have → ai_model, a refused key → ai_rejected',
      errs['429'] == (429, 'ai_slow') and errs['credit'] == (402, 'ai_quota') and errs['down'] == (503, 'ai_busy') and errs['404'] == (404, 'ai_model') and errs['401'] == (401, 'ai_rejected'), errs)
check('P09 a web page instead of an API answer (proxy) or a dropped connection → 502 ai_unreachable', errs['html'] == (502, 'ai_unreachable') and errs['reset'] == (502, 'ai_unreachable'), errs)
T0 = qs.AI_TIMEOUT
qs.AI_TIMEOUT = 1; A.MODE['delay'] = 2.5; st, d, _ = chat(); A.MODE['delay'] = 0.0; qs.AI_TIMEOUT = T0
check('P09b no answer in time → 504 ai_timeout', (st, d.get('error', {}).get('code')) == (504, 'ai_timeout'), (st, d))

# ---------------- safety ----------------
cap, old_err = io.StringIO(), sys.stderr; sys.stderr = cap
A.MODE['delay'] = 2.5
host, port = BASE.split('//')[1].split(':')
sk = socket.create_connection((host, int(port))); body = json.dumps({'system': 's', 'prompt': 'p'}).encode()
sk.sendall(b'POST /api/ai/chat HTTP/1.1\r\nHost: 127.0.0.1:' + port.encode() + b'\r\nX-QAWS: 1\r\nContent-Type: application/json\r\nContent-Length: ' + str(len(body)).encode() + b'\r\n\r\n' + body)
time.sleep(0.4); sk.close()          # the page pressed Cancel: the browser closed the connection
time.sleep(3.2); A.MODE['delay'] = 0.0; sys.stderr = old_err
check('P15 the page cancels while the AI is answering: no error trace is printed in the terminal (the late answer is dropped quietly)', 'Traceback' not in cap.getvalue() and 'BrokenPipe' not in cap.getvalue(), cap.getvalue()[-600:])
st, d, _ = R('GET', '/api/ai/status')
check('P10 status never carries the key', A.GK not in json.dumps(d) and d.get('last4') == A.GK[-4:], d)
big = {'system': 's', 'prompt': 'x' * (2 * 1024 * 1024 + 10)}
check('P12 a request over 2 MB is refused (413); GET on a POST route is refused (405); without the page header it is refused (403)',
      R('POST', '/api/ai/chat', big)[0] == 413 and R('GET', '/api/ai/chat')[0] == 405 and R('POST', '/api/ai/chat', {'system': 's', 'prompt': 'p'}, headers={'X-QAWS': None})[0] == 403)
def big_try():
    try: return R('POST', '/api/ai/chat', big)
    except Exception as e: return (repr(e)[:80], {}, {})
tries = [big_try() for _ in range(8)]
check('P12c a request over 2 MB always gets its answer (413, code ai_too_big) instead of a broken connection, so the page can say “use fewer Stories”', all(t[0] == 413 and (t[1].get('error') or {}).get('code') == 'ai_too_big' for t in tries), [t[0] for t in tries])
M.raw(BASE, 'POST', '/api/logout', {})
check('P11c signing out of Jira does not drop the AI connection', R('GET', '/api/ai/status')[1].get('connected') is True)
st, d, _ = R('POST', '/api/ai/disconnect', {})
check('P12b after Disconnect: not connected, and a chat says so (409 ai_not_connected, naming the company’s AI)', d.get('connected') is False and chat()[1]['error']['code'] == 'ai_not_connected' and 'Claude' not in chat()[1]['error']['message'], chat()[1])

# ---------------- a personal key remembered by an earlier version ----------------
qs.KEYCHAIN_TOOL = str(FAKE)
STORE.write_text(json.dumps({'qa-workspace-ai\tclaude': CK}))
srv2, BASE2 = M.start_server(None)
st, d, _ = R('GET', '/api/ai/status', base=BASE2)
check('P20 a Claude key remembered by an earlier version is not used after the update: not connected, nothing sent', d.get('connected') is False and CK not in json.dumps(d), d)
st, d, _ = R('POST', '/api/ai/connect', A.co_body(remember=True), base=BASE2)
check('P21 remembering the company’s AI replaces it: only the company item is left in the Keychain', d.get('remembered') is True and list(kc()) == ['qa-workspace-ai\tcompany'], kc())
STORE.write_text(json.dumps({'qa-workspace-ai\tchatgpt': OK, 'qa-workspace-ai\tcompany': kc()['qa-workspace-ai\tcompany']}))
srv3, BASE3 = M.start_server(None)
st, d, _ = R('GET', '/api/ai/status', base=BASE3)
check('P22 the company item is found even when an old personal item is listed first', d.get('connected') is True and d.get('provider') == 'company', d)
R('POST', '/api/ai/disconnect', {}, base=BASE3)
check('P23 Disconnect clears every item of the program’s AI service (the old personal key too)', kc() == {}, kc())
qs.KEYCHAIN_TOOL = None
qs.DPAPI = (lambda b: b'ENC:' + bytes(x ^ 0x5A for x in b), lambda b: bytes(x ^ 0x5A for x in b[4:])); qs.DPAPI_DIR = TMP / 'appdata'
f = TMP / 'appdata' / 'ai.json'; f.parent.mkdir(parents=True, exist_ok=True)
f.write_text(json.dumps({'provider': 'chatgpt', 'blob': base64.b64encode(qs.DPAPI[0](OK.encode())).decode()}))
srv4, BASE4 = M.start_server(None)
check('P24 Windows: a ChatGPT key remembered by an earlier version is not used either', R('GET', '/api/ai/status', base=BASE4)[1].get('connected') is False)
PAGE = (Path(qs.__file__).resolve().parent / 'index.html').read_text(encoding='utf-8')
m = re.search(r"ai_timeout: L\((.*?)\),\n", PAGE)
check('P16 a long answer is waited for long enough: one batch may ask for 16,000 tokens, which takes a model about 3–7 minutes without streaming, so the program waits 10 minutes, and the page says the same', T0 >= 600 and bool(m) and '10 minutes' in m.group(1), (T0, m and m.group(1)))
SRC = (Path(qs.__file__).resolve().parent / 'server.py').read_text(encoding='utf-8')
check('P25 server.py has no address of a personal AI account any more (api.anthropic.com / api.openai.com)', 'api.anthropic.com' not in SRC and 'api.openai.com' not in SRC)
qs.DPAPI = None; qs.DPAPI_DIR = None
for s in (srv, srv2, srv3, srv4): s.shutdown()
n_ok = sum(1 for _, ok in results if ok); print('%d/%d passed' % (n_ok, len(results)))
sys.exit(0 if n_ok == len(results) else 1)
