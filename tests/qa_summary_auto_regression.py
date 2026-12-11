#!/usr/bin/env python3
"""Summary auto-row regression. Synthetic fixture by default; --workbook checks an optional local copy.
Requires playwright (Chromium), openpyxl and optionally LibreOffice for real formula recalculation.
No customer data is stored in this repository. Runs the actual browser code, without Jira/network.
"""
import argparse, base64, json, os, re, shutil, subprocess, tempfile
from pathlib import Path
from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
STAT = ['Passed','PwC','Failed','Pending','Blocked','N/A','Deferred','Not Start','Skip']

def fixture(path):
    w=Workbook(); c=w.active; c.title='Confirm_PPS-24535'
    c.append(['External ID','Scenario','Test Result']); c.append([None]); c.append(['\u00a0','Not a case','Passed']); c.append(['PPS-24535','Section','Passed'])
    for i in range(1,122): c.append([f'TCM_Confirm_{i:03d}',f'Scenario {i}','Passed'])
    e=w.create_sheet('ERP_Confirm'); e.append(['External ID','Test Result']); e.append(['PPS-20373 : New ERP System - CONFIRM','Passed'])
    for i in range(1,13): e.append([f'TCM_ERP_{i:03d}','Passed'])
    v=w.create_sheet('Reversal'); v.append(['TCM_Number','Test Scenario','Test Result'])
    for i in range(1,11):
        if i==5: v.append(['STATUS INQUIRY','Section','Passed']); v.append([' \u00a0 ',None,'Passed'])
        v.append([f'TCM_Reversal_{i:03d}','Scenario',STAT[i-1] if i<=9 else 'unmapped*'])
    p=w.create_sheet('Payment'); p.append(['External ID','Payment DB','Test Result']); p.append([None,'Status',None]); p.merge_cells('A1:A2');p.merge_cells('C1:C2');p.append(['TCM_Payment_001','SUCCESS',None]);p.append(['TCM_Payment_002','FAIL',None])
    n=w.create_sheet('Numeric'); n.append(['Test Case No.','Test Result']); n.append([1,'Passed']);n.append([2,None]);n.append(['Notes',None]);
    s=w.create_sheet('Existing Summary'); s.append(['Old summary']); idx=w.create_sheet('Existing Index');idx.append(['Old index'])
    m=w.create_sheet('_qaws_sum');m.sheet_state='veryHidden';m['A1']='qa-workspace-summary v1 (do not edit this sheet)';m['A2']=json.dumps({'app':'qa-workspace','kind':'team-summary','v':1,'summary':'Existing Summary','index':'Existing Index','map':{},'sheets':[{'name':'Confirm_PPS-24535','idCol':1,'resCol':2,'first':2,'on':True},{'name':'ERP_Confirm','idCol':0,'resCol':1,'first':2,'on':True}]})
    w.save(path)

def read_rows(path, name):
    w=load_workbook(path,data_only=True); s=w[name]; rows={}
    for r in range(3,s.max_row+1):
        k=s.cell(r,1).value
        if s.cell(r,2).value=='Total Overview': k='TOTAL'
        if k and isinstance(s.cell(r,13).value,(int,float)):
            rows[k]={'total':s.cell(r,13).value,'other':s.cell(r,23).value,'progress':s.cell(r,3).value,'rate':s.cell(r,4).value,**{x:s.cell(r,14+i).value for i,x in enumerate(STAT)}}
    return rows

def recalc(path, directory):
    exe=shutil.which('soffice')
    if not exe: print('SKIP external formula recalculation: LibreOffice not installed'); return None
    out=directory/'recalc';out.mkdir(exist_ok=True)
    subprocess.run([exe,f'-env:UserInstallation={ (directory / "lo-profile").as_uri() }','--headless','--calc','--convert-to','xlsx','--outdir',str(out),str(path)],check=True,capture_output=True,timeout=120)
    return out/path.name

