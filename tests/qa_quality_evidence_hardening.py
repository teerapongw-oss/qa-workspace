#!/usr/bin/env python3
"""Source coverage links, explicit HTTP rules, duplicate JSON keys and UI safety."""
import copy, json, os, shutil
from playwright.sync_api import sync_playwright
from qa_ai_quality_gate import setup
from qa_ai_repair_loop import fixture

def main():
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}))
        p=b.new_page(accept_downloads=True,viewport={'width':1280,'height':900});errors=[];p.on('pageerror',lambda e:errors.append(str(e)));setup(p)
        src='Invalid request must be rejected.\nHTTP status for invalid request must be 400.'
        def source(text,extra=None):
            p.evaluate('''([text,extra])=>{const it=G.items[0];it.src=[{id:'source-1',kind:'text',slot:'story',name:'Story',text},...(extra||[])];AQ.retained.clear();AQ.first.clear();AQ.history.clear();AQ.records.clear();G.p1=gBuildPack1([it]);G.c1=null;G.raw1='';G.f1=[];G.firstError='';renderStep6()}''',[text,extra])
        base=fixture();st=base['stories'][0];c=st['cases'][0];c['expected'][0]='[CP1] Invalid request is rejected';c['expected'][1]='[CP2] HTTP status for invalid request is 400';st['coverage']=[{'item':'S1:L1','from':'S1','cases':['c1']},{'item':'S1:L2','from':'S1','cases':['c1']}]
        def imp(o):
            raw=o if isinstance(o,str) else json.dumps(o);p.locator('#g6File1').set_input_files({'name':'answer.json','mimeType':'application/json','buffer':raw.encode()});p.wait_for_function('!G.firstReading')
        def codes():return p.evaluate('G.f1.map(x=>x.code)')
        n=0
        def pass_(name):
            nonlocal n;n+=1;print('PASS',name,flush=True)
        def blocked(code):assert code in codes(),codes();assert not p.locator('#g6Accept').is_visible()
        def mut(fn):x=copy.deepcopy(base);fn(x['stories'][0]);return x
        source(src);imp(base);assert p.locator('#g6Accept').is_visible();pass_('explicit outcome and HTTP status correctly linked')
        source(src);imp(mut(lambda s:s['coverage'][0].update(cases=['c2'])));blocked('evidence.link');pass_('coverage points to unrelated case')
        source(src);imp(mut(lambda s:s['cases'][0]['expected'].__setitem__(1,'[CP2] HTTP status for invalid request is 200')));blocked('evidence.outcome');pass_('incorrect HTTP status even though 200 is a known HTTP code')
        source(src);imp(mut(lambda s:s['cases'][0]['expected'].__setitem__(0,'[CP1] Verify result')));blocked('evidence.link');pass_('generic expected text does not cover an explicit source rule')
        with p.expect_download() as dl:p.locator('#g6DownloadFix').click()
        txt=dl.value.path().read_text();assert 'S1:L1' in txt and 'c1' in txt and 'FULL corrected answer.json' in txt;pass_('repair prompt has exact missing rule and candidate ID')
        source(src+'\nInvalid request must be accepted.');x=copy.deepcopy(base);x['stories'][0]['coverage'].append({'item':'S1:L3','from':'S1','cases':['c1']});imp(x);blocked('evidence.conflict');pass_('contradictory source rules block, not silently choose one')
        source(src,[{'id':'other','kind':'text','slot':'spec','name':'Story','text':'Other context'}]);imp(mut(lambda s:s['coverage'][0].update(**{'from':'Story'})));blocked('evidence.anchor');pass_('duplicate source names require source ID')
        source(src);imp(base);p.evaluate("G.items[0].src[0].text+='\\nDuplicate request must be rejected.'");p.locator('#g6Accept').click();blocked('evidence.anchor');pass_('source change invalidates stale acceptance')
        source(src);raw=json.dumps(base);imp(raw.replace('"version": 1','"version": 1, "version": 2'));assert not p.locator('#g6Accept').is_visible() and 'Duplicate' in p.locator('#g6RepairArea').inner_text();pass_('duplicate root key rejected')
        source(src);imp('```json\n'+raw.replace('"id": "c1"','"id": "c1", "\\u0069d": "c2"')+'\n```');assert not p.locator('#g6Accept').is_visible();pass_('duplicate escaped nested key in fenced JSON rejected')
        source(src);imp(raw.replace('"version": 1','"version": 1, "__proto__": {}'));assert not p.locator('#g6Accept').is_visible();pass_('unsafe property rejected')
        source(src);imp(base);assert p.locator('#g6Accept').is_visible();pass_('ordinary JSON restored after invalid import')
        before=base;after=mut(lambda s:(s['cases'][0]['matrix'].pop('last'),s['cases'][1]['matrix'].update(last='x')))
        r=p.evaluate("""([b,a])=>{const prev=gCheckAnswer(G.items,JSON.stringify(b)).norm;const r=gCheckAnswer(G.items,JSON.stringify(a),prev);return {ok:r.ok,codes:r.f.map(f=>f.code)}}""",[before,after]);assert not r['ok'] and 'repair.tcm' in r['codes'],r;pass_('connected AI review uses same TCM preservation policy')
        after=mut(lambda s:(s['cases'].pop(),s['coverage'][0].update(cases=['c1'])))
        r=p.evaluate("""([b,a])=>{const prev=gCheckAnswer(G.items,JSON.stringify(b)).norm;const r=gCheckAnswer(G.items,JSON.stringify(a),prev);return {ok:r.ok,codes:r.f.map(f=>f.code)}}""",[before,after]);assert not r['ok'] and 'repair.lost' in r['codes'],r;pass_('bulk review cannot silently remove original case')

        assert p.evaluate(r'''()=>aqStrictJson('{"x":"literal \\" braces }", "nested":[{"x":1},{"x":2}]}').nested.length===2''');pass_('same property in different objects and escaped literals accepted')
        with p.expect_download() as dl:p.locator('#g6AuditMetadata').click()
        audit=json.loads(dl.value.path().read_text());assert audit['stories'][0]['caseCount']==2 and audit['stories'][0]['businessVerified'] is False and src not in json.dumps(audit);pass_('session report contains metrics without source content or false certification')
        p.evaluate("()=>{window.oldSave=browserSave;browserSave=()=>window.downloaded++;window.downloaded=0;}")
        p.evaluate("window.originalConfirm=window.confirm;window.confirm=()=>false;aqDownload('repair.txt','client_secret='+ 'a'.repeat(24))");assert p.evaluate('window.downloaded')==0,p.evaluate("({n:window.downloaded,k:aqSensitiveKinds('client_secret='+ 'a'.repeat(24)),fn:aqDownload.toString()})");pass_('sensitive prompt download cancellation honored')
        p.evaluate("window.confirm=()=>true;aqDownload('repair.txt','client_secret='+ 'a'.repeat(24));window.confirm=window.originalConfirm");assert p.evaluate('window.downloaded')==1;pass_('explicit authorized download allowed')
        p.evaluate('browserSave=window.oldSave');p.set_viewport_size({'width':390,'height':844});p.locator('#langTh').click();assert p.evaluate('document.documentElement.scrollWidth<=innerWidth+1');pass_('Thai mobile layout')
        assert not errors,errors;print(f'{n}/{n} passed; 0 uncaught browser errors',flush=True);b.close()
if __name__=='__main__':main()
