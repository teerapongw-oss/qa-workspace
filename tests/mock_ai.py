"""Stand-ins for the Claude and ChatGPT APIs (127.0.0.1), for the page tests of the direct AI connection.
The chat answer is built from the request: a draft request (①) gets test cases for the Stories it names, a review
request (②) gets them back with one change, a fix request gets them corrected. MODE switches the faults on."""
import json, re, socket, threading, time, http.server

CK = 'sk-ant-api03-' + 'A' * 40 + 'wxyz'
OK = 'sk-proj-' + 'B' * 40 + 'mnop'
SEEN = []      # dicts: provider, method, path, headers, body, kind
LOCK = threading.Lock(); FLIGHT = {'now': 0, 'max': 0}   # how many chat requests are answered at the same time
MODE = {'models': 'ok', 'cases': 'ok', 'delay': 0.0}
# cases: ok | bad_once (the draft misses a case, the fix is right) | bad_always | cut (answer cut by the output limit)
#        | down (529) | quota (429 insufficient_quota) | html (a proxy page) | junk (not JSON at all)

T101 = """User story: As a customer I want to open an account.
AC1: When the request is valid the system returns 200 and creates the account.
AC2: When name is empty the system returns 400 with code E001."""
S101 = "POST /accounts. Request fields: name (M) string max 50; type (M) SAVING or CURRENT. Response: 200 success, 400 invalid request, 500 server error."
T102 = "User story: As a customer I want to see my accounts.\nAC1: The list returns 200 with every account of the customer."

def val(k, l): return {'key': k, 'label': l}
def matrix101():
    return {'groups': [
        {'id': 'rq', 'title': 'Request', 'params': [{'name': 'name', 'values': [val('name.ok', 'Valid'), val('name.empty', 'Empty')]}, {'name': 'type', 'values': [val('type.ok', 'SAVING')]}]},
        {'id': 'rs', 'title': 'Response', 'params': [{'name': 'Http', 'values': [val('h200', '200'), val('h400', '400')]}]}]}
def matrix102():
    return {'groups': [{'id': 'rs', 'title': 'Response', 'params': [{'name': 'Http', 'values': [val('h200', '200')]}]}]}
def case(i, desc, steps, exp, src, pn='P', mx=None, inferred=False, ba='', pri='High', vv='Verify', eh='N'):
    return {'id': i, 'description': desc, 'preconditionData': [], 'steps': steps, 'expected': exp, 'priority': pri, 'positiveNegative': pn, 'validateVerify': vv,
            'errorHandling': eh, 'source': src, 'inferred': inferred, 'baComment': ba, 'matrix': mx or {}}
def cases101(miss=False):
    out = [case('c1', 'Open an account with valid data', ['Send POST /accounts with name and type'], ['[CP1] Http 200 and the account is created'], 'AC-1', mx={'name.ok': 'x', 'type.ok': 'x', 'h200': 'x'}),
           case('c2', 'Name is empty', ['Send POST /accounts with name empty and type SAVING'], ['[CP1] request rejected: Http 400 code E001', '[CP2] no account is created'], 'AC-2', 'N', {'name.empty': 'x1', 'type.ok': 'x2', 'h400': 'x'}, pri='Medium', eh='Y')]
    return out[:1] if miss else out
def cases102():
    return [case('c1', 'List the accounts', ['Send GET /accounts'], ['[CP1] Http 200 and every account is listed'], 'AC-1', mx={'h200': 'x'})]

def text_of(content):
    """The text of a message: a plain string, or the text parts of a list of parts (documents and files are not text)."""
    if isinstance(content, list): return '\n'.join(p.get('text', '') for p in content if isinstance(p, dict) and p.get('type') == 'text')
    return content or ''
def docs_of(content):
    return [p for p in content if isinstance(p, dict) and p.get('type') != 'text'] if isinstance(content, list) else []
def doc_problem(provider, parts):
    """None when every PDF part has the shape the API takes; else the message the API would give."""
    import base64
    for p in parts:
        try:
            if provider == 'chatgpt':
                f = p.get('file') or {}; d = f.get('file_data') or ''
                ok = p.get('type') == 'file' and isinstance(f.get('filename'), str) and d.startswith('data:application/pdf;base64,') and base64.b64decode(d.split(',', 1)[1]).startswith(b'%PDF')
            else:
                src = p.get('source') or {}
                ok = p.get('type') == 'document' and src.get('type') == 'base64' and src.get('media_type') == 'application/pdf' and base64.b64decode(src.get('data') or '').startswith(b'%PDF')
        except Exception: ok = False
        if not ok: return 'messages.0.content: invalid file part'
    return None
