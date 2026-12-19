'use strict';
// Small schematic symbols distinguish routing, inspection and annotation.
function challengeArt(i){
 const diagrams=[
  '<path d="M7 19H31L52 40H92L110 22H136M7 31H26L47 52H96L114 34H136M7 43H20L41 64H101L119 46H136"/><circle cx="52" cy="40" r="4"/><circle cx="96" cy="52" r="4"/>',
  '<circle cx="67" cy="35" r="24"/><path d="M85 52L109 76M45 36H56L62 23L70 47L76 35H89M8 24H27L37 34M98 36L110 24H135"/><circle cx="8" cy="24" r="4"/><circle cx="135" cy="24" r="4"/>',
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
 return `<div class="challenge-head">
  <div><p class="cap eyebrow">OpenPCB Bench / ${T('challenges')}</p>${T('challengeTitle','h1')}${T('challengesDesc','p','lead')}</div>
  <a class="target panel" href="${target}">
   <span class="cap">135° · Naive</span>
   <strong>${metric(baseline?.joint_count,'ratio')}</strong>
   <span>${T('joint')} · ${T('economy')} · ${metric(D.meta.cf_budget_s)} ${T("perBoard")}</span>
   <b>${T('beatIt')} ${icon('arrow')}</b>
  </a>
 </div>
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
