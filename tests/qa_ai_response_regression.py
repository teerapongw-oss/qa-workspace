#!/usr/bin/env python3
"""Offline browser tests for AI output contract, import, repair and large prompt UX."""
import json, os, shutil, tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from qa_ai_quality_gate import report
ROOT = Path(__file__).resolve().parents[1]

def main():
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as td:
        exe = os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        b = pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}))
        p = b.new_page(accept_downloads=True); errors=[]; p.on('pageerror', lambda e:errors.append(str(e)))
        p.evaluate("""()=>{const m=new Map();Object.defineProperty(window,'localStorage',{value:{getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}})}""")
        p.set_content((ROOT/'index.html').read_text(),wait_until='domcontentloaded'); p.wait_for_selector('#q2HomeTitle')
        p.locator('.q2-task[data-job=ai]').click()
        p.evaluate('''()=>{S.blocks=[{name:'Sprint',rows:[{key:'PPS-24515',summary:'Reverse',inc:true}]}]; S.source='manual'; G.manual=true; G.lang='en'; gSync(); const it=G.items[0]; it.gathered=true;it.mode='tech';it.src=[{id:'source-1',kind:'text',slot:'story',name:'Story',text:'Reverse payment; verify success.'}]; G.stage='p1';G.p1=gBuildPack1([it]);stepState(6,'on');renderStep6();}''')
        case={'id':'c1','description':'Reverse payment','preconditionData':[],'steps':['Call reverse'],'expected':['[CP1] Success'],'priority':'High','positiveNegative':'P','validateVerify':'Verify','errorHandling':'N','source':'Story','inferred':False,'baComment':'','matrix':{}}
        story={'key':'PPS-24515','mode':'tech','cases':[case],'understanding':{'change':'Reverse payment','flow':[],'rules':[],'risks':[],'questions':[]},'coverage':[{'item':'Reverse payment','from':'Story','cases':['c1']}],'matrix':{'groups':[]}}
        valid={'version':1,'language':'en','stories':[story]}; raw=json.dumps(valid)
        def checks(v): return p.evaluate('''raw=>{const r=gCheckAnswer(gBatches()[G.bi],raw);return {ok:r.ok,err:r.parseErr?gErrText(r.parseErr):null,codes:(r.f||[]).filter(x=>x.lvl==='err').map(x=>x.code),norm:r.norm};}''',v)
        assert checks(raw)['ok'],checks(raw)
        for v in ['\ufeff'+raw, 'Here is the file:\n```json\n'+raw+'\n```', '```text\nexample\n```\n```json\n'+raw+'\n```', 'Answer:\n'+raw+'\nDone.', '```json\n{"http":200}\n```\n```json\n'+raw+'\n```']:
            assert checks(v)['ok'],checks(v)
        special=json.loads(raw);special['stories'][0]['cases'][0]['steps']=['Call with literal comma,} and smart quote “x” and path C:\\tmp'];assert checks(json.dumps(special))['norm']['stories'][0]['cases'][0]['steps']==special['stories'][0]['cases'][0]['steps']
        print('PASS: strict JSON, BOM, Markdown/prose extraction and literal data preservation',flush=True)
        for v in ['# Source summary\n```json\n{"amount": 100}\n```', 'Summary only', raw[:-2], '```json\n'+raw[:-2]+'\n```', raw+'\n'+raw, '```json\n'+raw+'\n```\n```json\n'+raw[:-2], raw.replace('"version": 1','"version": 1,')]:
            assert not checks(v)['ok'],v[:100]
        print('PASS: source summary, invalid/truncated JSON, multiple answers rejected',flush=True)
        def mutate(fn):
            x=json.loads(raw);fn(x);return json.dumps(x)
        for v,code in [(mutate(lambda x:x['stories'][0].update(key='PPS-99999')),'story.missing'),(mutate(lambda x:x.update(stories=[])),'story.missing'),(mutate(lambda x:x['stories'][0].update(cases=[])),'case.none'),(mutate(lambda x:x['stories'][0]['cases'].append(None)),'json.structure'),(mutate(lambda x:x['stories'][0]['cases'][0].pop('id')),'json.structure'),(mutate(lambda x:x['stories'][0]['cases'][0].update(steps=[{'bad':True}])),'json.structure'),(mutate(lambda x:x['stories'][0].update(storyKey='PPS-99999')),'json.structure'),(mutate(lambda x:x['stories'][0].update(matrix={'groups':[None]})),'json.structure'),(mutate(lambda x:x['stories'][0]['cases'][0].update(expected=[])),'case.field'),(mutate(lambda x:x['stories'][0]['cases'].append(case)),'case.dupid')]:
            r=checks(v);assert not r['ok'] and code in r['codes'],r
        x=json.loads(raw);st=x['stories'][0];st['storyKey']=st.pop('key');st['testCases']=st.pop('cases');assert checks(json.dumps(x))['ok']
        assert p.evaluate('''([valid,bad])=>{const before=gCheckAnswer(gBatches()[0],valid).norm;return !gCheckAnswer(gBatches()[0],bad,before).ok;}''',[raw,mutate(lambda x:x['stories'][0].update(matrix={'groups':[None]}))])
        print('PASS: Story mismatch, missing/duplicate cases, malformed schema, aliases and review validation',flush=True)
        # Real input and paste controls, invalid input clears any previously accepted review.
        p.locator('#g6drop1 details summary').click();p.locator('#g6Paste1').fill('Summary only');p.locator('#g6PasteCheck1').click();assert p.locator('#g6Repair1').is_visible();assert not p.locator('#g6drop2').count()
        p.locator('#g6drop1 details summary').click();p.locator('#g6Paste1').fill(raw);p.locator('#g6PasteCheck1').click();assert p.locator('#g6drop2').count()==0 and p.locator('#g6Accept').is_visible()
        path=Path(td)/'answer.md';path.write_text('```json\n'+raw+'\n```');p.locator('#g6File1').set_input_files(str(path));p.wait_for_selector('#g6Accept');assert p.locator('#g6Accept').is_enabled()
        path=Path(td)/'summary.md';path.write_text('# Summary\n```json\n{"http": 200}\n```');p.locator('#g6File1').set_input_files(str(path));p.wait_for_selector('#g6Repair1');assert not p.locator('#g6Accept').count()
        print('PASS: paste/upload/repair/review UI; invalid replacement clears review',flush=True)
        # Large request retains all content, starts/ends with contract and downloads full UTF-8 file.
        p.evaluate('''()=>{G.p1=gBuildPack1(gBatches()[0]).replace('===== END DATA =====','ก'.repeat(213225)+'\\n===== END DATA =====');renderStep6();}''');assert p.locator('#g6Copy1File').is_visible()
        expected=p.evaluate('gForChat(G.p1,1)');assert expected.count('FINAL OUTPUT CONTRACT')>=2 and 'PPS-24515' in expected and 'answer.json' in expected
        with p.expect_download() as dl:p.locator('#g6Copy1File').click()
        assert dl.value.suggested_filename=='qa-request-g6p1.txt';assert dl.value.path().read_text()==expected
        print('PASS: 213,225-character request, full attachment download without truncation',flush=True)
        # Stale upload cannot overwrite the newest answer.
        assert p.evaluate('''async raw=>{const mk=(text,delay)=>({name:'answer.json',size:text.length,text:async()=>{await new Promise(r=>setTimeout(r,delay));return text;}});await Promise.all([gAnsTake(1,mk('old summary',80),gCheck1),gAnsTake(1,mk(raw,0),gCheck1)]);return G.raw1===raw;}''',raw)
        # Review and export the valid answer; make sure the generated workbook contains the case.
        p.evaluate('''raw=>{G.raw1=raw;gCheck1();}''',raw);p.locator('#g6Accept').click()
        p.wait_for_selector('#g6Approve'); p.locator('#g6AdvancedFinal-PPS-24515 > summary').click(); root='#aq-final-PPS-24515'; p.locator(root+'-paste').fill(json.dumps(report(p)));p.locator(root+'-import').click();p.locator(root+'-confirm').check();p.locator('#g6Approve').check();p.locator('#g6fname').fill('QA-AI-Regression.xlsx')
        with p.expect_download(timeout=10000) as dl:p.locator('#g6AdvancedExport').evaluate('(e)=>e.open=true');p.locator('#g6Export').click()
        from openpyxl import load_workbook
        import io; w=load_workbook(io.BytesIO(dl.value.path().read_bytes()),data_only=True); assert any('TC_PPS-24515_01'==c.value for sh in w for row in sh for c in row)
        print('PASS: accepted JSON reaches actual Excel export and case ID survives',flush=True)
        # Selected Story without an accepted answer cannot silently export an empty sheet.
        p.evaluate('''()=>{S.blocks[0].rows.push({key:'PPS-24516',summary:'Missing',inc:true});gSync();G.stage='review';renderStep6();}''')
        p.locator('#g6Approve').check();p.locator('#g6AdvancedExport').evaluate('(e)=>e.open=true');p.locator('#g6Export').click();assert 'PPS-24516' in p.locator('#s6msg').inner_text()
        print('PASS: incomplete selected Story blocks export',flush=True)
        assert not errors,errors
        print('PASS: stale upload protection; no uncaught page errors',flush=True)
        b.close()
if __name__=='__main__':main()
