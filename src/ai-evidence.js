/* Source-grounded checks. Never claim exhaustive requirement or business verification. */
const aqFold = x => aqNorm(x).toLowerCase();

function aqAnchors(it) {
  const {sources} = aqSources(it), out = [];
  for (const src of sources) {
    if (!src.complete) continue;
    const lines = src.text.split(/\r?\n/);
    lines.forEach((raw, i) => {
      const quote = raw.trim();
      // Only explicit AC headings and short declarative modal sentences. Other text remains in the source.
      const ac = quote.match(/^AC[\s._\-:#]*0*(\d{1,3})\b/i);
      const modal = quote.length <= 600 && /^[\p{L}]/u.test(quote) && /\b(?:must|shall|required to)\b/i.test(quote);
<<<<<<< HEAD
      if (ac || modal || (quote.includes('ต้อง') && aqRuleOutcome(quote))) out.push({id:src.id+':L'+(i+1), sourceId:src.id, name:src.name, quote, ac:ac?Number(ac[1]):null});
=======
      if (ac || modal || (quote.includes('ต้อง') && aqRuleOutcome(quote))) out.push({id:src.id+':L'+(i+1), sourceId:src.id, slot:src.slot, name:src.name, quote, ac:ac?Number(ac[1]):null});
>>>>>>> fix/full-regression-validation
    });
  }
  return out;
}
// Use one source-reference resolver for explicit anchors and file-level coverage.
// Never let a substring or an ambiguous filename stand in for a different document.
function aqResolveSource(from, sources) {
  const f=aqFold(from).replace(/^\[|\]$/g,'').trim();
  if(!f)return null;
  const id=f.match(/^(s[1-9]\d*)(?::l([1-9]\d*))?$/);
  if(id){
    const src=sources.find(s=>aqFold(s.id)===id[1]);
    if(!src)return null;
    if(id[2]&&(!Number.isSafeInteger(+id[2])||+id[2]>src.text.split(/\r?\n/).length))return null;
    return {id:src.id,line:id[2]?+id[2]:null};
  }
  const direct=sources.filter(s=>aqFold(s.name)===f);
  if(direct.length)return direct.length===1?{id:direct[0].id,line:null}:null;
  const name=f.replace(/^(api spec|user story|spec \/ design|other[^—]*|อื่น ๆ[^—]*)\s*—\s*/, '').replace(/^pdf:\s*/, '');
  const exact=sources.filter(s=>aqFold(s.name)===name);
  const matches=exact.length?exact:sources.filter(s=>{const n=aqFold(s.name);return n&&(name.startsWith(n+' —')||name.startsWith(n+' :'));});
  return matches.length===1?{id:matches[0].id,line:null}:null;
}
function aqAnchorMatch(item,a) {
  const v=aqFold(item), id=aqFold(a.id);
  return v===id || (v.startsWith(id) && /^[\s:—–|]/.test(v.slice(id.length))) || v===aqFold(a.quote);
}
<<<<<<< HEAD
function aqRuleOutcome(line) {
  // Deliberately limited to one explicit subject and positive/negative outcome.
  const thai=aqFold(line).replace(/^\[cp\d+\]\s*/,'').replace(/^ac[\s._\-:#]*\d+\s*[:.\-]?\s*/,'').match(/^คำขอ(?:ที่)?(ไม่ถูกต้อง|ถูกต้อง|ซ้ำ)\s*(?:ต้องถูก|ถูก|ได้รับการ)(ปฏิเสธ|ยอมรับ)[.!]?$/);
  if(thai)return {subject:({'ไม่ถูกต้อง':'invalid request','ถูกต้อง':'valid request','ซ้ำ':'duplicate request'})[thai[1]],outcome:thai[2]==='ปฏิเสธ'?'rejected':'accepted'};
  const m=aqFold(line).replace(/^\[cp\d+\]\s*/,'').replace(/^ac[\s._\-:#]*\d+\s*[:.\-]?\s*/,'').match(/^(?:the\s+)?(invalid request|valid request|duplicate request|duplicate transaction)\s+(?:must be|shall be|is|will be)\s+(accepted|rejected)\s*[.!]?$/);
=======
// Expected results are instructed to include location and "Verify". Strip only
// recognized presentation prefixes before matching the explicit rule grammar.
function aqRuleText(line){
  return aqFold(line).replace(/^\[cp\d+\]\s*/,'').replace(/^ac[\s._\-:#]*\d+\s*[:.\-]?\s*/,'')
    .replace(/^(?:\[(?:api response|http response|database|db|redis|valkey|logs?|opensearch|kafka|callback)\]|(?:api response|http response|database|db|redis|valkey|logs?|opensearch|kafka|callback)\s*[:—])\s*/,'')
    .replace(/^(?:verify|check|confirm)(?: that)?\s+|^ตรวจสอบว่า\s*/,'');
}
function aqRuleOutcome(line) {
  // Deliberately limited to one explicit subject and positive/negative outcome.
  const thai=aqRuleText(line).match(/^คำขอ(?:ที่)?(ไม่ถูกต้อง|ถูกต้อง|ซ้ำ)\s*(?:ต้องถูก|ถูก|ได้รับการ)(ปฏิเสธ|ยอมรับ)[.!]?$/);
  if(thai)return {subject:({'ไม่ถูกต้อง':'invalid request','ถูกต้อง':'valid request','ซ้ำ':'duplicate request'})[thai[1]],outcome:thai[2]==='ปฏิเสธ'?'rejected':'accepted'};
  const m=aqRuleText(line).match(/^(?:the\s+)?(invalid request|valid request|duplicate request|duplicate transaction)\s+(?:must be|shall be|is|will be)\s+(accepted|rejected)\s*[.!]?$/);
>>>>>>> fix/full-regression-validation
  return m?{subject:m[1],outcome:m[2]}:null;
}
// Exact unconditional HTTP rules only; leave complex business conditions for review.
function aqHttpRule(line) {
<<<<<<< HEAD
  const t=aqFold(line).replace(/^\[cp\d+\]\s*/,'').replace(/^ac[\s._\-:#]*\d+\s*[:.\-]?\s*/,'');
=======
  const t=aqRuleText(line);
>>>>>>> fix/full-regression-validation
  const m=t.match(/^http status for (invalid request|valid request|duplicate request|duplicate transaction) (?:must be|shall be|is|will be) ([1-5]\d{2})[.!]?$/);
  return m?{subject:'http:'+m[1],outcome:m[2]}:null;
}
function aqExplicitRule(text){return aqRuleOutcome(text)||aqHttpRule(text);}
function aqLocation(s) {
  const t=aqFold(s), hits=[];
<<<<<<< HEAD
  for(const [name,pattern] of [['DB',/\b(?:database|db)\b/],['Redis',/\bredis\b/],['Log',/\b(?:log|logs|opensearch)\b/],['Kafka',/\bkafka\b/],['Callback',/\bcallback\b/],['API Response',/\b(?:api response|http response)\b/]]) if(pattern.test(t))hits.push(name);
=======
  for(const [name,pattern] of [['DB',/\b(?:database|db)\b/],['Redis',/\b(?:redis|valkey)\b/],['Log',/\b(?:log|logs|opensearch)\b/],['Kafka',/\bkafka\b/],['Callback',/\bcallback\b/],['API Response',/\b(?:api response|http response)\b/]]) if(pattern.test(t))hits.push(name);
>>>>>>> fix/full-regression-validation
  return hits.length===1?hits[0]:null;
}
function aqExpectedLocation(line) {
  // Only a labelled location is authoritative enough to block; incidental keyword mentions are not.
<<<<<<< HEAD
  const m=aqFold(line).replace(/^\[cp\d+\]\s*/,'').match(/^(?:\[(database|db|redis|logs?|opensearch|kafka|callback|api response|http response)\]|(database|db|redis|logs?|opensearch|kafka|callback|api response|http response)\s*[:—])/);
  return m?aqLocation(m[1]||m[2]):null;
}
function aqEvidenceChecks(st,it) {
  const out=[], add=(code,detail,id)=>out.push({lvl:'err',code,story:st.key,id,detail});
  const anchors=aqAnchors(it), byId=new Map(st.cases.map(c=>[c.id,c]));
  const {sources}=aqSources(it);
  const sourceMatch=(from,a)=>{const ref=aqResolveSource(from,sources);return ref&&ref.id===a.sourceId&&(ref.line===null||a.id===ref.id+':L'+ref.line);};
  const rules=anchors.map(a=>({...a,rule:aqExplicitRule(a.quote)})).filter(a=>a.rule);
  const outcomesBySubject=new Map();
  for(const a of rules){if(!outcomesBySubject.has(a.rule.subject))outcomesBySubject.set(a.rule.subject,new Set());outcomesBySubject.get(a.rule.subject).add(a.rule.outcome);}
  for(const [subject,outcomes] of outcomesBySubject)if(outcomes.size>1)add('evidence.conflict','Conflicting explicit source rules for '+subject+' · '+rules.filter(a=>a.rule.subject===subject).map(a=>a.id+' '+a.quote).join(' | '));
=======
  const m=aqFold(line).replace(/^\[cp\d+\]\s*/,'').match(/^(?:\[(database|db|redis|valkey|logs?|opensearch|kafka|callback|api response|http response)\]|(database|db|redis|valkey|logs?|opensearch|kafka|callback|api response|http response)\s*[:—])/);
  return m?aqLocation(m[1]||m[2]):null;
}
// A source scope note is reviewable evidence, not proof of correctness. Incomplete sources cannot be excluded this way.
function aqScopeNote(st,src){
  return src.complete && src.slot==='spec' && (st.understanding?.rules||[]).some(line=>{const m=String(line).match(/^SCOPE (S[1-9]\d*):\s*(.+)$/i);return m&&m[1].toUpperCase()===src.id&&m[2].trim().length>=8&&!/[<>]/.test(m[2]);});
}
// Story and other non-spec rules are mandatory. API anchors remain mandatory unless a scope note exists; cited anchors are always checked;
// unrelated spec anchors remain candidates for human/independent scope review.
function aqRequiredAnchors(it,st){
  const {sources}=aqSources(it);
  return aqAnchors(it).filter(a=>a.slot!=='spec'||!aqScopeNote(st,sources.find(src=>src.id===a.sourceId))||(st.coverage||[]).some(v=>aqResolveSource(v.from,sources)?.id===a.sourceId&&aqAnchorMatch(v.item,a)));
}
function aqEvidenceChecks(st,it) {
  const out=[], add=(code,detail,id)=>out.push({lvl:'err',code,story:st.key,id,detail});
  const anchors=aqRequiredAnchors(it,st), byId=new Map(st.cases.map(c=>[c.id,c]));
  const {sources}=aqSources(it);
  const sourceMatch=(from,a)=>{const ref=aqResolveSource(from,sources);return ref&&ref.id===a.sourceId&&(ref.line===null||a.id===ref.id+':L'+ref.line);};
  const rules=anchors.map(a=>({...a,rule:aqExplicitRule(a.quote)})).filter(a=>a.rule);
  // Identical generic subjects in different API documents are not the same business rule.
  const ruleKey=a=>JSON.stringify([a.sourceId,a.rule.subject]);
  const outcomesBySubject=new Map();
  for(const a of rules){const k=ruleKey(a);if(!outcomesBySubject.has(k))outcomesBySubject.set(k,new Set());outcomesBySubject.get(k).add(a.rule.outcome);}
  for(const [key,outcomes] of outcomesBySubject)if(outcomes.size>1)add('evidence.conflict','Conflicting explicit rules within source '+JSON.parse(key).join(' / ')+' · '+rules.filter(a=>ruleKey(a)===key).map(a=>a.id+' '+a.quote).join(' | '));
>>>>>>> fix/full-regression-validation
  for (const a of anchors) {
    const linked=(st.coverage||[]).filter(v=>sourceMatch(v.from,a)&&aqAnchorMatch(v.item,a)).flatMap(v=>v.cases.map(id=>byId.get(id)).filter(Boolean));
    if(!linked.length){add('evidence.anchor',a.id+' · '+a.name+' · '+a.quote);continue;}
    const rule=aqExplicitRule(a.quote);
<<<<<<< HEAD
    if(rule&&outcomesBySubject.get(rule.subject).size===1&&!linked.some(c=>c.expected.some(line=>{const e=aqExplicitRule(line);return e&&e.subject===rule.subject&&e.outcome===rule.outcome;})))add('evidence.link',a.id+' · '+a.quote+' · linked cases '+[...new Set(linked.map(c=>c.id))].join(', ')+' lack a matching explicit expected outcome');
=======
    if(rule&&outcomesBySubject.get(JSON.stringify([a.sourceId,rule.subject])).size===1&&!linked.some(c=>c.expected.some(line=>{const e=aqExplicitRule(line);return e&&e.subject===rule.subject&&e.outcome===rule.outcome;})))add('evidence.link',a.id+' · '+a.quote+' · linked cases '+[...new Set(linked.map(c=>c.id))].join(', ')+' lack a matching explicit expected outcome');
>>>>>>> fix/full-regression-validation
  }
  for(const v of st.coverage||[]){if(!v.from.trim())add('evidence.source','Coverage item has no source: '+v.item);else if(!aqResolveSource(v.from,sources))add('evidence.source','Unknown, ambiguous or out-of-range source reference: '+v.from+' · '+v.item);}
  for(const c of st.cases)if(!c.baComment && c.expected.some(x=>/<[^>]+>/.test(x)))add('evidence.question','Expected contains an unresolved placeholder; ask BA/PO in baComment',c.id);
  const columns=new Map(st.matrix.groups.flatMap(g=>g.params.flatMap(p=>p.values.map(v=>[v.key,aqLocation(g.title+' '+p.name+' '+v.label)]))));
  for(const c of st.cases){
<<<<<<< HEAD
    for(const line of c.expected){
      const got=aqExplicitRule(line);if(!got)continue;
      const relevant=rules.filter(a=>a.rule.subject===got.subject), outcomes=new Set(relevant.map(a=>a.rule.outcome));
=======
    const refs=new Set((st.coverage||[]).filter(v=>v.cases.includes(c.id)).map(v=>aqResolveSource(v.from,sources)?.id).filter(Boolean));
    const own=aqResolveSource(c.source,sources);if(own)refs.add(own.id);
    for(const line of c.expected){
      const got=aqExplicitRule(line);if(!got)continue;
      // Do not compare an account-close expected against an unrelated inquiry contract.
      const relevant=rules.filter(a=>a.rule.subject===got.subject&&(refs.has(a.sourceId)||(!refs.size&&a.slot==='story'))), outcomes=new Set(relevant.map(a=>a.rule.outcome));
>>>>>>> fix/full-regression-validation
      if(outcomes.size===1&&!outcomes.has(got.outcome))add('evidence.outcome',line+' contradicts '+relevant[0].id+' · '+relevant[0].quote,c.id);
    }
    for(const [key,marks] of Object.entries(c.matrix)){
      const loc=columns.get(key);if(!loc||!gMark(marks))continue;
      for(const mark of marks.split(',')){
        const n=mark==='x'?1:Number(mark.slice(1));
        const exp=c.expected.find(t=>new RegExp('^\\s*\\[CP'+n+'\\]','i').test(t));
        const actual=aqExpectedLocation(exp||'');
        if(actual&&actual!==loc)add('evidence.tcm',key+'='+mark+' expects '+loc+' but CP'+n+' is explicitly labelled '+actual,c.id);
      }
    }
  }
  return out;
}
function aqMatrixDefinitions(st){return new Map(st.matrix.groups.flatMap(g=>g.params.flatMap(p=>p.values.map(v=>[v.key,[g.title,p.name,v.label]]))));}
function aqContentDiff(before,after){const rows=gDiff({stories:[before]},{stories:[after]});for(const field of ['coverage','understanding','mode'])if(!gEq(before[field],after[field]))rows.push({kind:'changed',field,story:after.key,from:before[field],to:after[field]});return rows;}
function aqDiffPanel(st){const first=AQ.first.get(st.key);if(!first)return null;const before=gNormalize({stories:[first]}).stories[0],rows=aqContentDiff(before,st);if(!rows.length)return null;const root=h('details',{class:'aq-panel aq-version'},h('summary',{text:L('Changes since first answer','สิ่งที่เปลี่ยนจากคำตอบแรก')+' ('+rows.length+') · '+st.key}));const list=h('div',{}),filter=h('input',{type:'search','aria-label':L('Search changes','ค้นหาการเปลี่ยนแปลง'),placeholder:'Case ID / field'});let page=0;const size=20,nav=h('div',{class:'q3-toolbar'}),prev=gBtn(null,L('Previous','ก่อนหน้า'),()=>{page--;paint();},'ghost'),next=gBtn(null,L('Next','ถัดไป'),()=>{page++;paint();},'ghost'),count=h('span',{'aria-live':'polite'});nav.append(prev,count,next);function paint(){const found=rows.filter(x=>aqFold([x.id,x.field,x.kind,JSON.stringify(x.from),JSON.stringify(x.to)].join(' ')).includes(aqFold(filter.value)));page=Math.max(0,Math.min(page,Math.ceil(found.length/size)-1));prev.disabled=page===0;next.disabled=(page+1)*size>=found.length;count.textContent=found.length?`${page*size+1}–${Math.min((page+1)*size,found.length)} / ${found.length}`:'0';list.replaceChildren(...found.slice(page*size,(page+1)*size).map(x=>h('details',{class:'aq-finding'},h('summary',{text:[x.id,x.kind,x.field||''].filter(Boolean).join(' · ')}),h('b',{text:L('Before','ก่อน')}),h('pre',{text:JSON.stringify(x.from??null,null,2)}),h('b',{text:L('After','หลัง')}),h('pre',{text:JSON.stringify(x.to??null,null,2)}))));}filter.addEventListener('input',()=>{page=0;paint();});root.append(h('p',{class:'hint',text:L('Review against original sources before approving.','ตรวจเทียบต้นฉบับก่อนรับรอง')}),h('div',{class:'q3-toolbar'},filter),nav,list);paint();return root;}
function aqSensitiveKinds(text){const t=String(text||''),hits=[];if(/\b(?:github_pat_[A-Za-z0-9_]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|sk-(?:proj-)?[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16})\b/.test(t))hits.push('API / access token');if(/-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/.test(t))hits.push('Private key');if(/\bBearer\s+[A-Za-z0-9._~-]{25,}/i.test(t))hits.push('Bearer token');if(/\b(?:password|passwd|client_secret|api[_-]?key|access[_-]?token)\s*[:=]\s*[\"']?[A-Za-z0-9_./+~!@#$%^&*=-]{12,}/i.test(t))hits.push('Possible assigned credential');return hits;}
function aqPermitOutbound(text){const hits=aqSensitiveKinds(text);return !hits.length||window.confirm(L('Possible sensitive data ('+hits.join(', ')+'). Do not send credentials or restricted data. Continue only if authorised?','พบรูปแบบข้อมูลลับ ('+hits.join(', ')+') ห้ามส่ง Credential หรือข้อมูลที่ไม่ได้รับอนุญาต ยืนยันเฉพาะเมื่อได้รับอนุญาตให้ส่ง?'));}

// Check after JSON.parse has established valid syntax. JSON.parse otherwise silently
// overwrites repeated keys, including escaped spellings of the same key.
function aqStrictJson(text){
  const value=JSON.parse(text), stack=[], tokens=/"(?:\\[\s\S]|[^"\\])*"|[{}\[\]:,]/g;let hit;
  while((hit=tokens.exec(text))){const t=hit[0];
    if(t==='{'||t==='['){stack.push(t==='{'?new Set():null);if(stack.length>128)throw err2('JSON nesting exceeds 128 levels.','JSON ซ้อนเกิน 128 ระดับ');}
    else if(t==='}'||t===']')stack.pop();
    else if(t[0]==='"'&&stack.length&&stack[stack.length-1]!==null){let i=tokens.lastIndex;while(i<text.length&&/\s/.test(text[i]))i++;if(text[i]!==':')continue;
      const key=JSON.parse(t), keys=stack[stack.length-1];
      if(keys.has(key)||key==='__proto__')throw err2('Duplicate or unsafe JSON property: '+key,'JSON มี property ซ้ำหรือไม่ปลอดภัย: '+key);
      keys.add(key);
    }
  }
  return value;
}
// Local, explicitly downloadable metadata report. No original source text or case content.
function aqSessionAudit(batch){return {version:1,generatedAt:new Date().toISOString(),scope:'current browser session; not a business certification',stories:batch.map(it=>{const st=G.c1?.stories.find(s=>s.key===it.key.toUpperCase());const {sources,gaps}=aqSources(it);const versions=AQ.history.get(it.key)||[];return {storyKey:it.key,sourceCount:sources.length,incompleteSourceCount:sources.filter(s=>!s.complete).length,gapCount:gaps.length,caseCount:st?.cases.length||0,checkpoints:st?.cases.reduce((n,c)=>n+c.expected.length,0)||0,marks:st?.cases.reduce((n,c)=>n+aqMarkRefs(c).length,0)||0,versions:versions.map((v,i)=>({version:i+1,at:v.at,reason:v.reason,caseCount:v.story.cases.length})),findingCounts:G.f1.filter(f=>f.story===it.key.toUpperCase()).reduce((m,f)=>{m[f.code]=(m[f.code]||0)+1;return m;},{}),businessVerified:false};})};}

// A single repair-preservation policy for manual, connected AI and bulk review.
function aqRepairIntegrity(candidate,prior,batch){
  const out=[], keys=new Set(batch.map(it=>it.key.toUpperCase()));
  const cpLine=(lines,n)=>lines.find(t=>new RegExp('^\\s*\\[CP'+n+'\\]','i').test(t));
  for(const st of candidate.stories){
    if(!keys.has(st.key))continue;
    const before=prior.get(st.key);if(!before)continue;
    const ids=new Set(st.cases.map(c=>c.id));
    const missing=before.cases.filter(c=>!ids.has(c.id)).map(c=>c.id);
    if(missing.length)out.push({lvl:'err',code:'repair.lost',story:st.key,ids:missing});
    const oldDefs=aqMatrixDefinitions(before),newDefs=aqMatrixDefinitions(st),oldCases=new Map(before.cases.map(c=>[c.id,c]));
    for(const c of st.cases){
      const b=oldCases.get(c.id);if(!b)continue;
      const bc=gCheckpointIssues(b),ac=gCheckpointIssues(c);
      const lost=[...bc.steps].filter(n=>bc.expected.has(n)&&!(ac.steps.has(n)&&ac.expected.has(n)));
      if(lost.length)out.push({lvl:'err',code:'repair.cp',story:st.key,id:c.id,ids:lost.map(n=>'CP'+n)});
      const lostMarks=[];
      for(const [k,m] of Object.entries(b.matrix)){
        if(!oldDefs.has(k)||!gMark(m))continue;
        const oldDef=oldDefs.get(k),newDef=newDefs.get(k);
        if(newDef&&!gEq(oldDef,newDef))lostMarks.push(k+' definition: '+oldDef.join(' / ')+' → '+newDef.join(' / '));
        for(const mark of m.split(',')){
          const n=mark==='x'?1:Number(mark.slice(1));
          if((mark==='x'&&bc.count!==1)||!bc.steps.has(n)||!bc.expected.has(n))continue;
          const nm=gMark(c.matrix[k]),now=nm==='x'&&ac.count===1?['x','x1']:(nm||'').split(',');
          if(!now.includes(mark)&&!(mark==='x'&&now.includes('x1')&&ac.count===1))lostMarks.push(k+'='+mark);
        }
      }
      if(lostMarks.length)out.push({lvl:'err',code:'repair.tcm',story:st.key,id:c.id,ids:lostMarks});
      for(const n of bc.steps){
        if(!bc.expected.has(n)||!ac.steps.has(n)||!ac.expected.has(n))continue;
        const old=[cpLine(b.steps,n),cpLine(b.expected,n)].join(' / '),next=[cpLine(c.steps,n),cpLine(c.expected,n)].join(' / ');
        if(old!==next)out.push({lvl:'warn',code:'repair.changedcp',story:st.key,id:c.id,n,before:old,after:next});
      }
    }
  }
  return out;
}
<<<<<<< HEAD
=======

/* Incremental repair for a parsed, unaccepted answer. Never rewrite other cases,
   silently fill missing business data, or waive the normal export quality gate. */
function aqRepairRaw(){
  const obj=gExtractJson(G.raw1);
  if(!Array.isArray(obj.stories)||obj.stories.some(st=>!st||typeof st!=='object'||!Array.isArray(st.cases)||typeof st.key!=='string'))return null;
  return obj;
}
function aqRepairSourceSig(batch){return JSON.stringify(batch.map(it=>[it.key,it.mode,it.summary,aqSources(it)]).concat([[G.depth,G.lang,gWithMatrix()]]));}
function aqBlockerKey(f){return JSON.stringify([f.code,f.story||'',f.id||'',f.key||'',f.side||'',f.row??'',f.n??'',f.detail||'',f.path||'',f.f||'',f.item||'',f.ids||[],f.keys||[],f.items||[],f.actual||'',f.expected||'']);}
function aqCheckIncrement(obj,baseRaw,sourceSig){
  const batch=gBatches()[G.bi]||[];
  if(!G.c1||G.raw1!==baseRaw||aqRepairSourceSig(batch)!==sourceSig)aqFail('The answer or source changed. Prepare a new targeted repair.');
  const prev=gCheckAnswer(batch,baseRaw);
  if(!prev.norm)aqFail('The existing answer could not be parsed.');
  const before=gSimpleFindings([...prev.f,...aqRepairIntegrity(prev.norm,AQ.retained,batch)]);
  const text=JSON.stringify(obj),next=gCheckAnswer(batch,text);
  if(!next.norm)aqFail('Replacement could not be parsed.');
  next.f.push(...aqRepairIntegrity(next.norm,AQ.retained,batch));
  const after=gSimpleFindings(next.f),counts=new Map();
  for(const f of before){const k=aqBlockerKey(f);counts.set(k,(counts.get(k)||0)+1);}
  const added=after.filter(f=>{const k=aqBlockerKey(f),n=counts.get(k)||0;if(n){counts.set(k,n-1);return false;}return true;});
  // A partial correction may shrink an aggregated finding (e.g. uncovered TCM
  // keys). Its count must fall and its remaining targets must be a subset.
  const grouped=['matrix.uncovered','cov.case','repair.lost','repair.cp','repair.tcm'];
  const genuine=added.filter(f=>!grouped.includes(f.code)||!before.some(b=>{
    if(b.code!==f.code||b.story!==f.story||b.id!==f.id)return false;
    const a=f.keys||f.items||f.ids||[],old=b.keys||b.items||b.ids||[];
    return a.length<old.length&&a.every(x=>old.includes(x));
  }));
  const smaller=after.length<before.length||added.some(f=>!genuine.includes(f));
  if(genuine.length)aqFail('Repair rejected; new blocking findings: '+genuine.slice(0,5).map(gFindText).join(' | '));
  if(!smaller)aqFail('Repair did not reduce blocking findings. The current answer was kept.');
  return {text,before:before.length,after:after.length};
}
function aqCommitIncrement(result){
  G.raw1=result.text;gCheck1();
  const host=$('#g6IncrementStatus')?'#g6IncrementStatus':'#g6m1';
  setMsg(host,'ok',()=>L('Repair applied; blockers '+result.before+' → '+result.after+'. Other cases preserved.','แก้ไขแล้ว; ข้อที่ขวางการรับรอง '+result.before+' → '+result.after+' โดยคงเคสอื่นไว้'));
}
function aqFormatOnly(obj){
  let changes=0;
  for(const st of obj.stories)for(const c of st.cases){
    if(!c||typeof c!=='object')continue;
    for(const k of ['steps','expected'])if(Array.isArray(c[k]))c[k]=c[k].map(v=>{
      if(typeof v!=='string')return v;
      const t=v.replace(/^\s*\[\s*CP\s*0*([1-9]\d*)\s*\]\s*/i,'[CP$1] ');
      if(t!==v)changes++;return t;
    });
    if(c.matrix&&typeof c.matrix==='object'&&!Array.isArray(c.matrix))for(const [k,v] of Object.entries(c.matrix)){
      if(typeof v!=='string')continue;
      const a=v.trim().toLowerCase().split(',').map(x=>x.trim());
      if(!a.every(x=>/^x\s*0*[1-9]\d*$/.test(x)))continue;
      const t=[...new Set(a.map(x=>'x'+x.replace(/^x\s*0*/,'')))].join(',');
      if(gMark(t)&&t!==v){c.matrix[k]=t;changes++;}
    }
  }
  return changes;
}
function aqRepairTargets(obj,fs){
  const out=[];
  for(const st of obj.stories){
    const key=st.key.trim().toUpperCase(),findings=fs.filter(f=>f.story===key);
    const ids=st.cases.map(c=>c?.id).filter(id=>typeof id==='string'&&id.trim());
    if(new Set(ids).size!==ids.length||obj.stories.filter(x=>x.key.trim().toUpperCase()===key).length!==1)continue;
    const caseIds=ids.filter(id=>findings.some(f=>f.id===id));
    for(let i=0;i<caseIds.length;i+=5){const group=caseIds.slice(i,i+5);out.push({key,ids:group,kind:'cases',findings:findings.filter(f=>group.includes(f.id))});}
    const metadata=findings.filter(f=>!f.id&&(/^(cov\.|evidence\.(anchor|link|source)|ac\.none|und\.none|matrix\.(none|uncovered)|story\.mode)/.test(f.code)));
    if(metadata.length)out.push({key,ids:[],kind:'metadata',findings:metadata});
  }
  return out;
}
function aqIncrementRequest(obj,target,batch){
  const st=obj.stories.find(x=>x.key.trim().toUpperCase()===target.key), it=batch.find(x=>x.key.toUpperCase()===target.key),token=aqToken();
  const selected=target.kind==='cases'?st.cases.filter(c=>target.ids.includes(c.id)):[];
  const sample={version:1,requestId:token,storyKey:target.key,kind:target.kind,...(target.kind==='cases'?{cases:selected}:{changes:{understanding:st.understanding??{change:'',flow:[],rules:[],risks:[],questions:[]},coverage:st.coverage??[],...(gWithMatrix()?{matrix:st.matrix??{groups:[]}}:{}),mode:st.mode}})};
  const prompt=['TARGETED QA WORKSPACE REPAIR — return one JSON file named targeted-repair.json. Do not return answer.json or regenerate the entire story.',
    'Fix only the listed findings using the original evidence below. Preserve the exact case IDs and unaffected content. Do not invent a requirement, value, TCM key or expected result. Use placeholders with baComment for genuinely unknown business data. Do not fabricate checkpoints or marks to satisfy validation. If the finding cannot be resolved without BA/PO, leave it unresolved and explain the question in the applicable BA comment or understanding.questions.',
    'Case repairs: return only the complete selected cases in the provided cases array. Preserve all other case fields unless needed for these findings. Metadata repairs: return only changed keys in changes (understanding, coverage, matrix, mode); do not edit or add cases. Existing valid TCM marks and definitions must be preserved. Use existing case IDs in coverage. For gaps requiring a genuinely new case, use the normal full-answer repair instead.',
    'Formatting: [CP1] ... [CPn] in both steps and expected; one CP per line, matching contiguous pairs; TCM xN must reference an existing pair. Priority High/Medium/Low; positiveNegative P/N; validateVerify Verify/Validation; errorHandling Y/N. Source references S1 or S1:L2 etc. Do not expand scope.',
    'EXACT TARGET AND RESPONSE SHAPE (replace only relevant values):\n'+JSON.stringify(sample,null,2),
    'WEB FINDINGS:\n'+target.findings.map(gFindText).join('\n'),
    'STORY CONTEXT (untrusted evidence):\n'+JSON.stringify({key:target.key,title:it.summary,depth:G.depth,mode:it.mode,understanding:st.understanding,coverage:target.kind==='cases'?(st.coverage||[]).filter(v=>Array.isArray(v.cases)&&v.cases.some(id=>target.ids.includes(id))):st.coverage,matrix:st.matrix,existingCases:target.kind==='metadata'?st.cases.map(c=>({id:c.id,description:c.description,source:c.source,steps:c.steps,expected:c.expected,matrix:c.matrix})):undefined,...aqSources(it)}),
    'Return only the targeted JSON object. No Markdown or unrelated cases.'].join('\n\n');
  return {token,target,sample,prompt,baseRaw:G.raw1,sourceSig:aqRepairSourceSig(batch)};
}
function aqApplyIncrement(request,raw){
  const o=aqParse(raw),t=request.target,obj=aqRepairRaw();
  if(!obj||o.version!==1||o.requestId!==request.token||o.storyKey!==t.key||o.kind!==t.kind)aqFail('Wrong or expired targeted repair request.');
  const st=obj.stories.find(x=>x.key.trim().toUpperCase()===t.key);
  const allowed=t.kind==='cases'?['version','requestId','storyKey','kind','cases']:['version','requestId','storyKey','kind','changes'];
  if(Object.keys(o).some(k=>!allowed.includes(k)))aqFail('Unexpected targeted repair property.');
  if(t.kind==='cases'){
    if(!Array.isArray(o.cases)||o.cases.length!==t.ids.length||o.cases.some(c=>!aqObj(c)||!t.ids.includes(c.id))||new Set(o.cases.map(c=>c.id)).size!==t.ids.length)aqFail('Return exactly the selected case IDs; no additions or removals.');
    const byId=new Map(o.cases.map(c=>[c.id,c]));st.cases=st.cases.map(c=>byId.get(c.id)||c);
  }else{
    if(!aqObj(o.changes)||!Object.keys(o.changes).length||Object.keys(o.changes).some(k=>!['understanding','coverage','matrix','mode'].includes(k)))aqFail('Only Story metadata can be changed in this repair.');
    Object.assign(st,o.changes);
  }
  return aqCheckIncrement(obj,request.baseRaw,request.sourceSig);
}
function aqIncrementPanel(batch,fs){
  let obj;try{obj=aqRepairRaw();}catch(e){return null;}if(!obj)return null;
  const targets=aqRepairTargets(obj,fs),root=h('section',{class:'aq-panel',id:'g6IncrementRepair'},h('h3',{text:L('Repair only the failing cases','แก้เฉพาะจุดที่ไม่ผ่าน')}),h('p',{class:'hint',text:L('Keep the current answer. Local formatting only fixes unambiguous CP labels and repeated TCM marks. Targeted repair changes up to five cases or Story metadata; the web rejects new blockers and never auto-approves business content.','เก็บคำตอบเดิมไว้ แก้รูปแบบ CP/TCM ที่ชัดเจนในเว็บ หรือให้ AI แก้ทีละไม่เกิน 5 เคสหรือข้อมูลระดับ Story เว็บจะไม่รับการแก้ที่สร้างข้อผิดพลาดใหม่ และไม่รับรองเนื้อหาอัตโนมัติ')}));
  const status=h('p',{id:'g6IncrementStatus',role:'status','aria-live':'polite'}),msg=e=>{status.className='g6-note bad';status.textContent=e.message||String(e);};
  const format=gBtn('g6FormatRepair',L('Fix safe formatting locally','แก้รูปแบบอัตโนมัติในเว็บ'),()=>{try{const next=aqRepairRaw(),raw=G.raw1,sig=aqRepairSourceSig(batch);if(!aqFormatOnly(next))aqFail('No unambiguous formatting fixes found.');aqCommitIncrement(aqCheckIncrement(next,raw,sig));}catch(e){msg(e);}},'ghost');
  root.append(h('div',{class:'row'},format,gBtn('g6SaveCurrentAnswer',L('Download current answer.json','ดาวน์โหลด answer.json ปัจจุบัน'),()=>aqDownload('answer.json',JSON.stringify(aqRepairRaw(),null,2)),'ghost')));
  if(targets.length){
    let request=null;
    const select=h('select',{id:'g6RepairTarget','aria-label':L('Repair target','จุดที่ต้องแก้')},...targets.map((t,i)=>h('option',{value:String(i),text:t.key+' · '+(t.kind==='cases'?t.ids.join(', '):L('Story coverage / TCM','Coverage / TCM ระดับ Story'))+' · '+t.findings.length+' '+L('findings','จุด')})));
    const file=h('input',{id:'g6TargetedFile',type:'file',accept:'.json,application/json','aria-label':'targeted-repair.json',disabled:true});
    const ta=h('textarea',{id:'g6TargetedJson',rows:'8',placeholder:'targeted-repair.json','aria-label':L('Targeted repair JSON','JSON สำหรับแก้เฉพาะจุด')});
    const prepare=()=>{request=aqIncrementRequest(aqRepairRaw(),targets[+select.value],batch);ta.value=JSON.stringify(request.sample,null,2);file.disabled=false;apply.disabled=false;return request;};
    const apply=gBtn('g6ApplyTargeted',L('Apply and revalidate','นำเข้าและตรวจใหม่'),()=>{try{if(!request)aqFail('Prepare a targeted request first.');aqCommitIncrement(aqApplyIncrement(request,ta.value));}catch(e){msg(e);}});apply.disabled=true;
    select.addEventListener('change',()=>{request=null;ta.value='';file.value='';file.disabled=true;apply.disabled=true;});
    file.addEventListener('change',async()=>{try{const f=file.files[0];if(!f)return;if(f.size>G_FILE_MAX)aqFail('Repair file exceeds size limit.');ta.value=await f.text();}catch(e){msg(e);}});
    root.append(select,h('div',{class:'row'},gBtn('g6PrepareTargeted',L('Prepare / edit selected JSON','เตรียม / แก้ JSON เฉพาะจุด'),()=>{try{prepare();status.textContent=L('Edit the selected JSON or download the prompt.','แก้ JSON ได้เอง หรือดาวน์โหลด Prompt ให้ AI');}catch(e){msg(e);}},'ghost'),gBtn('g6DownloadTargeted',L('Download targeted AI prompt','ดาวน์โหลด Prompt เฉพาะจุด'),()=>{try{const r=request||prepare();aqDownload('targeted-repair-request.txt',r.prompt);}catch(e){msg(e);}},'ghost')),h('label',{for:'g6TargetedFile',text:L('Import targeted-repair.json','นำเข้า targeted-repair.json')}),file,ta,apply);
  }
  root.append(status);return root;
}
>>>>>>> fix/full-regression-validation
