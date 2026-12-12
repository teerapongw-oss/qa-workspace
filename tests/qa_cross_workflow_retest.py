#!/usr/bin/env python3
"""Cross-function parity plus actual exports for the 18 exotic fixtures.
Tests run offline in Chromium; --recalc independently evaluates exported XLSX.
No company workbook data is committed.
"""
import argparse, base64, collections, io, json, os, shutil, subprocess, tempfile
from pathlib import Path
from openpyxl import load_workbook
from playwright.sync_api import sync_playwright
from qa_smart_update import sheetparts
ROOT=Path(__file__).resolve().parents[1]
# Import only the fixture definitions (the existing script executes its tests at module level).
source=(ROOT/'tests/qa_exotic_retest.py').read_text(); ns={'__file__':str(ROOT/'tests/qa_exotic_retest.py')}
exec(compile(source[:source.index('parser=argparse.ArgumentParser()')], 'fixture_defs','exec'),ns)
JS='''async ({data,name,output=true})=>{
 const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0)),i=await readExisting(bytes),s=await inspectTeamFile(bytes).catch(e=>({sheets:[],error:e.code||e.message})),m=await mergeInspect(bytes).catch(e=>({sheets:[],error:e.code||e.message})),v=q2Analyze(await openBook(bytes));
 const stats=a=>a?{cases:a.cases,passed:[...(a.vals||new Map())].reduce((n,[k,c])=>n+(autoStatus(k)==='Passed'?c:0),0),records:a.records.map(x=>[x.id,autoStatus(x.status)||(!cellNorm(x.status)?'Not Start':x.status)])}:null;
 const find=x=>x.find(a=>a.name===name&&a.ok), u=find(i.smart.sheets),sa=find(s.sheets),ma=find(m.sheets),val=v.sheets.find(a=>a.name===name);
 const ret={update:stats(u),summary:stats(sa),merge:stats(ma),validation:val?{cases:val.cases,passed:val.counts.Passed}:null,summaryError:s.error||null,mergeError:m.error||null,issues:v.issues};
 if(!output||!sa||!ma)return ret;
 // Include hidden sheets explicitly, as the normal UI offers that choice.
 s.sheets.forEach(a=>a.on=a===sa);m.sheets.forEach(a=>a.on=a===ma);
 S.sumFile={name:'input.xlsx',bytes,info:s,map:s.map,fname:'input.xlsx',off:'keep'};S.job='sum';renderSum();
 const plan=sumPlan(),o=await buildTeamSummary(bytes,plan);ret.summaryName=plan.summary;ret.summaryBad=await checkTeamBuild(o.bytes,plan,o.stats);ret.summaryBytes=Array.from(o.bytes);
 const opts=Object.assign(mrgNew(),{files:[{id:1,name:'input.xlsx',tester:'QA',sheets:m.sheets}],renum:false});S.mrg=opts;S.job='merge';renderMrg();const mr=buildMerged(opts);ret.mergeBad=await checkMerged(mr.res.bytes,mr.plan);ret.mergeBytes=Array.from(mr.res.bytes);ret.mergeTotal=mr.plan.total;ret.stories=mr.plan.stories.map(x=>({name:x.name,ids:x.cases.map(c=>c.v[0]),statuses:x.cases.map(c=>c.v[7])}));
 return ret;
}'''
STAT=['Passed','PwC','Failed','Pending','Blocked','N/A','Deferred','Not Start','Skip']
def counts(path,name,team=False):
 w=load_workbook(path,data_only=True);s=w[name];rows=[r for r in s.iter_rows(values_only=True) if len(r)>=22 and r[1]=='Total Overview'];assert len(rows)==1,(name,rows);r=rows[0];w.close();return (r[12],r[13],list(r[13:22]))
def recalc(files,dst,work):
 exe=shutil.which('soffice');assert exe,'LibreOffice required'
 # One invocation per batch, with separate output paths.
 cmd=[exe,'-env:UserInstallation='+(work/'profile').as_uri(),'--headless','--convert-to','xlsx','--outdir',str(dst),*[str(x) for x in files]]
 proc=subprocess.run(cmd,capture_output=True,text=True,timeout=240);assert proc.returncode==0,proc.stderr

