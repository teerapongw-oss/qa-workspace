#!/usr/bin/env python3
"""QA Workspace - local server.

Serves index.html on http://127.0.0.1:8080 and lets the page READ Jira with YOUR OWN
Jira account. Standard library only - nothing to install.

    python3 server.py

The browser opens by itself. Sign in on the page (Jira site, email, API token). You can
also give JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN in the environment, and the page is
then signed in already. The token is kept in this program's memory: it is never written to a
file, never sent back to the page and never printed. Closing the program forgets it - unless,
on a Mac, you tick "Remember on this computer": then it is kept in your macOS login Keychain
(nowhere else) until you click Sign out.

The first run also puts a double-click launcher next to this file ("QA Workspace.command" on
a Mac, "QA Workspace.bat" on Windows): it gets the latest version and starts the program.

What it will and will not do
  * listens on 127.0.0.1 only (this computer), never on the network
  * reads Jira through 7 fixed read-only calls only (sign-in check, Project list, a Project's
    issue types, issue search, one issue's text, one attachment, one Confluence page of the
    same site) - it is not a general proxy; the only other calls sign in / sign out on this
    program. Files you add in step 6 are read by the page in the browser, never by this program
  * talks only to the Jira site you gave, over https, and never follows a redirect - except
    one: Jira sends an attachment to Atlassian's own file host, and that one hop is followed
    without your credentials, to *.atlassian.com / *.atlassian.net only
  * has no write call to Jira at all; Jira's own permissions and Issue Security decide what
    you see, and a 403 is shown as Access Denied (nothing tries to get around it)
  * refuses requests whose Host or Origin is not this server (DNS-rebinding / other websites)
  * step 6 can ask Claude or ChatGPT directly, only if you connect one with YOUR OWN API key:
    then it sends the request the page prepared to api.anthropic.com or api.openai.com only
    (fixed here, no address field), over https, without following a redirect. The key stays in
    this program (the page sees its last 4 characters), kept like the Jira token: in memory, or
    with "Remember on this computer" in the Keychain / Windows (DPAPI) under its own name.
    Disconnect forgets it. Nothing of the request or the answer is written to a file or a log
"""
import base64
import hashlib
import hmac
import http.client
import json
import os
import re
import secrets
import socket
import ssl
import subprocess
import sys
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from html.parser import HTMLParser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDEX = HERE / 'index.html'
CLOUD_SUFFIXES = ('.atlassian.net', '.jira.com')
FIELDS_RE = re.compile(r'^[A-Za-z0-9_*.,-]{1,400}$')
PAGE_TOKEN_RE = re.compile(r'^[A-Za-z0-9+/=_.:~-]{1,2000}$')
UPSTREAM_TIMEOUT = 40
MAX_BODY = 20 * 1024 * 1024
MAX_LOGIN_BODY = 8 * 1024
ALLOW_HTTP_FOR_TESTS = False   # the test suite sets this in-process to talk to a mock Jira on http://127.0.0.1


class LoginError(ValueError):
    pass


def site_base(raw):
    """Keep only https://<host> of what was typed or pasted (a board or issue link is fine)."""
    raw = (raw or '').strip()
    if raw and '://' not in raw:
        raw = 'https://' + raw
    try:
        u = urllib.parse.urlsplit(raw)
        u.port  # raises ValueError for a port that is not a number
        host = u.hostname
    except ValueError:
        raise LoginError('The Jira site must look like https://yourcompany.atlassian.net')
    if host and not re.fullmatch(r'[A-Za-z0-9.-]+', host):
        raise LoginError('The Jira site must look like https://yourcompany.atlassian.net')
    ok_scheme = u.scheme == 'https' or (ALLOW_HTTP_FOR_TESTS and u.scheme == 'http')
    if not ok_scheme or not u.hostname or u.username or u.password:
        raise LoginError('The Jira site must look like https://yourcompany.atlassian.net')
    if not ALLOW_HTTP_FOR_TESTS and not u.hostname.endswith(CLOUD_SUFFIXES) and os.environ.get('JIRA_ALLOW_ANY_HOST') != '1':
        raise LoginError('This is not an Atlassian Cloud address (*.atlassian.net)')
    return f'{u.scheme}://{u.netloc}'


# ---------------- macOS Keychain (optional "Remember on this computer") ----------------
KEY_SERVICE = 'qa-workspace'
KEYCHAIN_TOOL = '/usr/bin/security' if sys.platform == 'darwin' else None   # the tests point this at a stand-in
_SAFE_KEY_VALUE = re.compile(r'[^"\\\x00-\x1f]{1,2000}')


def _keychain_run(args, stdin=None):
    return subprocess.run([KEYCHAIN_TOOL] + args, input=stdin, capture_output=True, text=True, timeout=15)


def keychain_available():
    return bool(KEYCHAIN_TOOL) and os.path.exists(KEYCHAIN_TOOL)


def keychain_load():
    """The saved sign-in, or None. Nothing is sent anywhere here: it is checked against Jira when the page connects."""
    if not keychain_available():
        return None
    try:
        r = _keychain_run(['find-generic-password', '-s', KEY_SERVICE])
        m = re.search(r'"acct"<blob>="([^"]*)"', r.stdout) if r.returncode == 0 else None
        if not m or ' ' not in m.group(1):
            return None
        email, base = m.group(1).rsplit(' ', 1)
        w = _keychain_run(['find-generic-password', '-s', KEY_SERVICE, '-a', m.group(1), '-w'])
        token = w.stdout.strip() if w.returncode == 0 else ''
        return Config(site_base(base), email, token, via='keychain') if token else None
    except (OSError, subprocess.SubprocessError, LoginError, ValueError):
        return None


def keychain_delete():
    if not keychain_available():
        return
    for _ in range(5):   # there should be one; never loop forever
        try:
            if _keychain_run(['delete-generic-password', '-s', KEY_SERVICE]).returncode != 0:
                return
        except (OSError, subprocess.SubprocessError):
            return


def keychain_save(cfg, token):
    """The token goes to `security` through stdin (interactive mode), never on a command line other processes can read."""
    if not keychain_available():
        return False
    acct = f'{cfg.email} {cfg.base}'
    if not (_SAFE_KEY_VALUE.fullmatch(acct) and _SAFE_KEY_VALUE.fullmatch(token)):
        return False
    keychain_delete()
    try:
        _keychain_run(['-i'], stdin=f'add-generic-password -U -s {KEY_SERVICE} -a "{acct}" -l "QA Workspace (Jira API token)" -w "{token}"\nquit\n')
    except (OSError, subprocess.SubprocessError):
        return False
    saved = keychain_load()
    return bool(saved and saved.email == cfg.email and saved.base == cfg.base)


