'use strict';
// Unified S1 v0.4.0 leaderboard (new 9 tasks):
//  * Rank view (GDPx-inspired: 1 row per model, pass bar, length/via multiples on shared-pass tasks only,
//    elapsed time, tokens + $/task self-reported tag, top difficulty filter).
//  * Metric comparison matrix view (rows=solvers/models, cols=pass/opens/length/vias/Craft/time/tokens/A1/P1,
//    calm relative-to-reference color scale, sortable by column).
//  * Reserved mainstream model placeholder slots ("待测", zero fake scores) + issue CTA.
let s1V04View='rank';
let s1V04Tier='all';
let s1V04MatrixSort={key:'pass',dir:-1};
const S1_V04_TIERS=['all','entry','intermediate','challenge'];
const S1_V04_ISSUE_URL='https://github.com/NutPCB/nutpcb-bench/issues/new?title=%5BModel+Eval%5D+Request+S1+benchmark+run';

function s1V04Tasks(data,tier='all'){
 const all=Array.isArray(data?.tasks)?data.tasks:[];
 return tier==='all'?all:all.filter(x=>x?.level===tier);
}

function s1V04SolverStats(solver,tasks){
 const pt=solver?.per_task||{};
 let pass=0,total=0,opens=0,sumLen=0,sumVias=0,sumTime=0,sumCraft=0,craftN=0,lenN=0,viaN=0;
 const byTier={entry:[0,0],intermediate:[0,0],challenge:[0,0]};
 for(const task of tasks){
  const r=pt[task.id];
  if(!r)continue;
  total++;
  if(byTier[task.level])byTier[task.level][1]++;
  if(r.hard===true){
   pass++;
   if(byTier[task.level])byTier[task.level][0]++;
  }
  if(Number.isFinite(r.opens))opens+=r.opens;
  if(Number.isFinite(r.length_mm)){sumLen+=r.length_mm;lenN++;}
  if(Number.isFinite(r.vias)){sumVias+=r.vias;viaN++;}
  if(Number.isFinite(r.route_seconds))sumTime+=r.route_seconds;
  if(Number.isFinite(r.craft_score_100)){sumCraft+=r.craft_score_100;craftN++;}
 }
 return {
  pass,total,
  rate:total>0?pass/total:null,
  opens:total>0?opens:null,
  totalLen:lenN>0?sumLen:null,
  totalVias:viaN>0?sumVias:null,
  meanTime:total>0?sumTime/total:null,
  meanCraft:craftN>0?sumCraft/craftN:null,
  byTier,
  tokens:Number.isFinite(solver?.tokens)?solver.tokens:null,
  costPerTask:Number.isFinite(solver?.cost_usd_total)&&Number.isFinite(solver?.n_tasks)&&solver.n_tasks>0
   ?solver.cost_usd_total/solver.n_tasks:null,
 };
}

// Compute length & via multiples strictly over tasks BOTH solver and reference passed.
function s1V04SharedMultiples(solver,refSolver,tasks){
 const pt=solver?.per_task||{}, rt=refSolver?.per_task||{};
 let n=0,sLen=0,rLen=0,sVia=0,rVia=0;
 for(const task of tasks){
  const a=pt[task.id], b=rt[task.id];
  if(!a||!b||a.hard!==true||b.hard!==true)continue;
  n++;
  if(Number.isFinite(a.length_mm)&&Number.isFinite(b.length_mm)){sLen+=a.length_mm;rLen+=b.length_mm;}
  if(Number.isFinite(a.vias)&&Number.isFinite(b.vias)){sVia+=a.vias;rVia+=b.vias;}
 }
 if(n===0)return {n:0,lenMult:null,viaMult:null};
 return {
  n,
  lenMult:rLen>0?sLen/rLen:null,
  viaMult:rVia>0?sVia/rVia:(sVia===0?1:null),
 };
}