def run(pg, path, directory, actual=False):
    data=base64.b64encode(path.read_bytes()).decode()
    result=pg.evaluate('''async data => {
      const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0)); const info=await inspectTeamFile(bytes);
      S.sumFile={name:'fixture.xlsx',bytes,info,map:info.map,fname:'fixture.xlsx',off:'keep'};S.job='sum';renderSum();
      const plan=sumPlan();const out=await buildTeamSummary(bytes,plan);const bad=await checkTeamBuild(out.bytes,plan,out.stats);
      return {summary:plan.summary, rows:plan.sheets.map(x=>({name:x.name,first:x.first,id:x.idCol,res:x.resCol,total:x.cv.total,counts:x.cv.counts,other:x.cv.other})),bad,bytes:Array.from(out.bytes)};
    }''',data)
    assert not result['bad'],result['bad']; assert pg.locator('#sumTbl input[data-k=first], #sumTbl input[data-k=last]').count()==0
    rows={x['name']:x for x in result['rows']}; assert rows['Confirm_PPS-24535']['total']==121 and rows['ERP_Confirm']['total']==12
    assert rows['Confirm_PPS-24535']['id']==0
    out=directory/('actual.xlsx' if actual else 'synthetic.xlsx');out.write_bytes(bytes(result['bytes']))
    cached=read_rows(out,result['summary'])
    for n,x in rows.items():
        assert cached[n]['total']==x['total'],(n,cached[n],x)
        assert sum(cached[n][k] for k in STAT)+cached[n]['other']==x['total'],(n,cached[n])
    if not actual:
        assert cached['Confirm_PPS-24535']['Passed']==121 and cached['ERP_Confirm']['Passed']==12
        assert cached['Reversal']['total']==10 and cached['Reversal']['other']==1 and all(cached['Reversal'][k]==1 for k in STAT)
        assert rows['Payment']['res']==2 and cached['Payment']['Not Start']==2
        assert cached['Numeric']['total']==2
    if actual:
        original=load_workbook(path,read_only=True,data_only=True)
        for n,x in rows.items():
            expected=sum(bool(re.fullmatch(r'(?i)(?:TCM|TC)[ _.-].*\d', str(row[x['id']] or '').strip())) for row in original[n].iter_rows(values_only=True) if len(row)>x['id'])
            assert expected==x['total'],(n,expected,x['total'])
        original.close()
    # Clear cached values on a temporary test copy to force actual evaluation of every formula.
    uncached=directory/('uncached_actual.xlsx' if actual else 'uncached_synthetic.xlsx')
    w=load_workbook(out);w.calculation.calcMode='auto';w.calculation.fullCalcOnLoad=True;w.save(uncached)
    rc=recalc(uncached,directory)
    if rc:
        recalculated=read_rows(rc,result['summary'])
        for n,x in cached.items():
            assert n in recalculated,(n,recalculated)
            for k in ['total','other',*STAT]: assert recalculated[n][k]==x[k],(n,k,x[k],recalculated[n][k])
        print(f'PASS: independent recalculation ({len(rows)} sheets, {sum(x["total"] for x in rows.values())} cases)')
    # Change statuses in exported workbook, without running the summary builder again.
    edited=directory/('actual_all_passed.xlsx' if actual else 'synthetic_live_edit.xlsx')
    blob=pg.evaluate('''async ({data,actual})=>{
       const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));const info=await inspectTeamFile(bytes);
       for(const a of info.sheets.filter(a=>a.on)) for(const r of a.caseRows) a.g.setText(r,a.resCol,'Passed');
       if(!actual){const a=info.sheets.find(a=>a.name==='Confirm_PPS-24535');a.g.setText(5000,a.idCol,'TCM_Confirm_122');a.g.setText(5000,a.resCol,'Failed');}
       return Array.from(await bookBytes(info.book));
    }''',{'data':base64.b64encode(out.read_bytes()).decode(),'actual':actual}); edited.write_bytes(bytes(blob))
    w=load_workbook(edited); w.calculation.calcMode="auto"; w.calculation.fullCalcOnLoad=True; w.save(edited)
    rc=recalc(edited,directory)
    if rc:
        live=read_rows(rc,result['summary'])
        for n,x in rows.items():
            extra=int(not actual and n=='Confirm_PPS-24535');assert live[n]['total']==x['total']+extra and live[n]['Passed']==x['total'] and live[n]['Failed']==extra and live[n]['other']==0,(n,live[n],x)
            assert abs(live[n]['progress']-1)<1e-9,(n,live[n]);assert abs(live[n]['rate']-x['total']/(x['total']+extra))<1e-9,(n,live[n])
        print('PASS: live Excel formulas update after Passed edits'+(' and new case at row 5000' if not actual else ' across all included sheets'))
    print('PASS: automatic row range, old metadata ignored, Preview / Export counts match, no manual row inputs')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--workbook',type=Path);args=ap.parse_args()
    with tempfile.TemporaryDirectory() as td, sync_playwright() as p:
        d=Path(td); f=d/'fixture.xlsx'; fixture(f)
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        b=p.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}));pg=b.new_page()
        pg.evaluate('''()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}''')
        pg.set_content((ROOT/'index.html').read_text(),wait_until='domcontentloaded');run(pg,f,d)
        if args.workbook: run(pg,args.workbook,d,True)
        b.close()