# ---------------- Windows: the same "Remember on this computer", encrypted with the Windows account (DPAPI) ----------------
def _dpapi_real():
    """CryptProtectData / CryptUnprotectData through ctypes (standard library): only this Windows user can decrypt."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [('cbData', wintypes.DWORD), ('pbData', ctypes.POINTER(ctypes.c_char))]

    def run(data, protect):
        buf = ctypes.create_string_buffer(data, len(data))
        src, out = Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), Blob()
        fn = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
        if not fn(ctypes.byref(src), None, None, None, None, 0x01, ctypes.byref(out)):   # 0x01: never show a prompt
            raise OSError('DPAPI refused')
        try:
            return ctypes.string_at(out.pbData, out.cbData)
        finally:
            ctypes.windll.kernel32.LocalFree(out.pbData)
    return (lambda b: run(b, True)), (lambda b: run(b, False))


DPAPI = _dpapi_real() if sys.platform.startswith('win') else None   # (protect, unprotect); the tests put a stand-in here
DPAPI_DIR = None                                                      # the tests point this at a temporary folder


def _dpapi_file():
    base = DPAPI_DIR or Path(os.environ.get('APPDATA') or (Path.home() / 'AppData' / 'Roaming')) / 'qa-workspace'
    return Path(base) / 'remember.json'


def dpapi_available():
    return DPAPI is not None


def dpapi_load():
    if not dpapi_available():
        return None
    try:
        d = json.loads(_dpapi_file().read_text())
        token = DPAPI[1](base64.b64decode(d['blob'])).decode('utf-8')
        return Config(site_base(d['site']), d['email'], token, via='keychain') if token else None
    except (OSError, ValueError, KeyError, TypeError, LoginError):
        return None


def dpapi_delete():
    try:
        _dpapi_file().unlink()
    except OSError:
        pass


def dpapi_save(cfg, token):
    if not dpapi_available():
        return False
    try:
        f = _dpapi_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        blob = base64.b64encode(DPAPI[0](token.encode('utf-8'))).decode('ascii')
        f.write_text(json.dumps({'site': cfg.base, 'email': cfg.email, 'blob': blob}))   # the token itself is never in the file
    except (OSError, ValueError):
        return False
    saved = dpapi_load()
    return bool(saved and saved.email == cfg.email and saved.base == cfg.base)


# one place for "Remember on this computer": the Mac Keychain, or DPAPI on Windows
def remember_where():
    return 'keychain' if keychain_available() else 'windows' if dpapi_available() else ''


def remember_load():
    return keychain_load() if keychain_available() else dpapi_load()


def remember_save(cfg, token):
    return keychain_save(cfg, token) if keychain_available() else dpapi_save(cfg, token)


def remember_delete():
    if keychain_available():
        keychain_delete()
    if dpapi_available():
        dpapi_delete()


# ---------------- AI: Claude or ChatGPT, with the tester's own API key ----------------
# Only these two hosts, fixed here (no address field on the page). The tests repoint AI_BASES in-process.
AI_BASES = {'claude': 'https://api.anthropic.com', 'chatgpt': 'https://api.openai.com'}
AI_NAMES = {'claude': 'Claude', 'chatgpt': 'ChatGPT', 'company': "Your company's AI"}
AI_PROVIDERS = ('claude', 'chatgpt', 'company')   # company = a gateway of the tester's company that speaks the Anthropic API at its own address
AI_KEY_SERVICE = 'qa-workspace-ai'
AI_TIMEOUT = 600                 # seconds for one answer: up to 16,000 tokens without streaming can take several minutes
AI_MAX_BODY = 40 * 1024 * 1024   # one request from the page, with its PDF files
AI_MAX_TEXT = 2 * 1024 * 1024    # the text of one request (the instructions, the Stories and their sources)
AI_MAX_FILES = 20                 # PDF files in one request
AI_MAX_OUT = 16000               # output budget asked for (a model with a lower limit is asked again with 8192)
ANTHROPIC_VERSION = '2023-06-01'
_AI_KEY_CHARS = re.compile(r'[A-Za-z0-9_\-]{20,400}')
_AI_MODEL_RE = re.compile(r'[A-Za-z0-9._:/@\-]{1,160}')
_AI_ANY_KEY = re.compile(r'[A-Za-z0-9._~+/=:\-]{8,4000}')          # a company gateway's key or token: no fixed prefix
_AI_PATH_RE = re.compile(r'[A-Za-z0-9._~/\-]{0,200}')
AI_MAC_CA_KEYCHAINS = ('/Library/Keychains/System.keychain',)     # where IT installs the company's certificates (admin only)
_AI_EXTRA_CA = {'pems': None}                                     # the System keychain certificates, once they were needed
_COMPANY_NOT_CHAT = ('embed', 'whisper', 'tts', 'dall-e', 'moderation', 'transcribe', 'realtime', 'rerank', 'gpt-image', 'imagen', 'speech')
_OPENAI_NOT_CHAT = ('embedding', 'whisper', 'tts', 'dall-e', 'realtime', 'audio', 'transcribe', 'moderation', 'image', 'search', 'davinci', 'babbage', 'instruct', 'computer-use')


def ai_key_problem(provider, key):
    """'' when the key looks right for the provider; a message otherwise (checked before anything is sent)."""
    if provider == 'company':
        return '' if _AI_ANY_KEY.fullmatch(key) else 'The key has characters that cannot be in a key (a space, a quote or a line break inside?), or is cut off'
    if provider == 'claude' and not key.startswith('sk-ant-'):
        return 'A Claude API key starts with sk-ant- — this one does not (is it a ChatGPT key?)'
    if provider == 'chatgpt' and (not key.startswith('sk-') or key.startswith('sk-ant-')):
        return 'A ChatGPT (OpenAI) API key starts with sk- — this one does not (is it a Claude key?)' if not key.startswith('sk-ant-') else 'This is a Claude key (sk-ant-) — choose Claude, or paste a ChatGPT key'
    if not _AI_KEY_CHARS.fullmatch(key):
        return 'The key has characters that cannot be in an API key (a space or a line break inside?)'
    return ''


def company_base(url):
    """(clean address, '') for a company gateway address, or (None, message). https only, no user / password / query;
    a trailing /v1 or /v1/messages is taken off (the program adds /v1/messages itself, as Claude Code does)."""
    u = url.strip().strip('"\'').strip() if isinstance(url, str) else ''
    if not u:
        return None, 'Paste the address of your company\'s AI (it starts with https://)'
    try:
        p = urllib.parse.urlsplit(u)
        port = p.port
    except ValueError:
        return None, 'This is not a web address'
    if p.scheme.lower() != 'https':
        return None, 'The address must start with https://'
    host = p.hostname or ''
    if not re.fullmatch(r'[a-z0-9.\-]{1,253}', host) or p.username or p.password or p.query or p.fragment or not _AI_PATH_RE.fullmatch(p.path):
        return None, 'This is not a plain web address (no spaces, no user name or password, nothing after ? or #)'
    path = p.path.rstrip('/')
    for tail in ('/v1/messages', '/v1'):
        if path.endswith(tail):
            path = path[:-len(tail)]
            break
    return 'https://' + host + (f':{port}' if port else '') + path, ''


class AiConfig:
    def __init__(self, provider, key, via='page', base=None, key_as='x-api-key'):
        self.provider, self._key, self.via = provider, key, via   # via: 'page' or 'keychain' (remembered)
        self.base, self.key_as = base, key_as                     # company only: its address, and how the key is sent (x-api-key or bearer)
        self.models, self.model = None, None

    @property
    def last4(self):
        return self._key[-4:]


def _system_keychain_pems():
    """The certificates in the Mac's System keychain (PEM), or ''. Python from python.org does not read the keychain,
    so a company certificate installed by IT is not known to it; it is added for the company gateway only."""
    if not keychain_available():
        return ''
    try:
        r = _keychain_run(['find-certificate', '-a', '-p'] + list(AI_MAC_CA_KEYCHAINS))
    except (OSError, subprocess.SubprocessError):
        return ''
    return r.stdout if r.returncode == 0 and 'BEGIN CERTIFICATE' in r.stdout else ''


def _ai_opener(extra_pems=None):
    if not extra_pems:
        return _opener()
    ctx = _ssl_context()
    try:
        ctx.load_verify_locations(cadata=extra_pems)   # still verified: only adds what the computer's administrator trusts
    except (ssl.SSLError, ValueError):
        pass
    return urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=ctx))


def _ai_request(cfg, method, path, body=None):
    """(status, parsed JSON or None). status 0 = could not reach, -1 = no answer in time, -2 = certificate not trusted.
    Never follows a redirect."""
    if cfg.provider in ('claude', 'company'):
        h = {'anthropic-version': ANTHROPIC_VERSION}
        if cfg.key_as == 'bearer':
            h['Authorization'] = 'Bearer ' + cfg._key
        else:
            h['x-api-key'] = cfg._key
    else:
        h = {'Authorization': 'Bearer ' + cfg._key}
    data = None
    if body is not None:
        data = json.dumps(body).encode('utf-8'); h['Content-Type'] = 'application/json'
    url = (cfg.base if cfg.provider == 'company' else AI_BASES[cfg.provider]) + path
    extra = _AI_EXTRA_CA['pems'] if cfg.provider == 'company' else None
    for attempt in (0, 1):
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with _ai_opener(extra).open(req, timeout=AI_TIMEOUT) as r:
                raw, status = r.read(), r.status
            break
        except urllib.error.HTTPError as e:
            raw, status = e.read() if e.fp else b'', e.code
            break
        except socket.timeout:
            return -1, None
        except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
            reason = getattr(e, 'reason', e)
            if isinstance(reason, ssl.SSLCertVerificationError) or isinstance(e, ssl.SSLCertVerificationError):
                if cfg.provider == 'company' and attempt == 0 and not extra:
                    extra = _system_keychain_pems()
                    if extra:
                        continue
                return -2, None
            return (-1, None) if 'timed out' in str(e) else (0, None)
    if cfg.provider == 'company' and extra and 200 <= status < 500:
        _AI_EXTRA_CA['pems'] = extra   # it worked with them: keep using them
    try:
        return status, json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return (0 if status == 200 else status), None   # a web page instead of an API answer (proxy / sign-in page)


def _ai_message(data):
    e = data.get('error') if isinstance(data, dict) else None
    m = (e.get('message') if isinstance(e, dict) else '') or ''
    return re.sub(r'sk-[A-Za-z0-9_\-]{6,}', 'sk-…', str(m))[:300]


def _ai_error(cfg, status, data):
    name = AI_NAMES[cfg.provider]; msg = _ai_message(data); kind = ''
    if isinstance(data, dict) and isinstance(data.get('error'), dict):
        kind = (data['error'].get('type') or '') + ' ' + (data['error'].get('code') or '')
    if status == -1:
        return _err(504, 'ai_timeout', f'{name} did not answer within {AI_TIMEOUT} seconds')
    if status == -2:
        host = urllib.parse.urlsplit(cfg.base or AI_BASES.get(cfg.provider, '')).hostname or ''
        return _err(502, 'ai_cert', f'This computer does not trust the certificate of {host} — ask IT to install the company certificate')
    if status == 0:
        return _err(502, 'ai_unreachable', f'Could not reach {name} (no internet, or a company proxy page answered instead)')
    if status == 401:
        return _err(401, 'ai_rejected', f'{name} rejected the API key — check it, or create a new one')
    if 'insufficient_quota' in kind or 'credit balance' in msg.lower() or status == 402:
        return _err(402 if status != 429 else 429, 'ai_quota', f'{name}: no credit left on this API account — add credit, then try again')
    if status == 429:
        return _err(429, 'ai_slow', f'{name} asked to slow down (too many requests at once) — wait a minute and try again')
    if status == 403:
        return _err(403, 'ai_forbidden', f'{name}: this key is not allowed to do that' + (f' ({msg})' if msg else ''))
    if status == 404 and data is None:
        return _err(404, 'ai_address', f'{name}: nothing answers at this address in the expected way — check the address')
    if status == 404:
        return _err(404, 'ai_model', f'{name}: the chosen model is not available to this key — choose another model')
    if status >= 500:
        return _err(503, 'ai_busy', f'{name} is busy or down right now — try again in a moment')
    return _err(502, 'ai_upstream', f'{name} refused the request ({status})' + (f': {msg}' if msg else ''))


def _ai_list(cfg, data):
    items = data.get('data') if isinstance(data, dict) else None
    if not isinstance(items, list):
        return []
    out = []
    for m in items:
        mid = m.get('id') if isinstance(m, dict) else None
        if not isinstance(mid, str) or not _AI_MODEL_RE.fullmatch(mid):
            continue
        if cfg.provider == 'company' and any(w in mid.lower() for w in _COMPANY_NOT_CHAT):
            continue
        if cfg.provider == 'chatgpt':
            if not (mid.startswith(('gpt-', 'chatgpt-')) or re.match(r'o\d', mid)) or any(w in mid for w in _OPENAI_NOT_CHAT):
                continue
            out.append((m.get('created') or 0, mid, mid))
        else:
            out.append((str(m.get('created_at') or ''), mid, str(m.get('display_name') or mid)[:80]))
    out.sort(key=lambda t: t[0], reverse=True)
    return [{'id': mid, 'label': label} for _, mid, label in out]


def _ai_default(cfg, models):
    ids = [m['id'] for m in models]
    if cfg.provider == 'company':
        pick = []
    elif cfg.provider == 'claude':
        pick = [i for i in ids if 'sonnet' in i]
    else:
        pick = [i for i in ids if i.startswith('gpt-') and not re.search(r'mini|nano', i)]
    return (pick or ids or [None])[0]


def _ai_company_models(cfg):
    """A company gateway may list its models or not. Without a list (or with a model the list does not show),
    one tiny question checks the address, the key and the model together."""
    given = cfg.model
    status, data = _ai_request(cfg, 'GET', '/v1/models?limit=100')
    if status in (0, -1, -2, 401):
        return _ai_error(cfg, status, data)
    items = list(data.get('data') or []) if status == 200 and isinstance(data, dict) and isinstance(data.get('data'), list) else []
    for _ in range(9):   # a gateway with many models answers in pages (has_more / last_id, as the Anthropic API)
        if not (isinstance(data, dict) and data.get('has_more') and isinstance(data.get('last_id'), str) and _AI_MODEL_RE.fullmatch(data['last_id'])):
            break
        status, data = _ai_request(cfg, 'GET', '/v1/models?limit=100&after_id=' + urllib.parse.quote(data['last_id'], safe=''))
        if status != 200 or not isinstance(data, dict) or not isinstance(data.get('data'), list):
            break
        items += data['data']
    models = _ai_list(cfg, {'data': items})
    ids = [m['id'] for m in models]
    if not given and not models:
        return _err(400, 'ai_model_needed', 'Type the model name your company gave you (ANTHROPIC_MODEL)')
    if given and given not in ids:
        status, out = _ai_check_model(cfg, given)
        if status != 200:
            return status, out
        models.insert(0, {'id': given, 'label': given})
    cfg.models = models
    cfg.model = given or models[0]['id']
    return 200, {'models': models, 'model': cfg.model}


def _ai_check_model(cfg, model):
    """One tiny question to a company gateway: does this address + key + model answer?"""
    st, d = _ai_request(cfg, 'POST', '/v1/messages', {'model': model, 'max_tokens': 16, 'messages': [{'role': 'user', 'content': 'Reply with OK'}]})
    if st != 200 or not isinstance(d, dict) or not isinstance(d.get('content'), list):
        return _ai_error(cfg, st if st != 200 else 0, d)
    return 200, {}


def ai_models(cfg):
    """(status, {'models', 'model'}) or an error, asking the provider which models this key can use."""
    if cfg.provider == 'company':
        return _ai_company_models(cfg)
    status, data = _ai_request(cfg, 'GET', '/v1/models?limit=100' if cfg.provider == 'claude' else '/v1/models')
    if status != 200 or data is None:
        return _ai_error(cfg, status, data)
    models = _ai_list(cfg, data)
    if not models:
        return _err(502, 'ai_upstream', f'{AI_NAMES[cfg.provider]} listed no model this page can use')
    cfg.models = models
    if cfg.model not in [m['id'] for m in models]:
        cfg.model = _ai_default(cfg, models)
    return 200, {'models': models, 'model': cfg.model}


def ai_pdf_files(files):
    """The PDF files of a chat request: [(name, base64)], or None when the list is not that."""
    if files is None:
        return []
    if not isinstance(files, list) or len(files) > AI_MAX_FILES:
        return None
    out = []
    for f in files:
        if not isinstance(f, dict) or not isinstance(f.get('name'), str) or not isinstance(f.get('data'), str) or not 0 < len(f['name']) <= 255:
            return None
        try:
            head = base64.b64decode(f['data'][:64], validate=True)
        except ValueError:
            return None
        if not head.startswith(b'%PDF') or not re.fullmatch(r'[A-Za-z0-9+/]+=*', f['data']):
            return None
        out.append((f['name'], f['data']))
    return out


def _ai_content(cfg, prompt, pdfs):
    """The user message: the text alone, or the PDF files first (as the API takes them) and then the text."""
    if not pdfs:
        return prompt
    if cfg.provider == 'chatgpt':
        parts = [{'type': 'file', 'file': {'filename': n, 'file_data': 'data:application/pdf;base64,' + d}} for n, d in pdfs]
    else:
        parts = [{'type': 'document', 'source': {'type': 'base64', 'media_type': 'application/pdf', 'data': d}, 'title': n} for n, d in pdfs]
    return parts + [{'type': 'text', 'text': prompt}]


def _ai_pdf_refused(cfg, status, data, pdfs):
    """With PDF files, a request the AI refuses as such (400 / 413 / 415 / 422, not the output limit) is said plainly."""
    if pdfs and status in (400, 413, 415, 422) and not re.search(r'max[_ ]?tokens|max_completion_tokens', _ai_message(data), re.I):
        return _err(422, 'ai_pdf', f'{AI_NAMES[cfg.provider]} could not read the PDF files' + (f' ({_ai_message(data)[:200]})' if _ai_message(data) else ''))
    return None


def ai_chat(cfg, system, prompt, pdfs=()):
    """One question, one answer: (200, {'text', 'truncated', 'usage', 'model'}) or an error."""
    if cfg.provider in ('claude', 'company'):
        body = {'model': cfg.model, 'max_tokens': AI_MAX_OUT, 'system': system, 'messages': [{'role': 'user', 'content': _ai_content(cfg, prompt, pdfs)}]}
        status, data = _ai_request(cfg, 'POST', '/v1/messages', body)
        for lower in (8192, 4096):   # a model (or a gateway) with a lower output limit is asked again with less
            if not (status in (400, 422) and re.search(r'max[_ ]?tokens', _ai_message(data), re.I)):
                break
            body['max_tokens'] = lower; status, data = _ai_request(cfg, 'POST', '/v1/messages', body)
        if status != 200 or not isinstance(data, dict) or not isinstance(data.get('content'), list):
            return _ai_pdf_refused(cfg, status, data, pdfs) or _ai_error(cfg, status if status != 200 else 0, data)
        text = ''.join(c.get('text', '') for c in data['content'] if isinstance(c, dict) and c.get('type') == 'text')
        u = data.get('usage') or {}
        return 200, {'text': text, 'truncated': data.get('stop_reason') == 'max_tokens', 'usage': {'input': u.get('input_tokens', 0), 'output': u.get('output_tokens', 0)}, 'model': cfg.model}
    body = {'model': cfg.model, 'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': _ai_content(cfg, prompt, pdfs)}], 'max_completion_tokens': AI_MAX_OUT}
    status, data = _ai_request(cfg, 'POST', '/v1/chat/completions', body)
    if status == 400 and 'max_completion_tokens' in _ai_message(data):
        body.pop('max_completion_tokens'); body['max_tokens'] = AI_MAX_OUT; status, data = _ai_request(cfg, 'POST', '/v1/chat/completions', body)
    ch = data.get('choices') if isinstance(data, dict) else None
    if status != 200 or not isinstance(ch, list) or not ch or not isinstance(ch[0], dict):
        return _ai_pdf_refused(cfg, status, data, pdfs) or _ai_error(cfg, status if status != 200 else 0, data)
    msg = ch[0].get('message') or {}
    u = data.get('usage') or {}
    return 200, {'text': msg.get('content') or '', 'truncated': ch[0].get('finish_reason') == 'length', 'usage': {'input': u.get('prompt_tokens', 0), 'output': u.get('completion_tokens', 0)}, 'model': cfg.model}


# "Remember on this computer" for the AI key: its own Keychain service (account = provider), or ai.json (DPAPI) on Windows
def ai_remember_load():
    try:
        if keychain_available():
            r = _keychain_run(['find-generic-password', '-s', AI_KEY_SERVICE])
            m = re.search(r'"acct"<blob>="([^"]*)"', r.stdout) if r.returncode == 0 else None
            if not m or m.group(1) not in AI_PROVIDERS:
                return None
            w = _keychain_run(['find-generic-password', '-s', AI_KEY_SERVICE, '-a', m.group(1), '-w'])
            return _ai_unpack(m.group(1), w.stdout.strip() if w.returncode == 0 else '')
        if dpapi_available():
            d = json.loads((_dpapi_file().parent / 'ai.json').read_text())
            return _ai_unpack(d.get('provider'), DPAPI[1](base64.b64decode(d['blob'])).decode('utf-8'))
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return None
    return None


def _ai_pack(cfg):
    """What is kept: the key alone (Claude / ChatGPT), or for a company gateway the address, key, model and how the key is
    sent, together (base64 of JSON, so it is one plain value for the Keychain / the encrypted file)."""
    if cfg.provider != 'company':
        return cfg._key
    return 'v2:' + base64.b64encode(json.dumps({'k': cfg._key, 'b': cfg.base, 'm': cfg.model, 'a': cfg.key_as}).encode('utf-8')).decode('ascii')


def _ai_unpack(provider, value):
    if provider not in AI_PROVIDERS or not value:
        return None
    if provider != 'company':
        return AiConfig(provider, value, via='keychain') if not ai_key_problem(provider, value) else None
    try:
        d = json.loads(base64.b64decode(value[3:]).decode('utf-8')) if value.startswith('v2:') else None
    except (ValueError, UnicodeDecodeError):
        return None
    if not isinstance(d, dict) or not isinstance(d.get('k'), str) or ai_key_problem('company', d['k']):
        return None
    base, problem = company_base(d.get('b'))
    if problem:
        return None
    cfg = AiConfig('company', d['k'], via='keychain', base=base, key_as='bearer' if d.get('a') == 'bearer' else 'x-api-key')
    cfg.model = d['m'] if isinstance(d.get('m'), str) and _AI_MODEL_RE.fullmatch(d['m']) else None
    return cfg


def ai_remember_delete():
    if keychain_available():
        for _ in range(5):
            try:
                if _keychain_run(['delete-generic-password', '-s', AI_KEY_SERVICE]).returncode != 0:
                    break
            except (OSError, subprocess.SubprocessError):
                break
    if dpapi_available():
        try:
            (_dpapi_file().parent / 'ai.json').unlink()
        except OSError:
            pass


def ai_remember_save(cfg):
    ai_remember_delete()
    value = _ai_pack(cfg)
    if keychain_available():
        if not re.fullmatch(r'[^"\\\x00-\x1f]{1,8000}', value):
            return False
        label = 'QA Workspace (company AI key)' if cfg.provider == 'company' else f'QA Workspace ({AI_NAMES[cfg.provider]} API key)'
        try:
            _keychain_run(['-i'], stdin=f'add-generic-password -U -s {AI_KEY_SERVICE} -a "{cfg.provider}" -l "{label}" -w "{value}"\nquit\n')
        except (OSError, subprocess.SubprocessError):
            return False
    elif dpapi_available():
        try:
            f = _dpapi_file().parent / 'ai.json'
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps({'provider': cfg.provider, 'blob': base64.b64encode(DPAPI[0](value.encode('utf-8'))).decode('ascii')}))
        except (OSError, ValueError):
            return False
    else:
        return False
    back = ai_remember_load()
    return bool(back and back.provider == cfg.provider and back._key == cfg._key and back.base == cfg.base)


# ---------------- "already running?": only our own program, proved with a secret only it knows ----------------
def _state_dir():
    d = Path.home() / '.qa-workspace'
    try:
        d.mkdir(mode=0o700, exist_ok=True)
        if hasattr(os, 'getuid') and d.stat().st_uid != os.getuid():
            return None
    except OSError:
        return None
    return d


def instance_file(port):
    d = _state_dir()
    return d / f'instance-{port}' if d else None


def _proof(secret, nonce):
    return hmac.new(secret.encode(), nonce.encode(), hashlib.sha256).hexdigest()


def our_instance_on(port):
    """True only when the program answering on this port knows the secret this user's earlier run wrote down."""
    f = instance_file(port)
    try:
        secret = f.read_text().strip() if f and f.exists() else ''
    except OSError:
        secret = ''
    if not secret:
        return False
    nonce = secrets.token_hex(16)
    try:
        req = urllib.request.Request(f'http://127.0.0.1:{port}/api/whoami?nonce={nonce}', headers={'X-QAWS': '1'})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=3) as r:
            got = json.loads(r.read(2000)).get('proof', '')
        return hmac.compare_digest(str(got), _proof(secret, nonce))
    except (OSError, ValueError, AttributeError):
        return False