def kind_of(prompt):
    if 'TEST BASIS — for each file below' in prompt: return 'summary'
    if 'has these problems' in prompt or 'มีปัญหาตามรายการนี้' in prompt: return 'fix'
    if 'independent reviewer' in prompt or 'ผู้รีวิวคนที่สอง' in prompt: return 'review'
    return 'draft'
def keys_of(prompt):
    head = prompt.split('\n', 1)[0]
    return re.findall(r'[A-Z][A-Z0-9]+-\d+', head)
def spec_names(prompt, key):
    m = re.search(r'--- STORY ' + re.escape(key) + r' .*?(?=\n--- |\Z)', prompt, re.S)
    return re.findall(r'\[API spec — ([^\]\n]+)\]', m.group(0) if m else '')
def coverage_for(prompt, key, cases, kind):
    mode = MODE.get('cov', 'ok')
    if mode == 'none' and kind == 'draft': return None
    names = spec_names(prompt, key)
    if mode == 'miss_src' and kind == 'draft': names = names[:1]
    items = [{'item': 'AC-1', 'from': 'User story', 'cases': [cases[0]['id']]}]
    if mode == 'badcase' and kind != 'review': items.append({'item': 'AC-9', 'from': 'User story', 'cases': ['c99']})
    for n in names: items.append({'item': 'The request and responses of ' + n, 'from': n, 'cases': [c['id'] for c in cases]})
    return items
def summary_for(prompt):
    """A test basis like an AI would write: per file, its heading and the first 400 characters of the file (the rest is "condensed")."""
    if MODE.get('sum') == 'noheader': return 'Just some notes without the file headings.'
    blocks = re.findall(r'^=== FILE: (.+?) ===\n(.*?)(?=^=== FILE: |\Z)', prompt.split('\n\n', 1)[-1] if False else prompt, re.S | re.M)
    out = []
    for name, body in blocks:
        if name.startswith('<'): continue
        name = re.sub(r' \((User Story|API spec|Other|Spec / Design|Spec / Contract|Design)\)$', '', name.strip())
        if MODE.get('sum') == 'notseen' and body.strip().startswith('[PDF'): out.append('=== FILE: ' + name + ' ===\nNOT SEEN'); continue
        out.append('=== FILE: ' + name + ' ===\nTest basis of ' + name + ':\n' + body.strip()[:400])
    return '\n\n'.join(out)
def answer_for(prompt, kind):
    if kind == 'summary': return summary_for(prompt)
    keys = keys_of(prompt) if kind != 'review' else re.findall(r'"key"\s*:\s*"([A-Z][A-Z0-9]+-\d+)"', prompt)
    keys = list(dict.fromkeys(keys))
    lang = 'th' if 'ภาษาไทย' in prompt or 'ช่วยร่าง' in prompt or 'ผู้รีวิว' in prompt or 'มีปัญหา' in prompt else 'en'
    miss = (kind == 'draft' and MODE['cases'] in ('bad_once', 'bad_always')) or (kind == 'fix' and MODE['cases'] == 'bad_always')
    bad_k = set(MODE.get('bad_keys', ()))
    st = []
    for k in keys:
        if int(k.rsplit('-', 1)[1]) % 2 == 1:   # AB-101, AB-103 … get the account-opening shape; AB-102 … the listing one
            cs = cases101(miss or (k in bad_k and kind != 'review'))
            if kind == 'review': cs[0] = dict(cs[0], description='Open an account with a valid name and type')
            st.append({'key': k, 'mode': 'feature', 'matrix': matrix101(), 'cases': cs})
        elif k in MODE.get('nomatrix', ()):   # a Story with nothing to split: no Matrix, no marks
            st.append({'key': k, 'mode': 'feature', 'matrix': {'groups': []}, 'cases': [dict(c, matrix={}) for c in cases102()]})
        else:
            st.append({'key': k, 'mode': 'feature', 'matrix': matrix102(), 'cases': cases102()})
    for x in st:
        cv = coverage_for(prompt, x['key'], x['cases'], kind)
        if cv is not None: x['coverage'] = cv
        und = MODE.get('und')
        if not (und == 'none' or (und == 'review_none' and kind == 'review')):
            odd = int(x['key'].rsplit('-', 1)[1]) % 2 == 1
            x['understanding'] = {'change': ('Customers can open an account through POST /accounts.' if odd else 'Customers can list their accounts.'),
                                  'flow': (['The app calls POST /accounts with name and type', 'The service creates the account and returns 200'] if odd else ['The app calls GET /accounts', 'The service returns the list']),
                                  'rules': (['name is mandatory', 'type must be SAVINGS or CURRENT'] if odd else ['only the customer’s own accounts are listed']),
                                  'risks': ['an account opened twice'] if odd else [],
                                  'questions': (['What is the longest name allowed?'] if odd else [])}
    return 'Here are the cases:\n```json\n' + json.dumps({'version': 1, 'language': lang, 'stories': st}, ensure_ascii=False) + '\n```'

