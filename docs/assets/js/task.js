'use strict';
// Dedicated task detail page renderer (docs/task.html?id=<task-id>).
// Displays full PCB render (with lightbox zoom), task brief, constraints, specs,
// original-board self-checks (L1-L4), local fetch instructions, and provenance/license section.
function taskParamId(){
 try{
  const id=new URLSearchParams(location.search).get('id')||'';
  return /^[a-z0-9-]+$/.test(id)?id:'';
 }catch(e){return '';}
}
function renderTaskDetail(task,allTasks=[]){
 const levels=['entry','intermediate','challenge'];
 const fabTiers=['economy','fine'];
 const text=v=>typeof v==='string'&&v.trim()?esc(v):'—';
 const count=(n,min=1)=>Number.isSafeInteger(n)&&n>=min?n:'—';
 const posNum=v=>typeof v==='number'&&Number.isFinite(v)&&v>0?String(v):'—';
 const gate=v=>v==='PASS'?T('rtPass'):v==='FAIL'?T('rtFail'):'—';
 const validId=x=>typeof x?.id==='string'&&/^[a-z0-9-]+$/.test(x.id);
 const safeUrl=u=>typeof u==='string'&&/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+$/.test(u)?u:null;
 const safeSha=s=>typeof s==='string'&&/^[a-f0-9]{40}$/.test(s)?s:null;
 const safeHex64=s=>typeof s==='string'&&/^[a-f0-9]{64}$/.test(s)?s:null;

 if(!task||!validId(task)){
  return `<section class="panel td-missing">
   <p class="cap eyebrow">NutPCB / ${T('rtTitle')}</p>
   <h1>${T('tdNotFound')}</h1>
   <p class="muted">${T('tdNotFoundD')}</p>
   <div class="actions">${btn('tdBackBank','challenges.html#routing-tasks','primary')}${btn('tdBackData','data.html','ghost')}</div>
  </section>`;
 }

 const loc=task[lang]&&typeof task[lang]==='object'?task[lang]:{};
 const otherLang=lang==='zh'?'en':'zh';
 const otherLoc=task[otherLang]&&typeof task[otherLang]==='object'?task[otherLang]:{};
 const title=typeof loc.title==='string'&&loc.title.trim()?loc.title:null;
 const otherTitle=typeof otherLoc.title==='string'&&otherLoc.title.trim()?otherLoc.title:null;
 const level=levels.includes(task.level)?task.level:null;
 const fabTier=fabTiers.includes(task.fab_tier)?task.fab_tier:null;
 const layers=count(task.layers,1);
 const o=task.oracle&&typeof task.oracle==='object'?task.oracle:{};
 const imgSrc=`assets/img/tasks/${esc(task.id)}.webp`;
 const imgAlt=esc(t('rtImageAlt').replace('{name}',title||task.id));
 const imgCap=`${task.name||task.id} · ${layers==='—'?'—':layers+'L'} · ${count(task.pads)} ${t('rt_pads')} · ${count(task.nets)} ${t('rt_nets')}`;
 const command=`.venv/bin/python scripts/09_routing_tasks.py ${task.id}`;
 const repoUrl=safeUrl(task.url);
 const repoShort=repoUrl?repoUrl.split('/').slice(3).join('/'):null;
 const commit=safeSha(task.commit);
 const treeUrl=repoUrl&&commit?`${repoUrl}/tree/${commit}`:null;
 const licPath=typeof task.license_path==='string'&&/^[\w./-]+$/.test(task.license_path)?task.license_path:null;
 const licUrl=treeUrl&&licPath?`${repoUrl}/blob/${commit}/${licPath}`:null;
 const mSha=safeHex64(task.manifest_sha256);
 const sSha=safeHex64(task.stripped_sha256);
 const kicadMin=typeof D!=='undefined'&&typeof D?.meta?.kicad_version==='string'&&/^\d+\.\d+/.test(D.meta.kicad_version)?D.meta.kicad_version.match(/^\d+\.\d+/)[0]:'9.0';
 const fabDetail=fabTier==='economy'?t('tdFabEcon'):fabTier==='fine'?t('tdFabFine'):'—';

 const specItems=[
  ['rt_layers',layers==='—'?'—':layers+'L'],
  ['rt_pads',count(task.pads)],
  ['rt_nets',count(task.nets)],
  ['rt_parts',count(task.parts)],
  ['tdArea',posNum(task.area_cm2)==='—'?'—':posNum(task.area_cm2)+' cm²'],
  ['rtDensity',posNum(task.pads_per_cm2)],
  ['rtIC',count(task.ic_refs,0)],
  ['tdOpens',count(task.opens,0)]
 ];

 const gateItems=[
  {code:'L1',label:t('tdGateL1'),val:gate(o.l1),cls:o.l1==='PASS'?'pass':o.l1==='FAIL'?'fail':'pending'},
  {code:'L2',label:t('tdGateL2'),val:gate(o.l2),cls:o.l2==='PASS'?'pass':o.l2==='FAIL'?'fail':'pending'},
  {code:'L3',label:t('tdGateL3'),val:o.l3==='INDETERMINATE'?T('rtIndet'):'—',cls:'pending'},
  {code:'L4',label:t('tdGateL4'),val:o.l4==='NOT_EXECUTED_IN_V0_SIM_ONLY'?T('rtSkip'):'—',cls:'pending'}
 ];

 const l2Failures=o.l2==='FAIL'&&Array.isArray(o.failures)&&o.failures.length
  ?`<div class="td-fail-list"><b>${T('tdL2Failures')}</b><div class="td-codes">${o.failures.map(f=>`<code>${text(f)}</code>`).join('')}</div></div>`
  :'';

 const parityLine=o.parity_errors!=null&&Number.isSafeInteger(o.parity_errors)&&o.parity_errors>=0
  ?`<p class="td-note">${T('tdParityErrors')}: <span class="mono">${o.parity_errors}</span></p>`
  :'';

 const idx=allTasks.findIndex(x=>x?.id===task.id);
 const prev=idx>0?allTasks[idx-1]:null;
 const next=idx>=0&&idx<allTasks.length-1?allTasks[idx+1]:null;
 const navLink=(item,dir)=>item&&validId(item)?`<a class="panel td-nav-card ${dir}" href="task.html?id=${esc(item.id)}"><span class="cap">${dir==='prev'?'← '+esc(t('tdPrev')):esc(t('tdNext'))+' →'}</span><b>${text((item[lang]||{}).title||item.name)}</b><small class="mono muted">${text(item.name)}</small></a>`:'<span></span>';

 // Public continuous metrics (non-gating) for this task, if the feed is loaded and valid.
 const cmRoot = (typeof D !== 'undefined' && D && D.continuousMetrics && D.continuousMetrics.schema === 'nutpcb.continuous-metrics/1' && D.continuousMetrics.tasks && typeof D.continuousMetrics.tasks === 'object') ? D.continuousMetrics.tasks : null;
 const cm = cmRoot && Object.prototype.hasOwnProperty.call(cmRoot, task.id) ? cmRoot[task.id] : null;
 const cmVias = cm && Number.isSafeInteger(cm.via_count) && cm.via_count >= 0 ? cm.via_count : null;
 const cmLen = cm && typeof cm.total_trace_length_mm === 'number' && Number.isFinite(cm.total_trace_length_mm) && cm.total_trace_length_mm >= 0 ? cm.total_trace_length_mm : null;
 const cmTracks = cm && Number.isSafeInteger(cm.track_count) && cm.track_count >= 0 ? cm.track_count : null;
 const cmNets = cm && cm.by_net && typeof cm.by_net === 'object' && !Array.isArray(cm.by_net)
  ? Object.entries(cm.by_net).filter(([,v])=>v&&typeof v==='object'&&typeof v.length_mm==='number'&&Number.isFinite(v.length_mm)&&v.length_mm>=0).sort((a,b)=>b[1].length_mm-a[1].length_mm)
  : [];
 const cmHasData = cmVias !== null && cmLen !== null && cmTracks !== null;
 const cmNetTable = cmNets.length
  ? `<details class="td-cm-nets"><summary>${T('tdContNets')} (${cmNets.length})</summary><div class="tableWrap"><table><thead><tr><th>${T('tdContNet')}</th><th>${T('tdContLen')}</th><th>${T('tdContVias')}</th><th>${T('tdContTracks')}</th></tr></thead><tbody>${cmNets.map(([net,v])=>`<tr><td class="mono">${esc(net)}</td><td>${v.length_mm.toFixed(2)} mm</td><td>${Number.isSafeInteger(v.via_count)?v.via_count:'—'}</td><td>${Number.isSafeInteger(v.track_count)?v.track_count:'—'}</td></tr>`).join('')}</tbody></table></div></details>`
  : '';
 const contSection = `<section class="td-section" id="continuous-metrics">
   <div class="sectHead"><h2>${T('tdContTitle')}</h2><span class="chip reference">hard_gate = false</span></div>
   <p class="td-note">${T('tdContNote')}</p>
   ${cmHasData
    ? `<div class="td-spec-grid">
     <div class="panel td-stat"><span class="cap">${T('tdContVias')}</span><strong>${cmVias}</strong></div>
     <div class="panel td-stat"><span class="cap">${T('tdContLen')}</span><strong>${cmLen.toFixed(2)} mm</strong></div>
     <div class="panel td-stat"><span class="cap">${T('tdContTracks')}</span><strong>${cmTracks}</strong></div>
    </div>${cmNetTable}`
    : `<p class="muted">${T('tdContNoData')}</p>`}
  </section>`;

 const repoBase=typeof cfg!=='undefined'&&cfg?.REPO_URL?cfg.REPO_URL:null;
 const subUrl=repoBase?`${repoBase}/blob/main/SUBMISSIONS.md`:null;
 const ledgerUrl=repoBase?`${repoBase}/blob/main/data/phase2/README.md`:null;
 const noticesUrl=repoBase?`${repoBase}/blob/main/THIRD_PARTY_NOTICES.md`:null;

 return `<nav class="td-crumb" aria-label="${esc(t('tdBreadcrumb'))}">
   <a href="challenges.html#routing-tasks">${T('rtTitle')}</a>
   <span aria-hidden="true">/</span>
   <span>${text(task.name)}</span>
  </nav>
  <div class="td-head">
   <div>
    <div class="td-chips">
     ${level?`<span class="rt-cat lvl" data-i18n="rt_${level}">${esc(t('rt_'+level))}</span>`:''}
     ${fabTier?`<span class="rt-cat fab" data-i18n="${fabTier}">${esc(t(fabTier))}</span>`:''}
     ${layers!=='—'?`<span class="rt-cat">${esc(layers)}L</span>`:''}
     <span class="chip pending">${T('rtPending')}</span>
    </div>
    <h1>${text(title||task.name)}</h1>
    ${otherTitle&&otherTitle!==title?`<p class="td-sub">${esc(otherTitle)}</p>`:''}
   </div>
   <div class="td-score-box panel">
    <span class="cap">${T('rtScore')}</span>
    <strong>— / ${T('rtPending')}</strong>
    <small class="muted">${T('tdScoreNote')}</small>
   </div>
  </div>

  <section class="td-main grid two">
   <div class="panel td-stage">
    <div class="td-img-wrap">
     <img class="task-stage-img" src="${imgSrc}" alt="${imgAlt}" width="720" height="540" decoding="async" fetchpriority="high" data-lightbox-src="${imgSrc}" data-lightbox-alt="${imgAlt}" data-lightbox-title="${esc(title||task.name||task.id)}" data-lightbox-caption="${esc(imgCap)}">
     <button type="button" class="rt-zoom-btn td-zoom-btn" data-lightbox-src="${imgSrc}" data-lightbox-alt="${imgAlt}" data-lightbox-title="${esc(title||task.name||task.id)}" data-lightbox-caption="${esc(imgCap)}" aria-label="${esc(t('lbOpen'))}">${icon('full')}<span>${T('lbOpenShort')}</span></button>
    </div>
    <p class="td-img-cap">${esc(imgCap)} · ${T('tdImgHint')}</p>
   </div>

   <div class="td-brief-col">
    <article class="panel td-card">
     <h2>${T('tdBrief')}</h2>
     <p class="td-purpose">${text(loc.purpose)}</p>
     <dl class="td-kv">
      <dt>${T('tdGoal')}</dt><dd>${T('tdGoalV')}</dd>
      <dt>${T('tdInput')}</dt><dd>${T('tdInputV')}</dd>
      <dt>${T('tdSubmit')}</dt><dd>${T('tdSubmitV')}</dd>
      <dt>${T('tdConstraints')}</dt><dd>${esc(layers==='—'?'—':layers+'L')} · ${esc(fabDetail)} · KiCad ≥ ${esc(kicadMin)}</dd>
      <dt>${T('tdReason')}</dt><dd>${text(loc.reason)}</dd>
     </dl>
    </article>

    <article class="panel td-card td-participate">
     <div class="row"><h2>${T('tdParticipate')}</h2><span class="chip pending">${T('tdOnlinePending')}</span></div>
     <p class="muted">${T('tdParticipateD')}</p>
     <div class="terminal compact-term"><pre tabindex="0"><code>${esc(command)}</code></pre>${copy(command)}</div>
     <div class="actions">
      <a class="btn ghost" href="reproduce.html">${T('tdReproLink')}${icon('arrow')}</a>
      ${subUrl?`<a class="btn ghost" href="${subUrl}" target="_blank" rel="noopener noreferrer">${T('submissions')}${icon('ext')}</a>`:''}
     </div>
     <p class="td-pending-note">${T('tdOnlineNote')}</p>
    </article>
   </div>
  </section>

  <section class="td-section">
   <div class="sectHead"><h2>${T('tdMetrics')}</h2><a class="link" href="challenges.html#glossary">${T('glossaryLink')} →</a></div>
   <div class="td-spec-grid">
    ${specItems.map(([k,v])=>`<div class="panel td-stat"><span class="cap">${T(k)}</span><strong>${v}</strong></div>`).join('')}
   </div>
   <div class="panel td-checks">
    <div class="row"><h3>${T('rtChecks')}</h3><span class="muted">${T('tdOracleNote')}</span></div>
    <div class="td-gate-grid">
     ${gateItems.map(g=>`<div class="td-gate-item"><span class="mono cap">${g.code} · ${esc(g.label)}</span><span class="chip ${g.cls}">${g.val}</span></div>`).join('')}
    </div>
    ${parityLine}
    ${l2Failures}
   </div>
  </section>

  ${contSection}

  <section class="panel td-prov" id="provenance">
   <div class="row"><h2>${T('tdProvenance')}</h2><span class="chip reference">${text(task.license)}</span></div>
   <p class="muted">${T('tdProvNote')}</p>
   <dl class="td-prov-grid">
    <dt>${T('tdRepo')}</dt><dd>${repoUrl?`<a class="link" href="${repoUrl}" target="_blank" rel="noopener noreferrer">${esc(repoShort)}${icon('ext')}</a>`:'—'}</dd>
    <dt>${T('tdCommit')}</dt><dd>${treeUrl?`<a class="link mono" href="${treeUrl}" target="_blank" rel="noopener noreferrer">${esc(commit)}${icon('ext')}</a>`:(commit?`<span class="mono">${esc(commit)}</span>`:'—')}</dd>
    <dt>${T('tdLicense')}</dt><dd>${licUrl?`<a class="link" href="${licUrl}" target="_blank" rel="noopener noreferrer">${text(task.license)} (${esc(licPath)})${icon('ext')}</a>`:text(task.license)}</dd>
    <dt>${T('tdAuthor')}</dt><dd>${text(task.author)}</dd>
    ${mSha?`<dt>${T('tdManifestSha')}</dt><dd class="mono td-sha">${esc(mSha)}</dd>`:''}
    ${sSha?`<dt>${T('tdStrippedSha')}</dt><dd class="mono td-sha">${esc(sSha)}</dd>`:''}
   </dl>
   <div class="actions">
    ${ledgerUrl?`<a class="link" href="${ledgerUrl}" target="_blank" rel="noopener noreferrer">${T('rtLedger')}${icon('ext')}</a>`:''}
    ${noticesUrl?`<a class="link" href="${noticesUrl}" target="_blank" rel="noopener noreferrer">${T('tdNotices')}${icon('ext')}</a>`:''}
   </div>
  </section>

  <nav class="td-pager" aria-label="${esc(t('tdPager'))}">${navLink(prev,'prev')}${navLink(next,'next')}</nav>`;
}

function taskPage(){
 const tasks=Array.isArray(D?.routingTasks)?D.routingTasks:[];
 const id=taskParamId();
 const task=id?tasks.find(x=>x?.id===id)||null:null;
 return renderTaskDetail(task,tasks);
}

function initTask(){
 const tasks=Array.isArray(D?.routingTasks)?D.routingTasks:[];
 const id=taskParamId();
 const task=id?tasks.find(x=>x?.id===id)||null:null;
 const title=(task?.[lang]||{}).title||task?.name;
 if(title){
  document.title=title+(lang==='zh'?' · 题目详情 · NutPCB · 板栗':' · Task · NutPCB');
  const og=document.querySelector('meta[property="og:title"]');
  if(og)og.content=document.title;
 }
}
