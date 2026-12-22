'use strict';
// Intuitive engineering icons for Routing, Audit, and Annotation challenges.
function challengeArt(i){
 const diagrams=[
  // 0: 135-degree PCB routing lanes with hollow vias
  '<path d="M7 19H31L52 40H92L110 22H136M7 31H26L47 52H96L114 34H136M7 43H20L41 64H101L119 46H136"/><circle cx="52" cy="40" r="4.2"/><circle cx="96" cy="52" r="4.2"/>',
  // 1: Oscilloscope/magnifier electrical probe over trace
  '<circle cx="67" cy="35" r="24"/><path d="M85 52L109 76M45 36H56L62 23L70 47L76 35H89M8 24H27L37 34M98 36L110 24H135"/><circle cx="8" cy="24" r="4"/><circle cx="135" cy="24" r="4"/>',
  // 2: Spec tag + electrical constraint label on board
  '<path d="M10 62H37L61 38H91M10 48H32L56 24H91M90 13H124L138 27L124 41H90ZM60 55H111L126 70"/><circle cx="124" cy="27" r="3"/><circle cx="10" cy="48" r="4"/><circle cx="10" cy="62" r="4"/><circle cx="60" cy="55" r="4"/>'
 ];
 return `<svg viewBox="0 0 148 84" fill="none" stroke="currentColor" stroke-linejoin="round" stroke-width="2" aria-hidden="true">${diagrams[i]}</svg>`
}
function challenges(){
 const clean=D.leaderboard.tracks.clean;
 const baseline=clean?.rows.find(r=>r.solver_id==='naive_unadapted');
 const target='leaderboard.html#clean';
 const tracks=[
  ['routeTrack',target,'quick','publicTrack'],
  ['auditTrack','efdp.html#cases','auditCases','prepTrack'],
  ['labelTrack','data.html','openData','prepTrack']
 ];
 const reasonKey=id=>id==='physics_oracle'?'reasonOracleS':id==='naive_unadapted'?'reasonNaiveS':id==='freerouting'?'reasonFrCleanS':'reasonKctS';
 const cleanRows=(clean?.rows||[]).map(r=>{
  const reasonOk=Boolean(!r.degraded&&r.solver_id&&r.raw_drc?.value!=null&&r.hard_gates?.value!=null&&r.joint_count?.value!=null);
  return [
   (r.solver_id?T(r.solver_id,'b'):'<b>—</b>')+(r.verification==='reference'?' '+chip('reference'):''),
   metric(r.raw_drc,'ratio'),
   metric(r.hard_gates,'ratio'),
   metric(r.joint_count,'ratio'),
   reasonOk?T(reasonKey(r.solver_id)):'<span class="num">—</span>'
  ];
 });
 const quickCmd='.venv/bin/python scripts/04_signature_counterfactual_v030.py\n.venv/bin/python scripts/08_human_oracle_funnel.py';
 return `<div class="challenge-head">
  <div><p class="cap eyebrow">NutPCB / ${T('challenges')}</p>${T('challengeTitle','h1')}${T('challengesDesc','p','lead')}
  <div class="scope-pills">${chip('routingActive','measured')}${chip('placementPlanned','pending')}<a class="link" href="#routing-tasks">${T('rtTitle')} ↓</a><a class="link" href="#glossary">${T('glossaryLink')} ↓</a></div></div>
  <a class="target panel" href="${target}">
   <span class="cap">135° · Naive</span>
   <strong>${metric(baseline?.joint_count,'ratio')}</strong>
   <span>${T('joint')} · ${T('economy')} · ${metric(D.meta.cf_budget_s)} ${T('perBoard')}</span>
   <b>${T('beatIt')} ${icon('arrow')}</b>
  </a>
 </div>
 <section class="workbench grid two" aria-label="${t('challengeBoard')}">
  <div class="panel spec-card">
   <div class="row"><span class="cap">${esc(t('capSpec'))}</span>${chip('routingActive','measured')}</div>
   ${T('taskParams','h2')}
   <dl class="param-list">
    ${[
     ['paramScope',T('paramScopeV')],
     ['paramBoard',`4L FR4 · 62 × 44 mm · ${metric(D.meta.n_variants)} ${T('variant')} + ${D.human_oracles?.admitted?D.human_oracles.admitted.length:'—'} ${T('hoAdmitted')} (${T('hoScopeShort')})`],
     ['paramGates',`${T('paramGatesV')} <a class="link gl-link" href="#glossary">${esc(t('paramGlossary'))}</a>`],
     ['paramBudget',`${esc(t('counterfactual'))} ${metric(D.meta.cf_budget_s)} · ${esc(t('canonical'))} ${metric(D.meta.budget_s)} · ${T('cap')} ≤ ${D.meta.layer_cap??'—'}`],
     ['paramTier',T('tierHelp')]
    ].map(([k,v])=>T(k,'dt')+'<dd>'+v+'</dd>').join('')}
   </dl>
   <div class="quick-steps">
    <span class="cap">${esc(t('capQuick'))}</span>
    <ol>
     <li>${T('qs1')}</li>
     <li>${T('qs2')}</li>
     <li>${T('qs3')}</li>
    </ol>
    <div class="terminal compact-term"><pre tabindex="0"><code>${esc(quickCmd)}</code></pre>${copy(quickCmd)}</div>
    <div class="actions">${btn('openData','data.html','ghost')}${btn('join3','reproduce.html#check','ghost')}</div>
   </div>
  </div>
  <div class="panel board-snap">
   <div class="row"><span class="cap">${esc(t('capLive'))}</span>${btn('allRanks',target,'ghost')}</div>
   ${T('clean','h2')}
   ${table([T('solver'),T('rawDrc'),T('hardShort'),T('joint'),T('failureReason')],cleanRows,'miniTable')}
   <p class="fr-note">${T('frExplain')}</p>
  </div>
 </section>
 ${routingBank(D.routingTasks)}
 ${glossary()}
 <section class="grid three tracks" aria-label="${t('challenges')}">
 ${tracks.map(([key,url,action,state],i)=>`<article class="panel" id="${key}">
  <div class="row"><span class="cap">${esc(t(['capTrackRoute','capTrackAudit','capTrackLabel'][i]))}</span>${chip(state,i?'pending':'measured')}</div>
  <div class="circuit">${challengeArt(i)}</div>
  ${T(key,'h2')}${T(key+'Task','p')}
  <div class="track-rule">${T('rules','b')}${T(key+'Rules','p')}</div>
  ${btn(action,url,'ghost')}
 </article>`).join('')}
 </section>
 <div class="entry-panel panel"><div>${T('entryTitle','h2')}${T('entryGuide','p')}</div>
 ${btn('submissions',cfg.REPO_URL+'/blob/main/SUBMISSIONS.md','primary','ext')}</div>`
}

