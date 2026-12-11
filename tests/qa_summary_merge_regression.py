#!/usr/bin/env python3
"""Regression for DF-001..006; offline browser engines + exported XLSX.
Run: python3 tests/qa_summary_merge_regression.py [--workbook /path/to/local.xlsx]
Requires Playwright Chromium, openpyxl, and LibreOffice for independent live formula checks.
The real workbook is optional and is never copied into the repo.
"""
import argparse, base64, collections, os, shutil, subprocess, tempfile
from pathlib import Path
from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]

def fixture(path):
    w=Workbook();s=w.active;s.title='ERP_Confirm';s.append(['External ID','Scenario','Test Result']);s.append(['PPS-20373 : New ERP System - CONFIRM','Header','Passed'])
    for i in range(1,13):s.append([f'TCM_ERP_CONFIRM_{i:03d}','Real','Passed'])
    s=w.create_sheet('House Keeping');s.append(['*ID\nTC_<StoryID>_<Function>_<RunningNo>','Scenario','Test Result']);s.append(['TC_House_01','Real','Passed'])
    s=w.create_sheet('Validate');s.append(['TCM_Number','Sequence','TEST SCENARIO','Test Result']);s.append(['TCM_VALIDATE_001','step 1','Redis found','Passed']);s.append(['TCM_VALIDATE_002','step 1','Redis found','Failed'])
    s=w.create_sheet('Mixed');s.append(['Test Case ID','Description','Test Result']);s.append(['TC_001','Real','Passed']);s.append(['R-01','Real','Passed']);s.append(['TCM_PAY_002','Real','Passed']);s.append(['PPS-12345','Section title',None]);s.append(['\u00a0','Blank','Passed']);s.append(['R-02','Real',None])
    s=w.create_sheet('Compact');s.append(['Test Case ID','Description','Test Result']);s.append(['R-01','Real','Passed']);s.append(['PPS-12345','Section title',None]);s.append(['R-02','Real','Failed'])
    s=w.create_sheet('Live');s.append(['Test Case ID','Description','Test Result']);s.append(['TC001','Real','Passed']);s.append(['TC002','Real','Passed']);s.append(['TC003','Real','Not Start']);s.append(['TC004','Real','Failed']);s.append(['TC005','Real','PwC'])
    w.save(path)