function s1V04FmtTierMini(byTier){
 const lbl=(k)=>lang==='zh'?({entry:'入',intermediate:'中',challenge:'挑'})[k]:({entry:'E',intermediate:'I',challenge:'C'})[k];
 return ['entry','intermediate','challenge']
  .filter(k=>byTier[k]&&byTier[k][1]>0)
  .map(k=>`${lbl(k)} ${byTier[k][0]}/${byTier[k][1]}`)
  .join(' · ');
}

function s1V04FmtTok(n){
 if(n==null||!Number.isFinite(n))return '—';
 return Math.round(n).toLocaleString('en-US');
}

function s1V04FmtUsd(v){
 if(v==null||!Number.isFinite(v))return '—';
 return v===0?'$0':'$'+(v<1?v.toFixed(3):v.toFixed(2));
}

function s1V04ScaleClass(val,refVal,lowerIsBetter=true){
 if(val==null||refVal==null||!Number.isFinite(val)||!Number.isFinite(refVal))return '';
 if(Math.abs(val-refVal)<1e-6)return 'mx-ref';
 const better=lowerIsBetter?val<refVal:val>refVal;
 return better?'mx-better':'mx-worse';
}

function s1V04SortSolvers(items){
 return items.slice().sort((a,b)=>{
  // Reference rows stay unranked after real competitors, or first when no ranked competitors exist.
  const ra=a.solver.role==='reference'?1:0;
  const rb=b.solver.role==='reference'?1:0;
  if(ra!==rb)return ra-rb;
  const pa=a.stats.pass??-1, pb=b.stats.pass??-1;
  if(pa!==pb)return pb-pa;
  const ta=a.stats.meanTime??Infinity, tb=b.stats.meanTime??Infinity;
  if(ta!==tb)return ta-tb;
  const ka=a.stats.tokens??Infinity, kb=b.stats.tokens??Infinity;
  return ka-kb;
 });
}