// Keep unscored, public routing tasks independent of all historical tracks.
// Card shelf layout: PCB render with zoom lightbox, bilingual title, specs, self-checks,
// search/filter, and click-through to dedicated task detail pages (task.html?id=<id>).
// Provenance (repo URL, commit, license, author) lives on each task detail page.
function routingBank(tasks){
 const list=Array.isArray(tasks)?tasks:[];
 const text=v=>typeof v==='string'&&v.trim()?esc(v):'—';
 const count=(n,min=1)=>Number.isSafeInteger(n)&&n>=min?n:'—';
 const gate=v=>v==='PASS'?T('rtPass'):v==='FAIL'?T('rtFail'):'—';
 const levels=['entry','intermediate','challenge'];
 const fabTiers=['economy','fine'];
 const validId=t=>typeof t?.id==='string'&&/^[a-z0-9-]+$/.test(t.id);
 const levelOf=t=>levels.includes(t?.level)?t.level:null;
 const fabOf=t=>fabTiers.includes(t?.fab_tier)?t.fab_tier:null;
 function card(task){
  const local=task?.[lang]||{}, otherLocal=task?.[lang==='zh'?'en':'zh']||{}, o=task?.oracle;
  const idOk=validId(task);
  const level=levelOf(task), fabTier=fabOf(task);
  const title=typeof local?.title==='string'&&local.title.trim()?local.title:null;
  const otherTitle=typeof otherLocal?.title==='string'&&otherLocal.title.trim()?otherLocal.title:null;
  const alt=esc(t('rtImageAlt').replace('{name}',title||(idOk?task.id:'')));
  const layers=count(task?.layers,1);
  const lbSrc=idOk?`assets/img/tasks/${esc(task.id)}.webp`:'';
  const lbCap=idOk?`${task.name||task.id} · ${layers==='—'?'—':layers+'L'} · ${count(task?.pads)} ${t('rt_pads')} · ${count(task?.nets)} ${t('rt_nets')}`:'';
  const img=idOk?`<div class="rt-thumb"><img src="${lbSrc}" alt="${alt}" width="360" height="270" decoding="async" data-lightbox-src="${lbSrc}" data-lightbox-alt="${alt}" data-lightbox-title="${esc(title||task?.name||task.id)}" data-lightbox-caption="${esc(lbCap)}"><button type="button" class="rt-zoom-btn" data-lightbox-src="${lbSrc}" data-lightbox-alt="${alt}" data-lightbox-title="${esc(title||task?.name||task.id)}" data-lightbox-caption="${esc(lbCap)}" aria-label="${esc(t('lbOpen'))}">${icon('full')}</button></div>`:'';
  const detailHref=idOk?`task.html?id=${esc(task.id)}`:null;
  const stats=['layers','pads','nets','parts'].map(k=>
   `<div>${T('rt_'+k,'dt')}<dd>${count(task?.[k])}</dd></div>`).join('');
  const hay=[task?.name,title,otherTitle,task?.author,task?.license,task?.id,
   typeof local?.purpose==='string'?local.purpose:null,
   typeof otherLocal?.purpose==='string'?otherLocal.purpose:null]
   .filter(v=>typeof v==='string'&&v.trim()).join(' ').toLowerCase();
  const tags=`${level?`<span class="rt-cat lvl" data-i18n="rt_${level}">${esc(t('rt_'+level))}</span>`:''}${fabTier?`<span class="rt-cat fab" data-i18n="${fabTier}">${esc(t(fabTier))}</span>`:''}${layers!=='—'?`<span class="rt-cat">${esc(layers)}L</span>`:''}`;
  const heading=detailHref?`<a class="rt-card-link" href="${detailHref}">${text(title||task?.name)}</a>`:text(title||task?.name);
  return `<article class="panel rt-card" data-rt-item="1" data-rt-level="${level||''}" data-rt-fab="${fabTier||''}" data-rt-search="${esc(hay)}">
    ${img}
    <div class="rt-head">
     <div class="row"><span class="cap">${text(task?.name)}</span><span class="rt-score">— / ${T('rtPending')}</span></div>
     <h4>${heading}</h4>
     ${otherTitle&&otherTitle!==title?`<p class="rt-en">${esc(otherTitle)}</p>`:''}
     ${tags?`<div class="rt-tags">${tags}</div>`:''}
    </div>
    <p class="rt-purpose">${text(local?.purpose)}</p>
    <dl>${stats}</dl>
    <div class="rt-gates">${T('rtRef')} · L1 ${gate(o?.l1)} · L2 ${gate(o?.l2)}<br>
    L3 ${o?.l3==='INDETERMINATE'?T('rtIndet'):'—'} · L4 ${o?.l4==='NOT_EXECUTED_IN_V0_SIM_ONLY'?T('rtSkip'):'—'}</div>
    <div class="rt-foot">${detailHref?`<span class="rt-cta">${T('rtViewDetail')}${icon('arrow')}</span>`:'<span class="muted">—</span>'}</div>
   </article>`
 }
 const presentLevels=levels.filter(lv=>list.some(x=>levelOf(x)===lv));
 const presentFabs=fabTiers.filter(f=>list.some(x=>fabOf(x)===f));
 const cats=[...presentLevels.map(lv=>({k:'lvl:'+lv,label:t('rt_'+lv)})),...presentFabs.map(f=>({k:'fab:'+f,label:t(f)}))];
 const shelf=list.length?`<div class="rt-shelf">
   <div class="rt-tools">
    <label class="rt-search">${icon('search')}<span class="sr-only">${esc(t('rtSearchLabel'))}</span><input class="rt-q" type="search" placeholder="${esc(t('rtSearch'))}" aria-label="${esc(t('rtSearchLabel'))}" autocomplete="off" spellcheck="false"></label>
    <span class="rt-count" aria-live="polite">${list.length} ${esc(t('rtCountUnit'))}</span>
    <button type="button" class="rt-reset-btn" data-rt-reset="1" hidden>${esc(t('reset'))}</button>
   </div>
   <div class="rt-filters" role="group" ${label('rtShelfLabel')}>
    <button type="button" class="rt-catbtn" data-rt-cat="all" aria-pressed="true">${esc(t('rtShelfAll'))}</button>
    ${cats.map(c=>`<button type="button" class="rt-catbtn" data-rt-cat="${esc(c.k)}" aria-pressed="false">${esc(c.label)}</button>`).join('')}
   </div>
   <div class="rt-empty" hidden><p>${esc(t('rtShelfEmpty'))}</p><button type="button" class="btn ghost" data-rt-reset="1">${esc(t('reset'))}</button></div>
  </div>`:'';
 const groups=levels.map(level=>{
  const group=list.filter(x=>levelOf(x)===level);
  if(!group.length)return '';
  return `<div class="rt-group" data-rt-group="${level}"><h3 data-i18n="rt_${level}">${esc(t('rt_'+level))}</h3><div class="grid three rt-grid">${group.map(card).join('')}</div></div>`;
 }).join('');
 const unknown=list.filter(x=>!levelOf(x));
 const rest=unknown.length?`<div class="rt-group" data-rt-group="__other__"><h3>—</h3><div class="grid three rt-grid">${unknown.map(card).join('')}</div></div>`:'';
 return `<section id="routing-tasks"><div class="row">${T('rtTitle','h2')}
   ${btn('rtLedger',cfg.REPO_URL+'/blob/main/data/phase2/README.md','ghost','ext')}</div>
   ${T('rtGuide','p','rt-guide')}${shelf}${groups}${rest}</section>`
}
// On-site definitions for L1-L4, L1/L2 structural reference, Naive and the S1/S2 boundary.
function glossary(){
 const items=[['glL1','glL1D'],['glL2','glL2D'],['glL3','glL3D'],['glL4','glL4D'],['glOracle','glOracleD'],['glNaive','glNaiveD'],['glS1','glS1D']];
 return `<section class="glossary" id="glossary" aria-label="${esc(t('glossaryTitle'))}">
  <div class="row">${T('glossaryTitle','h2')}</div>
  <p class="rt-guide">${esc(t('glossaryLead'))}</p>
  <div class="grid three gl-grid">${items.map(([h,d])=>`<article class="panel gl-card"><h3 data-i18n="${h}">${esc(t(h))}</h3><p data-i18n="${d}">${esc(t(d))}</p></article>`).join('')}</div>
 </section>`
}
