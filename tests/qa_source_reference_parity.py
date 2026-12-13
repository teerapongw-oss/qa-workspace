#!/usr/bin/env python3
"""Source IDs, exact filenames and ambiguity through the real answer upload UI."""
import copy, json, os, shutil
from playwright.sync_api import sync_playwright
from qa_ai_quality_gate import setup
from qa_ai_repair_loop import fixture

def main():
    failures=[]; n=0
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        browser=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}))
        p=browser.new_page(accept_downloads=True); errors=[];p.on('pageerror',lambda e:errors.append(str(e)));setup(p)
        def run(name, names, refs, expected, excluded=False, shared=False):
            nonlocal n
            p.evaluate('''([names,excluded,shared])=>{const it=G.items[0];AQ.retained.clear();AQ.first.clear();AQ.history.clear();AQ.records.clear();G.shared=[];it.src=[{id:'story-1',kind:'text',slot:'story',name:'Story',text:'Reverse payment.'}];if(excluded)it.src.push({id:'excluded',kind:'text',slot:'spec',name:'Excluded',text:'Old context',off:true});names.forEach((name,i)=>(shared&&i===names.length-1?G.shared:it.src).push({id:'spec-'+i,kind:'text',slot:'spec',name,text:'Verify payment response.'}));G.p1=gBuildPack1([it]);G.c1=null;G.raw1='';G.f1=[];G.firstError='';renderStep6()}''',[names,excluded,shared])
            x=fixture();x['stories'][0]['coverage'] += [{'item':'Response check','from':ref,'cases':['c1']} for ref in refs]
            p.locator('#g6File1').set_input_files({'name':'answer.json','mimeType':'application/json','buffer':json.dumps(x).encode()});p.wait_for_function('!G.firstReading')
            actual=p.locator('#g6Accept').is_visible(); codes=p.evaluate('G.f1.map(x=>x.code)');n+=1
            if actual!=expected or (not expected and 'cov.src' not in codes):failures.append((name,expected,actual,codes));print('FAIL',failures[-1],flush=True)
            else:print('PASS',name,flush=True)
        run('canonical source ID S2', ['Payment API.pdf.txt'],['S2'],True)
        run('exact filename', ['Payment API.pdf.txt'],['Payment API.pdf.txt'],True)
        run('source ID line reference', ['Payment API.pdf.txt'],['S2:L1'],True)
        run('legacy typed filename', ['Payment API.pdf.txt'],['API spec — Payment API.pdf.txt'],True)
        run('short substring cannot cover full filename', ['Payment API.pdf.txt'],['Payment'],False)
        run('two similarly named specs each require coverage', ['Payment','Payment API.pdf.txt'],['Payment API.pdf.txt'],False)
        run('duplicate names need explicit source IDs', ['Spec.txt','Spec.txt'],['Spec.txt'],False)
        run('duplicate names resolved via both IDs', ['Spec.txt','Spec.txt'],['S2','S3'],True)
        run('excluded source retains numbering', ['Spec.txt'],['S3'],True,excluded=True)
        run('shared spec included in same numbering', ['First.txt','Shared.txt'],['S2','S3'],True,shared=True)
        run('unknown source ID cannot replace document reference', ['Spec.txt'],['S99'],False)
        run('out-of-range source line', ['Spec.txt'],['S2:L999'],False)
        run('literal name resembling typed prefix', ['Other notes — Spec.txt'],['Other notes — Spec.txt'],True)
        run('no coverage for second spec', ['First.txt','Second.txt'],['S2'],False)
        # An extra invented source cannot be accepted just because all specs are also covered.
        p.evaluate("G.items[0].src=G.items[0].src.slice(0,1);G.shared=[];AQ.retained.clear();AQ.first.clear();G.p1=gBuildPack1(G.items)")
        x=fixture();x['stories'][0]['coverage'][0]['from']='fabricated.txt'
        r=p.evaluate("raw=>{const z=gCheckAnswer(G.items,raw);return {ok:z.ok,codes:z.f.map(f=>f.code)}}",json.dumps(x))
        assert not r['ok'] and 'evidence.source' in r['codes'],r
        n+=1;print('PASS invented coverage source without explicit anchors is rejected',flush=True)
        p.evaluate("G.items[0].src.push({id:'a',name:'Duplicate.txt',slot:'spec',kind:'text',text:'Alpha context'},{id:'b',name:'Duplicate.txt',slot:'spec',kind:'text',text:'Beta context'});G.shared.push({id:'c',name:'Shared.txt',slot:'spec',kind:'text',text:'Gamma context'})")
        prompt=p.evaluate('gBuildPack1(G.items)'); review=p.evaluate('gBuildPack2(G.items,{stories:[]})')
        for txt in [prompt,review]:
            assert 'SOURCE REFERENCE: S2\n[API spec — Duplicate.txt]\nAlpha context' in txt
            assert 'SOURCE REFERENCE: S3\n[API spec — Duplicate.txt]\nBeta context' in txt
            assert 'SOURCE REFERENCE: PPS-24515=S4\n[API spec — Shared.txt]\nGamma context' in txt
        n+=1;print('PASS generation and review prompts map source IDs to actual data blocks',flush=True)
        assert not errors,errors
        browser.close()
    print(f'{n-len(failures)}/{n} passed',flush=True)
    assert not failures,failures
if __name__=='__main__':main()
