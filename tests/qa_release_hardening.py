#!/usr/bin/env python3
"""Synthetic adversarial ZIP, preservation, usability and privacy regression."""
import base64, io, os, shutil, struct, tempfile, zipfile
from pathlib import Path
from openpyxl import Workbook
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
def encoded(b): return base64.b64encode(b).decode()
def fixture(blank=None, numeric=False):
    w=Workbook();s=w.active;s.title='QA-123';s.append(['Test Case ID','Expected Result','Test Result','Remark']);s.append(['TC_001','OK','Passed',blank]);s.append(['TC_002',None,'unknown']);s.append(['TC_002','OK','Failed']);s['E2']=1 if numeric else '1';b=io.BytesIO();w.save(b);return b.getvalue()
def archive(entries,compression=zipfile.ZIP_STORED):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',compression=compression) as z:
        for n,v in entries:z.writestr(n,v)
    return b.getvalue()
def mutate(data,offset,value):
    b=bytearray(data);p=b.index(b'PK\x01\x02');struct.pack_into('<I',b,p+offset,value);return bytes(b)
def main():
    good=fixture();plain=archive([('one',b'abc')]);compressed=archive([('one',b'A'*4096)],zipfile.ZIP_DEFLATED)
    bad=[(mutate(plain,24,129*1024*1024),'too_big'),(mutate(plain,16,0),'not_xlsx'),(mutate(plain,42,0xffffffff),'not_xlsx'),(mutate(compressed,24,1),'too_big'),(archive([('../escape',b'a')]),'not_xlsx'),(plain[:-5],'not_xlsx')]
    with tempfile.TemporaryDirectory() as d,sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium');browser=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}));p=browser.new_page();errs=[];p.on('pageerror',lambda e:errs.append(str(e)))
        p.evaluate('''()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}''')
        p.set_content((ROOT/'index.html').read_text(),wait_until='domcontentloaded');p.wait_for_selector('#q2HomeTitle')
        p.evaluate('''()=>{window.dec=x=>Uint8Array.from(atob(x),c=>c.charCodeAt(0))}''')
        for data,expected in bad:
            got=p.evaluate('''async x=>{try{await unzip(dec(x));return 'accepted'}catch(e){return e.code||e.name}}''',encoded(data));assert got==expected,(got,expected)
        assert p.evaluate('''async x=>(await openBook(dec(x))).sheets.length''',encoded(good))==1
        print('PASS: 6 adversarial archive cases, valid workbook opens')
        for changed in [fixture('unexpected'),fixture(numeric=True)]:
            r=p.evaluate('''async ([a,b])=>{try{await q2VerifyUpdate(dec(a),dec(b));return false}catch(e){return /Existing test case changed/.test(e.message)}}''',[encoded(good),encoded(changed)]);assert r
        print('PASS: reject blank-to-value and text-to-number mutation')
        r=p.evaluate('''async ([a,b])=>{S.job='sum';const make=(name,data,delay)=>({name,size:100,arrayBuffer:async()=>{await new Promise(r=>setTimeout(r,delay));return dec(data).buffer;}});await Promise.all([pickSumFile(make('old.xlsx',a,100)),pickSumFile(make('new.xlsx',b,0))]);return S.sumFile.name;}''',[encoded(good),encoded(fixture('new'))]);assert r=='new.xlsx',r
        print('PASS: latest Summary upload wins over slow prior upload')
        path=Path(d)/'cases.xlsx';path.write_bytes(good);p.locator('.q2-task[data-job=validate]').click();p.locator('#q2ValidationFile').set_input_files(str(path));p.wait_for_selector('#q3Severity');p.locator('#q3Severity').select_option('error');assert p.locator('#q3FindRows tbody tr').count()==1;p.locator('#q3FindSearch').fill('no match');assert p.locator('#q3FindRows tbody tr').count()==0;p.locator('#q3FindSearch').fill('duplicate');assert p.locator('#q3FindRows tbody tr').count()==1
        p.locator('#q3Portfolio summary').click();p.locator('#q3PortfolioFile').set_input_files(str(path));p.wait_for_selector('#q3PortfolioOutput tbody tr');assert p.locator('#q3PortfolioOutput tbody tr td').nth(1).inner_text()=='3';assert p.locator('#q3PortfolioOutput tbody tr td').nth(4).inner_text()=='66.7%';assert p.locator('#q3PortfolioOutput tbody tr td').nth(5).inner_text()=='50.0%'
        p.locator('#q2HomeBtn').click();p.evaluate("store.set(FILES_KEY,[{fname:'example.xlsx',meta:{fid:'x'}}]);q2RenderHome()");p.get_by_text('Quick start & privacy',exact=True).click();p.once('dialog',lambda x:x.accept());p.locator('#q3ClearHistory').click();assert p.evaluate('filesGet().length')==0
        assert not errs,errs;browser.close();print('PASS: severity/search filter, local portfolio and clear local history')
if __name__=='__main__': main()
