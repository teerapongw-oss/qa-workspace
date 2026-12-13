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
function aqSourceMatch(from, a) {
  const f=aqFold(from), name=aqFold(a.name);
  return f===name || f===aqFold(a.sourceId) || f===aqFold(a.id) || f.startsWith(name+' —') || f.startsWith(name+' :');
}
function aqAnchorMatch(item,a) {
  const v=aqFold(item), id=aqFold(a.id);
  return v===id || (v.startsWith(id) && /^[\s:—–|]/.test(v.slice(id.length))) || v.includes(aqFold(a.quote));
}
function aqRuleOutcome(line) {
  // Deliberately limited to one explicit subject and positive/negative outcome.
  const thai=aqFold(line).replace(/^\[cp\d+\]\s*/,'').replace(/^ac[\s._\-:#]*\d+\s*[:.\-]?\s*/,'').match(/^คำขอ(?:ที่)?(ไม่ถูกต้อง|ถูกต้อง|ซ้ำ)\s*(?:ต้องถูก|ถูก|ได้รับการ)(ปฏิเสธ|ยอมรับ)[.!]?$/);
  if(thai)return {subject:({'ไม่ถูกต้อง':'invalid request','ถูกต้อง':'valid request','ซ้ำ':'duplicate request'})[thai[1]],outcome:thai[2]==='ปฏิเสธ'?'rejected':'accepted'};
  const m=aqFold(line).replace(/^\[cp\d+\]\s*/,'').replace(/^ac[\s._\-:#]*\d+\s*[:.\-]?\s*/,'').match(/^(?:the\s+)?(invalid request|valid request|duplicate request|duplicate transaction)\s+(?:must be|shall be|is|will be)\s+(accepted|rejected)\s*[.!]?$/);
  return m?{subject:m[1],outcome:m[2]}:null;
}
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
  const anchors=aqAnchors(it), ids=new Set(st.cases.map(c=>c.id));
  for (const a of anchors) {
    const match=(st.coverage||[]).some(v=>aqSourceMatch(v.from,a)&&aqAnchorMatch(v.item,a)&&v.cases.some(id=>ids.has(id)));
    if(!match)add('evidence.anchor',a.id+' · '+a.name+' · '+a.quote);
  }
  for(const v of st.coverage||[])if(!v.from.trim())add('evidence.source','Coverage item has no source: '+v.item);
  for(const c of st.cases)if(!c.baComment && c.expected.some(x=>/<[^>]+>/.test(x)))add('evidence.question','Expected contains an unresolved placeholder; ask BA/PO in baComment',c.id);
  const rules=anchors.map(a=>({...a,rule:aqRuleOutcome(a.quote)})).filter(a=>a.rule);
  const columns=new Map(st.matrix.groups.flatMap(g=>g.params.flatMap(p=>p.values.map(v=>[v.key,aqLocation(g.title+' '+p.name+' '+v.label)]))));
  for(const c of st.cases){
    for(const line of c.expected){
      const got=aqRuleOutcome(line);if(!got)continue;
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
function aqSensitiveKinds(text){const t=String(text||''),hits=[];if(/\b(?:github_pat_[A-Za-z0-9_]{30,}|gh[pousr]_[A-Za-z0-9]{30,}|sk-(?:proj-)?[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16})\b/.test(t))hits.push('API / access token');if(/-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----/.test(t))hits.push('Private key');if(/\bBearer\s+[A-Za-z0-9._~-]{25,}/i.test(t))hits.push('Bearer token');return hits;}
function aqPermitOutbound(text){const hits=aqSensitiveKinds(text);return !hits.length||window.confirm(L('Possible sensitive data ('+hits.join(', ')+'). Do not send credentials or restricted data. Continue only if authorised?','พบรูปแบบข้อมูลลับ ('+hits.join(', ')+') ห้ามส่ง Credential หรือข้อมูลที่ไม่ได้รับอนุญาต ยืนยันเฉพาะเมื่อได้รับอนุญาตให้ส่ง?'));}