class Prov(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _out(self, status, obj=None, raw=None, ctype='application/json'):
        b = raw if raw is not None else json.dumps(obj).encode()
        try:
            self.send_response(status); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
        except (BrokenPipeError, ConnectionResetError):
            pass
    def do_GET(self):
        SEEN.append({'provider': self.server.name, 'method': 'GET', 'path': self.path, 'headers': {k.lower(): v for k, v in self.headers.items()}, 'body': None, 'kind': 'models'})
        if MODE['models'] == '401': return self._out(401, {'error': {'type': 'authentication_error', 'message': 'invalid x-api-key'}})
        if self.server.name == 'claude':
            return self._out(200, {'data': [{'id': 'claude-haiku-5-5', 'display_name': 'Claude Haiku 5.5', 'created_at': '2026-05-01T00:00:00Z'},
                                            {'id': 'claude-sonnet-5-5', 'display_name': 'Claude Sonnet 5.5', 'created_at': '2026-05-02T00:00:00Z'},
                                            {'id': 'claude-opus-5-5', 'display_name': 'Claude Opus 5.5', 'created_at': '2026-05-03T00:00:00Z'}]})
        return self._out(200, {'data': [{'id': 'gpt-x-mini', 'created': 300}, {'id': 'gpt-x', 'created': 290}, {'id': 'text-embedding-3-large', 'created': 400}]})
    def do_POST(self):
        with LOCK: FLIGHT['now'] += 1; FLIGHT['max'] = max(FLIGHT['max'], FLIGHT['now'])
        try: return self._post()
        finally:
            with LOCK: FLIGHT['now'] -= 1
    def _post(self):
        n = int(self.headers.get('Content-Length') or 0); body = json.loads(self.rfile.read(n) or b'{}')
        content = body['messages'][-1]['content'] if body.get('messages') else ''
        prompt = text_of(content); docs = docs_of(content)
        k = kind_of(prompt)
        if docs and doc_problem(self.server.name, docs): return self._out(400, {'error': {'type': 'invalid_request_error', 'message': doc_problem(self.server.name, docs)}})
        SEEN.append({'provider': self.server.name, 'method': 'POST', 'path': self.path, 'headers': {k2.lower(): v for k2, v in self.headers.items()}, 'body': body, 'kind': k, 'keys': _keys(prompt, k)})
        return self._reply(prompt, k, self.server.name)
    def _reply(self, prompt, k, fmt):
        """the faults MODE switches on, then the answer in the Anthropic ('claude') or OpenAI ('chatgpt') shape"""
        if MODE.get('rate_once'):
            MODE['rate_once'] -= 1
            return self._out(429, {'type': 'error', 'error': {'type': 'rate_limit_error', 'message': 'Number of request tokens has exceeded your per-minute rate limit'}})
        if MODE['delay']: time.sleep(MODE['delay'])
        m = MODE['cases']
        if k == 'summary' and MODE.get('sum') == 'down': return self._out(529, {'error': {'type': 'overloaded_error', 'message': 'Overloaded'}})
        if m == 'down': return self._out(529, {'error': {'type': 'overloaded_error', 'message': 'Overloaded'}})
        if m == 'quota': return self._out(429, {'error': {'message': 'You exceeded your current quota', 'type': 'insufficient_quota', 'code': 'insufficient_quota'}})
        if m == 'html': return self._out(200, raw=b'<html>Sign in to the proxy</html>', ctype='text/html')
        if m == 'credit': return self._out(400, {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'Your credit balance is too low to access the Anthropic API.'}})
        if m == 'reset': self.connection.shutdown(socket.SHUT_RDWR); return
        if m == 'status': st, msg = MODE['answer']; return self._out(st, {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': msg}} if msg else None)   # a chosen refusal
        if m == 'cut_once':   # the first answer stops halfway; asked to go on (the end it saw is quoted), it writes the rest
            base = prompt.split('\n\nYOUR ANSWER WAS CUT')[0]; full = answer_for(base, kind_of(base))
            t = re.search(r'<<<\n(.*?)\n>>>', prompt, re.S)
            if t and t.group(1) in full:
                text = full[full.index(t.group(1)) + len(t.group(1)):]; cut = False
            else:
                text = full[: len(full) // 2]; cut = True
        else:
            text = 'Sorry, I cannot help with that.' if m == 'junk' else answer_for(prompt, k)
            cut = m == 'cut'
            if cut: text = text[: len(text) // 2]
        if fmt == 'claude':
            return self._out(200, {'type': 'message', 'content': [{'type': 'text', 'text': text}], 'stop_reason': 'max_tokens' if cut else 'end_turn', 'usage': {'input_tokens': 1000, 'output_tokens': 500}})
        return self._out(200, {'choices': [{'message': {'role': 'assistant', 'content': text}, 'finish_reason': 'length' if cut else 'stop'}], 'usage': {'prompt_tokens': 1000, 'completion_tokens': 500}})

def _keys(prompt, k): return keys_of(prompt) if k != 'review' else re.findall(r'"key"\s*:\s*"([A-Z][A-Z0-9]+-\d+)"', prompt)
def start():
    out = {}
    for name in ('claude', 'chatgpt'):
        s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Prov); s.name = name; s.daemon_threads = True
        threading.Thread(target=s.serve_forever, daemon=True).start(); out[name] = (s, f'http://127.0.0.1:{s.server_address[1]}')
    return out
def reset():
    SEEN.clear(); MODE.update({'models': 'ok', 'cases': 'ok', 'delay': 0.0, 'nomatrix': (), 'bad_keys': (), 'rate_once': 0, 'cov': 'ok'}); FLIGHT.update(now=0, max=0)
def chats(kind=None): return [x for x in SEEN if x['method'] == 'POST' and (kind is None or x['kind'] == kind)]

# ---------------- a company AI gateway (Anthropic format under /anthropic, https with a test CA) ----------------
GK = 'sk-bf-' + '00000000-0000-4000-8000-' + 'c0ffee12abcd'     # made-up, same shape as a gateway key
GW = {'models': '404', 'auth': 'x-api-key', 'maxtok': 8192, 'models_list': ['deepseek-v4-pro', 'deepseek-v4-flash'], 'extra_listed': [], 'unlisted': [], 'page': 0}

def make_certs(d):
    """A test CA and a certificate for 127.0.0.1 / localhost signed by it (openssl command line)."""
    import subprocess
    from pathlib import Path
    d = Path(d); d.mkdir(parents=True, exist_ok=True)
    run = lambda *a: subprocess.run(['openssl'] + list(a), check=True, capture_output=True, cwd=d)
    run('req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-keyout', 'ca.key', '-out', 'ca.pem', '-days', '2', '-subj', '/CN=QAWS Test Company CA',
        '-addext', 'basicConstraints=critical,CA:TRUE', '-addext', 'keyUsage=critical,keyCertSign,cRLSign')
    run('req', '-newkey', 'rsa:2048', '-nodes', '-keyout', 'srv.key', '-out', 'srv.csr', '-subj', '/CN=localhost')
    (d / 'ext.cnf').write_text('subjectAltName=IP:127.0.0.1,DNS:localhost\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n')
    run('x509', '-req', '-in', 'srv.csr', '-CA', 'ca.pem', '-CAkey', 'ca.key', '-CAcreateserial', '-out', 'srv.pem', '-days', '2', '-extfile', 'ext.cnf')
    return {'ca': str(d / 'ca.pem'), 'cert': str(d / 'srv.pem'), 'key': str(d / 'srv.key')}

class Gw(Prov):
    def _auth_ok(self):
        h = {k.lower(): v for k, v in self.headers.items()}
        return h.get('x-api-key') == GK if GW['auth'] == 'x-api-key' else h.get('authorization') == 'Bearer ' + GK
    def _rec(self, method, kind, body=None, prompt=''):
        SEEN.append({'provider': 'gateway', 'method': method, 'path': self.path, 'headers': {k.lower(): v for k, v in self.headers.items()}, 'body': body, 'kind': kind, 'keys': _keys(prompt, kind) if method == 'POST' else []})
    def do_GET(self):
        self._rec('GET', 'models')
        if not self.path.startswith('/anthropic/v1/models'): return self._out(404, raw=b'<html>Not Found</html>', ctype='text/html')
        if not self._auth_ok(): return self._out(401, {'type': 'error', 'error': {'type': 'authentication_error', 'message': 'invalid api key'}})
        if GW['models'] == '404': return self._out(404, {'error': {'type': 'not_found_error', 'message': 'route not found'}})
        allm = [{'id': m, 'type': 'model', 'display_name': m, 'created_at': ''} for m in GW['models_list'] + GW.get('extra_listed', [])]
        if GW.get('page'):   # Anthropic-style pages: limit / after_id / has_more / last_id
            import urllib.parse as up
            q = dict(up.parse_qsl(up.urlsplit(self.path).query)); start = 0
            if q.get('after_id'): start = [m['id'] for m in allm].index(q['after_id']) + 1
            chunk = allm[start:start + GW['page']]
            return self._out(200, {'data': chunk, 'has_more': start + GW['page'] < len(allm), 'first_id': chunk[0]['id'] if chunk else None, 'last_id': chunk[-1]['id'] if chunk else None})
        return self._out(200, {'data': allm})
    def _post(self):
        n = int(self.headers.get('Content-Length') or 0); body = json.loads(self.rfile.read(n) or b'{}')
        content = body['messages'][-1]['content'] if body.get('messages') else ''
        prompt = text_of(content); docs = docs_of(content)
        k = 'ping' if (body.get('max_tokens') or 0) <= 32 else kind_of(prompt)
        self._rec('POST', k, body, prompt)
        if self.path != '/anthropic/v1/messages': return self._out(404, raw=b'<html>Not Found</html>', ctype='text/html')
        if not self._auth_ok(): return self._out(401, {'type': 'error', 'error': {'type': 'authentication_error', 'message': 'invalid api key'}})
        if body.get('model') not in GW['models_list'] + GW.get('unlisted', []): return self._out(404, {'type': 'error', 'error': {'type': 'not_found_error', 'message': 'model: %s' % body.get('model')}})
        if (body.get('max_tokens') or 0) > GW['maxtok']:
            return self._out(400, {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': 'max_tokens: %d > %d, which is the maximum allowed number of output tokens for %s' % (body['max_tokens'], GW['maxtok'], body['model'])}})
        if docs and GW.get('nodocs'):
            return self._out(400, {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': "messages.0.content.0.type: Input tag 'document' found using 'type' does not match any of the expected tags: 'text'"}})
        if docs and doc_problem('claude', docs): return self._out(400, {'type': 'error', 'error': {'type': 'invalid_request_error', 'message': doc_problem('claude', docs)}})
        if k == 'ping': return self._out(200, {'type': 'message', 'content': [{'type': 'text', 'text': 'OK'}], 'stop_reason': 'end_turn', 'usage': {'input_tokens': 9, 'output_tokens': 1}})
        return self._reply(prompt, k, 'claude')   # the same faults and answers as the Claude stand-in (do_POST of Prov counts the requests in flight)

def start_gateway(certs):
    import ssl
    s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Gw); s.daemon_threads = True
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(certs['cert'], certs['key'])
    s.socket = ctx.wrap_socket(s.socket, server_side=True)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s, f'https://127.0.0.1:{s.server_address[1]}/anthropic'
def reset_gateway():
    GW.update({'models': '404', 'auth': 'x-api-key', 'maxtok': 8192, 'models_list': ['deepseek-v4-pro', 'deepseek-v4-flash'], 'extra_listed': [], 'unlisted': [], 'page': 0, 'nodocs': False})

# ---------------- the company AI for the tests of the one-click way (the only one besides the free ways) ----------------
_CO = {}
def company(qs):
    """start the https gateway stand-in once, let this server.py trust its test CA (as the System keychain would give it), and
    return its address; connect with co_body()"""
    if 'base' not in _CO:
        import tempfile
        from pathlib import Path
        d = Path(tempfile.mkdtemp(prefix='qaws-gw-')); certs = make_certs(d / 'certs'); s, base = start_gateway(certs)
        _CO.update(base=base, ca=Path(certs['ca']).read_text(), server=s)
    reset_gateway(); GW['maxtok'] = 64000; qs._AI_EXTRA_CA['pems'] = _CO['ca']   # one request per chat (a lower limit is tested in qa_ai_company)
    return _CO['base']
CO_MODEL = 'deepseek-v4-pro'
def co_body(remember=False, key=None, model=None):
    return {'provider': 'company', 'key': key or GK, 'base': _CO['base'], 'model': model or CO_MODEL, 'auth': 'x-api-key', 'remember': remember}