def test(pg,source,work,real=False):
    data=base64.b64encode(source.read_bytes()).decode()
    result=pg.evaluate('''async data=>{
      const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0)), info=await inspectTeamFile(bytes), m=await mergeInspect(bytes);
      const snapshot=a=>({name:a.name,id:a.idCol,res:a.resCol,ids:a.caseRows.map(r=>a.g.get(r,a.idCol)),n:a.cases});
      const sums=info.sheets.filter(a=>a.on).map(snapshot), merges=m.sheets.filter(a=>a.on).map(snapshot);
      S.sumFile={name:'input.xlsx',bytes,info,map:info.map,fname:'input.xlsx',off:'keep'};S.job='sum';renderSum();
      const sp=sumPlan(), output=await buildTeamSummary(bytes,sp), errors=await checkTeamBuild(output.bytes,sp,output.stats);
      const opts=Object.assign(mrgNew(),{files:[{id:1,name:'input.xlsx',tester:'QA',sheets:m.sheets}],renum:false});
      S.mrg=opts;S.job='merge';renderMrg();const mr=buildMerged(opts),bad=await checkMerged(mr.res.bytes,mr.plan);
      const ren=buildMerged(Object.assign({},opts,{renum:true}));
      return {sums,merges,summary:sp.summary,errors,bad,total:mr.plan.total,renTotal:ren.plan.total,renBad:await checkMerged(ren.res.bytes,ren.plan),renDups:ren.plan.dups,
        output:Array.from(output.bytes),merged:Array.from(mr.res.bytes),
        stories:mr.plan.stories.map(s=>({name:s.name,ids:s.cases.map(c=>c.v[0]),results:s.cases.map(c=>c.v[7])})),
        rowInputs:document.querySelectorAll('#mrgTbl input[data-k=first],#mrgTbl input[data-k=last]').length};
    }''',data)
    assert not result['errors'] and not result['bad'] and not result['renBad'], (result['errors'],result['bad'],result['renBad'])
    assert result['sums']==result['merges'], 'Summary and Merge must select identical rows and columns'
    by={x['name']:x for x in result['sums']}; total=sum(x['n'] for x in by.values())
    assert result['total']==result['renTotal']==total and not result['renDups'] and result['rowInputs']==0
    if real:
        assert total==697 and len(by)==20
        assert by['Confirm_PPS-24535']['n']==121 and by['ERP_Confirm']['n']==12
        for name,n in [('Regresstion BPP',16),('House Keeping_PPS-24842',11),('PPS-24510_PPOA Validate',36),('PPS-24516_PPOA_Inquiry',26),('PPS-24506_PPOA REQEST',45),('PPS-24532_BPP_INQUIRY',19)]:
            assert by[name]['n']==n and by[name]['id']==0,(name,by[name])
    else:
        assert {k:v['n'] for k,v in by.items()}=={'ERP_Confirm':12,'House Keeping':1,'Validate':2,'Mixed':4,'Compact':2,'Live':5}
        assert by['Validate']['id']==0 and by['Mixed']['ids']==['TC_001','R-01','TCM_PAY_002','R-02']
    f=work/('real_merge.xlsx' if real else 'merge.xlsx');f.write_bytes(bytes(result['merged']))
    w=load_workbook(f,data_only=True)
    assert sum(len(x['ids']) for x in result['stories'])==total
    expected_ids=collections.Counter(str(v).strip() for x in by.values() for v in x['ids'])
    # For these fixtures all IDs are stored as plain text. Every ID must survive export.
    actual_ids=collections.Counter(str(w[x['name']].cell(i+7,1).value) for x in result['stories'] for i in range(len(x['ids'])))
    assert actual_ids==expected_ids,(expected_ids-actual_ids,actual_ids-expected_ids)
    for x in result['stories']:
        assert [w[x['name']].cell(i+7,8).value for i in range(len(x['ids']))]==x['results'],x['name']
    summary=w['Summary'];assert sum(summary.cell(r,13).value for r in range(3,summary.max_row+1) if summary.cell(r,2).value=='Total Overview')==total
    print(f'PASS: shared row/column detection, Merge export, IDs/results preserved, renumber, automatic row controls ({len(by)} sheets, {total} cases)',flush=True)
    if real:return
    f=work/'live.xlsx';f.write_bytes(bytes(result['output']));w=load_workbook(f)
    # Simulate later edits, not rebuilding the Summary.
    s=w['Live'];s['C2']=' Passed ';s['C3']='Passed\u00a0';s['C4']=' \t\u00a0 ';s['C5']='\tFailed\n';s['C6']='Pass  with\u00a0condition';w.save(f)
    exe=shutil.which('soffice')
    if not exe:raise RuntimeError('LibreOffice missing: live formula regression cannot be verified')
    dst=work/'rc';dst.mkdir();subprocess.run([exe,f'-env:UserInstallation={(work/"lo").as_uri()}','--headless','--convert-to','xlsx','--outdir',str(dst),str(f)],check=True,capture_output=True,timeout=120)
    w=load_workbook(dst/f.name,data_only=True);s=w[result['summary']]; rows={s.cell(r,1).value:r for r in range(3,s.max_row+1)}
    r=rows['Live'];assert [s.cell(r,c).value for c in (13,14,15,16,21,23)]==[5,2,1,1,1,0], [s.cell(r,c).value for c in range(13,24)]
    assert s.cell(rows['Mixed'],13).value==4 and s.cell(rows['Compact'],13).value==2
    print('PASS: independent live formula recalculation (spaces, NBSP, tabs, newline, blank, mixed IDs and Jira exclusions)',flush=True)

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--workbook',type=Path);args=ap.parse_args()
    with tempfile.TemporaryDirectory() as td,sync_playwright() as p:
        work=Path(td);f=work/'fixture.xlsx';fixture(f);exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        b=p.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}));pg=b.new_page()
        pg.evaluate('''()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}''')
        pg.set_content((ROOT/'index.html').read_text(),wait_until='domcontentloaded');test(pg,f,work)
        if args.workbook:test(pg,args.workbook,work,True)
        b.close()
