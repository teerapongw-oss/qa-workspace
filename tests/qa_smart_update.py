#!/usr/bin/env python3
"""Smart update integration: actual OOXML preservation and repeat update through browser engine."""
import argparse, base64, io, os, shutil, zipfile
from pathlib import Path
from openpyxl import Workbook, load_workbook
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
def enc(b):return base64.b64encode(b).decode()
def fixture():
    w=Workbook();s=w.active;s.title='Summary';s.append(['Team tracking','Do not overwrite']);s['B2']='=1+2'
    s=w.create_sheet('Index');s.append(['Status','Team note']);s['A2']='Passed'
    s=w.create_sheet('Confirm_QA-101');s.append(['QA-101','Old title']);s.append(['Test Case ID','Test Result','Remark']);s.append(['TC_001','Passed','Evidence']);s.append(['TC_002','Failed','Keep']);s['D3']='=1+1'
    s=w.create_sheet('Combined QA-102 ,QA 103');s.append(['Test Case ID','Test Result']);s.append(['TC_001','Passed'])
    s=w.create_sheet('Unmapped');s.append(['Test Case ID','Expected Result']);s.append(['TC_001','OK'])
    s=w.create_sheet('QA Jira Summary');s['A1']='Name collision - keep';s=w.create_sheet('Hidden notes');s.sheet_state='hidden';s['A1']='private note'
    f=io.BytesIO();w.save(f);return f.getvalue()
def sheetparts(data):
    import xml.etree.ElementTree as ET
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        wb=ET.fromstring(z.read('xl/workbook.xml')); rel=ET.fromstring(z.read('xl/_rels/workbook.xml.rels')); paths={x.attrib['Id']:x.attrib['Target'] for x in rel}; ns={'m':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}; out={}
        for s in wb.findall('m:sheets/m:sheet',ns):
            t=paths[s.attrib['{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id']];path=t.lstrip('/') if t.startswith('/') else 'xl/'+t;out[s.attrib['name']]=(s.attrib.get('state','visible'),z.read(path))
        return out
JS='''async ({data,oldKey,newKey,title})=>{const b=Uint8Array.from(atob(data),c=>c.charCodeAt(0)),i=await readExisting(b); const stories=Object.fromEntries([...i.stories].map(([k,v])=>[k,{s:v.title,g:null}])); if(!i.smart)throw Error('not smart');const meta={app:'qa-workspace',v:1,fid:'regression',site:'',project:{key:oldKey.split('-')[0],name:'Test'},mode:'sprint',scope:[],stories,excluded:[],gone:[],created:'2026-12-11',synced:'2026-12-11'}; if(i.meta)Object.assign(meta,JSON.parse(JSON.stringify(i.meta)));meta.stories[oldKey]={...meta.stories[oldKey],s:title};meta.stories[newKey]={...meta.stories[newKey],s:'New test story'}; const plan={date:'11/12/2026',pad:2,changed:[{key:oldKey,summary:title}],added:[{name:'Sprint 1',rows:[{key:newKey,summary:'New test story'}]}],gone:[],back:[],meta};const out=await applyUpdate(i,plan);await q2VerifyUpdate(b,out.bytes);const re=await readExisting(out.bytes);return {report:out.report,links:[...re.smart.links],unmapped:re.smart.unmapped,stories:[...re.stories],bytes:Array.from(out.bytes)};}'''
def run(page,data,old,new,expected=None):
    r=page.evaluate(JS,dict(data=enc(data),oldKey=old,newKey=new,title='Updated Jira title'));o=bytes(r['bytes']); rep=r['report']; print('first',rep, 'links',r['links'],flush=True)
    before=sheetparts(data);after=sheetparts(o)
    for name,part in before.items(): assert after.get(name)==part,('original changed',name)
    assert rep['sheets']==1 and new in after;assert new in dict(r['links']);assert old in dict(r['links']);assert dict(r['stories'])[old]['title']=='Updated Jira title'
    if expected is not None:assert rep['cases']==expected+1,(rep,expected)
    assert list(after)[:len(before)]==list(before), 'original sheet order changed'
    w=load_workbook(io.BytesIO(o),data_only=True);sm=w[rep['summary']];rows={x[0]:x for x in sm.iter_rows(values_only=True) if x[0]};assert rows[new][12]==1 and rows[new][20]==1,(new,rows[new]);assert any(x[1]==old and x[2]=='Updated Jira title' for x in w[rep['index']].iter_rows(values_only=True));
    if old=='PPS-24535':assert rows['Confirm_PPS-24535'][12]==121 and rows['ERP_Confirm'][12]==12
    assert sum(x[12] for x in rows.values() if isinstance(x[12],int))==rep['cases']
    w.close()
    r2=page.evaluate(JS,dict(data=enc(o),oldKey=old,newKey=new,title='Updated Jira title again'));o2=bytes(r2['bytes']);assert r2['report']['sheets']==0;assert r2['report']['cases']==rep['cases'];assert r2['report']['summary']==rep['summary'];assert set(sheetparts(o2))==set(after)
    for name,part in before.items():assert sheetparts(o2)[name]==part,('repeat changed',name)
    assert dict(r2['stories'])[old]['title']=='Updated Jira title again'
    print('PASS: original worksheet bytes and visibility preserved; standard story added once; report counts, titles and repeat update',flush=True)
    return r