def main():
 ap=argparse.ArgumentParser();ap.add_argument('--results',type=Path);ap.add_argument('--recalc',action='store_true');args=ap.parse_args();results=[]
 with tempfile.TemporaryDirectory() as td,sync_playwright() as pw:
  work=Path(td);outdir=work/'export';outdir.mkdir();rc=work/'recalc';rc.mkdir()
  exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium');b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}));pg=b.new_page();errors=[];pg.on('pageerror',lambda e:errors.append(str(e)))
  pg.evaluate('''()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}''');pg.set_content((ROOT/'index.html').read_text(),wait_until='domcontentloaded');pg.wait_for_selector('#q2HomeTitle')
  for label,name,rows,merges,hidden,ec,ep,ek in ns['fixtures']:
   src=ns['build'](name,rows,merges,hidden);r=pg.evaluate(JS,{'name':name,'data':base64.b64encode(src).decode()});result={'case':label,'expected_cases':ec,'expected_passed':ep,'parity':{},'exports':{}}
   for k in ['update','summary','merge','validation']:
    val=r[k] or {'cases':0,'passed':0};actual=(val['cases'],val['passed']);result['parity'][k]=list(actual);assert actual==(ec,ep),(label,k,actual)
   if ec:
    assert not r['summaryBad'] and not r['mergeBad'],(label,r['summaryBad'],r['mergeBad']);assert r['mergeTotal']==ec
    summary=outdir/(label+'-summary.xlsx');summary.write_bytes(bytes(r['summaryBytes']));merged=outdir/(label+'-merged.xlsx');merged.write_bytes(bytes(r['mergeBytes']))
    ss=counts(summary,r['summaryName']);ms=counts(merged,'Summary');assert ss[:2]==ms[:2]==(ec,ep),(label,ss,ms)
    before=sheetparts(src);after=sheetparts(summary.read_bytes());assert set(before)<=set(after);assert after[name][0]==before[name][0]
    # Summary's existing standard missing-result flow adds a result column. All other fixture cell values survive.
    wo=load_workbook(io.BytesIO(src));wn=load_workbook(summary);assert all(wn[n][cell.coordinate].value==cell.value for n in wo.sheetnames for row in wo[n] for cell in row if cell.value is not None),(label,'source cell changed');wo.close();wn.close()
    expected_records=collections.Counter(tuple(x) for x in r['update']['records']);actual_records=collections.Counter((x,y) for story in r['stories'] for x,y in zip(story['ids'],story['statuses']));assert actual_records==expected_records,(label,expected_records,actual_records)
    if label=='changing_columns':assert actual_records==collections.Counter({('TC_001','Passed'):1,('TC_002','Failed'):1,('TC_003','Passed'):1,('TC_004','Failed'):1})
    if label=='jira_column':assert {x['name']:x['ids'] for x in r['stories']}=={'QA-111':['TC_001'],'QA-112':['TC_002']}
    if label=='uuid_ids':assert set(x for x,y in actual_records)=={rows[1][0],rows[2][0]}
    result['exports']={'summary':list(ss[:2]),'merged':list(ms[:2]),'summary_name':r['summaryName'],'source_cells_preserved':True,'merge_ids_and_results_preserved':True}
   else:assert r['summaryError']=='sum_none' and r['mergeError']=='mrg_none',(label,r)
   results.append(result);print('PASS',label,result['parity'],result['exports'],flush=True)
  # Uncertain layout: never silently treat an unconfirmed mapping as a valid test table.
  src=ns['build']('QA-301',[['ID','Status'],['R-01','Passed'],['R-02','Failed']]);r=pg.evaluate(JS,{'name':'QA-301','data':base64.b64encode(src).decode(),'output':False});assert all(r[k] is None for k in ['update','summary','merge','validation']) and any(x['code']=='uncertain-mapping' for x in r['issues']),r
  print('PASS uncertain mapping is not counted and validation reports it',flush=True)
  # A single UUID case at a deep header is recognized without needing repeated IDs.
  src=ns['build']('QA-401',[['Cover']]+[[]]*99+[['Test Case ID','Test Result'],['a14f94ce-199a-40ed-a972-e36421881dca','Passed']]);r=pg.evaluate(JS,{'name':'QA-401','data':base64.b64encode(src).decode(),'output':False});assert all((r[k]['cases'],r[k]['passed'])==(1,1) for k in ['update','summary','merge','validation']),r
  print('PASS single UUID at row 101',flush=True)
  # An uncertain table next to valid data must block exports until explicitly acknowledged.
  from openpyxl import Workbook
  w=Workbook();w.active.title='QA-501';w.active.append(['Test Case ID','Test Result']);w.active.append(['TC_01','Passed']);a=w.create_sheet('Ambiguous');a.append(['ID','Status']);a.append(['R-01','Passed']);a.append(['R-02','Failed']);buf=io.BytesIO();w.save(buf);source=buf.getvalue();w.close()
  pg.evaluate("()=>{S.dl=null;S.sumFile=null;S.mrg=null;window.showSaveFilePicker=undefined;}")
  pg.locator('.q2-task[data-job=sum]').click();pg.locator('#sumFile').set_input_files({'name':'ambiguous.xlsx','mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':source});pg.wait_for_selector('#btnSum',state='attached');assert pg.locator('#btnSum').is_disabled();pg.evaluate('buildSum()');assert 'Ambiguous' in pg.locator('#sumMsg').inner_text();pg.get_by_label('I confirm these sheets stay unchanged and are excluded from totals. To map them, use Update Workbook first.').check();assert pg.locator('#btnSum').is_enabled()
  pg.locator('#q2HomeBtn').click();pg.locator('.q2-task[data-job=merge]').click();pg.locator('#mrgFile').set_input_files({'name':'ambiguous.xlsx','mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':source});pg.wait_for_selector('#btnMrg',state='attached');assert pg.locator('#btnMrg').is_disabled();pg.evaluate('buildMrg()');assert 'Review uncertain sheets' in pg.locator('#mrgMsg').inner_text();pg.get_by_label('I confirm these sheets are excluded. Use Update Workbook to map them first.').check();assert pg.locator('#btnMrg').is_enabled()
  print('PASS actual Summary and Merge UI export guards',flush=True)
  # Guard uses the new row-level engine: change the second table's result and ensure rejection.
  src=ns['build']('QA-503',ns['fixtures'][12][2]);w=load_workbook(io.BytesIO(src));w['QA-503']['A7']='Passed';buf=io.BytesIO();w.save(buf);w.close();guard=pg.evaluate("async ([a,b])=>{const dec=x=>Uint8Array.from(atob(x),c=>c.charCodeAt(0));try{await q2VerifyUpdate(dec(a),dec(b));return false}catch(e){return /Existing test case changed/.test(e.message)}}",[base64.b64encode(src).decode(),base64.b64encode(buf.getvalue()).decode()]);assert guard
  print('PASS data integrity rejects edits in second custom table',flush=True)
  assert not errors,errors;b.close()
  if args.recalc:
   recalc(sorted(outdir.glob('*.xlsx')),rc,work)
   for r in results:
    if not r['exports']:continue
    e=r['exports'];label=r['case'];s=counts(rc/(label+'-summary.xlsx'),e['summary_name']);m=counts(rc/(label+'-merged.xlsx'),'Summary');want=(r['expected_cases'],r['expected_passed']);assert s[:2]==m[:2]==want,(label,s,m,want);e['recalc_summary']=list(s[:2]);e['recalc_merged']=list(m[:2]);print('PASS recalc',label,s[:2],m[:2],flush=True)
   # Live multi-table Summary after changing results, without re-importing the workbook.
   w=load_workbook(outdir/'changing_columns-summary.xlsx');w['QA-115']['B3']='Passed';w['QA-115']['A7']='Passed';live=outdir/'live.xlsx';w.save(live);w.close();recalc([live],rc,work);assert counts(rc/live.name,'Summary')[:2]==(4,4);print('PASS live custom Summary 4/4 Passed',flush=True)
  if args.results:args.results.write_text(json.dumps(results,ensure_ascii=False,indent=2))
  print('PASS: 72/72 cross-workflow checks, 34 exports, review gate'+(', 34 recalculated exports and live status update' if args.recalc else ''),flush=True)
if __name__=='__main__':main()
