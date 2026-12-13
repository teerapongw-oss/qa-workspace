#!/usr/bin/env python3
"""Negative tests for optional evidence review and targeted repair, using real browser code."""
import copy, json, os, shutil
from playwright.sync_api import sync_playwright
from qa_ai_quality_gate import setup, report
from qa_ai_repair_loop import fixture


def main():
    results=[]
    with sync_playwright() as pw:
        exe=os.environ.get('CHROMIUM_PATH') or shutil.which('chromium')
        b=pw.chromium.launch(**({'executable_path':exe,'args':['--no-sandbox']} if exe else {}))
        p=b.new_page(accept_downloads=True); errors=[];p.on('pageerror',lambda e:errors.append(str(e)));setup(p)
        raw=fixture()
        def check(name,cond,detail=''):
            results.append(bool(cond));print(('PASS' if cond else 'FAIL')+' '+name+' '+str(detail),flush=True)
        def reset():
            p.evaluate('''raw=>{AQ.records.clear();AQ.retained.clear();AQ.first.clear();AQ.history.clear();G.done.clear();G.stage='p1';G.raw1=raw;gCheck1()}''',json.dumps(raw))
        def import_report(stage,data):
            return p.evaluate('''([stage,data])=>{const s=aqSnapshot('PPS-24515',stage),r=aqRemember(s);return aqImport(s,r,data)}''',[stage,data])
        def flagged(stage):
            r=report(p,stage);r['caseReviews'][0]['checkpoints'][0]['status']='incorrect';r['findings']=[{'id':'F1','type':'CHECKPOINT_MISMATCH','severity':'high','caseIds':['c1'],'requirementIds':['R1'],'sourceId':'S1','quote':r['requirements'][0]['quote'],'message':'Correct CP1 expected result','action':'UPDATE_CASE','question':''}];return r
        reset();check('no attempted optional review permits first answer',p.evaluate('gKnownReviewIssues(G.items).length===0'))
        assert import_report('first',json.dumps(flagged('first')))
        check('known first review finding blocks acceptance',p.evaluate('gKnownReviewIssues(G.items).length>0'))
        assert not import_report('first','{truncated')
        check('malformed replacement cannot clear first review blocker',p.evaluate('gKnownReviewIssues(G.items).length>0'))
        p.evaluate('renderStep6()');check('first answer Continue button is hidden after failed review import',not p.locator('#g6Accept').is_visible())
        assert import_report('first',json.dumps(report(p,'first')))
        check('correct report restores first-answer eligibility',p.evaluate('gKnownReviewIssues(G.items).length===0'))
        reset();p.evaluate('gAcceptFirst()');assert p.evaluate("G.done.has('PPS-24515')")
        check('no attempted optional final review permits local draft',p.evaluate('aqSimpleFinalGate().length===0'))
        assert import_report('final',json.dumps(flagged('final')))
        check('known final review finding blocks local export',p.evaluate('aqSimpleFinalGate().length>0'))
        assert not import_report('final','{truncated')
        check('malformed replacement cannot clear final export blocker',p.evaluate('aqSimpleFinalGate().length>0'))
        p.evaluate('renderStep6()');p.locator('#g6Approve').check();p.locator('#g6LocalExport').click();check('actual local export UI blocks invalid independent report','Web validation blocked export' in p.locator('#s6msg').inner_text(),p.locator('#s6msg').inner_text())
        assert import_report('final',json.dumps(report(p,'final')))
        check('correct replacement restores local export eligibility',p.evaluate('aqSimpleFinalGate().length===0'))
        reset();r=flagged('first');assert import_report('first',json.dumps(r))
        def repair(name,fn,expected):
            c=copy.deepcopy(raw['stories'][0]['cases'][0]);fn(c)
            o={'version':1,'requestId':r['requestId'],'storyKey':'PPS-24515','operations':[{'findingId':'F1','action':'UPDATE_CASE','caseId':'c1','value':c}]}
            z=p.evaluate('''o=>{const s=aqSnapshot('PPS-24515','first'),r=aqRemember(s);try{return {ok:true,out:aqRepair(s,r,JSON.stringify(o),r.report.findings)}}catch(e){return {ok:false,error:e.message}}}''',o)
            check(name,z['ok']==expected,z.get('error',''))
        repair('approved targeted change retaining checkpoint and TCM',lambda c:c['expected'].__setitem__(0,'[CP1] Verify rejected'),True)
        repair('targeted repair cannot silently delete CP10 pair',lambda c:(c['steps'].pop(),c['expected'].pop(),c['matrix'].update(last='x9')),False)
        repair('targeted repair cannot silently drop TCM mark covered by c2',lambda c:c['matrix'].pop('first'),False)
        # An explicitly selected removal may still be previewed, with updated coverage.
        r=report(p,'first');base_f={'type':'DUPLICATE_TEST_CASE','severity':'low','caseIds':['c2'],'requirementIds':['R1'],'sourceId':'S1','quote':r['requirements'][0]['quote'],'message':'Explicit removal fixture','question':''};r['findings']=[dict(base_f,id='F1',action='REMOVE_CASE'),dict(base_f,id='F2',action='UPDATE_COVERAGE')];assert import_report('first',json.dumps(r))
        o={'version':1,'requestId':r['requestId'],'storyKey':'PPS-24515','operations':[{'findingId':'F1','action':'REMOVE_CASE','caseId':'c2'},{'findingId':'F2','action':'UPDATE_COVERAGE','value':[{'item':'Reverse payment','from':'Story','cases':['c1']}]}]}
        z=p.evaluate('''o=>{const s=aqSnapshot('PPS-24515','first'),r=aqRemember(s);try{return {ok:true,ids:aqRepair(s,r,JSON.stringify(o),r.report.findings).story.cases.map(c=>c.id)}}catch(e){return {ok:false,error:e.message}}}''',o)
        check('explicit case removal remains previewable with updated coverage',z.get('ids')==['c1'],z)
        check('no uncaught browser errors',not errors,errors)
        b.close()
    print(f'{sum(results)}/{len(results)} passed',flush=True);assert all(results)
if __name__=='__main__':main()