# ---------------- double-click launcher ----------------
LAUNCHER_MARK = 'QA Workspace launcher (made by server.py; it is safe to delete - the next run makes it again)'
MAC_LAUNCHER = """#!/bin/bash
# {mark}
cd "$(dirname "$0")" || exit 1
if command -v git >/dev/null 2>&1 && [ -d .git ]; then
  echo "Getting the latest version..."
  git pull --ff-only || echo "Could not get the latest version - starting the one you have."
fi
if ! command -v python3 >/dev/null 2>&1; then
  echo "Python 3 is not installed. Get it from https://www.python.org/downloads/ and double-click this file again."
  echo "ยังไม่ได้ติดตั้ง Python 3 - ดาวน์โหลดจาก https://www.python.org/downloads/ แล้วดับเบิลคลิกไฟล์นี้อีกครั้ง"
  read -r -p "Press Enter to close."
  exit 1
fi
python3 server.py
"""
WIN_LAUNCHER = """@echo off\r
chcp 65001 >nul\r
rem {mark}\r
cd /d "%~dp0"\r
where git >nul 2>nul\r
if not errorlevel 1 if exist .git (\r
  echo Getting the latest version...\r
  git pull --ff-only\r
  if errorlevel 1 echo Could not get the latest version - starting the one you have.\r
)\r
where py >nul 2>nul\r
if not errorlevel 1 (py server.py & goto end)\r
where python >nul 2>nul\r
if not errorlevel 1 (python server.py & goto end)\r
echo Python 3 is not installed. Get it from https://www.python.org/downloads/ then double-click this file again.\r
echo ยังไม่ได้ติดตั้ง Python 3 - ดาวน์โหลดจาก https://www.python.org/downloads/ แล้วดับเบิลคลิกไฟล์นี้อีกครั้ง\r
:end\r
pause\r
"""


