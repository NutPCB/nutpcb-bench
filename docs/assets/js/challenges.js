'use strict';
function challenges(){
 const template=cfg.REPO_URL+'/blob/main/CONTRIBUTING_TASKS.md';
 return publicPageHeading('navBank','bankIntro')+`<a class="link" href="${esc(template)}" target="_blank" rel="noopener noreferrer">${lang==='zh'?'贡献题目 · 查看模板':'Contribute a board · View template'}${icon('ext')}</a>`+routingBank(D.routingTasks)+extensionBank(D.routingExtension);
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
    <details class="card-disclosure"><summary>${lang==='zh'?'题卡 · 约束与检查点':'Task card · Constraints and checks'}</summary>${taskCardBody(task)}</details>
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

// Optional exercises are separate from the frozen leaderboard and its filters.
function extensionBank(entries){
 if(!Array.isArray(entries)||!entries.length)return '';
 const zh=lang==='zh';
 const positive=v=>Number.isSafeInteger(v)&&v>0?String(v):'—';
 const label=v=>typeof v==='string'&&v.trim()?esc(v):'—';
 const verdict=v=>v==='PASS'||v==='FAIL'?v:'—';
 const cards=entries.filter(e=>typeof e?.id==='string'&&/^[a-z0-9-]+$/.test(e.id||'')).map(e=>{
  const name=label(e[lang]?.title),oracle=e.oracle||{};
  const source=/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+$/.test(e.url)&&/^[a-f0-9]{40}$/.test(e.commit)
   ?`<a class="link" target="_blank" rel="noopener noreferrer" href="${e.url}/tree/${e.commit}">${label(e.author)}</a>`:'—';
  const level=['entry','intermediate','challenge'].includes(e.level)?T('rt_'+e.level):'—';
  const stats=['layers','pads','nets','parts'].map(key=>
   `<div>${T('rt_'+key,'dt')}<dd>${positive(e[key])}</dd></div>`).join('');
  const fab=['economy','fine'].includes(e.fab_tier)?T(e.fab_tier):'—';
  const c=e.calibration;
  const route=c?.status==='OK'&&typeof c.hard==='boolean'?(c.hard?'L1/L2 PASS':'L1/L2 FAIL')
    :c?.status==='TIMEOUT'?(zh?'超时':'timeout')
    :c?.status==='DSN_EXPORT_FAIL'?(zh?'DSN 导出失败':'DSN export failed'):'—';
  const l3=oracle.l3==='INDETERMINATE'?(zh?'未判定':'undetermined'):'—';
  const l4=oracle.l4==='NOT_EXECUTED_IN_V0_SIM_ONLY'?(zh?'未执行':'not run'):'—';
  return `<article class="panel rt-card" data-extension="${e.id}">
   <div class="rt-head"><div class="row"><span class="rt-cat lvl">${level}</span><span class="rt-cat fab">${fab}</span>
   <span class="rt-score">— / ${T('rtPending')}</span></div><h4>${name}</h4></div>
   <p class="rt-purpose">${label(e[lang]?.purpose)}</p><dl>${stats}</dl>
   <div class="rt-foot">${source} · ${label(e.license)}</div>
   <p>Freerouting · ${route}</p>
   <details><summary>${zh?'题卡、原板检查与取题':'Task card, original board and setup'}</summary>
   ${taskCardBody(e)}
   <p>L1 ${verdict(oracle.l1)} · L2 ${verdict(oracle.l2)} · L3 ${l3} · L4 ${l4}</p>
   <code>python scripts/16_extension.py ${e.id}</code></details>
   </article>`;
 }).join('');
 return `<section id="extension"><h2>${zh?'扩展练习':'Extension exercises'}</h2>
 <p class="rt-guide">${zh?'独立题组，未计入九题主榜。展开卡片可以查看原板的检查结果。':'Separate from the nine-task leaderboard. Expand a card to see the original board checks.'}</p>
 <div class="grid three rt-grid">${cards}</div></section>`;
}

// The same reviewed card is included in the exported task.json.
function taskCardBody(entry){
 const card=entry?.task_card, c=card?.constraints, d=card?.difficulty_basis;
 const zh=lang==='zh';
 const text=v=>typeof v==='string'&&v.trim()?esc(v):'—';
 const mm=v=>Number.isFinite(v)&&v>0?String(v):'—';
 const fields=[
  ['min_track_mm','线宽','Track'],['min_drill_mm','钻孔','Drill'],
  ['min_via_diameter_mm','通孔外径','Through via'],['min_annular_ring_mm','环宽','Annular ring'],
  ['min_drill_to_copper_mm','孔到铜','Hole to copper'],['min_mask_sliver_mm','阻焊桥','Mask sliver']
 ];
 const valid=c&&c.layers===entry.layers&&c.fab_tier===entry.fab_tier&&c.minima_mm;
 const known=d&&['level','pads','nets','parts','opens'].every(key=>d[key]===entry[key]);
 const limits=valid?fields.map(([key,cn,en])=>`<li>${zh?cn:en} <b>${mm(c.minima_mm[key])}</b></li>`).join(''):'<li>—</li>';
 const custom=Array.isArray(c?.custom_rules)?c.custom_rules.map(text).join(', '):'—';
 const sheets=Number.isSafeInteger(c?.schematic_sheets)&&c.schematic_sheets>0?c.schematic_sheets:'—';
 const detail=known&&Number.isSafeInteger(d.opens)&&d.opens>0
  ?(zh?`${d.pads} 个焊盘，初始未连接 ${d.opens} 处。`:`${d.pads} pads and ${d.opens} initial opens. `)+text(d[lang]):'—';
 return `<div class="task-brief" data-task-card="${text(entry?.id)}">
   <h5>${zh?'重点检查':'What to check'}</h5><p>${text(card?.check_focus?.[lang])}</p>
   <h5>${zh?'约束清单':'Constraints'}</h5>
   <p>${valid?(zh?'保留板框、封装、网络、禁布区与项目规则。未连接、原理图差异错误和严格 DRC 错误均须为零。':'Keep the outline, footprints, nets, keepouts and project rules. Require zero opens, schematic parity errors and strict DRC errors.'):'—'}</p>
   <div class="cap">${zh?'最小尺寸 · mm':'Minimum sizes · mm'}</div>
   <ul>${limits}</ul>
   <p>${zh?'原理图页数':'Schematic sheets'} · ${sheets}${custom?' · '+custom:''}</p>
   <h5>${zh?'选题理由':'Why this board'}</h5><p>${text(card?.selection_reason?.[lang])}</p>
   <h5>${zh?'难度依据':'Difficulty basis'}</h5><p>${detail}</p>
  </div>`;
}
