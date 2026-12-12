#!/usr/bin/env python3
"""Review gating, user-confirmed mapping, reimport and live custom formulas."""
import base64, io, os, shutil, tempfile, subprocess
from pathlib import Path
from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright
from qa_smart_update import sheetparts
ROOT=Path(__file__).resolve().parents[1]
def enc(b):return base64.b64encode(b).decode()
def fixture(rows,name='QA-301'):
    w=Workbook();s=w.active;s.title=name
    for row in rows:s.append(row)
    q=w.create_sheet('Original notes');q['A1']='Keep';q['B1']='=1+2';q.sheet_state='hidden'
    f=io.BytesIO();w.save(f);return f.getvalue()
JS='''async ({data,confirm=false,choice=null})=>{const src=Uint8Array.from(atob(data),c=>c.charCodeAt(0)),i=await readExisting(src);const meta={app:'qa-workspace',v:1,fid:'review',project:{key:'QA',name:'Test'},mode:'sprint',scope:[],stories:Object.fromEntries([...i.stories].map(([k,v])=>[k,{s:v.title,g:null}])),excluded:[],gone:[],smartReviewed:confirm};if(choice)meta.smartMappings=[choice];if(i.meta)Object.assign(meta,{smartMappings:i.meta.smartMappings});meta.stories['QA-999999']={s:'New story'};try{const o=await applyUpdate(i,{date:'11/12/2026',pad:2,changed:[],added:[{name:'Sprint 1',rows:[{key:'QA-999999',summary:'New story'}]}],meta});return {review:i.smart.review,report:o.report,bytes:Array.from(o.bytes)};}catch(e){return {error:e.code||e.message,review:i.smart.review};}}'''
def status_row(data, name):
    w=load_workbook(io.BytesIO(data),data_only=True);s=w['QA Jira Summary'];row=next((x for x in s.iter_rows(values_only=True) if x[0]==name),None);w.close();return (row[12],row[13]) if row else (0,0)
with sync_playwright() as pw, tempfile.TemporaryDirectory() as d:
    exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium');b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}));p=b.new_page();errors=[];p.on('pageerror',lambda e:errors.append(str(e)))
    p.evaluate('''()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}''');p.set_content((ROOT/'index.html').read_text(),wait_until='domcontentloaded');p.wait_for_selector('#q2HomeTitle')
    src=fixture([['ID','Status'],['R-01','Passed'],['R-02','Failed']]);r=p.evaluate(JS,{'data':enc(src)});assert r['error']=='smart_review' and len(r['review'])==1 and r['review'][0]['candidates'],r
    print('PASS: ambiguous ID / Status is blocked until review',flush=True)
    excluded=p.evaluate(JS,{'data':enc(src),'confirm':True});out=bytes(excluded['bytes']);assert status_row(out,'QA-301')==(0,0);assert all(sheetparts(out)[k]==v for k,v in sheetparts(src).items());assert excluded['report']['cases']==1
    print('PASS: confirmed exclusion preserves source and reports only new story',flush=True)
    p.locator('.q2-task[data-job=update]').click();p.locator('#updFile').set_input_files({'name':'ambiguous.xlsx','mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':src});p.wait_for_function('S.upd && S.upd.info.smart');sel=p.get_by_label('Confirm mapping for QA-301',exact=True);assert sel.count()==1;sel.select_option('1');p.wait_for_function('S.upd.info.smart.review.length===0');assert p.evaluate('S.upd.info.smart.sheets[0].cases')==2
    choice=p.evaluate('S.upd.info.smart.choices[0]');assert choice['name']=='QA-301';assert p.evaluate('S.upd.info.smart.links.has("QA-301")')
    # Verify actual UI export with Jira fixture selection and saved mapping carried into the workbook.
    p.evaluate("""()=>{S.project={key:'QA',name:'Demo'};S.source='jira';S.mode='sprint';S.blocks=[{name:'Sprint 1',scope:{id:'1',name:'Sprint 1'},rows:[{key:'QA-301',summary:'Existing',jsum:'Existing',epic:'',status:'Open',inc:true},{key:'QA-999999',summary:'New',jsum:'New',epic:'',status:'Open',inc:true}]}];annotate();renderBlocks();window.showSaveFilePicker=undefined;S.dl=null;}""")
    with p.expect_download(timeout=20000) as dl:p.evaluate('buildUpdate()')
    out=dl.value.path().read_bytes();assert status_row(out,'QA-301')==(2,1);assert all(sheetparts(out)[k]==v for k,v in sheetparts(src).items());assert p.evaluate('S.upd.info.smart.choices.length')==1
    print('PASS: UI confirmed column pair, exported correct counts and preserved original sheets',flush=True)
    r=p.evaluate(JS,{'data':enc(out)});assert r['report']['sheets']==0 and r['report']['cases']==3;assert status_row(bytes(r['bytes']),'QA-301')==(2,1)
    print('PASS: saved mapping is reused on repeat update without duplicate story',flush=True)
    w=load_workbook(io.BytesIO(out));w['QA-301']['A3']='R-03';buf=io.BytesIO();w.save(buf);w.close();r=p.evaluate(JS,{'data':enc(buf.getvalue())});assert r['error']=='smart_review' and 'Saved mapping' in r['review'][0]['reason'],r
    print('PASS: changed ID evidence invalidates saved mapping and blocks export',flush=True)
    # Side-by-side tables are deliberately uncertain, not silently undercounted.
    horizontal=fixture([['Test Case ID','Test Result','Test Case ID','Test Result'],['TC_01','Passed','TC_03','Failed'],['TC_02','Failed','TC_04','Passed']],'QA-302');r=p.evaluate(JS,{'data':enc(horizontal)});assert r['error']=='smart_review',r
    print('PASS: side-by-side ambiguous tables require review',flush=True)
    # Test live Excel formulas after an execution result is edited in a custom, multi-table layout.
    multi=fixture([['Test Case ID','Test Result'],['TC_01','Passed'],['TC_02','Failed'],[],['Test Result','Test Case ID'],['Failed','TC_03'],['Passed','TC_04']],'QA-303');r=p.evaluate(JS,{'data':enc(multi)});out=bytes(r['bytes']);assert status_row(out,'QA-303')==(4,2)
    w=load_workbook(io.BytesIO(out));w['QA-303']['B3']='Passed';w['QA-303']['A6']='Passed';work=Path(d);inp=work/'live.xlsx';w.save(inp);w.close();recalc=work/'recalc';recalc.mkdir();exe=shutil.which('soffice');assert exe
    proc=subprocess.run([exe,'-env:UserInstallation='+(work/'profile').as_uri(),'--headless','--convert-to','xlsx','--outdir',str(recalc),str(inp)],capture_output=True,text=True,timeout=120);assert proc.returncode==0,proc.stderr
    assert status_row((recalc/'live.xlsx').read_bytes(),'QA-303')==(4,4)
    print('PASS: independently recalculated custom table status after edits (4/4 Passed)',flush=True)
    assert not errors,errors;b.close()
