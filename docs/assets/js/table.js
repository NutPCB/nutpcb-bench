'use strict';
const filters={cats:new Set(),tags:new Set(),tier:'',query:'',sort:0,dir:1};
function solver(id){return D.solvers.find(r=>r.id===id)}
const ranked=()=>{
 const rs=D.leaderboard.tracks.canonical.rows.map(r=>({...r,s:solver(r.solver_id)}));
 let n=0;
 return rs.sort((a,b)=>upper(b.joint_pass)-upper(a.joint_pass)).sort((a,b)=>lower(b.joint_pass)-lower(a.joint_pass)).sort((a,b)=>priority(a)-priority(b)).map(r=>({...r,rank:priority(r)===1?++n:null}))
};
function priority(r){return r.verification==='reference'?0:r.joint_pass.placeholder?2:1}
function score(r){
 const m=r.joint_pass;
 if(m.placeholder)return chip('pending');
 return `<div class="score">${r.joint_count?'':metric(m)}${bar(m)}</div>`
}
function solverTags(s){
 return (s?.tags||[]).map(k=>`<span class="tag-pill" data-tag-pill="${k}">#${esc(t('tag_'+k))}</span>`).join('')
}
function fmtLen(m){
 if(!m||m.placeholder||m.value==null)return '<span class="num">—</span>';
 return `<span class="num">${Number(m.value).toFixed(1)} mm${m.n?' ('+t('samplesShort')+'='+m.n+')':''}</span>`
}
function fmtVia(m){
 if(!m||m.placeholder||m.value==null)return '<span class="num">—</span>';
 return `<span class="num">${Number(m.value).toFixed(1).replace(/\.0$/,'')}${m.n?' ('+t('samplesShort')+'='+m.n+')':''}</span>`
}
function fmtTime(r){
 if(!r?.mean_route_time_s||r.mean_route_time_s.placeholder||r.mean_route_time_s.value==null)return '<span class="num">—</span>';
 if(!r.time_split)return metric(r.mean_route_time_s,'dash');
 const ts=r.time_split;
 const hasSplit=ts.fail_n!=null&&ts.routed_n!=null&&ts.routed_mean_s!=null;
 const sub=hasSplit
  ? t('timeSplitNote').replace('{all}',ts.all_n).replace('{fail}',ts.fail_n).replace('{ok}',ts.routed_n).replace('{ok_s}',Number(ts.routed_mean_s).toFixed(2)+' s')
  : t('timeAllOnly').replace('{all}',ts.all_n);
 return `<div class="splitCell"><b>${metric(r.mean_route_time_s,'dash')}</b><small class="muted">${esc(sub)}</small></div>`
}
function leaderboard(){
 const order=['canonical','clean','counterfactual'].filter(k=>Object.hasOwn(D.leaderboard.tracks,k));
 return pageHead(btn('unranked','efdp.html'))+`<div class="metaRow">${chip('routingActive','measured')}${chip('placementPlanned','pending')}<span>${T('cap')} ≤ ${D.meta.layer_cap} · ${T('frozen')} · <span id="budgetLabel"></span> ${T('budget')} <span id="budget"></span></span></div>
 <div class="tabs">${order.map(k=>`<a href="#${k}">${T(k)}</a>`).join('')}</div>
 <div class="filters">
  ${cats.map(k=>`<button data-cat="${k}" class="${k}" aria-pressed="${filters.cats.has(k)}">${T(k)}</button>`).join('')}
  <span class="filter-sep" aria-hidden="true"></span>
  ${['rsi','byo'].map(k=>`<button data-tag="${k}" class="tag-btn" aria-pressed="${filters.tags.has(k)}">#${esc(t('tag_'+k))}</button>`).join('')}
  <select id="tiers" ${label('tier')}>${['','economy','fine'].map(k=>`<option value="${k}" ${filters.tier===k?'selected':''}>${t(k||'all')}</option>`).join('')}</select>
  <input id="query" type="search" placeholder="${t('search')}" data-i18n-attr="placeholder:search" aria-label="${t('search')}" value="${esc(filters.query)}"><button id="reset">${T('reset')}</button>
 </div>
 <div id="ranked" data-fx="calm" aria-live="polite"></div>
 <div class="notes">${T('tierHelp','p')}${T('costNote','p')+T('pns','p')}</div>`
}
function matches(r){
 const s=solver(r.solver_id),q=filters.query.toLowerCase().trim();
 if(!s)return false;
 const catOk=!filters.cats.size||filters.cats.has(s.category);
 const tagOk=!filters.tags.size||Array.from(filters.tags).every(tg=>(s.tags||[]).includes(tg));
 const tierOk=!filters.tier||r.fab_tier===filters.tier;
 const qOk=(t(s.name_key)+' '+s.id+' '+(s.tags||[]).join(' ')).toLowerCase().includes(q);
 return catOk&&tagOk&&tierOk&&qOk;
}
function canonical(){
 const keys=['rank','solver','category','tier','zero','drc','joint','trackLen','vias','cost','time','tokens','verify','reproduce'];
 const {sort,dir}=filters;
 const get=r=>[r.rank,t(r.solver_id),t(r.s.category),r.fab_tier,r.unconnected_zero.value,r.drc_clean.value,lower(r.joint_pass),r.mean_len_mm?.value,r.mean_vias?.value,r.mean_cost_usd?.value,r.mean_route_time_s.value,r.api_tokens.value,r.verification,r.repro_ref][sort];
 const rs=ranked().filter(matches).sort((a,b)=>priority(a)-priority(b)||dir*(typeof get(a)==='number'?get(a)-get(b)||(sort===6?upper(a.joint_pass)-upper(b.joint_pass):0):String(get(a)).localeCompare(String(get(b)))));
 const headers=keys.map((k,i)=>`<button data-sort="${i}">${T(k)} ${sort===i?dir===1?'↑':'↓':''}</button>`);
 const fields=r=>[
  priority(r)===0?chip('reference'):r.rank||'—',
  T(r.solver_id,'b'),
  chip(r.s.category)+solverTags(r.s),
  r.fab_tier?T(r.fab_tier):'—',
  metric(r.unconnected_zero,'ratio'),
  metric(r.drc_clean,'ratio'),
  score(r),
  fmtLen(r.mean_len_mm),
  fmtVia(r.mean_vias),
  metric(r.mean_cost_usd,'dash'),
  metric(r.mean_route_time_s,'dash'),
  metric(r.api_tokens),
  chip(r.verification||'pending'),
  r.repro_ref?copy(delivery(r.repro_ref).command):'—'
 ];
 const mobile=rs.map(r=>{
  const a=fields(r);
  return `<article class="panel rankcard"><div class="row"><span>${a[0]} · ${a[1]}</span>${a[2]}</div>${T('joint','p')+a[6]}<dl>${[3,4,5,7,8,9,10,11,12,13].map(i=>T(keys[i],'dt')+'<dd>'+a[i]+'</dd>').join('')}</dl></article>`
 }).join('');
 return `<div class="row subhead"><h2>${T('canonical')} · ${T('samplesLabel')} = ${metric(D.meta.n_boards)}</h2>${raw('D2')}</div>${rs.length?table(headers,rs.map(fields),'desktopRanks')+`<div class="mobileRanks"><select id="mobileSort" ${label('rank')}>${keys.map((k,i)=>`<option value="${i}" ${sort===i?'selected':''}>${t(k)}</option>`).join('')}</select><button id="direction" ${label('rank')}>${dir===1?'↑':'↓'}</button>${mobile}</div>`:T('none','p','empty')}${T('rankNote','p')}`
}
function failureNoteKey(id,clean){
 if(id==='physics_oracle')return 'reasonOracle';
 if(id==='naive_unadapted')return 'reasonNaive';
 if(id==='freerouting')return clean?'reasonFrClean':'reasonFrHist';
 if(id==='pcbroute')return 'reasonD4b';
 return 'reasonKct';
}
function counter(clean){
 const track=clean?D.leaderboard.tracks.clean:D.leaderboard.tracks.counterfactual;
 const variants=track.variants||D.variants;
 const rs=track.rows.filter(matches);
 const header=`<div class="row subhead"><h2>${T('parent')} × ${metric(D.meta.n_parent)} · ${T('samplesLabel')} = ${variants.length}</h2>${raw(clean?'D4c':'D4')}</div>${T(clean?'cleanNote':'cfNote','p')}`;
 if(!rs.length)return header+`<div class="panel empty-card">${T('none','p')}<button class="btn ghost" type="button" data-reset-inline="1">${T('reset')}</button></div>`;
 const cell=(r,v)=>{
  const m=v.cells[r.solver_id];
  const empty=!m||m.placeholder||m.value==null;
  const tip=m?.failed_rules?.length?` title="${esc(m.failed_rules.join(', '))}"`:'';
  return `<a href="${r.repro_ref!=='D4'?cfg.REPO_URL+'/blob/'+D.meta.commit+'/'+delivery(r.repro_ref).raw_json:`data.html#board=${v.id}-${r.solver_id}`}" class="heat"${tip} data-heat="${empty?'transparent':m.value===0?'#ff4d5e2e':m.value===100?'#39ff882e':'hsla('+(m.value<=50?m.value*.8:40+(m.value-50)*2)+',90%,55%,.18)'}">${empty?'—':(m.value===100?'✓ ':m.value===0?'✕ ':'')+T(m.value?'pass':'fail')}</a>`
 };
 const th=r=>r.repro_ref==='D4b'?T('pilot')+' · DeepSeek':T(r.solver_id)+(r.verification==='reference'?' '+chip('reference'):'');
 const vtitle=v=>`<b class="mono">${v.id}</b> · ${T(v.perturbation_key)} · ${T(v.fab_tier)}`;
 const legend=`<div class="legend">${chip('fail')} / ${chip('pass')} · ${T('joint')}</div>`;
 const metricRows=rs.map(r=>{
  const s=solver(r.solver_id);
  return [
   th(r),
   chip(s.category)+solverTags(s),
   metric(r.unconnected_zero,'ratio'),
   metric(r.raw_drc||r.drc_clean,'ratio'),
   metric(r.hard_gates||r.drc_clean,'ratio'),
   metric(r.joint_count,'ratio'),
   fmtLen(r.mean_len_mm),
   fmtVia(r.mean_vias),
   metric(r.mean_cost_usd,'dash'),
   fmtTime(r),
   T(failureNoteKey(r.solver_id,clean))
  ];
 });
 return header+
  `<div class="grid four cards summaries${clean?' clean':''}">${rs.map(r=>`<a class="panel" href="${cfg.REPO_URL}/blob/${D.meta.commit}/${delivery(r.repro_ref).raw_json}" target="_blank" rel="noopener"><div>${th(r)}</div><strong>${metric(r.joint_count,'ratio')}</strong>${score(r)}${clean&&r.hard_gates?`<small class="muted">${T('hardCount')} ${metric(r.hard_gates,'ratio')} · EFDP ${metric(r.efdp_rate)}</small>`:''}${r.repro_ref==='D4b'?`<small class="muted">${metric(D.meta.api_tokens_spent)} tokens · ${metric(D.meta.api_cost_offpeak_usd)} · EFDP 2/3 (${T('pilotEfdpBadge')})</small>`:''}</a>`).join('')}</div>`+
  `<div class="row subhead"><h3>${T('stdMetrics')}</h3></div>`+
  table(['solver','category','zero','rawDrc','hardCount','joint','trackLen','vias','cost','time','failureReason'].map(k=>T(k)),metricRows,'metricsTable')+
  `<div class="row subhead"><h3>${T('variantMatrix')}</h3></div>`+
  table([T('variant'),...rs.map(th)],variants.map(v=>[vtitle(v),...rs.map(r=>cell(r,v))]),'desktopRanks cf').replace('</thead>',`<tr><td colspan="${rs.length+1}">${legend}</td></tr></thead>`)+
  `<div class="mobileRanks">${legend}${variants.map(v=>`<article class="panel rankcard"><h3>${vtitle(v)}</h3>${rs.map(r=>`<div class="row">${th(r)+cell(r,v)}</div>`).join('')}</article>`).join('')}</div>`+
  `<div class="panel callout-note"><b>${T('frExplainH')}</b><p>${T('frExplain')}</p><b>${T('zeroViaH')}</b><p>${T('zeroViaExplain')}</p></div>`+
  T('cfMethod','p')+(rs.some(r=>r.repro_ref==='D4b')?pilotCaption()+raw('D4b'):'')+
  `<div class="row subhead"><h3>${T('splitCompare')}</h3>${raw('D4c')}</div>${baselineSplit()}`
}
function updateRanks(){
 const key=location.hash.slice(1);
 const tab=Object.hasOwn(D.leaderboard.tracks,key)?key:'canonical';
 const cf=tab!=='canonical';
 $$('.tabs a').forEach(a=>a.setAttribute('aria-current',a.hash==='#'+tab?'page':'false'));
 $('#budgetLabel').textContent=cf?'D4':'D2';$('#budget').innerHTML=metric(D.meta[cf?'cf_budget_s':'budget_s']);
 $('#ranked').innerHTML=cf?counter(tab==='clean'):canonical();
 $$('[data-sort]').forEach(x=>{if(+x.dataset.sort===filters.sort)x.parentElement.setAttribute('aria-sort',filters.dir===1?'ascending':'descending')});
 enhance($('#ranked'));
}
function initRanks(){
 $('#query').oninput=e=>{filters.query=e.target.value;updateRanks()};
 $('#tiers').onchange=e=>{filters.tier=e.target.value;updateRanks()};
 $('.filters').onclick=e=>{
  let b=e.target.closest('button');if(!b)return;
  if(b.id==='reset'){Object.assign(filters,{cats:new Set(),tags:new Set(),tier:'',query:'',sort:0,dir:1});$('#query').value=$('#tiers').value=''}
  else if(b.dataset.cat){const k=b.dataset.cat;filters.cats.has(k)?filters.cats.delete(k):filters.cats.add(k)}
  else if(b.dataset.tag){const k=b.dataset.tag;filters.tags.has(k)?filters.tags.delete(k):filters.tags.add(k)}
  $$('[data-cat]').forEach(x=>x.setAttribute('aria-pressed',filters.cats.has(x.dataset.cat)));
  $$('[data-tag]').forEach(x=>x.setAttribute('aria-pressed',filters.tags.has(x.dataset.tag)));
  updateRanks()
 };
 $('#ranked').onclick=e=>{
  if(e.target.closest('[data-reset-inline]')){$('#reset')?.click();return}
  const b=e.target.closest('[data-sort],#direction');if(!b)return;
  const i=+(b.dataset.sort??filters.sort);
  filters.dir=filters.sort===i?-filters.dir:[4,5,6,7,8,9,10,11].includes(i)?-1:1;filters.sort=i;
  updateRanks();$(b.id?'#direction':'[data-sort="'+i+'"]').focus({preventScroll:true})
 };
 $('#ranked').onchange=e=>{if(e.target.id==='mobileSort'){filters.sort=+e.target.value;filters.dir=1;updateRanks();$('#mobileSort').focus()}};
 updateRanks()
}
