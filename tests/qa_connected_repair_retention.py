#!/usr/bin/env python3
"""Connected AI regressions using synthetic mocked responses, no external API."""
import copy,json,os,shutil
from playwright.sync_api import sync_playwright
from qa_ai_quality_gate import setup
from qa_ai_repair_loop import fixture

def main():
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}));p=b.new_page();setup(p)
        valid=fixture();broken=copy.deepcopy(valid);broken['stories'][0]['cases'][0]['expected'].pop(2)
        worse=copy.deepcopy(broken);worse['stories'][0]['cases'][1]['priority']='bad'
        missing=copy.deepcopy(valid);missing['stories'][0]['cases'].pop()
        def raw(v):return v if isinstance(v,str) else json.dumps(v)
        def run(draft,repair,network=False):
            return p.evaluate('''async ([draft,repair,network])=>{AQ.retained.clear();AQ.first.clear();G.stage='p1';G.gen=null;G.p1=gBuildPack1(G.items);let calls=0;const orig=aiChat;aiChat=async()=>{calls++;if(calls===2&&network)throw Object.assign(new Error('Offline'),{code:'local_down'});return {text:calls===1?draft:repair,truncated:false};};try{await gRunAi();return {raw:G.raw1,has:!!G.c1,codes:G.f1.map(f=>f.code),error:G.genLast?.err?.code,calls,caseCount:G.c1?.stories[0]?.cases.length,retained:AQ.retained.get('PPS-24515')?.cases.length};}finally{aiChat=orig;}}''',[raw(draft),raw(repair),network])
        for name,replacement in [('unparseable repair','not json'),('regressive repair',worse),('removed case',missing)]:
            r=run(broken,replacement);assert r['has'] and json.loads(r['raw'])==broken and r['error']=='ai_unfixed' and r['caseCount']==2 and r['retained']==2,r;print('PASS '+name+' keeps repairable draft')
        r=run(broken,valid);assert r['has'] and json.loads(r['raw'])==valid and r['calls']==3,r;print('PASS genuine correction still progresses to review')
        r=run(broken,'',True);assert r['has'] and json.loads(r['raw'])==broken and r['error']=='local_down',r;print('PASS repair connection error retains draft')
        def bulk(draft,repair):
            return p.evaluate('''async ([draft,repair])=>{AQ.retained.clear();AQ.first.clear();const it=G.items[0],orig=aiChat;let calls=0;aiChat=async()=>({text:++calls===1?draft:repair,truncated:false});try{const r=await gAllOne(it,new AbortController().signal,{used:0},null);return {ok:r.ok,calls};}catch(e){return {error:e.code,calls,norm:e.best?.norm,codes:e.best?.f.map(f=>f.code)};}finally{aiChat=orig;}}''',[raw(draft),raw(repair)])
        r=bulk(broken,worse);assert r['error']=='ai_unfixed' and 'cp.missing' in r['codes'] and r['norm']['stories'][0]['cases'][1]['priority']==valid['stories'][0]['cases'][1]['priority'],r;print('PASS bulk repair does not replace original with new blocker')
        r=bulk(broken,valid);assert r['ok'] and r['calls']==3,r;print('PASS bulk genuine correction progresses')
        b.close();print('7/7 passed')
if __name__=='__main__':main()
