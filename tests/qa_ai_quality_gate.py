#!/usr/bin/env python3
"""Synthetic browser regression for first-answer checkpoints, TCM and evidence gate."""
import copy, json, os, shutil, io
from pathlib import Path
from playwright.sync_api import sync_playwright
from openpyxl import load_workbook
ROOT=Path(__file__).resolve().parents[1]

def setup(p):
    p.evaluate("""()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}""")
    p.set_content((ROOT/'index.html').read_text(),wait_until='domcontentloaded'); p.wait_for_selector('#q2HomeTitle')
    p.locator('.q2-task[data-job=ai]').click()
    p.evaluate('''()=>{S.blocks=[{name:'Sprint',rows:[{key:'PPS-24515',summary:'Synthetic reverse test',epic:'',status:'Open',inc:true}]}]; S.source='manual';G.manual=true;G.lang='en'; S.tt='api';gSync();const it=G.items[0];it.gathered=true;it.mode='tech';it.src=[{id:'source-1',kind:'text',slot:'story',name:'Story',text:'Send invalid request. Verify rejected. Send valid request. Verify accepted. Check DB. Verify persisted. Check log. Verify recorded.'}];G.stage='p1';G.p1=gBuildPack1([it]);stepState(6,'on');renderStep6();}''')

def report(p, stage='final'):
    return p.evaluate('''stage=>{const s=aqSnapshot('PPS-24515',stage),r=aqRemember(s), o=aqSchema(s,r),src=s.payload.sources[0];const e={status:'verified',sourceId:src.id,quote:src.text,reason:'Synthetic test fixture review'};o.requirements=[{id:'R1',sourceId:src.id,quote:src.text,rule:'Fixture rule',status:'covered',caseIds:s.payload.story.cases.map(c=>c.id)}];for(const v of o.caseReviews){for(const d of AQ_DIMS)v.checks[d]={...e};v.checkpoints=v.checkpoints.map(x=>({...x,...e}));v.matrixMarks=v.matrixMarks.map(x=>({...x,...e}));}o.findings=[];return o;}''',stage)

