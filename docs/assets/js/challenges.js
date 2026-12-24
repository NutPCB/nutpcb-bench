'use strict';
function challenges(){
 return publicPageHeading('navBank','bankIntro')+routingBank(D.routingTasks);
}

// Keep unscored, public routing tasks independent of all historical tracks.
// Card shelf layout: PCB render with zoom lightbox, bilingual title, specs, self-checks,
// search/filter, and click-through to dedicated task detail pages (task.html?id=<id>).
// Provenance (repo URL, commit, license, author) lives on each task detail page.
function routingBank(tasks){
 const list=Array.isArray(tasks)?tasks:[];
 const text=v=>typeof v==='string'&&v.trim()?esc(v):'—';
 const count=(n,min=1)=>Number.isSafeInteger(n)&&n>=min?n:'—';
 const levels=['entry','intermediate','challenge'];
 const fabTiers=['economy','fine'];
 const validId=t=>typeof t?.id==='string'&&/^[a-z0-9-]+$/.test(t.id);
 const levelOf=t=>levels.includes(t?.level)?t.level:null;
 const fabOf=t=>fabTiers.includes(t?.fab_tier)?t.fab_tier:null;
 function card(task){
  const local=task?.[lang]||{}, otherLocal=task?.[lang==='zh'?'en':'zh']||{};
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
 return `<section id="routing-tasks">${shelf}${groups}${rest}</section>`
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
