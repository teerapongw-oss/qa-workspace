#!/usr/bin/env python3
"""One-file generation/repair workflow; actual front-end controls, no AI/network."""
import copy, io, json, os, shutil
from playwright.sync_api import sync_playwright
from openpyxl import load_workbook
from qa_ai_quality_gate import setup

def fixture():
    case={'id':'c1','description':'Reverse payment and inspect every checkpoint','preconditionData':['Existing transaction'],'steps':[f'[CP{i}] Check log' for i in range(1,11)],'expected':[f'[CP{i}] Verify recorded' for i in range(1,11)],'priority':'High','positiveNegative':'P','validateVerify':'Verify','errorHandling':'N','source':'Story','inferred':False,'baComment':'','matrix':{'first':'x1','second':'x2','third':'x3','last':'x10','shared':'x1,x3'}}
    other=copy.deepcopy(case);other.update(id='c2',description='Second scenario',steps=['[CP1] Check DB'],expected=['[CP1] Verify persisted'],matrix={'first':'x'})
    st={'key':'PPS-24515','mode':'tech','cases':[case,other],'understanding':{'change':'Reverse payment','flow':[],'rules':[],'risks':[],'questions':[]},'coverage':[{'item':'Reverse payment','from':'Story','cases':['c1','c2']}],'matrix':{'groups':[{'id':'g1','title':'Business Rule','params':[{'name':'Outcome','values':[{'key':k,'label':k} for k in case['matrix']]}]}]}}
    return {'version':1,'language':'en','stories':[st]}