def main():
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium');b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}));p=b.new_page(accept_downloads=True,viewport={'width':1280,'height':900});errors=[];p.on('pageerror',lambda e:errors.append(str(e)));setup(p)
        case={'id':'c1','description':'Reverse payment','preconditionData':[],'steps':['[CP1] Send invalid request','[CP2] Send valid request','[CP3] Check DB','[CP4] Check log'],'expected':['[CP1] Verify rejected','[CP2] Verify accepted','[CP3] Verify persisted','[CP4] Verify recorded'],'priority':'High','positiveNegative':'P','validateVerify':'Verify','errorHandling':'N','source':'Story','inferred':False,'baComment':'','matrix':{'invalid':'x1','valid':'x2','persisted':'x3','recorded':'x4','shared':'x1,x3'}}
        st={'key':'PPS-24515','mode':'tech','cases':[case],'understanding':{'change':'Reverse payment','flow':[],'rules':[],'risks':[],'questions':[]},'coverage':[{'item':'Reverse payment','from':'Story','cases':['c1']}],'matrix':{'groups':[{'id':'g1','title':'Business Rule','params':[{'name':'Outcome','values':[{'key':k,'label':k} for k in case['matrix']]}]}]}}
        raw={'version':1,'language':'en','stories':[st]}
        def checks(x):return p.evaluate('''raw=>{const r=gCheckAnswer(gBatches()[G.bi],raw);return {ok:r.ok,codes:(r.f||[]).filter(x=>x.lvl==='err').map(x=>x.code),findings:r.f};}''',json.dumps(x))
        def mutate(fn):
            x=copy.deepcopy(raw);fn(x['stories'][0]['cases'][0]);return x
        assert checks(raw)['ok'],checks(raw);print('PASS valid CP1–4, x1–4, x1,x3',flush=True)
        for name,fn,code in [
            ('missing expected',lambda c:c['expected'].pop(2),'cp.missing'),('missing step',lambda c:c['steps'].pop(1),'cp.missing'),('duplicate CP',lambda c:c['steps'].__setitem__(2,'[CP2] Check DB'),'cp.sequence'),('out of order',lambda c:c['expected'].reverse(),'cp.sequence'),('unlabelled',lambda c:c['steps'].__setitem__(1,'Send valid request'),'cp.format'),('empty CP',lambda c:c['expected'].__setitem__(2,'[CP3]'),'cp.format'),('two CP one line',lambda c:c['steps'].__setitem__(1,'[CP2] action [CP3] another'),'cp.format'),('orphan x5',lambda c:c['matrix'].update(recorded='x5'),'cp.label'),('unnumbered x',lambda c:c['matrix'].update(valid='x'),'cp.ambiguous'),('x0',lambda c:c['matrix'].update(valid='x0'),'matrix.mark'),('duplicate mark',lambda c:c['matrix'].update(valid='x2,x2'),'matrix.mark'),('unknown matrix key',lambda c:c['matrix'].update(unknown='x1'),'matrix.key')]:
            r=checks(mutate(fn));assert not r['ok'] and code in r['codes'],(name,r);print('PASS rejected '+name,flush=True)
        ten=copy.deepcopy(raw);c=ten['stories'][0]['cases'][0];c['steps']=[f'[CP{i}] Check log' for i in range(1,11)];c['expected']=[f'[CP{i}] Verify recorded' for i in range(1,11)];c['matrix']['recorded']='x10';assert checks(ten)['ok'],checks(ten);print('PASS CP10 and x10',flush=True)
        bad=mutate(lambda c:c['expected'].pop(2));p.evaluate('''raw=>{G.raw1=raw;gCheck1();}''',json.dumps(bad));assert p.locator('#g6CopyFix').is_visible();assert p.locator('#g6drop2').count()==0
        with p.expect_download() as dl:p.locator('#g6DownloadFix').click()
        repair=dl.value.path().read_text();assert 'CP3' in repair and 'c1' in repair and 'PREVIOUS ANSWER' in repair and 'ORIGINAL REQUEST' in repair;print('PASS first-answer repair prompt download and blocks review',flush=True)
        p.evaluate('''raw=>{G.raw1=raw;gCheck1();}''',json.dumps(raw));root='#aq-first-PPS-24515';assert p.locator(root).count()==1;assert '4 checkpoints' in p.locator('#g6LocalValidation').inner_text();assert '6 TCM marks' in p.locator('#g6LocalValidation').inner_text()
        p.locator('#g6AdvancedReview > summary').click();r=report(p,'first');
        def imp(x):
            p.locator(root+'-paste').fill(json.dumps(x));p.locator(root+'-import').click()
        x=copy.deepcopy(r);x['caseReviews'][0]['checkpoints'].pop();imp(x);assert 'Incomplete checkpoint review' in p.locator(root).inner_text();assert p.locator(root+'-fix-report').count();print('PASS incomplete AI checkpoint review rejected',flush=True)
        x=copy.deepcopy(r);x['caseReviews'][0]['matrixMarks'].pop();imp(x);assert 'Incomplete TCM mark review' in p.locator(root).inner_text();print('PASS incomplete AI TCM review rejected',flush=True)
        x=copy.deepcopy(r);x['caseReviews'][0]['checkpoints'][0]['quote']='invented quote';imp(x);assert 'Quote not found' in p.locator(root).inner_text();print('PASS fabricated evidence rejected',flush=True)
        x=copy.deepcopy(r);x['caseReviews'][0]['checkpoints'][2]['status']='incorrect';x['findings']=[{'id':'F1','type':'CHECKPOINT_MISMATCH','severity':'high','caseIds':['c1'],'requirementIds':['R1'],'sourceId':'S1','quote':r['requirements'][0]['quote'],'message':'CP3 needs correction','action':'UPDATE_CASE','question':''}];imp(x);assert 'Checkpoint / TCM review incomplete or incorrect' in p.locator(root).inner_text()
        with p.expect_download() as dl:p.locator(root+'-full-repair').click()
        txt=dl.value.path().read_text();assert 'CP3 needs correction' in txt and 'xN' in txt and 'FULL corrected answer.json' in txt;print('PASS semantic findings generate full-answer repair prompt',flush=True)
        imp(r);assert p.locator(root+'-confirm').count()==1;assert p.locator('#g6Accept').is_visible();p.locator('#g6Accept').click();root='#aq-final-PPS-24515';p.locator('#g6Approve').check();p.locator('#g6AdvancedExport').evaluate('(e)=>e.open=true');p.locator('#g6Export').click();assert 'Quality Gate blocked' in p.locator('#s6msg').inner_text();print('PASS final strict export blocked without human evidence confirmation',flush=True);p.locator('#g6AdvancedFinal-PPS-24515 > summary').click()
        r=report(p);p.locator(root+'-paste').fill(json.dumps(r));p.locator(root+'-import').click();p.locator(root+'-confirm').check();p.locator('#g6Approve').check();p.locator('#g6fname').fill('qa-checkpoints.xlsx')
        assert p.evaluate('aqGate()')==[],p.evaluate('aqGate()')
        with p.expect_download(timeout=10000) as dl:p.locator('#g6AdvancedExport').evaluate('(e)=>e.open=true');p.locator('#g6Export').click()
        w=load_workbook(io.BytesIO(dl.value.path().read_bytes()),data_only=True);values=[c.value for sh in w for row in sh for c in row if c.value is not None];assert all(m in values for m in ['x1','x2','x3','x4','x1,x3']),[v for v in values if str(v).startswith('x')];assert any('[CP4]' in str(v) for v in values);print('PASS actual Excel preserves CP4 and every TCM mark',flush=True)
        assert not errors,errors;print('PASS no uncaught browser errors',flush=True);b.close()
if __name__=='__main__':main()
