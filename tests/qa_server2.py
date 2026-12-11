#!/usr/bin/env python3
"""server.py additions: "Remember on this computer" (macOS Keychain, through a stand-in for /usr/bin/security that
records how it was called), the already-running check (only our own program, proved with a secret), the double-click
launcher. No real Keychain, no real token."""
import json, os, socket, stat, subprocess, sys, tempfile, threading, http.server
from pathlib import Path
import mock_jira as M
qs = M.qs
results = []
def check(name, cond, detail=''):
    results.append((name, bool(cond))); print(('PASS ' if cond else 'FAIL ') + name + ((' — ' + str(detail)[:400]) if (detail and not cond) else ''), flush=True)
TMP = Path(tempfile.mkdtemp(prefix='qaws-srv2-')); STORE = TMP / 'kc.json'; LOG = TMP / 'argv.log'
FAKE = TMP / 'security'
FAKE.write_text('''#!/usr/bin/env python3
import json, shlex, sys
from pathlib import Path
S, LOG = Path(%r), Path(%r)
LOG.open('a').write(json.dumps(sys.argv[1:]) + '\\n')
db = json.loads(S.read_text()) if S.exists() else {}
def run(a):
    if a[:1] == ['find-generic-password']:
        acct = a[a.index('-a') + 1] if '-a' in a else None
        hits = [k for k in db if acct is None or k == acct]
        if not hits: print('security: SecKeychainSearchCopyNext: The specified item could not be found in the keychain.', file=sys.stderr); return 44
        if '-w' in a: print(db[hits[0]]); return 0
        print('keychain: "/Users/x/Library/Keychains/login.keychain-db"'); print('    "acct"<blob>="%%s"' %% hits[0]); return 0
    if a[:1] == ['delete-generic-password']:
        if not db: return 44
        db.pop(next(iter(db))); S.write_text(json.dumps(db)); return 0
    if a[:1] == ['add-generic-password']:
        db[a[a.index('-a') + 1]] = a[a.index('-w') + 1]; S.write_text(json.dumps(db)); return 0
    return 1
if sys.argv[1:] == ['-i']:
    for line in sys.stdin:
        line = line.strip()
        if line == 'quit': break
        if line: run(shlex.split(line))
    sys.exit(0)
sys.exit(run(sys.argv[1:]))
''' % (str(STORE), str(LOG)))
FAKE.chmod(0o755)

# ---------------- Keychain ----------------
qs.KEYCHAIN_TOOL = None
check('K01 not a Mac (no security tool): "Remember" is not offered', qs.keychain_available() is False and qs.keychain_load() is None)
qs.KEYCHAIN_TOOL = str(FAKE)
check('K02 with the tool: "Remember" is offered, nothing saved yet', qs.keychain_available() is True and qs.keychain_load() is None)
cfg = qs.Config(qs.site_base('x.atlassian.net'), 'qa@example.com', 'TOK-123', via='page')
ok = qs.keychain_save(cfg, 'TOK-123'); got = qs.keychain_load()
check('K03 save then load: the same site, email and token, marked "keychain"', ok and got and got.base == 'https://x.atlassian.net' and got.email == 'qa@example.com' and got.via == 'keychain', (ok, got and vars(got)))
argv = LOG.read_text()
check('K04 the token never appears in a command line (it goes through stdin), only in the -w read-back call', 'TOK-123' not in argv, argv[-300:])
check('K05 values with a quote or a backslash are refused (never pasted into the security command)', qs.keychain_save(qs.Config('https://x.atlassian.net', 'a@b.c', 'x'), 'bad"token') is False and qs.keychain_save(qs.Config('https://x.atlassian.net', 'a@b.c', 'x'), 'bad\\token') is False)
qs.keychain_save(cfg, 'TOK-456'); check('K06 saving again replaces the old token (one item, the new token)', len(json.loads(STORE.read_text())) == 1 and qs.keychain_load().auth == qs.Config('https://x.atlassian.net', 'qa@example.com', 'TOK-456').auth, STORE.read_text())
qs.keychain_delete(); check('K07 delete: nothing remembered any more', qs.keychain_load() is None and json.loads(STORE.read_text()) == {})
# through the page API
srv, BASE = M.start_server(None)
s, b, _ = M.raw(BASE, 'GET', '/api/status'); check('K08 /api/status tells the page "Remember" can be offered', b.get('canRemember') is True and b.get('signedIn') is False, b)
s, b, _ = M.raw(BASE, 'POST', '/api/login', {'site': M.SITE, 'email': M.EMAIL, 'token': M.TOKEN, 'remember': True})
check('K09 sign in with remember: signed in via "keychain", the token saved, never in the answer', s == 200 and b['via'] == 'keychain' and M.TOKEN not in json.dumps(b) and list(json.loads(STORE.read_text()).values()) == [M.TOKEN], (s, b))
check('K10 a new start finds the remembered sign-in (no typing)', (qs.keychain_load() or qs.Config('', '', '')).auth == M.GOOD)
s, b, _ = M.raw(BASE, 'POST', '/api/logout', {}); check('K11 Sign out also removes it from the Keychain', b['signedIn'] is False and qs.keychain_load() is None)
s, b, _ = M.raw(BASE, 'POST', '/api/login', {'site': M.SITE, 'email': M.EMAIL, 'token': M.TOKEN, 'remember': 'yes'}); check('K12 "remember" must be exactly true (a string is not)', b['via'] == 'page' and qs.keychain_load() is None, b)
s, b, _ = M.raw(BASE, 'POST', '/api/login', {'site': M.SITE, 'email': M.EMAIL, 'token': 'WRONG', 'remember': True}); check('K13 a rejected token is never saved', s == 401 and qs.keychain_load() is None, (s, b))
broken = TMP / 'broken'; broken.write_text('#!/bin/sh\nexit 1\n'); broken.chmod(0o755); qs.KEYCHAIN_TOOL = str(broken)
s, b, _ = M.raw(BASE, 'POST', '/api/login', {'site': M.SITE, 'email': M.EMAIL, 'token': M.TOKEN, 'remember': True}); check('K14 Keychain refuses: still signed in for this session, the page is told it was not saved', s == 200 and b['via'] == 'page' and b.get('rememberFailed') is True, b)
qs.KEYCHAIN_TOOL = None; M.raw(BASE, 'POST', '/api/logout', {})
check('K15 Keychain code never passes the token as an argument (source check)', "'-w', token" not in (M.WEB / 'server.py').read_text() and '"-w", token' not in (M.WEB / 'server.py').read_text())

