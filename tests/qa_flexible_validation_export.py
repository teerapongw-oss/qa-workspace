#!/usr/bin/env python3
"""Browser tests for draft-only export; real XLSX contents and repair state."""
import copy, json, os, shutil, io
from playwright.sync_api import sync_playwright
from openpyxl import load_workbook
from qa_ai_quality_gate import setup, report
from qa_ai_repair_loop import fixture

def main():
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}))
        p=b.new_page(accept_downloads=True); errors=[];p.on('pageerror',lambda e:errors.append(str(e)));setup(p)
        raw=fixture()
        def load(x):
            p.evaluate('''raw=>{AQ.records.clear();AQ.retained.clear();AQ.first.clear();AQ.history.clear();G.done.clear();G.stage='p1';G.raw1=raw;gCheck1()}''',x if isinstance(x,str) else json.dumps(x))
        def check(name,condition):
            assert condition,name;print('PASS '+name,flush=True)
        def download(selector):
            with p.expect_download(timeout=10000) as d:p.locator(selector).click()
            return d.value.suggested_filename,load_workbook(io.BytesIO(d.value.path().read_bytes()))
        load(raw);check('valid answer offers approved review and draft',p.locator('#g6Accept').is_visible() and p.locator('#g6FirstDraft').is_enabled())
        x=copy.deepcopy(raw);x['stories'][0]['cases'][0]['expected'][0]='[CP1] Verify rejected with 987654321';load(x)
        check('unsupported expected value blocks approved review, not draft',not p.locator('#g6Accept').is_visible() and p.locator('#g6FirstDraft').is_enabled())
        before=p.evaluate('JSON.stringify([G.stage,G.c1,G.f1,G.approved,G.done.size])')
        name,w=download('#g6FirstDraft');check('draft labelled filename and validation worksheet',name.startswith('DRAFT-NOT-VALIDATED-') and 'Validation findings' in w.sheetnames)
        rows=list(w['Validation findings'].values);check('validation finding and case ID preserved',any('num.unknown' in row and row[2]=='TC_PPS-24515_01' for row in rows))
        vals=[str(c.value) for row in w['PPS-24515'] for c in row if c.value is not None]
        check('draft preserves expected and visible per-case draft marking',any('987654321' in v for v in vals) and any('DRAFT — NOT VALIDATED' in v for v in vals))
        check('draft does not accept or mutate current candidate',before==p.evaluate('JSON.stringify([G.stage,G.c1,G.f1,G.approved,G.done.size])'))
        for title,fn in [('checkpoint mismatch',lambda st:st['cases'][0]['expected'].pop()),('duplicate ID',lambda st:st['cases'].append(copy.deepcopy(st['cases'][0]))),('empty cases',lambda st:st.update(cases=[])),('wrong Story',lambda st:st.update(key='BAD-999')),('invalid TCM key',lambda st:st['cases'][0]['matrix'].update(unknown='x1'))]:
            x=copy.deepcopy(raw);fn(x['stories'][0]);load(x);check(title+' blocks draft',p.locator('#g6FirstDraft').is_disabled())
        load('{broken');check('malformed JSON cannot export draft',p.locator('#g6FirstDraft').count()==0)
        load(raw);x=copy.deepcopy(raw);x['stories'][0]['coverage']=[]
        p.locator('#g6File1').set_input_files({'name':'answer.json','mimeType':'application/json','buffer':json.dumps(x).encode()});p.wait_for_function('!G.firstReading')
        check('actual import with missing coverage permits draft',p.locator('#g6FirstDraft').is_enabled() and not p.locator('#g6Accept').is_visible())
        _,w=download('#g6FirstDraft');check('missing coverage is recorded',any('cov.none' in row for row in w['Validation findings'].values))
        load(raw);p.locator('#g6Accept').click();p.locator('#g6AdvancedExport').evaluate('(e)=>e.open=true');p.locator('#g6fname').fill('qa-draft.xlsx');p.on('dialog',lambda d:d.accept());name,w=download('#g6DraftExport');check('final draft export without approval',name.startswith('DRAFT-NOT-VALIDATED-') and 'Validation findings' in w.sheetnames and not p.locator('#g6Approve').is_checked())
        p.locator('#g6LocalExport').click();check('approved export still requires human approval','tick the box' in p.locator('#s6msg').inner_text())
        r=report(p);r['caseReviews'][0]['checkpoints'][0]['status']='incorrect';r['findings']=[{'id':'F1','type':'CHECKPOINT_MISMATCH','severity':'high','caseIds':['c1'],'requirementIds':['R1'],'sourceId':'S1','quote':r['requirements'][0]['quote'],'message':'Correct CP1 expected result','action':'UPDATE_CASE','question':''}]
        assert p.evaluate('o=>{const s=aqSnapshot(\'PPS-24515\'),r=aqRemember(s);return aqImport(s,r,JSON.stringify(o))}',r)
        p.evaluate('renderStep6()');p.locator('#g6Approve').check();p.locator('#g6LocalExport').click();check('independent mismatch still blocks approved export','Web validation blocked export' in p.locator('#s6msg').inner_text())
        p.locator('#g6fname').fill('qa-draft.xlsx');p.locator('#g6AdvancedExport').evaluate('(e)=>e.open=true');_,w=download('#g6DraftExport');check('independent finding preserved in draft',any('Correct CP1 expected result' in row for row in w['Validation findings'].values))
        check('no browser errors',not errors);b.close()
if __name__=='__main__':main()