function s1V04RankTable(data,tasks){
 const solvers=Array.isArray(data?.solvers)?data.solvers:[];
 const refSolver=solvers.find(s=>s.role==='reference')||solvers[0]||null;
 const ranked=s1V04SortSolvers(solvers.map(s=>({
  solver:s,
  stats:s1V04SolverStats(s,tasks),
  mult:s1V04SharedMultiples(s,refSolver,tasks),
 })));
 const placeholders=Array.isArray(data?.placeholder_models)?data.placeholder_models:[];
 let rankNo=0;

 const head=[
  t('v4Rank'),t('v4Solver'),t('v4PassCount'),t('v4LenMult'),t('v4ViaMult'),t('v4MeanTime'),t('v4TokCost')
 ].map(h=>`<th scope="col">${esc(h)}</th>`).join('');

 const rowsHtml=ranked.map(({solver,stats,mult})=>{
  const isRef=solver.role==='reference';
  const rankCell=isRef?`<span class="chip reference">${esc(t('v4RefBadge'))}</span>`:`<span class="s1-rank">#${++rankNo}</span>`;
  const pct=stats.rate!=null?(stats.rate*100).toFixed(1).replace(/\.0$/,'')+'%':'—';
  const pctNum=stats.rate!=null?Math.round(stats.rate*1000)/10:0;
  const tierMini=s1V04Tier==='all'?`<small class="v4-tier-mini">${esc(s1V04FmtTierMini(stats.byTier))}</small>`:'';
  const passCell=`<div class="v4-pass-cell"><div class="s1-drc-line"><b>${stats.pass}/${stats.total}</b><small class="muted">${pct}</small></div><span class="bar" data-low="${pctNum}" data-high="${pctNum}"><i></i></span>${tierMini}</div>`;
  const multNote=mult.n>0?`<small class="muted">${esc(t('v4SharedN').replace('{n}',mult.n))}</small>`:'';
  const lenCell=mult.lenMult!=null?`<div class="v4-num-cell"><span class="num">${mult.lenMult.toFixed(2)}×</span>${multNote}</div>`:'<span class="num s1-dash">—</span>';
  const viaCell=mult.viaMult!=null?`<div class="v4-num-cell"><span class="num">${mult.viaMult.toFixed(2)}×</span>${multNote}</div>`:'<span class="num s1-dash">—</span>';
  const timeCell=stats.meanTime!=null?`<span class="num">${stats.meanTime.toFixed(2)} s</span>`:'<span class="num s1-dash">—</span>';
  const tokSub=solver.self_reported?esc(t('v4SelfReported')):esc(t('s1LocalRun'));
  const tokCell=`<div class="v4-num-cell"><span class="num">${s1V04FmtTok(stats.tokens)} · ${s1V04FmtUsd(stats.costPerTask)}</span><small class="muted">${tokSub}</small></div>`;
  return `<tr class="${isRef?'v4-ref-row':''}"><th scope="row">${rankCell}</th><td><b>${esc(solver.name)}</b></td><td>${passCell}</td><td>${lenCell}</td><td>${viaCell}</td><td>${timeCell}</td><td>${tokCell}</td></tr>`;
 }).join('');

 const phGroupHead=`<tr class="v4-ph-group"><th colspan="7" scope="rowgroup"><div class="v4-ph-head"><span>${esc(t('v4PhGroup'))}</span><a class="link" href="${S1_V04_ISSUE_URL}" target="_blank" rel="noopener noreferrer">${esc(t('v4SubmitCta'))}${icon('ext')}</a></div></th></tr>`;
 const phRows=placeholders.map(m=>`<tr class="v4-ph-row"><th scope="row"><span class="chip pending">${esc(t('v4Pending'))}</span></th><td><b>${esc(m.name)}</b> <small class="muted">${esc(m.vendor||'')}</small></td><td class="s1-dash">—</td><td class="s1-dash">—</td><td class="s1-dash">—</td><td class="s1-dash">—</td><td class="s1-dash">—</td></tr>`).join('');

 const mobileCards=ranked.map(({solver,stats,mult})=>{
  const isRef=solver.role==='reference';
  const pct=stats.rate!=null?(stats.rate*100).toFixed(1).replace(/\.0$/,'')+'%':'—';
  const pctNum=stats.rate!=null?Math.round(stats.rate*1000)/10:0;
  return `<article class="panel rankcard s1-card">
   <div class="row"><span>${isRef?`<span class="chip reference">${esc(t('v4RefBadge'))}</span>`:''} <b>${esc(solver.name)}</b></span><small class="muted">${esc(s1V04FmtTierMini(stats.byTier))}</small></div>
   <div class="s1-crow"><span>${esc(t('v4PassCount'))}</span><div class="v4-pass-cell"><div class="s1-drc-line"><b>${stats.pass}/${stats.total}</b><small>${pct}</small></div><span class="bar" data-low="${pctNum}" data-high="${pctNum}"><i></i></span></div></div>
   <div class="s1-crow"><span>${esc(t('v4LenMult'))}</span><span class="num">${mult.lenMult!=null?mult.lenMult.toFixed(2)+'×':'—'}</span></div>
   <div class="s1-crow"><span>${esc(t('v4ViaMult'))}</span><span class="num">${mult.viaMult!=null?mult.viaMult.toFixed(2)+'×':'—'}</span></div>
   <div class="s1-crow"><span>${esc(t('v4MeanTime'))}</span><span class="num">${stats.meanTime!=null?stats.meanTime.toFixed(2)+' s':'—'}</span></div>
   <div class="s1-crow"><span>${esc(t('v4TokCost'))}</span><span class="num">${s1V04FmtTok(stats.tokens)} · ${s1V04FmtUsd(stats.costPerTask)}</span></div>
  </article>`;
 }).join('')+`<div class="panel v4-ph-mcard"><div class="v4-ph-head"><b>${esc(t('v4PhGroup'))}</b><a class="link" href="${S1_V04_ISSUE_URL}" target="_blank" rel="noopener noreferrer">${esc(t('v4SubmitCta'))}${icon('ext')}</a></div><div class="v4-ph-pills">${placeholders.map(m=>`<span class="v4-ph-pill">${esc(m.name)} · ${esc(t('v4Pending'))}</span>`).join('')}</div></div>`;

 return `<div class="tableWrap desktopRanks v4-tableWrap"><table class="s1-table v4-table"><thead><tr>${head}</tr></thead><tbody>${rowsHtml}${phGroupHead}${phRows}</tbody></table></div><div class="mobileRanks s1-mcards">${mobileCards}</div>`;
}

