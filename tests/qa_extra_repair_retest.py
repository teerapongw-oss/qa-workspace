import copy,json,os,shutil
from playwright.sync_api import sync_playwright
from qa_ai_quality_gate import setup
from qa_ai_repair_loop import fixture

def run():
  rows=[]
  with sync_playwright() as pw:
    exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium'); b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {})); p=b.new_page(viewport={'width':1280,'height':900},accept_downloads=True); errors=[];p.on('pageerror',lambda e:errors.append(str(e)));setup(p);p.set_default_timeout(10000)
    def test(name,fn,expect,depth='thorough',prior=False,feature=False):
      raw=fixture();p.evaluate('''([depth,feature])=>{AQ.retained.clear();AQ.first.clear();AQ.records.clear();G.depth=depth;const it=G.items[0];it.mode=feature?'feature':'tech';it.src[0].text=feature?'AC-1 Send invalid request. AC-2 Verify rejected. AC-3 Check DB.':'Send invalid request. Verify rejected. Send valid request. Verify accepted. Check DB. Verify persisted. Check log. Verify recorded.';G.p1=gBuildPack1(G.items);}''',[depth,feature]);
      if feature:
        raw['stories'][0]['mode']='feature';raw['stories'][0]['cases'][0]['source']='AC-1, AC-2, AC-3';raw['stories'][0]['cases'][1]['source']='AC-1'
      if prior:p.evaluate('''raw=>{G.raw1=raw;gCheck1()}''',json.dumps(raw))
      fn(raw)
      p.locator('#g6File1').set_input_files({'name':'answer.json','mimeType':'application/json','buffer':json.dumps(raw).encode()});p.wait_for_function('!G.firstReading')
      actual='accept' if p.locator('#g6Accept').is_visible() else 'block'
      data=p.evaluate('''()=>({findings:G.f1.map(f=>f.code),blocking:gSimpleFindings(G.f1).map(f=>f.code),repair:!!document.querySelector('#g6CopyFix'),status:document.querySelector('#g6ValidationStatus')?.textContent})''')
      row=dict(name=name,expected=expect,actual=actual,pass_=actual==expect,**data);rows.append(row); print(json.dumps(row,ensure_ascii=False),flush=True)
    def c(x):return x['stories'][0]['cases'][0]
    def st(x):return x['stories'][0]
    test('CP1-CP10 baseline',lambda x:None,'accept')
    test('AC-3 omitted from sources',lambda x:c(x).update(source='AC-1, AC-2'),'block',feature=True)
    test('TCM x11 with ten CP',lambda x:c(x)['matrix'].update(last='x11'),'block')
    test('CP10 steps only',lambda x:c(x)['expected'].pop(),'block')
    test('Nonexistent CP in shared marks',lambda x:c(x)['matrix'].update(shared='x1,x12'),'block')
    test('TCM x3 removed but column covered elsewhere on first import',lambda x:(c(x)['matrix'].pop('third'),st(x)['cases'][1]['matrix'].update(third='x')),'accept')
    test('Repair drops TCM mark while column covered by another case',lambda x:(c(x)['matrix'].pop('third'),st(x)['cases'][1]['matrix'].update(third='x')),'block',prior=True)
    test('Repair drops entire TCM column and its mark',lambda x:(c(x)['matrix'].pop('last'),st(x)['matrix']['groups'][0]['params'][0]['values'].pop(3)),'block',prior=True)
    with p.expect_download() as dl:p.locator('#g6DownloadFix').click()
    prompt=dl.value.path().read_text();assert all(k in prompt for k in ['RETAINED PRIOR BASELINE','last=x10','"last":"x10"','"key":"last"']);print('PASS repair prompt includes retained TCM definition and mark',flush=True)
    p.once('dialog',lambda d:d.dismiss());p.locator('#g6ConfirmTCMChange').click();assert not p.locator('#g6Accept').is_visible();print('PASS decline intentional TCM change keeps block',flush=True)
    p.once('dialog',lambda d:d.accept());p.locator('#g6ConfirmTCMChange').click();assert p.locator('#g6Accept').is_visible();print('PASS deliberate TCM removal after confirmation allows revalidation',flush=True)
    test('TCM removal with CP loss',lambda x:(c(x)['steps'].pop(),c(x)['expected'].pop(),c(x)['matrix'].pop('last'),st(x)['matrix']['groups'][0]['params'][0]['values'].pop(3)),'block',prior=True)
    p.once('dialog',lambda d:d.accept());p.locator('#g6ConfirmTCMChange').click();assert not p.locator('#g6Accept').is_visible();assert 'repair.cp' in p.evaluate('G.f1.map(f=>f.code)');print('PASS confirmation does not override missing CP blocker',flush=True)
    test('Repair keeps CP label but removes substantive check',lambda x:c(x)['expected'].__setitem__(9,'[CP10] OK'),'accept',prior=True)
    assert 'repair.changedcp' in rows[-1]['findings']
    test('Known limit: structurally valid but wrong source outcome',lambda x:c(x)['expected'].__setitem__(0,'[CP1] Invalid request is accepted'),'accept')
    test('Known limit: first answer omits entire CP10 pair and TCM key',lambda x:(c(x)['steps'].pop(),c(x)['expected'].pop(),c(x)['matrix'].pop('last'),st(x)['matrix']['groups'][0]['params'][0]['values'].pop(3)),'accept')
    test('Thorough mode uncovered TCM value',lambda x:c(x)['matrix'].pop('last'),'block')
    test('Standard mode uncovered TCM value',lambda x:c(x)['matrix'].pop('last'),'block',depth='standard')
    test('Core mode uncovered TCM value',lambda x:c(x)['matrix'].pop('last'),'block',depth='core')
    test('Case without any TCM marks, other cases cover all keys',lambda x:st(x)['cases'][1].update(matrix={}),'accept')
    test('Missing coverage whole array',lambda x:st(x).update(coverage=[]),'block')
    test('Wrong story mode bypasses explicit AC coverage',lambda x:(st(x).update(mode='tech'),c(x).update(source='Story'),st(x)['cases'][1].update(source='Story')),'block',feature=True)
    print('BROWSER ERRORS',errors,flush=True);assert not errors; b.close()
  assert all(r['pass_'] for r in rows), rows
  print(f"{sum(r['pass_'] for r in rows)}/{len(rows)} passed",flush=True)
if __name__=='__main__':run()
