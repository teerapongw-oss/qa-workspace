#!/usr/bin/env python3
"""Real browser tests: repair a few invalid cases, keep the full baseline intact."""
import copy, json, os, shutil
from playwright.sync_api import sync_playwright
from qa_ai_quality_gate import setup
from qa_ai_repair_loop import fixture

def main():
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}))
        p=b.new_page(accept_downloads=True); errors=[]; p.on('pageerror',lambda e:errors.append(str(e)));setup(p)
        n=0
        def check(title,test):
            nonlocal n
            assert test,title
            n+=1;print('PASS '+title,flush=True)
        def load(raw):
            p.evaluate('''raw=>{AQ.retained.clear();AQ.first.clear();AQ.records.clear();AQ.history.clear();G.done.clear();G.stage='p1';G.raw1=JSON.stringify(raw);gCheck1()}''',raw)
        def codes():return p.evaluate('G.f1.map(f=>f.code)')
        def data():return p.evaluate('JSON.parse(G.raw1)')
        def prepare():
            p.locator('#g6PrepareTargeted').click();return json.loads(p.locator('#g6TargetedJson').input_value())
        def apply(x):
            p.locator('#g6TargetedJson').fill(json.dumps(x));p.locator('#g6ApplyTargeted').click()
        base=fixture(); x=copy.deepcopy(base); c=x['stories'][0]['cases'][0];c['steps'][0]='[ CP 01 ] Check log';c['expected'][0]='[CP 01] Verify recorded';c['matrix']['first']='X01, x1';load(x)
        check('invalid formatting still detected before opt-in repair','cp.format' in codes() and 'matrix.mark' in codes())
        p.locator('#g6FormatRepair').click()
        check('safe formatting repaired locally and accepted by normal validator',p.locator('#g6Accept').is_visible() and not {'cp.format','matrix.mark'}.intersection(codes()))
        check('format-only repair preserves case count and expected text',data()==base)
        x=copy.deepcopy(base);x['stories'][0]['cases'][0]['expected'].pop(2);load(x);req=prepare();check('target contains only failing case',len(req['cases'])==1 and req['cases'][0]['id']=='c1')
        with p.expect_download() as dl:p.locator('#g6DownloadTargeted').click()
        prompt=dl.value.path().read_text();check('target prompt includes exact request, original source and CP finding',req['requestId'] in prompt and 'CP3' in prompt and 'Verify rejected' in prompt and 'Second scenario' not in prompt)
        old=data();wrong=copy.deepcopy(req);wrong['requestId']='stale';apply(wrong);check('wrong request rejected without changing existing answer',data()==old and 'expired' in p.locator('#g6IncrementStatus').inner_text())
        wrong=copy.deepcopy(req);wrong['cases'][0]['id']='c2';apply(wrong);check('different case ID rejected without changes',data()==old and 'selected case IDs' in p.locator('#g6IncrementStatus').inner_text())
        wrong=copy.deepcopy(req);wrong['cases'][0]=copy.deepcopy(base['stories'][0]['cases'][0]);wrong['cases'][0]['priority']='unknown';apply(wrong);check('fix that introduces new validation blocker is rejected',data()==old and 'new blocking' in p.locator('#g6IncrementStatus').inner_text())
        apply(req);check('no-op repair is rejected without overwriting candidate',data()==old and 'did not reduce' in p.locator('#g6IncrementStatus').inner_text())
        req['cases'][0]=copy.deepcopy(base['stories'][0]['cases'][0]);p.locator('#g6TargetedFile').set_input_files({'name':'targeted-repair.json','mimeType':'application/json','buffer':json.dumps(req).encode()});p.wait_for_function("JSON.parse(document.querySelector('#g6TargetedJson').value).cases[0].expected.length===10");p.locator('#g6ApplyTargeted').click()
        check('actual targeted JSON upload repairs missing CP and preserves other case byte-equivalent',data()==base and p.locator('#g6Accept').is_visible())
        x=copy.deepcopy(base);x['stories'][0]['coverage']=[];load(x);req=prepare();check('coverage metadata repair targets no case',req['kind']=='metadata' and 'cases' not in req);req['changes']={'coverage':base['stories'][0]['coverage']};apply(req);check('coverage metadata correction preserves every case',data()==base and p.locator('#g6Accept').is_visible())
        x=copy.deepcopy(base);x['stories'][0]['cases'][0]['source']='';load(x);p.evaluate('gAcceptFirst()');check('repeat validation cannot silently convert missing source to pass','src.empty' in codes() and not p.locator('#g6Accept').is_visible());req=prepare();req['cases'][0]['source']='Story';apply(req);check('actual source correction passes',p.locator('#g6Accept').is_visible())
        x=copy.deepcopy(base);x['stories'][0]['cases'][0]['expected'].pop(2);load(x);req=prepare();req['cases'][0]=base['stories'][0]['cases'][0];old=data();p.evaluate("G.items[0].src[0].text+=' New requirement.'");apply(req);check('source change invalidates targeted request',data()==old and 'source changed' in p.locator('#g6IncrementStatus').inner_text())
        # Different services may legitimately return different outcomes for the same generic subject.
        p.evaluate('''()=>{const it=G.items[0];it.src=[{id:'s',kind:'text',slot:'story',name:'Story',text:'Check two API flows.'},{id:'a',kind:'text',slot:'spec',name:'API A',text:'Invalid request must be rejected.'},{id:'b',kind:'text',slot:'spec',name:'API B',text:'Invalid request must be accepted.'}];G.p1=gBuildPack1([it]);}''')
        x=copy.deepcopy(base);st=x['stories'][0];st['coverage']=[{'item':'S2:L1','from':'S2','cases':['c1']},{'item':'S3:L1','from':'S3','cases':['c2']}];st['cases'][0]['source']='S2';st['cases'][1]['source']='S3';st['cases'][0]['expected'][0]='[CP1] API Response: Verify that invalid request is rejected';st['cases'][1]['expected'][0]='[CP1] [API Response] Confirm invalid request is accepted';load(x)
        check('different API outcomes and explicit location/Verify prefixes do not create false blocks',not {'evidence.conflict','evidence.link','evidence.outcome'}.intersection(codes()) and p.locator('#g6Accept').is_visible())
        y=copy.deepcopy(x);y['stories'][0]['cases'][0]['expected'][0]='[CP1] API Response: Verify that invalid request is accepted';load(y);check('real wrong expected still blocked within relevant API','evidence.outcome' in codes() and 'evidence.link' in codes() and not p.locator('#g6Accept').is_visible())
        p.evaluate("G.items[0].src[1].text+='\\nInvalid request must be accepted.'");load(x);check('actual contradictory rules within same source remain blocked','evidence.conflict' in codes())
        check('no uncaught browser errors',not errors);print(f'{n}/{n} passed',flush=True);b.close()
if __name__=='__main__':main()