function s1V04MatrixTable(data,tasks){
 const solvers=Array.isArray(data?.solvers)?data.solvers:[];
 const refSolver=solvers.find(s=>s.role==='reference')||solvers[0]||null;
 const refStats=refSolver?s1V04SolverStats(refSolver,tasks):null;
 const placeholders=Array.isArray(data?.placeholder_models)?data.placeholder_models:[];

 const cols=[
  {k:'name',label:t('v4Solver'),num:false},
  {k:'pass',label:t('v4MxPass'),num:true,lowBetter:false},
  {k:'opens',label:t('v4MxOpens'),num:true,lowBetter:true},
  {k:'len',label:t('v4MxLen'),num:true,lowBetter:true},
  {k:'vias',label:t('v4MxVias'),num:true,lowBetter:true},
  {k:'craft',label:t('v4MxCraft'),num:true,lowBetter:false},
  {k:'time',label:t('v4MeanTime'),num:true,lowBetter:true},
  {k:'tokens',label:t('v4MxTokens'),num:true,lowBetter:true},
  {k:'a1',label:t('v4MxA1'),num:false},
  {k:'p1',label:t('v4MxP1'),num:false},
 ];

 const valOf=(item,k)=>{
  if(k==='name')return item.solver.name;
  if(k==='pass')return item.stats.pass;
  if(k==='opens')return item.stats.opens;
  if(k==='len')return item.stats.totalLen;
  if(k==='vias')return item.stats.totalVias;
  if(k==='craft')return item.stats.meanCraft;
  if(k==='time')return item.stats.meanTime;
  if(k==='tokens')return item.stats.tokens;
  return null;
 };

 const items=solvers.map(s=>({solver:s,stats:s1V04SolverStats(s,tasks)}));
 items.sort((a,b)=>{
  const av=valOf(a,s1V04MatrixSort.key), bv=valOf(b,s1V04MatrixSort.key);
  if(av==null&&bv==null)return 0;
  if(av==null)return 1;
  if(bv==null)return -1;
  return typeof av==='number'&&typeof bv==='number'
   ?s1V04MatrixSort.dir*(av-bv)
   :s1V04MatrixSort.dir*String(av).localeCompare(String(bv));
 });

 const head=cols.map(c=>{
  const arrow=s1V04MatrixSort.key===c.k?(s1V04MatrixSort.dir===1?' ↑':' ↓'):'';
  return `<th scope="col"><button type="button" class="v4-sort-btn" data-v4-sort="${c.k}">${esc(c.label)}${arrow}</button></th>`;
 }).join('');

 const refVal=(k)=>refStats?valOf({solver:refSolver,stats:refStats},k):null;

 const body=items.map(({solver,stats})=>{
  const isRef=solver.role==='reference';
  const cell=(k,txt,lowBetter=true)=>{
   const cls=s1V04ScaleClass(valOf({solver,stats},k),refVal(k),lowBetter);
   return `<td class="mx-cell ${cls}">${txt}</td>`;
  };
  return `<tr>
   <th scope="row" class="mx-name"><b>${esc(solver.name)}</b>${isRef?`<span class="chip reference">${esc(t('v4RefBadge'))}</span>`:''}</th>
   ${cell('pass',`<span class="num">${stats.pass}/${stats.total}</span>`,false)}
   ${cell('opens',stats.opens!=null?`<span class="num">${stats.opens}</span>`:'—',true)}
   ${cell('len',stats.totalLen!=null?`<span class="num">${stats.totalLen.toFixed(1)} mm</span>`:'—',true)}
   ${cell('vias',stats.totalVias!=null?`<span class="num">${stats.totalVias}</span>`:'—',true)}
   ${cell('craft',stats.meanCraft!=null?`<span class="num">${stats.meanCraft.toFixed(1)}</span>`:'—',false)}
   ${cell('time',stats.meanTime!=null?`<span class="num">${stats.meanTime.toFixed(2)} s</span>`:'—',true)}
   ${cell('tokens',`<span class="num">${s1V04FmtTok(stats.tokens)}</span>`,true)}
   <td class="mx-cell mx-na"><span class="muted">${esc(t('v4NotRerun'))}</span></td>
   <td class="mx-cell mx-na"><span class="muted">${esc(t('v4NotRerun'))}</span></td>
  </tr>`;
 }).join('');

 const phRows=placeholders.map(m=>`<tr class="v4-ph-row"><th scope="row" class="mx-name"><b>${esc(m.name)}</b><span class="chip pending">${esc(t('v4Pending'))}</span></th>${cols.slice(1).map(()=>`<td class="s1-dash">—</td>`).join('')}</tr>`).join('');

 return `<div class="tableWrap v4-tableWrap v4-mxWrap"><table class="s1-table v4-mx-table"><thead><tr>${head}</tr></thead><tbody>${body}${phRows}</tbody></table></div><p class="v4-mx-legend muted">${esc(t('v4MxLegend'))}</p>`;
}

