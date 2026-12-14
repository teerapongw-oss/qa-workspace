#!/usr/bin/env python3
"""Risk-based prompt, scope evidence and explicit regeneration regression (no live AI)."""
import copy, json, os, shutil
from playwright.sync_api import sync_playwright
from qa_ai_quality_gate import setup
from qa_ai_repair_loop import fixture

def main():
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}))
        p=b.new_page(accept_downloads=True);errors=[];p.on('pageerror',lambda e:errors.append(str(e)));setup(p)
        n=0
        def check(title, condition):
            nonlocal n
            assert condition,title
            n+=1;print('PASS '+title,flush=True)
        check('standard default',p.evaluate("G.depth==='standard'"))
        for depth in ['core','standard','thorough']:
            for lang in ['en','th']:
                check(f'{depth}/{lang}: risk based generation and matrix',p.evaluate('''([d,l])=>{G.depth=d;G.lang=l;const r=gRules(l,d,true);const pack=gBuildPack1(G.items);return pack.includes('SCOPE S2:')&&pack.includes(r.depth)&&!pack.includes('every mandatory (M) request field ×')&&!pack.includes('ทุก field × ทุกแบบ')&&pack.includes('SOURCE REFERENCE: S1')}''',[depth,lang]))
        p.evaluate('''()=>{G.lang='en';G.depth='core';const it=G.items[0];it.mode='tech';it.src[0].text='Suggested Testing Approach: Verify cache configuration and account inquiry. Check DB. Verify persisted.';it.src.push({id:'spec',kind:'text',slot:'spec',name:'Unchanged API',text:'AC-99: Invalid request must be rejected.\\nValid request must be accepted.'});G.p1=gBuildPack1([it]);}''')
        check('mode detection uses Story not unrelated spec AC',p.evaluate("gDefaultMode(gStoryText(G.items[0]))==='tech'"))
        raw=fixture();st=raw['stories'][0];st['cases'][0]['source']='Suggested Testing Approach';st['coverage'][0]['from']='S1';st['coverage'].append({'item':'Verify DB','from':'S1','cases':['c1']})
        def validate(obj):
            return p.evaluate('''o=>{const r=gCheckAnswer(G.items,JSON.stringify(o));return {ok:r.ok,codes:r.f.map(x=>x.code)}}''',obj)
        check('missing spec with no scope reason is not silently accepted','cov.src' in validate(raw)['codes'] and 'evidence.anchor' in validate(raw)['codes'])
        scoped=copy.deepcopy(raw);scoped['stories'][0]['understanding']['rules']=['SCOPE S2: Unchanged validation contract; cache-only impact is tested through account inquiry.']
        check('one case can map multiple requirements; unchanged spec reason removes forced expansion',validate(scoped)['ok'] and not {'cov.src','evidence.anchor'}.intersection(validate(scoped)['codes']))
        bad=copy.deepcopy(scoped);bad['stories'][0]['understanding']['rules']=['SCOPE S9: Wrong source ID'];check('wrong scope ID cannot bypass source checks','cov.src' in validate(bad)['codes'])
        bad=copy.deepcopy(scoped);bad['stories'][0]['understanding']['rules']=['SCOPE S2: <reason>'];check('placeholder scope reason rejected','cov.src' in validate(bad)['codes'])
        p.evaluate("G.items[0].src[1].full=9999");check('truncated spec cannot be excluded by note','cov.src' in validate(scoped)['codes']);p.evaluate("delete G.items[0].src[1].full")
        p.evaluate("G.items[0].src[0].text+='\\nInvalid request must be rejected.'");check('Story explicit anchor still mandatory','evidence.anchor' in validate(scoped)['codes']);p.evaluate("G.items[0].src[0].text=G.items[0].src[0].text.split('\\n')[0]")
        bad=copy.deepcopy(scoped);bad['stories'][0]['coverage'].append({'item':'S2:L2','from':'S2','cases':['c1']});check('linked spec anchor outcome still validated','evidence.link' in validate(bad)['codes'])
        p.evaluate("G.items[0].mode='feature';G.items[0].src[0].text='AC-1: Verify cache configuration.'");check('missing Story AC cannot be scoped out','ac.none' in validate(scoped)['codes']);p.evaluate("G.items[0].mode='tech';G.items[0].src[0].text='Suggested Testing Approach: Verify cache configuration and account inquiry. Check DB. Verify persisted.'")
        p.evaluate('''o=>{G.raw1=JSON.stringify(o);gCheck1()}''',scoped)
        check('scope reason visible to human before accepting',p.get_by_text('Scope decisions — verify before approval',exact=False).is_visible())
        check('repair preserves prior cases by default',p.evaluate("gFixForChat([]).includes('Normal repair must retain existing case IDs')"))
        check('independent review prompt checks scope instead of full unchanged contracts',p.evaluate("(()=>{const s=aqSnapshot('PPS-24515','first');return aqPrompt(s,aqRemember(s)).includes('flag unsupported exclusions')})()"))
        check('explicit regeneration button displayed',p.locator('#g6OptimizeCases').is_visible())
        p.on('dialog',lambda d:d.accept());p.locator('#g6OptimizeCases').click();p.wait_for_function("G.stage==='p1' && !G.c1 && !AQ.retained.has('PPS-24515')")
        check('explicit regeneration clears only current unaccepted baseline',p.evaluate("G.p1.includes('SCOPE FIRST') && !G.raw1"))
        check('no uncaught browser errors',not errors);b.close();print(f'{n}/{n} passed',flush=True)
if __name__=='__main__':main()