# ---------------- Windows: DPAPI (a stand-in for CryptProtectData that is NOT the identity) ----------------
qs.KEYCHAIN_TOOL = None
check('K16 not Windows and no Keychain: “Remember” is not offered at all', qs.DPAPI is None and qs.remember_where() == '' and M.raw(BASE, 'GET', '/api/status')[1]['canRemember'] is False)
qs.DPAPI = (lambda b: b'ENC:' + bytes(x ^ 0x5A for x in b), lambda b: bytes(x ^ 0x5A for x in b[4:]) if b.startswith(b'ENC:') else (_ for _ in ()).throw(OSError('bad')))
qs.DPAPI_DIR = TMP / 'appdata'
s, b, _ = M.raw(BASE, 'GET', '/api/status'); check('K17 Windows: “Remember” is offered and the page is told where it goes (windows)', b['canRemember'] is True and b['rememberIn'] == 'windows', b)
s, b, _ = M.raw(BASE, 'POST', '/api/login', {'site': M.SITE, 'email': M.EMAIL, 'token': M.TOKEN, 'remember': True})
f = qs._dpapi_file(); raw = f.read_text() if f.exists() else ''
check('K18 sign in with remember on Windows: signed in, a file with the ENCRYPTED token only (never the token in clear)', s == 200 and b['via'] == 'keychain' and f.exists() and M.TOKEN not in raw and 'blob' in raw, (s, b, raw[:120]))
check('K19 a new start finds it (decrypted by the same Windows user)', (qs.remember_load() or qs.Config('', '', '')).auth == M.GOOD)
f.write_text('{not json'); check('K20 a damaged file is ignored (no crash, sign in again)', qs.remember_load() is None)
M.raw(BASE, 'POST', '/api/login', {'site': M.SITE, 'email': M.EMAIL, 'token': M.TOKEN, 'remember': True}); s, b, _ = M.raw(BASE, 'POST', '/api/logout', {})
check('K21 Sign out deletes the file', not f.exists())
qs.DPAPI = None; qs.DPAPI_DIR = None
# ---------------- already running? ----------------
home = TMP / 'home'; home.mkdir(); os.environ['HOME'] = str(home)
srv2, BASE2 = M.start_server(None); port2 = srv2.server_address[1]
check('I01 nothing written down for this port: not ours', qs.our_instance_on(port2) is False)
srv2.secret = 'a' * 32; f = qs.instance_file(port2); f.write_text(srv2.secret); f.chmod(0o600)
check('I02 our program on the port, with the secret this user wrote down: ours (open it, do not start a second one)', qs.our_instance_on(port2) is True)
check('I03 the secret file is private to the user (0600) and the folder 0700', stat.S_IMODE(f.stat().st_mode) == 0o600 and stat.S_IMODE(f.parent.stat().st_mode) == 0o700, (oct(f.stat().st_mode), oct(f.parent.stat().st_mode)))
f.write_text('b' * 32); check('I04 the program on the port does not know the secret: not ours', qs.our_instance_on(port2) is False)
class Other(http.server.BaseHTTPRequestHandler):
    def do_GET(self): b = json.dumps({'proof': 'x'}).encode(); self.send_response(200); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)
    def log_message(self, *a): pass