function s1V04PerTaskTable(data,tasks){
 const ref=data?.solvers?.[0];
 if(!ref||!tasks.length)return '';
 const rows=tasks.map(task=>{
  const r=ref.per_task?.[task.id]||{};
  const pass=r.hard===true?`<span class="chip pass">${esc(t('v4Pass'))}</span>`:`<span class="chip fail">${esc(t('v4FailShort'))}</span>`;
  const fails=Array.isArray(r.failures)&&r.failures.length?esc(r.failures.join(', ')):'—';
  const title=lang==='zh'?task.title_zh:task.title_en;
  return `<tr>
   <th scope="row"><a class="link" href="task.html?id=${esc(task.id)}">${esc(title||task.name)}</a> <small class="muted">${esc(t('s1Board'+task.level.charAt(0).toUpperCase()+task.level.slice(1)))}</small></th>
   <td>${pass}</td>
   <td><span class="num">${r.opens??'—'}</span></td>
   <td><span class="num">${Number.isFinite(r.length_mm)?r.length_mm.toFixed(1)+' mm':'—'}</span></td>
   <td><span class="num">${r.vias??'—'}</span></td>
   <td><span class="num">${r.craft_score_100??'—'}</span></td>
   <td><span class="num">${Number.isFinite(r.route_seconds)?r.route_seconds.toFixed(2)+' s':'—'}</span></td>
   <td class="mono v4-fail-col">${fails}</td>
  </tr>`;
 }).join('');
 return `<details class="panel v4-pertask"><summary>${esc(t('v4PerTaskTitle'))} (${tasks.length})</summary>
  <div class="tableWrap"><table><thead><tr>
   <th>${esc(t('rtBoard'))}</th><th>${esc(t('v4MxPass'))}</th><th>${esc(t('v4MxOpens'))}</th>
   <th>${esc(t('v4MxLen'))}</th><th>${esc(t('v4MxVias'))}</th><th>${esc(t('v4MxCraft'))}</th>
   <th>${esc(t('v4MeanTime'))}</th><th>${esc(t('failureReason'))}</th>
  </tr></thead><tbody>${rows}</tbody></table></div></details>`;
}