def main():
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'); b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {})); p=b.new_page(accept_downloads=True,viewport={'width':1280,'height':900}); errors=[]; p.on('pageerror',lambda e:errors.append(e.stack or str(e)));setup(p);p.set_default_timeout(10000)
        # Actual generation request: source >2,000 chars should NOT require summary.md in manual mode.
        p.evaluate("""async()=>{const it=G.items[0];it.src[0].text+=' Full original evidence. '.repeat(120)+'END-OF-ORIGINAL-SOURCE';G.sum.set(gSumKey(it.src[0]),{sumtext:'OLD CACHED SUMMARY',cut:false});G.stage='setup';await gStart();}""")
        assert p.evaluate("G.stage==='p1' && G.p1.includes('END-OF-ORIGINAL-SOURCE') && !G.p1.includes('OLD CACHED SUMMARY')")
        assert p.locator('#g6drop0').count()==0 and p.locator('#g6drop1').count()==1 and p.locator('#g6drop2').count()==0
        with p.expect_download() as dl:p.locator('#g6Copy1File').click()
        assert 'END-OF-ORIGINAL-SOURCE' in dl.value.path().read_text();print('PASS manual long original source -> single answer.json, downloadable prompt, cached summary not substituted',flush=True)
        raw=fixture()
        def imp(x,name='answer.json'):
            data=json.dumps(x).encode() if not isinstance(x,bytes) else x
            p.locator('#g6File1').set_input_files({'name':name,'mimeType':'application/json','buffer':data});p.wait_for_function('!G.firstReading')
        def fail(code=None):
            assert p.locator('#g6Accept').count()==0
            assert p.locator('#g6DownloadFix').is_visible()
            if code:assert code in p.evaluate('G.f1.map(x=>x.code)'),p.evaluate('G.f1')
        def ok():
            assert p.locator('#g6Accept').is_visible()
            assert p.locator('#g6drop2').count()==0
            assert 'PASS' in p.locator('#g6ValidationStatus').inner_text()
        x=copy.deepcopy(raw);x['stories'][0]['cases'][0]['expected'].pop(2);imp(x);fail('cp.missing');assert 'FAIL' in p.locator('#g6ValidationStatus').inner_text()
        with p.expect_download() as dl:p.locator('#g6DownloadFix').click()
        prompt=dl.value.path().read_text();assert all(a in prompt for a in ['CP3','c1','x10','END-OF-ORIGINAL-SOURCE','PREVIOUS ANSWER','FULL corrected answer.json']);print('PASS invalid CP upload fails, repair prompt includes exact finding + original source + full answer',flush=True)
        # Clipboard permission unavailable: fallback must display exact prompt, not claim it was copied.
        p.evaluate("Object.defineProperty(navigator,'clipboard',{configurable:true,value:{writeText:()=>Promise.reject(new Error('denied'))}})")
        p.locator('#g6CopyFix').click();p.wait_for_selector('#g6RepairFallback');assert p.locator('#g6RepairFallback').input_value()==prompt;print('PASS clipboard denied -> visible selectable complete repair prompt',flush=True)
        imp(raw);ok();print('PASS corrected answer.json reimported in the original box, no mandatory review file',flush=True)
        x=copy.deepcopy(raw);x['stories'][0]['cases'].pop();x['stories'][0]['coverage'][0]['cases']=['c1'];imp(x);fail('repair.lost');print('PASS silent loss of prior case is blocked even if coverage links were changed',flush=True)
        x=copy.deepcopy(raw);c=x['stories'][0]['cases'][0];c['steps'].pop();c['expected'].pop();c['matrix']['last']='x9';imp(x);fail('repair.cp');print('PASS silently shortened paired checkpoint list is blocked',flush=True)
        imp(raw);ok()
        x=copy.deepcopy(raw);x['stories'][0]['coverage']=[];imp(x);fail('cov.none');print('PASS empty coverage fails even with valid JSON and cases',flush=True)
        x=copy.deepcopy(raw);x['stories'][0]['coverage'][0]['cases'].append('ghost');imp(x);fail('cov.dangling');print('PASS dangling coverage link rejected',flush=True)
        x=copy.deepcopy(raw);x['stories'][0].pop('understanding');imp(x);fail('und.none');print('PASS missing understanding fails',flush=True)
        x=copy.deepcopy(raw);x['stories'][0]['cases'][0]['matrix'].pop('last');imp(x);fail('matrix.uncovered');print('PASS entirely uncovered TCM column triggers repair',flush=True)
        imp(raw);ok();imp(b'',name='empty.json');fail();assert 'empty' in p.locator('#g6RepairArea').inner_text().lower();print('PASS empty replacement clears prior PASS and presents repair',flush=True)
        imp(raw);ok();imp(b'bad',name='answer.xlsx');fail();assert 'Unsupported' in p.locator('#g6RepairArea').inner_text();print('PASS unsupported replacement clears prior PASS',flush=True)
        imp(raw);ok();p.evaluate("G.items[0].src.push({id:'missing-pdf',name:'spec.pdf',kind:'pdf',slot:'spec',text:''});G.p1=gBuildPack1(G.items);G.raw1=JSON.stringify(gToJson(G.c1));gCheck1();");fail('cov.src');assert 'spec.pdf' in p.locator('#g6body').inner_text();print('PASS unreadable/missing source clearly flagged with coverage finding',flush=True)
        p.evaluate("G.items[0].src.pop();G.p1=gBuildPack1(G.items);renderStep6();");imp(raw);ok()
        # Responsive manual repair panel and language switching.
        p.set_viewport_size({'width':390,'height':844});p.wait_for_timeout(100);assert p.evaluate('document.documentElement.scrollWidth <= innerWidth+1'),p.evaluate('({width:document.documentElement.scrollWidth,inner:innerWidth})');assert p.locator('#g6DownloadFix').is_visible();p.locator('#langTh').click();assert 'ผ่าน' in p.locator('#g6ValidationStatus').inner_text(),(p.locator('#g6ValidationStatus').inner_text(),p.evaluate('LANG'),errors);p.locator('#langEn').click();print('PASS mobile 390px layout and Thai/English validation status',flush=True)
        p.set_viewport_size({'width':1280,'height':900});p.locator('#g6Accept').click();p.locator('#g6LocalExport').click();assert 'tick' in p.locator('#s6msg').inner_text().lower();print('PASS local export requires human approval',flush=True)
        p.locator('#g6Approve').check();p.locator('#g6fname').fill('repair-loop.xlsx')
        with p.expect_download() as dl:p.locator('#g6LocalExport').click()
        w=load_workbook(io.BytesIO(dl.value.path().read_bytes()),data_only=True);values=[c.value for sh in w for row in sh for c in row if c.value is not None];assert all(m in values for m in ['x1','x2','x3','x10','x1,x3']);assert any('[CP10]' in str(v) for v in values);assert all('TC_PPS-24515_0'+str(i) in values for i in [1,2]);assert any('AI CONTENT NOT INDEPENDENTLY VALIDATED' in str(v) for v in values),[v for v in values if 'REVIEW' in str(v)];print('PASS one-file human-reviewed Excel download contains both cases, CP10, all TCM marks, explicit validation label',flush=True)
        assert not errors,errors;print('PASS zero uncaught browser errors',flush=True);b.close()
if __name__=='__main__':main()
