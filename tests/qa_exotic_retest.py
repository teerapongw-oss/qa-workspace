import io, os, base64, json, shutil, argparse, tempfile, subprocess
from pathlib import Path
from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright
from qa_smart_update import sheetparts
ROOT=Path(__file__).resolve().parents[1]

def build(name, rows, merges=(), hidden=False):
 w=Workbook();w.active.title='Team Report';w.active['A1']='Original report';w.active['B2']='=1+2'
 s=w.create_sheet(name)
 for r in rows:s.append(r)
 for x in merges:s.merge_cells(x)
 if hidden:s.sheet_state='hidden'
 f=io.BytesIO();w.save(f);return f.getvalue()
H=['Test Case ID','Test Result']; C=[['TC_001','Passed'],['TC_002','Failed']]
fixtures=[
 ('shifted_header', 'QA-101', [['cover']]+[[]]*18+[['Remark','Test Result','Expected Result','Test Case ID'],['note','Passed','OK','TC_001'],['note','Failed','Error','TC_002']], (),False,2,1,'QA-101'),
 ('thai_headers','QA-102',[['รหัสกรณีทดสอบ','ผลการทดสอบ'],['TC_001','ผ่าน'],['TC_002','ไม่ผ่าน']],(),False,2,1,'QA-102'),
 ('merged_headers','QA-103',[['Test Case ID','Execution'],[None,'Test Result'],*C],('A1:A2',),False,2,1,'QA-103'),
 ('numeric_ids','QA-104',[['No.','Test Result'],[1,'Pass'],[2,'Fail']],(),False,2,1,'QA-104'),
 ('mixed_id','QA-105',[H,['TC_001','Passed'],['R-01','Failed'],['QA-105',''],['TCM_PAY_002','Passed']],(),False,3,2,'QA-105'),
 ('hidden','QA-106',[H,*C],(),True,2,1,'QA-106'),
 ('no_result','QA-107',[['Test Case ID','Expected Result'],['TC_001','OK'],['TC_002','No']],(),False,2,0,'QA-107'),
 ('deep_header','QA-108',[['Cover']]+[[]]*69+[H,*C],(),False,2,1,'QA-108'),
 ('unknown_labels','QA-109',[['Scenario Ref','Verdict'],['TC_001','Passed'],['TC_002','Failed']],(),False,2,1,'QA-109'),
 ('uuid_ids','QA-110',[H,['a14f94ce-199a-40ed-a972-e36421881dca','Passed'],['cfbe84b8-0320-4baa-b117-32b722a380ec','Failed']],(),False,2,1,'QA-110'),
 ('jira_column','Payment Cases',[['Jira Key','Test Case ID','Test Result'],['QA-111','TC_001','Passed'],['QA-112','TC_002','Failed']],(),False,2,1,'QA-111,QA-112'),
 ('combined_title','QA-113 QA-114',[H,*C],(),False,2,1,'QA-113,QA-114'),
 ('changing_columns','QA-115',[H,*C,[],['Test Result','Test Case ID'],['Passed','TC_003'],['Failed','TC_004']],(),False,4,2,'QA-115'),
 ('no_headers','QA-116',C,(),False,2,1,'QA-116'),
 ('false_positive','QA-117',[['ID','Status'],['INV-01','Success'],['INV-02','Success']],(),False,0,0,''),
 ('transaction_status','QA-118',[['Test Case ID','Status','Test Result'],['TC_001','SUCCESS',''],['TC_002','SUCCESS','']],(),False,2,0,'QA-118'),
 ('thai_custom_id','QA-119',[H,['ทดสอบ-001','Passed'],['ทดสอบ-002','Failed']],(),False,2,1,'QA-119'),
 ('duplicate_id','QA-120',[H,['TC_001','Passed'],['TC_001','Failed']],(),False,2,1,'QA-120'),
]
JS='''async ({data})=>{const src=Uint8Array.from(atob(data),c=>c.charCodeAt(0)),i=await readExisting(src);const meta={app:'qa-workspace',v:1,fid:'exotic',project:{key:'QA',name:'Test'},mode:'sprint',scope:[],stories:Object.fromEntries([...i.stories].map(([k,v])=>[k,{s:v.title,g:null}])),excluded:[],gone:[]};meta.stories['QA-999999']={s:'New story'}; const o=await applyUpdate(i,{date:'11/12/2026',pad:2,changed:[],added:[{name:'Sprint 1',rows:[{key:'QA-999999',summary:'New story'}]}],meta});await q2VerifyUpdate(src,o.bytes);return {detected:i.smart.sheets.map(a=>({name:a.name,head:a.head,first:a.first,idCol:a.idCol,resCol:a.resCol,cases:a.cases,vals:[...a.vals],blank:a.blank,keys:a.keys})),links:[...i.smart.links],unmapped:i.smart.unmapped,report:o.report,bytes:Array.from(o.bytes)};}'''
parser=argparse.ArgumentParser();parser.add_argument('--results',type=Path);parser.add_argument('--recalc',action='store_true');args=parser.parse_args()
results=[];tmp=tempfile.TemporaryDirectory();work=Path(tmp.name);outdir=work/'export';outdir.mkdir();recalcdir=work/'recalc';recalcdir.mkdir()
with sync_playwright() as pw:
 exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium');b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}));p=b.new_page();p.evaluate('''()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}''');p.set_content((ROOT/'index.html').read_text(),wait_until='domcontentloaded');p.wait_for_selector('#q2HomeTitle')
 for label,name,rows,merges,hidden,ec,ep,ek in fixtures:
  src=build(name,rows,merges,hidden);rec={'case':label,'expected_cases':ec,'expected_passed':ep,'expected_keys':ek}
  try:
   r=p.evaluate(JS,{'data':base64.b64encode(src).decode()});out=bytes(r['bytes']);(outdir/(label+'.xlsx')).write_bytes(out);parts=sheetparts(out);rec['preserved']=all(parts.get(n)==v for n,v in sheetparts(src).items());w=load_workbook(io.BytesIO(out),data_only=True);s=w[r['report']['summary']];row=next((x for x in s.iter_rows(values_only=True) if x[0]==name),None);header=next(x for x in s.iter_rows(values_only=True) if x[0]=='Sheet Name');rec.update(actual_cases=row[12] if row else 0, actual_passed=row[13] if row else 0, actual_keys=','.join(k for k,v in r['links'] if name in v),detected=r['detected'],new_sheet='QA-999999' in w.sheetnames,report_total=r['report']['cases']);w.close()
   rec['result']='PASS' if rec['actual_cases']==ec and rec['actual_passed']==ep and set(rec['actual_keys'].split(','))==set(ek.split(',')) and rec['preserved'] and rec['new_sheet'] else 'FAIL'
  except Exception as e:rec['result']='ERROR';rec['error']=str(e)[:500]
  results.append(rec);print(json.dumps(rec,ensure_ascii=False),flush=True)
 b.close()
if args.recalc:
    exe=shutil.which('soffice');assert exe,'LibreOffice required for --recalc'
    # Recalculate independently, in a separate output folder. Never rewrite original test files.
    run=subprocess.run([exe,'-env:UserInstallation='+ (work/'profile').as_uri(),'--headless','--convert-to','xlsx','--outdir',str(recalcdir),*[str(f) for f in sorted(outdir.glob('*.xlsx'))]],capture_output=True,text=True,timeout=180)
    assert run.returncode==0,run.stderr
    for rec,fixture in zip(results,fixtures):
        label,name,_,_,_,ec,ep,_=fixture
        try:
            w=load_workbook(recalcdir/(label+'.xlsx'),data_only=True);s=w['QA Jira Summary'];row=next((x for x in s.iter_rows(values_only=True) if x[0]==name),None);a=row[12] if row else 0;b=row[13] if row else 0;rec['recalculated_cases']=a;rec['recalculated_passed']=b;rec['recalc_result']='PASS' if (a,b)==(ec,ep) else 'FAIL';w.close()
        except Exception as e:rec['recalc_result']='ERROR';rec['recalc_error']=str(e)
        print('Recalculated',label,rec['recalc_result'],rec.get('recalculated_cases'),rec.get('recalculated_passed'),flush=True)
if args.results:args.results.write_text(json.dumps(results,ensure_ascii=False,indent=2))
assert all(x['result']=='PASS' and (not args.recalc or x.get('recalc_result')=='PASS') for x in results),[x for x in results if x['result']!='PASS' or (args.recalc and x.get('recalc_result')!='PASS')]
print(f'PASS: {len(results)} exotic workbook scenarios'+(' with independent formula recalculation' if args.recalc else ''),flush=True)