function leaderboardV04(){
 const data=D?.s1V04;
 if(!data)return pageHead(null,{eyebrow:'S1',h1:`<h1>${esc(t('leaderboardH'))}</h1>`,desc:`<p class="lead">${esc(t('v4Unavailable'))}</p>`});
 const tasks=s1V04Tasks(data,s1V04Tier);
 const s2Eval=Number.isFinite(data?.s2_summary?.evaluated)?data.s2_summary.evaluated:0;
 const s2Tot=Number.isFinite(data?.s2_summary?.total)?data.s2_summary.total:28;

 const viewBtns=['rank','matrix'].map(v=>`<button type="button" class="v4-tab" data-v4-view="${v}" aria-pressed="${s1V04View===v}">${esc(t(v==='rank'?'v4ViewRank':'v4ViewMatrix'))}</button>`).join('');
 const tierBtns=S1_V04_TIERS.map(lv=>{
  const cnt=lv==='all'?data.tasks.length:data.tasks.filter(x=>x.level===lv).length;
  const lbl=lv==='all'?t('v4TierAll'):t('s1Board'+lv.charAt(0).toUpperCase()+lv.slice(1));
  return `<button type="button" class="rt-catbtn" data-v4-tier="${lv}" aria-pressed="${s1V04Tier===lv}">${esc(lbl)} (${cnt})</button>`;
 }).join('');

 const tableHtml=s1V04View==='matrix'?s1V04MatrixTable(data,tasks):s1V04RankTable(data,tasks);
 const s2Line=t('v4S2Line').replace('{eval}',s2Eval).replace('{total}',s2Tot);

 return `<div class="pagehead v4-head" data-fx="calm">
   <div class="row"><h1>${esc(t('leaderboardH'))}</h1><div class="v4-view-switch" role="group" aria-label="${esc(t('v4ViewLabel'))}">${viewBtns}</div></div>
   <div class="v4-toolbar">
    <p class="v4-def">${esc(t('v4DefLine'))}</p>
    <div class="v4-tier-bar" role="group" aria-label="${esc(t('v4TierLabel'))}">${tierBtns}</div>
   </div>
  </div>
  <section class="v4-section" id="s1">
   <div id="v4Host">${tableHtml}</div>
   <div class="v4-notes">
    <p>${esc(t('v4Foot1'))}</p>
    <p>${esc(t('v4Foot2'))} <a class="link" href="history.html">${esc(t('history'))} →</a></p>
   </div>
   <p class="v4-s2-line"><a class="link" href="efdp.html">${esc(s2Line)} →</a></p>
   ${s1V04PerTaskTable(data,tasks)}
  </section>`;
}

function initLeaderboardV04(){
 const rerender=()=>{
  const host=$('#v4Host');
  const data=D?.s1V04;
  if(!host||!data)return;
  const tasks=s1V04Tasks(data,s1V04Tier);
  host.innerHTML=s1V04View==='matrix'?s1V04MatrixTable(data,tasks):s1V04RankTable(data,tasks);
  $$('[data-v4-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.v4View===s1V04View)));
  $$('[data-v4-tier]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.v4Tier===s1V04Tier)));
  enhance(host);
  bindSort();
 };
 const bindSort=()=>{
  $$('[data-v4-sort]').forEach(b=>{
   b.onclick=()=>{
    const k=b.dataset.v4Sort;
    if(s1V04MatrixSort.key===k)s1V04MatrixSort.dir*=-1;
    else s1V04MatrixSort={key:k,dir:k==='name'||k==='time'||k==='tokens'||k==='opens'||k==='len'||k==='vias'?1:-1};
    rerender();
   };
  });
 };
 $$('[data-v4-view]').forEach(b=>b.onclick=()=>{s1V04View=b.dataset.v4View;rerender();});
 $$('[data-v4-tier]').forEach(b=>b.onclick=()=>{s1V04Tier=b.dataset.v4Tier;rerender();});
 bindSort();
 enhance($('#v4Host'));
}