def ui_and_native(p):
    p.locator('.q2-task[data-job=update]').click()
    p.locator('#updFile').set_input_files({'name':'team.xlsx','mimeType':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet','buffer':fixture()})
    p.wait_for_function('S.upd && S.upd.info.smart');assert 'QA Jira Summary 2' in p.locator('#updInfo').inner_text()
    p.evaluate("""()=>{S.project={key:'QA',name:'Demo'};S.source='jira';S.mode='sprint';S.blocks=[{name:'Sprint 1',scope:{id:'1',name:'Sprint 1'},rows:[{key:'QA-101',summary:'Changed title',jsum:'Changed title',epic:'',status:'Open',inc:true},{key:'QA-777',summary:'Existing but unmapped',jsum:'Existing but unmapped',epic:'',status:'Open',inc:true},{key:'QA-888',summary:'New',jsum:'New',epic:'',status:'Open',inc:true}]}];annotate();renderBlocks();}""")
    p.get_by_label('Map existing sheet for QA-777',exact=True).select_option('Unmapped')
    plan=p.evaluate('updPlan()');assert plan['meta']['stories']['QA-777']['sheets']==['Unmapped'];assert [x['key'] for b in plan['added'] for x in b['rows']]==['QA-888'],plan
    p.evaluate("window.showSaveFilePicker=undefined;S.dl=null;")
    with p.expect_download(timeout=20000) as dl:p.evaluate('buildUpdate()')
    data=dl.value.path().read_bytes();parts=sheetparts(data);assert 'QA-888' in parts and 'QA-777' not in parts
    for n,v in sheetparts(fixture()).items():
        # original fixture generation has a different ZIP timestamp, but worksheet XML is the same
        assert parts[n]==v,n
    assert p.evaluate("S.upd.info.smart.links.get('QA-777')[0]")=='Unmapped'
    print('PASS: UI upload, optional mapping, preview plan and actual downloaded workbook',flush=True)
    n=p.evaluate("""async()=>{const key='QA-11',meta={app:'qa-workspace',v:1,fid:'native',project:{key:'QA'},scope:[],stories:{[key]:{s:'Old title'}},excluded:[],gone:[]};const src=buildWorkbook([{name:'Sprint',rows:[{key,summary:'Old title'}]}],{meta}).bytes;const i=await readExisting(src);if(i.smart)throw Error('native routed to smart');const out=await applyUpdate(i,{date:'11/12/2026',pad:2,changed:[{key,summary:'Changed',old:'Old title'}],gone:[],back:[],added:[{name:'Sprint',rows:[{key:'QA-12',summary:'New'}]}],meta:{...meta,stories:{[key]:{s:'Changed'},'QA-12':{s:'New'}}}});await q2VerifyUpdate(src,out.bytes);return Array.from(out.bytes);}""")
    w=load_workbook(io.BytesIO(bytes(n)),data_only=True);assert 'QA-12' in w.sheetnames and w['QA-11']['B1'].value.endswith('Changed');w.close()
    print('PASS: native generated workbook still follows original update flow',flush=True)
    # A valid nonstandard workbook without a recognisable header can still receive new stories.
    w=Workbook();w.active.title='Notes';w.active['A1']='Unmapped team notes';buf=io.BytesIO();w.save(buf);source=buf.getvalue()
    r=p.evaluate("""async data=>{const bytes=Uint8Array.from(atob(data),c=>c.charCodeAt(0));const i=await readExisting(bytes);if(!i.smart||i.smart.sheets.length)throw Error('unexpected detection');const meta={app:'qa-workspace',v:1,fid:'blank',project:{key:'QA'},scope:[],stories:{'QA-900':{s:'New'}},excluded:[],gone:[]};return Array.from((await applyUpdate(i,{meta,date:'11/12/2026',changed:[],added:[{name:'Sprint',rows:[{key:'QA-900',summary:'New'}]}]})).bytes);}""",enc(source));parts=sheetparts(bytes(r));assert parts['Notes']==sheetparts(source)['Notes'] and 'QA-900' in parts
    print('PASS: valid workbook without recognised testcase headers remains readable',flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--workbook',type=Path);args=ap.parse_args()
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium');b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}));p=b.new_page();errors=[];p.on('pageerror',lambda e:errors.append(str(e)));p.evaluate('''()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}''');p.set_content((ROOT/'index.html').read_text(),wait_until='domcontentloaded');p.wait_for_selector('#q2HomeTitle')
        r=run(p,fixture(),'QA-101','QA-999',4);assert 'QA-102' in dict(r['links']) and 'QA-103' in dict(r['links']);assert r['report']['summary']=='QA Jira Summary 2';assert 'Unmapped' in r['unmapped']
        if args.workbook:
            real=run(p,args.workbook.read_bytes(),'PPS-24535','PPS-999999',697);assert dict(real['links'])['PPS-20373']==['ERP_Confirm']
        ui_and_native(p)
        assert not errors,errors;b.close()