oth = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Other); threading.Thread(target=oth.serve_forever, daemon=True).start(); po = oth.server_address[1]
qs.instance_file(po).write_text('c' * 32); check('I05 another program on the port that answers anything: not ours (never opened)', qs.our_instance_on(po) is False)
s, b, _ = M.raw(BASE2, 'GET', '/api/whoami?nonce=zz'); check('I06 /api/whoami refuses a malformed challenge', s == 400, (s, b))
s, b, _ = M.raw(BASE2, 'GET', '/api/whoami?nonce=' + '0' * 32, headers={'X-QAWS': None}); check('I07 /api/whoami needs the page header', s == 403, (s, b))
check('I08 the proof is an HMAC of the challenge, never the secret itself', srv2.secret not in json.dumps(M.raw(BASE2, 'GET', '/api/whoami?nonce=' + '1' * 32)[1]))

# ---------------- launcher ----------------
d = TMP / 'app'; d.mkdir()
p = qs.make_launcher(d, 'darwin'); t = p.read_text() if p else ''
check('L01 Mac: "QA Workspace.command" next to server.py, executable, updates with git when it can, then starts the program', p and p.name == 'QA Workspace.command' and os.access(p, os.X_OK) and 'git pull --ff-only' in t and 'python3 server.py' in t and qs.LAUNCHER_MARK in t)
check('L02 run again: an up-to-date launcher is not rewritten', qs.make_launcher(d, 'darwin') is None)
p.write_text('#!/bin/bash\necho mine\n'); check("L03 a file of the user's own with that name is never overwritten", qs.make_launcher(d, 'darwin') is None and 'mine' in p.read_text())
p.unlink(); p.write_text('#!/bin/bash\n# ' + qs.LAUNCHER_MARK + '\nold\n'); check('L04 an older launcher made by this program is brought up to date', qs.make_launcher(d, 'darwin') is not None and 'git pull' in p.read_text())
w = qs.make_launcher(d, 'win32'); wt = w.read_bytes() if w else b''
check('L05 Windows: "QA Workspace.bat" with CRLF line ends, py or python, and a pause so errors stay readable', w and w.name == 'QA Workspace.bat' and b'\r\n' in wt and b'py server.py' in wt and b'pause' in wt)
check('L06 Linux: no launcher (people there use the terminal)', qs.make_launcher(d, 'linux') is None)
check('L06b Windows launcher: UTF-8 code page, a clear EN + TH message when Python is missing, no crash on Thai text', b'chcp 65001' in wt and b'Python 3 is not installed' in wt and 'ยังไม่ได้ติดตั้ง Python 3'.encode('utf-8') in wt and b'goto end' in wt)
check('L06c the launchers are written as UTF-8 whatever the computer’s language (Windows defaults to another code page)', "encoding='utf-8'" in (M.WEB / 'server.py').read_text().split('def make_launcher')[1].split('class Config')[0])
gi = (M.WEB.parent / '.gitignore') if (M.WEB.parent / '.gitignore').exists() else None
srvtext = (M.WEB / 'server.py').read_text()
check('L07 the files server.py writes: the launcher, the instance secret, and on Windows the DPAPI-encrypted blobs of the Jira token and of the AI key (never in clear)', srvtext.count('write_text(') == 3 and 'path.write_text(text, ' in srvtext and srvtext.count("os.fdopen(fd, 'w')") == 1 and 'fh.write(srv.secret)' in srvtext and srvtext.count('fh.write(') == 1 and srvtext.count('.write(') == 3 and srvtext.count('f.write_text(json.dumps({') == 2 and "'blob': blob" in srvtext and "'blob': base64.b64encode(DPAPI[0](value.encode('utf-8')))" in srvtext and 'value = _ai_pack(cfg)' in srvtext, [l for l in srvtext.splitlines() if 'write' in l])
bad = [r for r in results if not r[1]]
print(f'{len(results) - len(bad)}/{len(results)} passed')
for r in bad: print('FAILED:', r[0])
sys.exit(1 if bad else 0)