def make_launcher(folder, platform=None):
    """Write the launcher for this computer next to server.py; returns its path when it was created or brought up to date."""
    platform = platform or sys.platform
    if platform == 'darwin':
        path, text = Path(folder) / 'QA Workspace.command', MAC_LAUNCHER.format(mark=LAUNCHER_MARK)
    elif platform.startswith('win'):
        path, text = Path(folder) / 'QA Workspace.bat', WIN_LAUNCHER.format(mark=LAUNCHER_MARK)
    else:
        return None
    try:
        if path.exists():
            old = path.read_text(encoding='utf-8', errors='replace')
            if LAUNCHER_MARK not in old or old == text:   # someone else's file, or already up to date
                return None
        path.write_text(text, encoding='utf-8', newline='')
        if platform == 'darwin':
            path.chmod(0o755)
        return path
    except OSError:
        return None


class Config:
    """base: https://<site>.atlassian.net   auth: value of the Authorization header (kept private)."""

    def __init__(self, base, email, token, via='env'):
        self.base = base.rstrip('/')
        self.email = email
        self.via = via          # 'env' (given when the program started) or 'page' (signed in on the page)
        self.auth = 'Basic ' + base64.b64encode(f'{email}:{token}'.encode('utf-8')).decode('ascii')
        self.host = urllib.parse.urlsplit(self.base).hostname or ''


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect could carry the Authorization header to another host - never follow one."""

    def redirect_request(self, *a, **k):
        return None


def _ssl_context():
    """Certificates are always verified. Python from python.org on macOS starts without any CA
    certificates (CERTIFICATE_VERIFY_FAILED); then the system list is loaded instead."""
    ctx = ssl.create_default_context()
    if not ctx.get_ca_certs() and not os.environ.get('SSL_CERT_FILE'):
        for path in ('/etc/ssl/cert.pem', '/etc/ssl/certs/ca-certificates.crt'):
            if os.path.exists(path):
                try:
                    ctx.load_verify_locations(path)
                    break
                except (OSError, ssl.SSLError):
                    pass
    return ctx


def _opener():
    return urllib.request.build_opener(_NoRedirect, urllib.request.HTTPSHandler(context=_ssl_context()))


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

# ---------------- text of one issue / one attachment / one Confluence page (for "Generate test cases") ----------------
PROJECT_KEY_RE = re.compile(r'^[A-Z][A-Z0-9_]{1,30}$')
ISSUE_KEY_RE = re.compile(r'^[A-Z][A-Z0-9_]{0,30}-\d{1,9}$')
DIGITS_RE = re.compile(r'^\d{1,20}$')
MAX_TEXT = 60000            # characters of one description / page
MAX_COMMENT = 8000          # characters of one comment
MAX_COMMENTS = 30
MAX_ATTACH = 8 * 1024 * 1024
MEDIA_SUFFIXES = ('.atlassian.com', '.atlassian.net', '.atl-paas.net')
URL_RE = re.compile(r'https?://[^\s<>"\')\]]+')


def adf_text(node, depth=0):
    """Atlassian Document Format -> plain text (lists, tables and code keep their shape). Never raises."""
    if node is None or depth > 40:
        return ''
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return ''.join(adf_text(n, depth + 1) for n in node)
    if not isinstance(node, dict):
        return ''
    t = node.get('type')
    kids = node.get('content') or []
    attrs = node.get('attrs') if isinstance(node.get('attrs'), dict) else {}
    if t == 'text':
        out = str(node.get('text') or '')
        for m in node.get('marks') or []:
            if isinstance(m, dict) and m.get('type') == 'link':
                href = (m.get('attrs') or {}).get('href')
                if href and href not in out:
                    out += ' <' + str(href) + '>'
        return out
    if t == 'hardBreak':
        return '\n'
    if t == 'mention':
        return str(attrs.get('text') or '')
    if t == 'emoji':
        return str(attrs.get('text') or attrs.get('shortName') or '')
    if t in ('inlineCard', 'blockCard', 'embedCard'):
        return '<' + str(attrs.get('url') or '') + '>' if attrs.get('url') else ''
    if t == 'status':
        return '[' + str(attrs.get('text') or '') + ']'
    if t == 'media':
        return '[attachment]\n'
    if t == 'rule':
        return '---\n'
    if t in ('paragraph', 'heading'):
        return ('\n' if t == 'heading' else '') + adf_text(kids, depth + 1) + '\n'
    if t in ('bulletList', 'orderedList'):
        out = []
        for i, it in enumerate(kids, 1):
            body = adf_text(it, depth + 1).strip('\n')
            lines = body.split('\n')
            mark = '- ' if t == 'bulletList' else f'{i}. '
            out.append(mark + lines[0] + ''.join('\n  ' + x for x in lines[1:]))
        return '\n'.join(out) + '\n'
    if t == 'codeBlock':
        return adf_text(kids, depth + 1).strip('\n') + '\n'
    if t == 'blockquote':
        return ''.join('> ' + x + '\n' for x in adf_text(kids, depth + 1).strip('\n').split('\n'))
    if t == 'table':
        rows = []
        for r in kids:
            if isinstance(r, dict) and r.get('type') == 'tableRow':
                cells = [adf_text(c, depth + 1).strip().replace('\n', ' / ') for c in (r.get('content') or [])]
                rows.append(' | '.join(cells))
        return '\n'.join(rows) + '\n'
    return adf_text(kids, depth + 1)


def tidy_text(text, limit):
    text = re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]', '', str(text or '')).replace('\r\n', '\n').replace('\r', '\n')
    text = re.sub(r'[ \t]+\n', '\n', text)
    text = re.sub(r'\n{3,}', '\n\n', text).strip()
    return text[:limit]


class _StorageText(HTMLParser):
    """Confluence storage format (XHTML + ac: macros) -> plain text; tables become 'a | b' rows."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.skip = 0
        self.cell = False

    def handle_starttag(self, tag, attrs):
        if tag in ('style', 'script', 'ac:parameter'):
            self.skip += 1
        elif tag in ('br',):
            self.out.append('\n')
        elif tag in ('p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'pre', 'ac:structured-macro'):
            self.out.append('\n')
        elif tag == 'li':
            self.out.append('\n- ')
        elif tag == 'tr':
            self.out.append('\n')

    def handle_endtag(self, tag):
        if tag in ('style', 'script', 'ac:parameter'):
            self.skip = max(0, self.skip - 1)
        elif tag in ('td', 'th'):
            self.out.append(' | ')
        elif tag in ('p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'pre'):
            self.out.append('\n')

    def handle_data(self, data):
        if not self.skip:
            self.out.append(re.sub(r'\s+', ' ', data))

    def unknown_decl(self, data):
        if data.startswith('CDATA[') and not self.skip:
            self.out.append(data[6:])

    def text(self):
        s = ''.join(self.out)
        s = re.sub(r'[ \t]*\|[ \t]*(?=\n|$)', '', s)
        s = re.sub(r' *\n *', '\n', s)
        return s


def storage_text(xhtml):
    p = _StorageText()
    try:
        p.feed(str(xhtml or ''))
        p.close()
    except Exception:
        pass
    return p.text()


def confluence_page_id(raw, host):
    """The numeric page id of a Confluence link on THIS Jira site, or None (other host / short link / not a page)."""
    try:
        u = urllib.parse.urlsplit((raw or '').strip())
    except ValueError:
        return None
    if u.scheme not in ('https', 'http') or (u.hostname or '').lower() != (host or '').lower():
        return None
    m = re.search(r'/wiki/spaces/[^/]+/pages/(\d{1,20})(?:/|$)', u.path)
    if m:
        return m.group(1)
    if re.search(r'/wiki/pages/viewpage\.action$', u.path):
        q = urllib.parse.parse_qs(u.query)
        pid = (q.get('pageId') or [''])[0]
        return pid if DIGITS_RE.match(pid) else None
    return None


def links_in(text, host):
    """Links in a text that point at this Jira site's Confluence (wiki), in order, without repeats."""
    out = []
    for m in URL_RE.finditer(text or ''):
        u = m.group(0).rstrip('.,;')
        if confluence_page_id(u, host) and u not in out:
            out.append(u)
    return out[:10]



class Handler(BaseHTTPRequestHandler):
    server_version = 'qaws'
    sys_version = ''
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
        try:
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            self.close_connection = True   # the page went away (e.g. Cancel while the AI was answering): nothing to print

    def _json(self, status, obj, extra=None):
        self._send(status, json.dumps(obj, ensure_ascii=False).encode('utf-8'), 'application/json; charset=utf-8', extra)

    @property
    def cfg(self):
        return self.server.cfg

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
        if u.path in self.POST_PATHS:
            return self._refuse_method()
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

    POST_PATHS = ('/api/login', '/api/logout', '/api/ai/connect', '/api/ai/model', '/api/ai/disconnect', '/api/ai/chat')

    def _refuse_method(self):
        post = urllib.parse.urlsplit(self.path).path in self.POST_PATHS
        self._json(*_err(405, 'method_not_allowed', 'POST only' if post else 'Read-only: GET only'), extra={'Allow': 'POST' if post else 'GET'})

    do_PUT = do_DELETE = do_PATCH = do_OPTIONS = do_HEAD = _refuse_method

    def do_POST(self):
        """Only the POST_PATHS (sign-in and the AI connection). Same checks as GET, plus JSON body and size limit."""
        if (self.headers.get('Host') or '').lower() not in self.allowed_hosts:
            return self._json(*_err(403, 'forbidden_host', 'This server only answers requests addressed to localhost'))
        path = urllib.parse.urlsplit(self.path).path
        if path not in self.POST_PATHS:
            return self._refuse_method()
        if self.headers.get('X-QAWS') != '1' or not self._origin_ok():
            return self._json(*_err(403, 'forbidden_origin', 'Request refused'))
        if (self.headers.get('Content-Type') or '').split(';')[0].strip().lower() != 'application/json':
            return self._json(*_err(415, 'bad_request', 'JSON only'))
        try:
            n = int(self.headers.get('Content-Length') or '0')
        except ValueError:
            n = -1
        if n < 0 or n > (AI_MAX_BODY if path == '/api/ai/chat' else MAX_LOGIN_BODY):
            self.close_connection = True
            if 0 < n <= 4 * AI_MAX_BODY:   # read what was sent, so the page gets this answer instead of a broken connection
                try:
                    while n > 0:
                        got = self.rfile.read(min(n, 65536))
                        if not got:
                            break
                        n -= len(got)
                except OSError:
                    return None
            if path == '/api/ai/chat':
                return self._json(*_err(413, 'ai_too_big', 'The request for the AI is too big'))
            return self._json(*_err(413, 'bad_request', 'Request too large'))
        try:
            body = json.loads(self.rfile.read(n) or b'{}')
        except ValueError:
            return self._json(*_err(400, 'bad_request', 'Bad JSON'))
        if not isinstance(body, dict):
            return self._json(*_err(400, 'bad_request', 'Bad JSON'))
        if path.startswith('/api/ai/'):
            return self._json(*self._ai_post(path, body))
        if path == '/api/logout':
            self.server.cfg = None
            remember_delete()   # Sign out also forgets a token remembered on this computer
            return self._json(200, {'signedIn': False, 'via': '', 'canRemember': bool(remember_where()), 'rememberIn': remember_where()})
        return self._json(*self._login(body))

    def _login(self, body):
        site, email, token = (body.get(k) for k in ('site', 'email', 'token'))
        remember = body.get('remember') is True
        if not all(isinstance(v, str) for v in (site, email, token)):
            return _err(400, 'login_input', 'Jira site, email and API token are all required')
        email, token = email.strip(), token.strip()
        if not site.strip() or not email or not token:
            return _err(400, 'login_input', 'Jira site, email and API token are all required')
        if len(site) > 300 or len(email) > 200 or len(token) > 2000 or re.search(r'[\x00-\x1f]', email + token):
            return _err(400, 'login_input', 'One of the values is too long or has characters that cannot be right')
        if '@' not in email:
            return _err(400, 'login_email', 'The email does not look like an email address')
        try:
            base = site_base(site)
        except LoginError as e:
            return _err(400, 'login_site', str(e))
        cfg = Config(base, email, token, via='page')
        status, data = self._jira('/rest/api/3/myself', None, cfg)
        if status != 200:
            if status == 401:
                return _err(401, 'login_rejected', 'Jira rejected the email or API token')
            return _upstream_error(status, data)
        if remember and remember_save(cfg, token):
            cfg.via = 'keychain'
        self.server.cfg = cfg
        out = self._status()
        if remember and cfg.via != 'keychain':
            out['rememberFailed'] = True
        return 200, out

    # ---- the AI connection (Claude / ChatGPT) ----
    def _ai_cfg(self):
        srv = self.server
        if srv.ai is None and not srv.ai_loaded:
            srv.ai_loaded = True
            srv.ai = ai_remember_load()   # remembered on this computer: found again after a restart
        return srv.ai

    def _ai_status(self):
        c, where = self._ai_cfg(), remember_where()
        out = {'connected': bool(c), 'canRemember': bool(where), 'rememberIn': where}
        if c:
            out.update(provider=c.provider, name=AI_NAMES[c.provider], last4=c.last4, model=c.model, remembered=c.via == 'keychain')
            if c.provider == 'company':
                out['base'] = c.base
            if c.models:
                out['models'] = c.models
        return out

    def _ai_post(self, path, body):
        srv = self.server
        if path == '/api/ai/connect':
            prov, key, remember = body.get('provider'), body.get('key'), body.get('remember') is True
            if prov not in AI_PROVIDERS or not isinstance(key, str) or not key.strip():
                return _err(400, 'ai_input', 'Choose Claude, ChatGPT or your company\'s AI and paste its key')
            key = key.strip().strip('"\'')
            base, auth, model = None, 'x-api-key', None
            if prov == 'company':
                base, problem = company_base(body.get('base'))
                if problem:
                    return _err(400, 'ai_base', problem)
                auth = body.get('auth') or 'x-api-key'
                model = (body.get('model') or '').strip() if isinstance(body.get('model') or '', str) else None
                if auth not in ('x-api-key', 'bearer') or model is None or (model and not _AI_MODEL_RE.fullmatch(model)):
                    return _err(400, 'ai_input', 'Unknown way to send the key, or a model name with a space or a sign it cannot have')
            problem = ai_key_problem(prov, key)
            if problem:
                return _err(400, 'ai_key_format', problem)
            cfg, old = AiConfig(prov, key, base=base, key_as=auth), self._ai_cfg()
            if prov == 'company':
                cfg.model = model or None
            elif old and old.provider == prov:
                cfg.model = old.model
            status, out = ai_models(cfg)
            if status != 200:
                return status, out   # the connection that worked before stays
            if remember:
                cfg.via = 'keychain' if ai_remember_save(cfg) else 'page'
            elif old and old.via == 'keychain':
                ai_remember_delete()   # a new key not to remember: the old remembered one must not come back after a restart
            srv.ai, srv.ai_loaded = cfg, True
            res = self._ai_status()
            if remember and cfg.via != 'keychain':
                res['rememberFailed'] = True
            return 200, res
        if path == '/api/ai/disconnect':
            srv.ai, srv.ai_loaded = None, True
            ai_remember_delete()
            return 200, self._ai_status()
        c = self._ai_cfg()
        if not c:
            return _err(409, 'ai_not_connected', 'Connect Claude, ChatGPT or your company\'s AI first')
        if path == '/api/ai/model':
            m, ids = body.get('model'), [x['id'] for x in (c.models or [])]
            m = m.strip() if isinstance(m, str) else m
            if c.provider == 'company' and isinstance(m, str) and m not in ids:
                if not _AI_MODEL_RE.fullmatch(m):
                    return _err(400, 'ai_input', 'A model name has no spaces or signs like these')
                status, out = _ai_check_model(c, m)   # another model the company has: checked before it is used
                if status != 200:
                    return status, out
                c.models = (c.models or []) + [{'id': m, 'label': m}]
                ids.append(m)
            if not isinstance(m, str) or (ids and m not in ids) or (not ids and not _AI_MODEL_RE.fullmatch(m)):
                return _err(400, 'ai_input', 'Choose one of the listed models')
            c.model = m
            if c.provider == 'company' and c.via == 'keychain':
                ai_remember_save(c)   # the remembered company connection keeps the model chosen
            return 200, {'model': m}
        system, prompt = body.get('system'), body.get('prompt')
        if not isinstance(system, str) or not isinstance(prompt, str) or not prompt.strip():
            return _err(400, 'ai_input', 'Nothing to send')
        if len(system.encode('utf-8')) + len(prompt.encode('utf-8')) > AI_MAX_TEXT:
            return _err(413, 'ai_too_big', 'The request for the AI is too big')
        pdfs = ai_pdf_files(body.get('files'))
        if pdfs is None:
            return _err(400, 'ai_input', f'Only PDF files can go with the request (at most {AI_MAX_FILES})')
        if not c.model:
            status, out = ai_models(c)
            if status != 200:
                return status, out
        return ai_chat(c, system, prompt, pdfs)

    def _status(self):
        """Signed in on the page: the page already knows the site and email (they were typed there).
        Signed in from the environment: the page is told only that it is signed in."""
        c, where = self.cfg, remember_where()
        can = {'canRemember': bool(where), 'rememberIn': where}
        if not c:
            return {'signedIn': False, 'via': '', **can}
        if c.via in ('page', 'keychain'):
            return {'signedIn': True, 'via': c.via, 'site': c.host, 'email': c.email, **can}
        return {'signedIn': True, 'via': 'env', **can}

    # ---- the three fixed Jira reads ----
    def _jira(self, path, params, cfg=None):
        cfg = cfg or self.cfg
        url = cfg.base + path + ('?' + urllib.parse.urlencode(params) if params else '')
        req = urllib.request.Request(url, method='GET', headers={
            'Authorization': cfg.auth, 'Accept': 'application/json', 'User-Agent': 'qa-workspace-local'})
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

    def _fetch_bytes(self, url, headers, limit):
        """One GET, never following a redirect. -> (status, headers, body | None when over the limit)"""
        req = urllib.request.Request(url, method='GET', headers=headers)
        try:
            with self.opener.open(req, timeout=UPSTREAM_TIMEOUT) as r:
                body = r.read(limit + 1)
                return r.status, r.headers, (None if len(body) > limit else body)
        except urllib.error.HTTPError as e:
            return e.code, e.headers, b''
        except (urllib.error.URLError, OSError, ValueError):
            return 0, {}, b''

    def _attachment(self, att_id):
        cfg = self.cfg
        base_headers = {'Authorization': cfg.auth, 'Accept': '*/*', 'User-Agent': 'qa-workspace-local'}
        status, hdrs, body = self._fetch_bytes(cfg.base + '/rest/api/3/attachment/content/' + att_id, base_headers, MAX_ATTACH)
        if status in (301, 302, 303, 307, 308):
            loc = (hdrs.get('Location') or '') if hdrs else ''
            try:
                u = urllib.parse.urlsplit(urllib.parse.urljoin(cfg.base + '/', loc))
                host = (u.hostname or '').lower()
            except ValueError:
                return _err(502, 'upstream_error', 'Jira sent the file somewhere this program will not go')
            same_site = host == cfg.host.lower() and u.scheme == urllib.parse.urlsplit(cfg.base).scheme
            media = u.scheme == 'https' and host.endswith(MEDIA_SUFFIXES)
            if not (same_site or media):
                return _err(502, 'upstream_error', 'Jira sent the file somewhere this program will not go')
            # the address already holds a one-time token: Jira's own credentials are not sent to the file host
            hop = {'Accept': '*/*', 'User-Agent': 'qa-workspace-local'}
            if same_site:
                hop['Authorization'] = cfg.auth
            status, hdrs, body = self._fetch_bytes(u.geturl(), hop, MAX_ATTACH)
        if status != 200:
            return _upstream_error(status, {})
        if body is None:
            return _err(413, 'too_large', 'The attachment is larger than %d MB' % (MAX_ATTACH // 1048576))
        mime = ((hdrs.get('Content-Type') or '') if hdrs else '').split(';')[0].strip()[:100]
        return 200, {'size': len(body), 'mime': mime, 'data': base64.b64encode(body).decode('ascii')}

    def _api(self, path, q):
        one = lambda k, d='': (q.get(k) or [d])[0]
        if path == '/api/ping':
            return 200, {'qaws': 1}
        if path == '/api/status':
            return 200, self._status()
        if path == '/api/ai/status':
            return 200, self._ai_status()
        if path == '/api/ai/models':
            c = self._ai_cfg()
            return ai_models(c) if c else _err(409, 'ai_not_connected', 'Connect Claude or ChatGPT first')
        if path == '/api/whoami':
            nonce = one('nonce')
            if not re.fullmatch(r'[0-9a-f]{32}', nonce) or not getattr(self.server, 'secret', ''):
                return _err(400, 'bad_request', 'Bad nonce')
            return 200, {'proof': _proof(self.server.secret, nonce)}
        if not self.cfg:
            return _err(401, 'local_login', 'Not signed in to Jira yet')
        if path == '/api/site':
            # checks the sign-in; nothing from Jira's answer is passed on
            status, data = self._jira('/rest/api/3/myself', None)
            if status != 200:
                return _upstream_error(status, data)
            return 200, [{'id': 'local', 'name': self.cfg.host, 'url': self.cfg.base}]
        if path == '/api/access':
            # the sign-in page's check: is the account active, and how many Projects may it browse (= read Stories in)?
            status, me = self._jira('/rest/api/3/myself', None)
            if status != 200:
                return _upstream_error(status, me)
            me = me if isinstance(me, dict) else {}
            name = re.sub(r'[\x00-\x1f\x7f]', '', str(me.get('displayName') or ''))[:80]
            status, data = self._jira('/rest/api/3/project/search', {'maxResults': 1, 'action': 'browse'})
            if status != 200:
                return _upstream_error(status, data)
            data = data if isinstance(data, dict) else {}
            total = data.get('total')
            if not isinstance(total, int) or total < 0:
                total = len(data.get('values') or [])
            return 200, {'name': name, 'active': me.get('active') is not False, 'projects': total}
        if path == '/api/projects':
            params = {'query': one('q')[:100], 'maxResults': _clamp(one('max'), 1, 100, 50), 'action': 'browse', 'orderBy': 'key'}
            status, data = self._jira('/rest/api/3/project/search', params)
            if status != 200:
                return _upstream_error(status, data)
            values = [{'key': p.get('key'), 'name': p.get('name')} for p in (data.get('values') or []) if isinstance(p, dict)]
            return 200, {'values': values, 'total': data.get('total', len(values)), 'isLast': bool(data.get('isLast', True))}
        if path == '/api/issuetypes':
            key = one('project').strip().upper()
            if not PROJECT_KEY_RE.match(key):
                return _err(400, 'bad_request', 'The Project key is not valid')
            status, data = self._jira('/rest/api/3/project/' + key, {'expand': 'issueTypes'})
            if status != 200:
                return _upstream_error(status, data)
            seen, out = set(), []
            for t in (data.get('issueTypes') if isinstance(data, dict) else None) or []:
                if isinstance(t, dict):
                    name = tidy_text(t.get('name'), 60)
                    if name and name.lower() not in seen:
                        seen.add(name.lower())
                        out.append({'name': name, 'subtask': t.get('subtask') is True, 'level': t.get('hierarchyLevel') if isinstance(t.get('hierarchyLevel'), int) else 0})
            return 200, {'types': out[:100]}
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
        if path == '/api/issue':
            key = one('key').strip().upper()
            if not ISSUE_KEY_RE.match(key):
                return _err(400, 'bad_request', 'The Jira key must look like AB-123')
            status, data = self._jira('/rest/api/3/issue/' + key, {'fields': 'summary,description,issuetype,comment,attachment'})
            if status != 200:
                return _upstream_error(status, data)
            f = data.get('fields') if isinstance(data, dict) and isinstance(data.get('fields'), dict) else {}
            desc = tidy_text(adf_text(f.get('description')) if isinstance(f.get('description'), (dict, list)) else f.get('description'), MAX_TEXT)
            com = f.get('comment') if isinstance(f.get('comment'), dict) else {}
            comments = []
            for c in (com.get('comments') or [])[:MAX_COMMENTS]:
                if isinstance(c, dict):
                    body = c.get('body')
                    t = tidy_text(adf_text(body) if isinstance(body, (dict, list)) else body, MAX_COMMENT)
                    if t:
                        comments.append({'text': t})
            atts = []
            for a in (f.get('attachment') or [])[:50]:
                if isinstance(a, dict) and DIGITS_RE.match(str(a.get('id') or '')):
                    atts.append({'id': str(a['id']), 'name': tidy_text(a.get('filename'), 200), 'size': a.get('size') if isinstance(a.get('size'), int) else 0, 'mime': tidy_text(a.get('mimeType'), 100)})
            links = links_in(desc + '\n' + '\n'.join(c['text'] for c in comments), self.cfg.host)
            rs, rl = self._jira('/rest/api/3/issue/' + key + '/remotelink', {})   # the Story's own "Confluence pages" / web links
            for r in (rl if rs == 200 and isinstance(rl, list) else [])[:30]:
                u = ((r.get('object') or {}).get('url') if isinstance(r, dict) and isinstance(r.get('object'), dict) else '') or ''
                if isinstance(u, str) and confluence_page_id(u, self.cfg.host) and u not in links:
                    links.append(u)
            links = links[:10]
            it = f.get('issuetype') if isinstance(f.get('issuetype'), dict) else {}
            return 200, {'key': key, 'summary': tidy_text(f.get('summary'), 500), 'type': tidy_text(it.get('name'), 60), 'description': desc, 'comments': comments, 'attachments': atts, 'links': links}
        if path == '/api/attachment':
            att = one('id').strip()
            if not DIGITS_RE.match(att):
                return _err(400, 'bad_request', 'The attachment id must be a number')
            return self._attachment(att)
        if path == '/api/confluence':
            pid = confluence_page_id(one('url'), self.cfg.host)
            if not pid:
                return _err(400, 'bad_link', 'Paste a Confluence page link of the same site (…/wiki/spaces/…/pages/<number>/…)')
            status, data = self._jira('/wiki/api/v2/pages/' + pid, {'body-format': 'storage'})
            if status != 200:
                return _upstream_error(status, data)
            body = ((data.get('body') or {}).get('storage') or {}).get('value') if isinstance(data, dict) else ''
            return 200, {'title': tidy_text(data.get('title') if isinstance(data, dict) else '', 300), 'text': tidy_text(storage_text(body), MAX_TEXT)}
        return _err(404, 'not_found', 'Not found')


def make_server(cfg=None, port=8080):
    """Bind 127.0.0.1 only. port=0 picks a free port (used by the tests). cfg=None: sign in on the page."""
    handler = type('H', (Handler,), {'opener': _opener()})
    srv = ThreadingHTTPServer(('127.0.0.1', port), handler)
    srv.daemon_threads = True
    srv.cfg = cfg
    srv.ai, srv.ai_loaded = None, False   # the AI connection: found in "remember" on first use
    p = srv.server_address[1]
    handler.allowed_hosts = (f'127.0.0.1:{p}', f'localhost:{p}')
    return srv


def load_config():
    """Signed in from the environment when all three values are set; otherwise sign in on the page."""
    names = ('JIRA_BASE_URL', 'JIRA_EMAIL', 'JIRA_API_TOKEN')
    vals = [os.environ.get(n, '').strip() for n in names]
    if not any(vals):
        return None
    if not all(vals):
        missing = ', '.join(n for n, v in zip(names, vals) if not v)
        print(f'Note: {missing} is not set - sign in on the page instead.', flush=True)
        return None
    try:
        base = site_base(vals[0])
    except LoginError as e:
        sys.exit(f'JIRA_BASE_URL: {e}')
    return Config(base, vals[1], vals[2])


def _open_browser(url):
    if os.environ.get('QAWS_NO_BROWSER') == '1':
        return
    threading.Timer(0.6, lambda: webbrowser.open(url)).start()


def main():
    port = _clamp(os.environ.get('PORT'), 1024, 65535, 8080)
    if not INDEX.exists():
        sys.exit('index.html must be in the same folder as server.py')
    try:
        sys.stdout.reconfigure(errors='replace')   # a console that cannot show Thai prints "?" instead of stopping the program
    except (AttributeError, ValueError):
        pass
    cfg = load_config() or remember_load()
    srv = None
    for p in range(port, port + 10):
        try:
            srv = make_server(cfg, p)
            break
        except OSError:
            # already running? Open it - but only when it proves it is our own program (another program could be
            # waiting on the port with a look-alike sign-in page)
            if our_instance_on(p):
                url = f'http://127.0.0.1:{p}/'
                print(f'QA Workspace is already running - opening {url}\nQA Workspace เปิดอยู่แล้ว - กำลังเปิด {url}', flush=True)
                _open_browser(url)
                if os.environ.get('QAWS_NO_BROWSER') != '1':
                    threading.Event().wait(1.5)
                return
            print(f'Port {p} is in use by another program - trying {p + 1}', flush=True)
    if srv is None:
        sys.exit(f'Ports {port}-{port + 9} are all in use. Close another program or set PORT=9000')
    p = srv.server_address[1]
    srv.secret = secrets.token_hex(16)
    marker = instance_file(p)
    try:
        if marker:
            fd = os.open(marker, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, 'w') as fh:
                fh.write(srv.secret)
    except OSError:
        marker = None
    launcher = None if os.environ.get('QAWS_NO_LAUNCHER') == '1' else make_launcher(HERE)
    # 127.0.0.1, not "localhost": localhost can resolve to ::1, where another program could listen
    url = f'http://127.0.0.1:{p}/'
    signed = {'env': f'Signed in to {cfg.host} from the environment.', 'keychain': f'Signed in to {cfg.host} with the token remembered on this computer.'}.get(cfg.via, '') if cfg else 'Sign in to Jira on the page.'
    tip = f'\nNext time: double-click "{launcher.name}" in this folder (you can drag it to the Dock / desktop).' if launcher else ''
    tip_th = f'\nครั้งหน้า: ดับเบิลคลิก "{launcher.name}" ในโฟลเดอร์นี้ได้เลย' if launcher else ''
    print(f'\nReady - open {url}  (this computer only)\n{signed}\nRead-only: the server never writes to Jira. Keep this window open; Ctrl+C (or closing it) stops the program.{tip}'
          f'\n\nพร้อมใช้งาน - เปิด {url} (เฉพาะเครื่องนี้) เปิดหน้าต่างนี้ค้างไว้ ปิดหน้าต่างหรือกด Ctrl+C เพื่อหยุดโปรแกรม{tip_th}\n', flush=True)
    _open_browser(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print('\nStopped.')
    finally:
        try:
            if marker and marker.read_text().strip() == srv.secret:
                marker.unlink()
        except OSError:
            pass


if __name__ == '__main__':
    main()
