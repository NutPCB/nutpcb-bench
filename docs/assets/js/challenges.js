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
  <div><p class="cap eyebrow">OpenPCB Bench / ${T('challenges')}</p>${T('challengeTitle','h1')}${T('challengesDesc','p','lead')}
  <div class="scope-pills">${chip('routingActive','measured')}${chip('placementPlanned','pending')}</div></div>
  <a class="target panel" href="${target}">
   <span class="cap">135° · Naive</span>
   <strong>${metric(baseline?.joint_count,'ratio')}</strong>
   <span>${T('joint')} · ${T('economy')} · ${metric(D.meta.cf_budget_s)} ${T('perBoard')}</span>
   <b>${T('beatIt')} ${icon('arrow')}</b>
  </a>
 </div>
 <section class="workbench grid two" aria-label="${t('challengeBoard')}">
  <div class="panel spec-card">
   <div class="row"><span class="cap">01 / SPEC</span>${chip('routingActive','measured')}</div>
   ${T('taskParams','h2')}
   <dl class="param-list">
    ${[
     ['paramScope',T('paramScopeV')],
     ['paramBoard',`4L FR4 · 62 × 44 mm · ${metric(D.meta.n_variants)} ${T('variant')} + ${D.human_oracles?.admitted?D.human_oracles.admitted.length:'—'} ${T('hoAdmitted')} (${T('hoScopeShort')})`],
     ['paramGates',T('paramGatesV')],
     ['paramBudget',`D4 ${metric(D.meta.cf_budget_s)} · D2 ${metric(D.meta.budget_s)} · ${T('cap')} ≤ ${D.meta.layer_cap??'—'}`],
     ['paramTier',T('tierHelp')]
    ].map(([k,v])=>T(k,'dt')+'<dd>'+v+'</dd>').join('')}
   </dl>
   <div class="quick-steps">
    <span class="cap">02 / QUICK START</span>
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
   <div class="row"><span class="cap">03 / LIVE BASELINE · 135° v0.3.x</span>${btn('allRanks',target,'ghost')}</div>
   ${T('clean','h2')}
   ${table([T('solver'),T('rawDrc'),T('hardShort'),T('joint'),T('failureReason')],cleanRows,'miniTable')}
   <p class="fr-note">${T('frExplain')}</p>
  </div>
 </section>
 <section class="grid three tracks" aria-label="${t('challenges')}">
 ${tracks.map(([key,url,action,state],i)=>`<article class="panel" id="${key}">
  <div class="row"><span class="cap">0${i+1} / ${['ROUTE','AUDIT','LABEL'][i]}</span>${chip(state,i?'pending':'measured')}</div>
  <div class="circuit">${challengeArt(i)}</div>
  ${T(key,'h2')}${T(key+'Task','p')}
  <div class="track-rule">${T('rules','b')}${T(key+'Rules','p')}</div>
  ${btn(action,url,'ghost')}
 </article>`).join('')}
 </section>
 <div class="entry-panel panel"><div>${T('entryTitle','h2')}${T('entryGuide','p')}</div>
 ${btn('submissions',cfg.REPO_URL+'/blob/main/SUBMISSIONS.md','primary','ext')}</div>`
}
