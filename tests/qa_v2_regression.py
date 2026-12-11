#!/usr/bin/env python3
"""Offline UI and integrity smoke/regression; no real Jira, AI, or company data required."""
import argparse, base64, os, shutil, tempfile
from pathlib import Path
from openpyxl import Workbook
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]

def fixture(path, changed=False):
    w=Workbook();s=w.active;s.title='QA-123';s.append(['Test Case ID','Expected Result','Test Result']);s.append(['TC_001','OK','Passed' if not changed else 'Failed']);s.append(['TC_001',None,'strange']);s.append(['TC_003','OK',' Failed ']);s.append(['\u00a0','Header','Passed']);s['D4']='=#REF!';w.save(path)

def b64(p):return base64.b64encode(p.read_bytes()).decode()
def run(workbook=None):
    with tempfile.TemporaryDirectory() as td,sync_playwright() as pw:
        d=Path(td);a=d/'cases.xlsx';z=d/'changed.xlsx';fixture(a);fixture(z,True)
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium');b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}));pg=b.new_page(viewport={'width':1440,'height':900});errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
        pg.evaluate('''()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}''')
        pg.set_content((ROOT/'index.html').read_text(),wait_until='domcontentloaded');pg.wait_for_selector('#q2HomeTitle')
        assert pg.locator('.q2-task').count()==6 and pg.locator('#gate').is_hidden()
        for job,selector in [('new','#s1'),('ai','#s1'),('update','#updFile'),('sum','#sumFile'),('merge','#mrgFile'),('validate','#q2ValidationFile')]:
            pg.locator('.q2-task[data-job='+job+']').click();assert pg.locator(selector).is_visible(),job;assert pg.locator('#gate').is_hidden();pg.locator('#q2HomeBtn').click()
        print('PASS: all six Home tasks, no forced Jira login, navigation')
        pg.locator('.q2-task[data-job=validate]').click();pg.locator('#q2ValidationFile').set_input_files(str(a));pg.wait_for_function('Q2.validation !== null');r=pg.evaluate('Q2.validation.report');assert r['total']==3 and r['counts']['Passed']==1 and r['counts']['Failed']==1 and r['counts']['Other']==1,r
        codes={x['code'] for x in r['issues']};assert {'duplicate-id','missing-expected','invalid-result','broken-reference'}<=codes,codes
        assert pg.locator('.q2-status-row').count()==10
        with pg.expect_download() as dl:pg.get_by_text('Download findings (CSV)',exact=True).click()
        assert dl.value.suggested_filename=='qa-workbook-validation.csv'
        print('PASS: validation, duplicate ID, missing expected, invalid result, broken formula, counts, CSV')
        result=pg.evaluate('''async ([a,b])=>{const dec=x=>Uint8Array.from(atob(x),c=>c.charCodeAt(0));let detected=false;try{await q2VerifyUpdate(dec(a),dec(b));}catch(e){detected=/Existing test case changed/.test(e.message);}return {same:await q2VerifyUpdate(dec(a),dec(a)),detected};}''',[b64(a),b64(z)]);assert result['same']>0 and result['detected'],result
        print('PASS: existing test case data integrity guard blocks altered results')
        pg.locator('#q2HomeBtn').click();pg.locator('.q2-task[data-job=sum]').click();pg.locator('#sumFile').set_input_files(str(a));pg.wait_for_selector('#btnSum');assert pg.evaluate('S.sumFile.off')=='keep';assert pg.locator('#sumView .q2-advanced').count()==1;assert pg.locator('#sumTbl input[data-k=first],#sumTbl input[data-k=last]').count()==0
        assert pg.evaluate('S.sumFile.info.sheets.find(x=>x.name==="QA-123").cases')==3
        pg.locator('#q2HomeBtn').click();pg.locator('#langTh').click();assert 'วันนี้' in pg.locator('#q2HomeTitle').inner_text();pg.set_viewport_size({'width':390,'height':844});assert pg.evaluate('document.documentElement.scrollWidth <= innerWidth+1');pg.locator('#langEn').click()
        print('PASS: smart summary, preserve unselected sheets default, Thai and mobile home')
        if workbook:
            pg.locator('.q2-task[data-job=validate]').click();pg.locator('#q2ValidationFile').set_input_files(str(workbook));pg.wait_for_function('Q2.validation !== null',timeout=45000);r=pg.evaluate('Q2.validation.report');assert r['total']==697 and len(r['sheets'])==20; by={x['name']:x['cases'] for x in r['sheets']};assert by['ERP_Confirm']==12 and by['Confirm_PPS-24535']==121;print('PASS: local real workbook, 697 cases / 20 sheets')
        assert not errors,errors;b.close()
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--workbook',type=Path);run(ap.parse_args().workbook)
