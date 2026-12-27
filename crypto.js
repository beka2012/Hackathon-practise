'use strict';
const $ = id => document.getElementById(id);
const el = (tag,text,cls) => {const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
const fmt = new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2});
const amount = v => fmt.format(v)+' ₸';
const signed = v => Number(v)>0?'+'+v:String(v);
const statusLabels={unique:'Один кандидат',ambiguous:'Неоднозначно',none:'Нет совпадений'};
let sources={bank:null,crypto:null}, report=null, selected=null, epoch=0, pending={bank:0,crypto:0};
function notice(text,error=false){$('cryptoStatus').textContent=text;$('cryptoStatus').classList.toggle('error',error)}
function clearResults(){
  epoch++;report=null;selected=null;$('cryptoWorkspace').hidden=true;
  $('cryptoRows').replaceChildren();$('cryptoStats').replaceChildren();$('cryptoCandidates').replaceChildren();$('cryptoGraph').replaceChildren();
  $('exportCrypto').disabled=true;$('cryptoFilter').value='all';
}
function canAnalyze(){ $('analyzePair').disabled=!(sources.bank!==null&&sources.crypto!==null) }
async function pick(kind,file){
  const token=++pending[kind];clearResults();sources[kind]=null;canAnalyze();
  const title=$(kind+'Source');title.textContent=file?'Выбран: '+file.name:'Файл не выбран';
  if(!file){notice('Выберите оба CSV.');return}
  if(file.size>3000000){notice('CSV превышает 3 МБ: '+file.name,true);return}
  try{
    // Strict UTF-8 decoding; File.text() would replace corrupt bytes silently.
    const raw=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
    if(token!==pending[kind])return;
    sources[kind]=raw;canAnalyze();notice('Файл выбран. '+($('analyzePair').disabled?'Выберите второй CSV.':'Нажмите «Найти кандидатов».'));
  }catch(e){if(token===pending[kind])notice('Некорректная кодировка UTF-8: '+file.name,true)}
}
$('bankPick').onclick=()=>{$('bankFile').value='';$('bankFile').click()};
$('bankFile').onchange=e=>pick('bank',e.target.files[0]);
$('cryptoPick').onclick=()=>{$('cryptoFile').value='';$('cryptoFile').click()};
$('cryptoFile').onchange=e=>pick('crypto',e.target.files[0]);
async function demo(){
  pending.bank++;pending.crypto++;clearResults();const token=epoch;
  sources={bank:null,crypto:null};canAnalyze();$('bankFile').value='';$('cryptoFile').value='';
  $('bankSource').textContent=$('cryptoSource').textContent='Загрузка демо…';notice('Загружаем парные учебные данные…');
  try {
    const responses=await Promise.all(['/crypto-demo-bank.csv','/crypto-demo-wallets.csv'].map(u=>fetch(u)));
    if(responses.some(r=>!r.ok))throw new Error('Не удалось загрузить демо.');
    const [bank,crypto]=await Promise.all(responses.map(r=>r.text()));
    if(token!==epoch)return;
    sources={bank,crypto};$('bankSource').textContent='Демо: crypto-demo-bank.csv';$('cryptoSource').textContent='Демо: crypto-demo-wallets.csv';
    canAnalyze();await analyze();
  }catch(e){if(token===epoch)notice(e.message,true)}
}
$('loadPair').onclick=demo;
async function analyze(){
  if(sources.bank===null||sources.crypto===null)return;
  clearResults();const token=epoch;notice('Ищем кандидатов…');$('analyzePair').disabled=true;
  try{
    const res=await fetch('/api/crypto-analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(sources)});
    const data=await res.json();
    if(token!==epoch)return;
    if(!res.ok)throw new Error(data.error||'Ошибка анализа.');
    report=data;
    render();
    notice(data.summary.pairs===0
      ? 'Совпадений не найдено'
      : 'Готово. Найдены возможные пары, доказательства связи отсутствуют.');
  }catch(e){if(token===epoch)notice(e.message,true)}
  finally{if(token===epoch)canAnalyze()}
}
$('analyzePair').onclick=analyze;
function render(){
  $('cryptoWorkspace').hidden=false;$('exportCrypto').disabled=false;
  const s=report.summary;
  const metrics=[['Банк / крипто',s.bank+' / '+s.crypto,'#315ee8'],['Один кандидат',s.unique,'#315ee8'],['Неоднозначно',s.ambiguous,'#e59813'],['Без кандидатов · банк',s.none,'#8491a4'],['Без кандидатов · крипто',s.unmatched_crypto,'#7953d9']];
  $('cryptoStats').replaceChildren(...metrics.map(([title,v,c])=>{const n=el('div',undefined,'card stat');n.style.setProperty('--accent',c);n.append(el('small',title),el('strong',String(v)));return n}));
  $('pairSummary').textContent=fmt.format(s.pairs)+' возможных пар · все варианты учтены';
  list();
}
function list(){
  if(!report)return;
  const filter=$('cryptoFilter').value;
  let rows=filter==='unmatchedCrypto'?report.unmatched_crypto.map(crypto=>({crypto,status:'none',candidates:[]})):report.groups.filter(g=>filter==='all'||g.status===filter);
  selected=rows.find(r=>(r.bank||r.crypto).id===(selected?.bank||selected?.crypto)?.id&&Boolean(r.bank)===Boolean(selected?.bank))||rows[0]||null;
  $('cryptoRows').replaceChildren();
  for(const row of rows){
    const t=row.bank||row.crypto,tr=el('tr');tr.dataset.id=t.id;
    const id=el('td'),button=el('button',t.id);button.type='button';
    const sub=el('small',t.timestamp);sub.style.display='block';id.append(button,sub);
    const td=el('td');td.append(el('span',statusLabels[row.status],'pill '+row.status));
    if(row.candidates.length){const small=el('small',row.candidates.length+(row.candidates.length===1?' вариант':row.candidates.length>=2&&row.candidates.length<=4?' варианта':' вариантов'));small.style.display='block';td.append(small)}
    tr.append(id,el('td',fmt.format(t.amount_kzt)),td);
    button.onclick=e=>{e.stopPropagation();choose(row)};
    tr.onclick=()=>choose(row);
    $('cryptoRows').append(tr);
  }
  $('cryptoCount').textContent='Показано: '+rows.length;
  choose(selected);
}
$('cryptoFilter').onchange=list;
function choose(row){
  selected=row;
  for(const tr of $('cryptoRows').children)tr.classList.toggle('selected',tr.dataset.id===(row?.bank||row?.crypto)?.id);
  $('cryptoDetail').hidden=!row;
  if(!row)return;
  const t=row.bank||row.crypto, status=$('detailStatus');
  status.textContent=statusLabels[row.status];status.className='pill end '+row.status;
  const info=$('selectedTransfer');info.replaceChildren(el('h3',t.id+' · '+amount(t.amount_kzt)),el('p',t.sender+' → '+t.receiver),el('small',t.timestamp+' · '+(row.bank?'банковская строка':'крипто-строка')));
  graph(row);
  const pane=$('cryptoCandidates');pane.replaceChildren(el('h3',row.candidates.length?'Варианты для проверки ('+row.candidates.length+')':'Нет вариантов'));
  if(!row.candidates.length)pane.append(el('p','В заданных пределах суммы и времени подходящих строк не найдено. Это не доказывает отсутствие связи.','muted'));
  for(const c of row.candidates){
    const v=c.crypto, box=el('div',undefined,'candidate');
    box.append(el('strong',v.id+' · '+amount(v.amount_kzt)),el('p',v.sender+' → '+v.receiver),el('small',v.timestamp));
    const d=el('div',undefined,'delta');d.append(el('span','Δ сумма '+signed(c.delta_amount_kzt)+' ₸'),el('span','Δ время '+signed(c.delta_seconds)+' с'));box.append(d);
    if(c.bank_candidate_count>1){
      box.append(el('p','Эта крипто-строка подходит '+c.bank_candidate_count+' банковским операциям. Другие варианты:','muted'));
      for(const id of c.bank_candidate_ids.filter(id=>id!==row.bank.id)){
        const other=el('button',id);other.onclick=()=>{$('cryptoFilter').value='ambiguous';list();choose(report.groups.find(g=>g.bank.id===id))};box.append(other);
      }
    }
    pane.append(box);
  }
}
function svg(tag,attrs={},text){const n=document.createElementNS('http://www.w3.org/2000/svg',tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);if(text!==undefined)n.textContent=text;return n}
function graph(row){
  const g=$('cryptoGraph'),w=720;
  const lines=row.bank?[{t:row.bank,kind:'bank'},...row.candidates.map(c=>({t:c.crypto,kind:'crypto'}))]:[{t:row.crypto,kind:'crypto'}];
  const height=lines.length*100+34;g.setAttribute('viewBox','0 0 '+w+' '+height);g.replaceChildren();
  const defs=svg('defs');
  for(const [id,color] of [['bank','#315ee8'],['crypto','#7953c9']]){
    const marker=svg('marker',{id:'clArrow'+id,markerWidth:8,markerHeight:8,refX:7,refY:4,orient:'auto'});
    marker.append(svg('path',{d:'M0 0L8 4L0 8Z',fill:color}));defs.append(marker);
  }
  g.append(defs);
  // Solid arrows represent CSV rows. Dashed undirected edges join transfer midpoints only.
  if(row.bank&&row.candidates.length){
    const last=98+(lines.length-1)*100;
    g.append(svg('path',{d:'M360 70 V98 H660 V'+last,fill:'none',stroke:'#ae7a22','stroke-width':2,'stroke-dasharray':'6 5'}));
    for(let i=1;i<lines.length;i++){
      const y=55+i*100;
      g.append(svg('path',{d:'M660 '+(y+43)+' H360 V'+(y+15),stroke:'#ae7a22','stroke-width':2,'stroke-dasharray':'6 5',fill:'none'}));
      g.append(svg('text',{x:508,y:y+58,fill:'#986819','font-size':12,'text-anchor':'middle','paint-order':'stroke',stroke:'#f8faff','stroke-width':4},'возможная связь'));
    }
  }
  const shorten=id=>id.length>20?id.slice(0,17)+'…':id;
  lines.forEach(({t,kind},i)=>{
    const y=55+i*100,bank=kind==='bank',color=bank?'#315ee8':'#7953c9';
    g.append(svg('line',{x1:140,y1:y,x2:555,y2:y,stroke:color,'stroke-width':2.5,'marker-end':'url(#clArrow'+kind+')'}));
    g.append(svg('rect',{x:247,y:y-27,width:226,height:42,rx:8,fill:'white',stroke:color,'stroke-width':1}));
    g.append(svg('text',{x:360,y:y-10,'text-anchor':'middle',fill:color,'font-weight':700,'font-size':13},shorten(t.id)),svg('text',{x:360,y:y+7,'text-anchor':'middle',fill:'#172742','font-size':12},amount(t.amount_kzt)));
    g.append(svg('circle',{cx:360,cy:y+15,r:3,fill:color}));
    for(const [x,id] of [[118,t.sender],[578,t.receiver]]){
      const group=svg('g');group.append(svg('title',{},id));
      if(bank)group.append(svg('circle',{cx:x,cy:y,r:17,fill:color,stroke:'white','stroke-width':2}));
      else group.append(svg('path',{d:'M'+x+' '+(y-23)+' L'+(x+23)+' '+y+' L'+x+' '+(y+23)+' L'+(x-23)+' '+y+' Z',fill:color,stroke:'white','stroke-width':2}));
      group.append(svg('text',{x,y:y+37,'text-anchor':'middle',fill:'#172742','font-size':12,'font-weight':600,'paint-order':'stroke',stroke:'#f8faff','stroke-width':4},shorten(id)));g.append(group);
    }
  });
}
$('exportCrypto').onclick=()=>{
  if(!report)return;
  const fields=['status','bank_transaction_id','bank_timestamp','sender_account','receiver_account','bank_amount_kzt','crypto_transaction_id','crypto_timestamp','sender_wallet','receiver_wallet','crypto_amount_kzt','delta_amount_kzt','delta_seconds','bank_candidate_count','bank_candidate_ids'];
  const values=t=>t?[t.id,t.timestamp,t.sender,t.receiver,t.amount_kzt]:['','','','',''];
  const rows=[];
  for(const row of report.groups){
    if(row.candidates.length)for(const c of row.candidates)rows.push([row.status,...values(row.bank),...values(c.crypto),c.delta_amount_kzt,c.delta_seconds,c.bank_candidate_count,c.bank_candidate_ids.join(';')]);
    else rows.push(['none_bank',...values(row.bank),...values(null),'','','','']);
  }
  for(const c of report.unmatched_crypto)rows.push(['none_crypto',...values(null),...values(c),'','','','']);
  const quote=v=>'"'+String(v).replaceAll('"','""')+'"';
  const csv=[fields.join(','),...rows.map(r=>r.map(quote).join(','))].join('\r\n')+'\r\n';
  const url=URL.createObjectURL(new Blob([csv],{type:'text/csv;charset=utf-8'})),a=el('a');a.href=url;a.download='crypto_candidates.csv';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
