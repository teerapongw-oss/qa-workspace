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
      if (ac || modal || (quote.includes('ต้อง') && aqRuleOutcome(quote))) out.push({id:src.id+':L'+(i+1), sourceId:src.id, name:src.name, quote, ac:ac?Number(ac[1]):null});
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
function aqRuleOutcome(line) {
  // Deliberately limited to one explicit subject and positive/negative outcome.
  const thai=aqFold(line).replace(/^\[cp\d+\]\s*/,'').replace(/^ac[\s._\-:#]*\d+\s*[:.\-]?\s*/,'').match(/^คำขอ(?:ที่)?(ไม่ถูกต้อง|ถูกต้อง|ซ้ำ)\s*(?:ต้องถูก|ถูก|ได้รับการ)(ปฏิเสธ|ยอมรับ)[.!]?$/);
  if(thai)return {subject:({'ไม่ถูกต้อง':'invalid request','ถูกต้อง':'valid request','ซ้ำ':'duplicate request'})[thai[1]],outcome:thai[2]==='ปฏิเสธ'?'rejected':'accepted'};
  const m=aqFold(line).replace(/^\[cp\d+\]\s*/,'').replace(/^ac[\s._\-:#]*\d+\s*[:.\-]?\s*/,'').match(/^(?:the\s+)?(invalid request|valid request|duplicate request|duplicate transaction)\s+(?:must be|shall be|is|will be)\s+(accepted|rejected)\s*[.!]?$/);
  return m?{subject:m[1],outcome:m[2]}:null;
}
// Exact unconditional HTTP rules only; leave complex business conditions for review.
function aqHttpRule(line) {
  const t=aqFold(line).replace(/^\[cp\d+\]\s*/,'').replace(/^ac[\s._\-:#]*\d+\s*[:.\-]?\s*/,'');
  const m=t.match(/^http status for (invalid request|valid request|duplicate request|duplicate transaction) (?:must be|shall be|is|will be) ([1-5]\d{2})[.!]?$/);
  return m?{subject:'http:'+m[1],outcome:m[2]}:null;
}
function aqExplicitRule(text){return aqRuleOutcome(text)||aqHttpRule(text);}
function aqLocation(s) {
  const t=aqFold(s), hits=[];
  for(const [name,pattern] of [['DB',/\b(?:database|db)\b/],['Redis',/\bredis\b/],['Log',/\b(?:log|logs|opensearch)\b/],['Kafka',/\bkafka\b/],['Callback',/\bcallback\b/],['API Response',/\b(?:api response|http response)\b/]]) if(pattern.test(t))hits.push(name);
  return hits.length===1?hits[0]:null;
}
function aqExpectedLocation(line) {
  // Only a labelled location is authoritative enough to block; incidental keyword mentions are not.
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
  for (const a of anchors) {
    const linked=(st.coverage||[]).filter(v=>sourceMatch(v.from,a)&&aqAnchorMatch(v.item,a)).flatMap(v=>v.cases.map(id=>byId.get(id)).filter(Boolean));
    if(!linked.length){add('evidence.anchor',a.id+' · '+a.name+' · '+a.quote);continue;}
    const rule=aqExplicitRule(a.quote);
    if(rule&&outcomesBySubject.get(rule.subject).size===1&&!linked.some(c=>c.expected.some(line=>{const e=aqExplicitRule(line);return e&&e.subject===rule.subject&&e.outcome===rule.outcome;})))add('evidence.link',a.id+' · '+a.quote+' · linked cases '+[...new Set(linked.map(c=>c.id))].join(', ')+' lack a matching explicit expected outcome');
  }
  for(const v of st.coverage||[]){if(!v.from.trim())add('evidence.source','Coverage item has no source: '+v.item);else if(!aqResolveSource(v.from,sources))add('evidence.source','Unknown, ambiguous or out-of-range source reference: '+v.from+' · '+v.item);}
  for(const c of st.cases)if(!c.baComment && c.expected.some(x=>/<[^>]+>/.test(x)))add('evidence.question','Expected contains an unresolved placeholder; ask BA/PO in baComment',c.id);
  const columns=new Map(st.matrix.groups.flatMap(g=>g.params.flatMap(p=>p.values.map(v=>[v.key,aqLocation(g.title+' '+p.name+' '+v.label)]))));
  for(const c of st.cases){
    for(const line of c.expected){
      const got=aqExplicitRule(line);if(!got)continue;
      const relevant=rules.filter(a=>a.rule.subject===got.subject), outcomes=new Set(relevant.map(a=>a.rule.outcome));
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
