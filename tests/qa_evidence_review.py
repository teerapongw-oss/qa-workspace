#!/usr/bin/env python3
"""Synthetic source-backed checks, single-file repair, diff and front-end safety."""
import copy, json, os, shutil
from playwright.sync_api import sync_playwright
from qa_ai_quality_gate import setup, report
from qa_ai_repair_loop import fixture

def main():
    n=0
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        browser=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}))
        p=browser.new_page(viewport={'width':1280,'height':900},accept_downloads=True)
        errors=[];p.on('pageerror',lambda e:errors.append(str(e)));setup(p)
        src='AC-1 Invalid request must be rejected.\nAC-2 Verify persisted data.\nDuplicate request must be rejected.'
        p.evaluate('''src=>{const it=G.items[0];it.src[0].text=src;G.p1=gBuildPack1([it]);renderStep6()}''',src)
        base=fixture();st=base['stories'][0];c=st['cases'][0]
        c['expected'][0]='[CP1] Invalid request is rejected'
        c['expected'][1]='[CP2] DB: Verify persisted'
        c['expected'][2]='[CP3] Redis: Verify key'
        c['expected'][3]='[CP4] Log: Verify record'
        c['expected'][4]='[CP5] Duplicate request is rejected'
        c['matrix']['second']='x2';c['matrix']['third']='x3'
        st['matrix']['groups'][0]['params'][0]['values'][1]['label']='DB'
        st['matrix']['groups'][0]['params'][0]['values'][2]['label']='Redis'
        st['coverage']=[{'item':f'S1:L{i} — {q}','from':'Story','cases':['c1']} for i,q in enumerate(src.splitlines(),1)]
        def fresh():
            p.evaluate('''()=>{AQ.retained.clear();AQ.first.clear();AQ.records.clear();AQ.history.clear();G.f1=[];G.c1=null;G.raw1='';renderStep6()}''')
        def imp(raw):
            p.locator('#g6File1').set_input_files({'name':'answer.json','mimeType':'application/json','buffer':json.dumps(raw).encode()});p.wait_for_function('!G.firstReading')
        def codes():return p.evaluate('G.f1.map(f=>f.code)')
        def test(name, fn):
            nonlocal n
            fn();n+=1;print('PASS',name,flush=True)
        def block(mut,code):
            fresh();x=copy.deepcopy(base);mut(x['stories'][0]);imp(x);assert code in codes(),codes();assert not p.locator('#g6Accept').is_visible()
        test('source anchors derived from original lines and embedded in prompt',lambda: (assert_true(p.evaluate("aqAnchors(G.items[0]).length===3 && G.p1.includes('S1:L3')"))))
        fresh();imp(base);test('valid answer, 10 checkpoints, explicit DB/Redis mapping and coverage',lambda:assert_true(p.locator('#g6Accept').is_visible()))
        test('first-answer missing explicit requirement',lambda:block(lambda s:s['coverage'].pop(2),'evidence.anchor'))
        test('first-answer contradictory expected result',lambda:block(lambda s:s['cases'][0]['expected'].__setitem__(0,'[CP1] Invalid request is accepted'),'evidence.outcome'))
        test('first-answer wrong source reference',lambda:block(lambda s:s['coverage'][0].update({'from':'Unrelated file'}),'evidence.anchor'))
        test('blank coverage source',lambda:block(lambda s:s['coverage'][0].update({'from':''}),'evidence.source'))
        test('anchor prefix collision L1 versus L10',lambda:block(lambda s:s['coverage'][0].update(item='S1:L10'),'evidence.anchor'))
        test('TCM x2 references explicitly labelled Redis instead of DB',lambda:block(lambda s:s['cases'][0]['matrix'].update(second='x3'),'evidence.tcm'))
        with p.expect_download() as d:p.locator('#g6DownloadFix').click()
        prompt=d.value.path().read_text();test('repair file has original sources, case and exact finding',lambda:assert_true(all(x in prompt for x in ['S1:L1','second=x3','CP3','PREVIOUS ANSWER','FULL corrected answer.json'])))
        fresh();imp(base);x=copy.deepcopy(base);x['stories'][0]['matrix']['groups'][0]['params'][0]['values'][0]['label']='Changed meaning';imp(x)
        test('repair cannot rename TCM definition silently',lambda:assert_true('repair.tcm' in codes() and not p.locator('#g6Accept').is_visible()))
        fresh();imp(base);x=copy.deepcopy(base);x['stories'][0]['cases'][0]['description']='Changed description';x['stories'][0]['cases'][0]['preconditionData']=['Updated data'];x['stories'][0]['coverage'][0]['item']+=' revised';imp(x)
        test('full content diff exposes description, data and coverage changes',lambda:assert_true(p.locator('.aq-version').count()==1 and all(k in p.locator('.aq-version').text_content() for k in ['description','preconditionData','coverage','Changed description'])))
        p.locator('.aq-version > summary').click();p.get_by_role('searchbox',name='Search changes').fill('preconditionData');test('diff search filters actual change list',lambda:assert_true(p.locator('.aq-version .aq-finding').count()==1))
        # Unlabelled technical prose is not incorrectly rejected by a keyword heuristic.
        fresh();x=copy.deepcopy(base);x['stories'][0]['cases'][0]['expected'][1]='[CP2] Verify response after Redis operation';imp(x)
        test('ambiguous location remains human-reviewable',lambda:assert_true('evidence.tcm' not in codes() and 'NOT verified' in p.locator('#g6ValidationStatus').inner_text()))
        fresh();imp(base);r=report(p,'first');r['requirements'][0]['quote']=src.splitlines()[0]
        result=p.evaluate('''o=>{const s=aqSnapshot('PPS-24515','first'),r=aqRemember(s);return {ok:aqImport(s,r,JSON.stringify(o)),err:r.error}}''',r)
        test('independent report cannot omit known explicit source anchors',lambda:assert_true(not result['ok'] and 'omitted source anchor' in result['err']))
        fresh();imp(base);r=report(p,'first');r['requirements']=[{'id':f'R{i}','sourceId':'S1','quote':q,'rule':q,'status':'covered','caseIds':['c1']} for i,q in enumerate(src.splitlines(),1)];result=p.evaluate('''o=>{const s=aqSnapshot('PPS-24515','first'),r=aqRemember(s);return aqImport(s,r,JSON.stringify(o))}''',r)
        test('independent report with source evidence accepted (human review still required)',lambda:assert_true(result))
        p.evaluate("G.items[0].notes=[{k:'attfail',name:'missing.pdf'}]")
        test('unresolved source retrieval blocks strict review',lambda:assert_true(p.evaluate("(()=>{const s=aqSnapshot('PPS-24515','first');return aqMetrics(s,aqRemember(s)).blockers.some(b=>b.includes('Source retrieval incomplete'))})()")))
        p.evaluate('G.items[0].notes=[]');fresh();x=copy.deepcopy(base);x['stories'][0]['coverage']=[];imp(x)
        p.get_by_role('searchbox',name='Search findings').fill('S1:L3');test('findings search exposes exact anchor',lambda:assert_true(p.locator('#g6f1 li').count()==1))
        p.get_by_role('combobox',name='Finding severity').select_option('warn');test('severity filter works',lambda:assert_true(p.locator('#g6f1 li').count()==0))
        p.evaluate("Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:t=>{window.copied=t;return Promise.resolve()}}})")
        p.once('dialog',lambda d:d.dismiss());p.evaluate("gCopy('github_pat_'+ 'A'.repeat(40),'g6m1c')")
        test('possible credential copy cancelled without exposing value',lambda:assert_true(p.evaluate('window.copied===undefined')))
        test('ordinary placeholder not flagged as credential',lambda:assert_true(p.evaluate("aqSensitiveKinds('<API_KEY> test data').length===0")))
        test('Thai explicit outcome mapping',lambda:assert_true(p.evaluate("aqRuleOutcome('คำขอที่ไม่ถูกต้องต้องถูกปฏิเสธ').outcome==='rejected' && aqRuleOutcome('[CP1] คำขอที่ไม่ถูกต้องได้รับการยอมรับ').outcome==='accepted'")))
        test('placeholder expected without BA question',lambda:block(lambda s:s['cases'][0]['expected'].__setitem__(0,'[CP1] Verify <unknown result>'),'evidence.question'))
        p.set_viewport_size({'width':390,'height':844});p.locator('#langTh').click();test('Thai mobile layout and keyboard-focusable search',lambda:assert_true(p.evaluate('document.documentElement.scrollWidth<=innerWidth+1') and p.get_by_role('searchbox',name='ค้นหาข้อผิดพลาด').is_visible()))
        assert not errors,errors;browser.close()
    print(f'{n}/{n} scenario groups passed; 0 uncaught browser errors',flush=True)

def assert_true(value):
    assert value, value

if __name__=='__main__':main()
