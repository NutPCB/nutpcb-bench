'use strict';
const cats=['traditional','single_agent','multi_agent'],anchors=['traditional','single','multi'];
const icons={
 lock:'M5 9h14v12H5zM8 9V6a4 4 0 0 1 8 0v3M12 14v3M2 12h3m-3 5h3m14-5h3m-3 5h3',
 folder:'M2 6V4h7l3 3h10v13H2V6M2 10h20',
 cloud:'M5 6a7 7 0 0 0-1 6 4 4 0 0 0 1 8h12M10 4q8-2 9 7 6 2 2 7M2 2l20 20',
 safe:'M3 4h18v16H3zM8 20v2m8-2v2M8 10v5M17 12a2 2 0 1 0-4 0 2 2 0 1 0 4 0',
 arrow:'M3 12h17m-6-6 6 6-6 6',ext:'M6 18 18 6M6 6h12v12',menu:'M2 6h20M2 12h20M2 18h20',close:'M5 5l14 14M19 5 5 19',
 copy:'M9 8h11v13H9zM5 16H3V3h11v2',info:'M21 12a9 9 0 1 0-18 0 9 9 0 1 0 18 0M12 11v5m0-9v.5',
 layers:'M2 7l10-5 10 5-10 5zM2 12l10 5 10-5M2 17l10 5 10-5',chip:'M5 5h14v14H5zM9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3',
 chart:'M3 20V4M3 20h18M7 16l4-5 3 2 6-8',pulse:'M2 12h5l3-9 4 18 3-9h5',
 full:'M3 9V3h6m6 0h6v6m0 6v6h-6m-6 0H3v-6',
 fit:'M3 5h18v14H3zM9 12h6m-3-3v6',plus:'M4 12h16M12 4v16',minus:'M4 12h16',
 audit:'M10 3a7 7 0 1 0 .1 0M16 16l5 5M7 10h2l1-3 2 6 1-3h1',
 db:'M3 6a9 3 0 1 0 18 0 9 3 0 1 0-18 0M3 6v12a9 3 0 0 0 18 0V6M3 12a9 3 0 0 0 18 0',
 search:'M10 3a7 7 0 1 0 .1 0M15 15l6 6'
};
const icon=k=>`<svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[k]}"/></svg>`;
const externalAttrs=href=>/^https?:\/\//i.test(href)?' target="_blank" rel="noopener noreferrer"':'';
const btn=(k,href,cl='ghost',i='arrow')=>`<a class="btn ${cl}" href="${href}"${externalAttrs(href)}>${T(k)}${i?icon(i):''}</a>`;
const brand=()=>`<a class="brand" href="index.html"><img width="32" height="32" src="assets/img/nutpcb.svg" alt="">NutPCB${lang==='zh'?'<span class="brand-zh">板栗</span>':''}</a>`;
const chip=(k,c=k)=>`<span class="chip ${c}">${({pass:'✓ ',fail:'✕ ',pending:'◌ ',review:'◌ ',reference:'◇ ',measured:'✓ ',local:'✓ ',outside:'— ',pending_bench_test:'◌ '})[k]||''}${T(k)}</span>`;
const section=(k,body,action='',id='',cl='')=>`<section class="${cl}" ${id?'id="'+id+'"':''}><div class="sectHead">${T(k,'h2')}${action}</div>${body}</section>`;
const link=(path,body)=>path&&cfg.REPO_URL?`<a class="link" href="${cfg.REPO_URL}/blob/${D.meta.commit}/${esc(path)}" target="_blank" rel="noopener noreferrer">${body}${icon('ext')}</a>`:'<span class="muted">'+(path?body:'—')+'</span>';
const delivery=id=>D.repro.deliverables.find(d=>d.id===id);
const raw=(id,k='source')=>link(delivery(id)?.raw_json,T(k));
const cal=(m,c='')=>`<div class="cap">${T(c)}</div><strong>${metric(m)}</strong>`;
const copy=val=>`<button class="copy" type="button" data-copy="${esc(val)}" ${label('copy')} data-tip="${t('copy')}">${icon('copy')}</button>`;
const nav=()=>navKeys.map(k=>`<a href="${k}.html" ${page===k?'aria-current="page"':''}>${T(k)}</a>`).join('');
function head(){
 $('header').innerHTML=`<div class="wrap top">${brand()}<button class="badge" aria-expanded="false" aria-controls="preview"><i></i>${T('badge')}</button>
 <div id="preview" class="panel" hidden>${T('preview')}</div><nav id="nav" ${label('menu')}>${nav()}</nav>
 <div class="tools"><div class="lang" role="group" ${label('lang')}>${['zh','en'].map((l,i)=>`<button data-lang="${l}" aria-pressed="${l===lang}">${i?'EN':'中'}</button>`).join('')}</div>
 ${cfg.REPO_URL?`<a class="repo" href="${cfg.REPO_URL}" target="_blank" rel="noopener noreferrer" ${label('repo')} data-tip="GitHub"><svg viewBox="0 0 24 24" width="21" height="21" fill="currentColor" aria-hidden="true"><path d="M12 1a11 11 0 0 0-3.48 21.44c.55.1.75-.24.75-.53v-2.08c-3.06.66-3.7-1.3-3.7-1.3-.5-1.27-1.22-1.61-1.22-1.61-1-.68.08-.67.08-.67 1.1.08 1.68 1.14 1.68 1.14.98 1.68 2.58 1.2 3.2.92.1-.71.38-1.2.69-1.48-2.44-.28-5.01-1.22-5.01-5.44 0-1.2.43-2.18 1.13-2.95-.11-.28-.49-1.4.11-2.91 0 0 .92-.3 3.03 1.13a10.6 10.6 0 0 1 5.5 0c2.1-1.43 3.03-1.13 3.03-1.13.6 1.51.22 2.63.11 2.91a4.3 4.3 0 0 1 1.13 2.95c0 4.23-2.57 5.16-5.02 5.43.4.34.74 1.01.74 2.04v3.05c0 .29.2.64.76.53A11 11 0 0 0 12 1Z"/></svg></a>`:''}
 <button id="burger" aria-controls="nav" aria-expanded="false" ${label('menu')}>${icon('menu')}</button></div></div>`;
 const m=D.meta;
 $('footer').innerHTML=`<div class="wrap"><div class="footgrid"><div><a class="brand" href="index.html">NutPCB</a> <small class="former">formerly OpenPCB Bench</small>${T('motto','p')}<a class="link" href="${cfg.REPO_URL}/blob/main/SUBMISSIONS.md" target="_blank" rel="noopener noreferrer">${T('submissions')}${icon('ext')}</a></div><nav>${nav()}</nav><div>${T('footerGuide','p')}${btn('challenges','challenges.html')}</div></div>
 <small class="versions">${esc(typeof m.bench_version==='string'&&m.bench_version?m.bench_version.replace(/^openpcb-/i,'NutPCB '):'—')} · ${esc(m.judge_version||'—')} · KiCad ${esc(m.kicad_version||'—')} · Freerouting ${esc(D.repro.toolchain[1]?.version||'—')} · kct ${esc(D.repro.toolchain[2]?.version||'—')} · ${T('pastJudge')} ${esc(D.raw?.llm_agent_pilot?.judge_version||'—')} · build ${esc(m.build_date||'—')}</small></div>`
}
function pageHead(extra=''){
 return `<div class="pagehead" data-fx="calm"><p class="cap eyebrow">${page==='efdp'?T('auditCap'):'NutPCB &nbsp; / &nbsp; '+T(page)}</p><div class="row">${T(page==='solvers'?'solversH':page,'h1')}${extra}</div>${T(page+'Desc','p','lead')}</div>`
}
function formula(){
 return `<div class="panel formula" data-fx="calm"><p class="cap">Electrical Failure rate after DRC Pass</p><div class="equation"><b>EFDP</b> ∈ [ N<sub>efdp</sub> / N<sub>hard</sub>, (N<sub>efdp</sub> + N<sub>indet</sub>) / N<sub>hard</sub> ]</div>
 <div class="grid three">${['hard','bad','indet'].map((k,i)=>`<div><b class="mono">N<sub>${['hard','efdp','indet'][i]}</sub></b>${T(k,'p')}</div>`).join('')}</div></div>`
}
// Intuitive engineering icons for solver classes and capability tags.
function trackIcon(kind){
 const svgs={
  // Deterministic rule-based router: grid + gear wheel + 135° route
  traditional:'<rect x="4" y="6" width="46" height="30" rx="4" opacity=".35"/><path d="M10 14H20L26 20H44M10 28H24L30 22"/><circle cx="10" cy="14" r="2.6"/><circle cx="44" cy="20" r="2.6"/><circle cx="10" cy="28" r="2.6"/><circle cx="38" cy="28" r="4.2"/><path d="M38 22V23.5M38 32.5V34M32 28H33.5M42.5 28H44"/>',
  // Single Agent: 1 IC brain + tool loop arrow
  single_agent:'<rect x="17" y="11" width="20" height="20" rx="3"/><path d="M22 6V11M32 6V11M22 31V36M32 31V36M12 16H17M12 26H17M37 16H42M37 26H42"/><circle cx="27" cy="21" r="3.5"/><path d="M44 10A16 16 0 0 1 44 32" stroke-dasharray="3 2"/>',
  // Multi Agent: 3 distinct agent nodes coordinating over a shared routing hub
  multi_agent:'<circle cx="11" cy="11" r="5"/><circle cx="43" cy="11" r="5"/><circle cx="27" cy="33" r="5"/><path d="M16 13L24 20M38 13L30 20M27 28V24"/><rect x="23" y="18" width="8" height="6" rx="1.5"/>',
  // RSI Tag: pit-stop wrench + closed improvement loop
  rsi:'<path d="M10 21A14 14 0 1 1 20 34M16 30L20 34L15 37"/><path d="M24 17L31 24M29 16L33 20M22 25L26 21" stroke-linecap="round"/>',
  // BYO Agent Tag: container plug-in connector
  byo:'<rect x="14" y="12" width="18" height="18" rx="3"/><path d="M6 17H14M6 25H14M32 21H46M41 16L46 21L41 26"/>'
 };
 return `<svg viewBox="0 0 54 42" class="trace" aria-hidden="true">${svgs[kind]||svgs.traditional}</svg>`
}
function flow(keys,loop=false){
 const w=loop?360:480,y=loop?65:85;
 return `<svg class="flow" role="img" viewBox="0 0 ${w} ${y+60}"><title>${t(loop?'loop':'localFirst')}</title><desc>${keys.map(t).join(' → ')}</desc>
 ${loop?`<path d="M324 65V35L306 17H54L36 35V65M28 55L36 65L44 55" stroke="#d98a4e" fill="none"/>`:`<g transform="translate(224 7) scale(1.4)" fill="none" stroke="#9fb3a9" stroke-width="1.6"><path d="${icons.cloud}"/></g>`}
 <path d="M${w/keys.length/2} ${y}H${w-w/keys.length/2}" stroke="#2b5942"/><path d="M${w/keys.length/2} ${y}H${w-w/keys.length/2}" class="moving"/>
 ${keys.map((k,i)=>`<g transform="translate(${w/keys.length*(i+.5)} ${y})"><circle r="10" fill="#07120d" stroke="#39ff88"/><circle r="4" fill="#d98a4e"/><text y="36" fill="#e6f1ea" font-size="${loop?12:16}" text-anchor="middle" data-i18n="${k}">${t(k)}</text></g>`).join('')}</svg>`
}
// Concept animation 1: Two responsive cards (stacks cleanly on mobile with readable >=12px text).
function auctionDiagram(){
 return `<div class="concept-pair">
  <svg class="concept-svg flow" role="img" viewBox="0 0 320 212">
   <title>${t('splitVizTitle')}</title><desc>${t('auctionDesc')}</desc>
   <rect x="4" y="4" width="312" height="204" rx="10" fill="#08130e" stroke="#284237"/>
   <text x="18" y="30" fill="#9fb3a9" font-size="14" font-family="monospace">${esc(t('splitVizTitle'))}</text>
   <rect x="18" y="46" width="128" height="58" rx="6" fill="#0d2219" stroke="#39ff88" stroke-opacity=".55"/>
   <text x="82" y="72" fill="#e6f1ea" font-size="14" text-anchor="middle">Agent A</text>
   <text x="82" y="93" fill="#9fb3a9" font-size="12" text-anchor="middle">${esc(t('splitZoneA'))}</text>
   <rect x="174" y="46" width="128" height="58" rx="6" fill="#18150f" stroke="#d98a4e" stroke-opacity=".6"/>
   <text x="238" y="72" fill="#e6f1ea" font-size="14" text-anchor="middle">Agent B</text>
   <text x="238" y="93" fill="#9fb3a9" font-size="12" text-anchor="middle">${esc(t('splitZoneB'))}</text>
   <line x1="160" y1="44" x2="160" y2="196" stroke="#5b7267" stroke-dasharray="4 4"/>
   <path d="M52 104V146L74 168H126" fill="none" stroke="#39ff88" stroke-width="2.4"/>
   <path d="M268 104V146L246 168H194" fill="none" stroke="#d98a4e" stroke-width="2.4"/>
   <rect x="122" y="150" width="76" height="34" rx="6" fill="#2c1216" stroke="#ff5b6b"/>
   <text x="160" y="172" fill="#ff949e" font-size="12.5" font-family="monospace" text-anchor="middle">${esc(t('splitStall'))}</text>
  </svg>
  <svg class="concept-svg flow" role="img" viewBox="0 0 320 212">
   <title>${t('auctionVizTitle')}</title><desc>${t('auctionDesc')}</desc>
   <rect x="4" y="4" width="312" height="204" rx="10" fill="#08130e" stroke="#604026"/>
   <text x="18" y="30" fill="#f0b27a" font-size="14" font-family="monospace">${esc(t('auctionVizTitle'))}</text>
   <rect x="16" y="46" width="100" height="50" rx="6" fill="#0d2219" stroke="#39ff88"/>
   <text x="66" y="68" fill="#e6f1ea" font-size="13.5" text-anchor="middle">Agent A</text>
   <text x="66" y="87" fill="#39ff88" font-size="13" font-family="monospace" text-anchor="middle">BID 28¢</text>
   <rect x="204" y="46" width="100" height="50" rx="6" fill="#18150f" stroke="#d98a4e"/>
   <text x="254" y="68" fill="#e6f1ea" font-size="13.5" text-anchor="middle">Agent B</text>
   <text x="254" y="87" fill="#f0b27a" font-size="13" font-family="monospace" text-anchor="middle">BID 12¢</text>
   <path d="M116 71H130" stroke="#39ff88" stroke-width="2.4" class="bid-win"/>
   <path d="M204 71H190" stroke="#d98a4e" stroke-width="2" stroke-dasharray="3 3"/>
   <rect x="130" y="50" width="60" height="42" rx="6" fill="#10291e" stroke="#39ff88" class="pulse"/>
   <text x="160" y="68" fill="#39ff88" font-size="12" font-family="monospace" text-anchor="middle">CH#1</text>
   <text x="160" y="84" fill="#e6f1ea" font-size="11.5" font-family="monospace" text-anchor="middle">WIN: A</text>
   <path d="M66 96V122L82 138H288" fill="none" stroke="#39ff88" stroke-width="3" class="moving"/>
   <path d="M254 96V160L236 178H32" fill="none" stroke="#d98a4e" stroke-width="2.2" stroke-dasharray="5 3"/>
   <circle cx="82" cy="138" r="4" fill="#07120d" stroke="#39ff88" stroke-width="2"/>
   <circle cx="236" cy="178" r="4" fill="#07120d" stroke="#d98a4e" stroke-width="2"/>
   <text x="174" y="130" fill="#9deab9" font-size="12" font-family="monospace" text-anchor="middle">${esc(t('auctionPrimary'))}</text>
   <text x="148" y="196" fill="#f0b27a" font-size="12" font-family="monospace" text-anchor="middle">${esc(t('auctionDetour'))}</text>
  </svg>
 </div>`
}
// Concept animation 2: Compact 320-wide Pit-Stop Self-Modification (RSI) so mobile renders >=11px text with zero clipping.
function pitstopDiagram(){
 return `<svg class="concept-svg pit-svg flow" role="img" viewBox="0 0 320 228">
  <title>${t('pitTitle')}</title><desc>${t('pitDesc')}</desc>
  <rect x="4" y="4" width="312" height="220" rx="10" fill="#08130e" stroke="#284237"/>
  <text x="16" y="26" fill="#9fb3a9" font-size="12.5" font-family="monospace">${esc(t('pitTrackLabel'))}</text>
  <path d="M18 62H302" fill="none" stroke="#2b5942" stroke-width="4"/>
  <path d="M18 62H302" fill="none" stroke="#39ff88" stroke-width="2.5" class="moving"/>
  <circle cx="38" cy="62" r="8.5" fill="#07120d" stroke="#39ff88" stroke-width="2"/>
  <text x="38" y="46" fill="#e6f1ea" font-size="12.5" text-anchor="middle">${esc(t('pitRun'))}</text>
  <circle cx="102" cy="62" r="8.5" fill="#2c1216" stroke="#ff5b6b" stroke-width="2"/>
  <text x="102" y="46" fill="#ff949e" font-size="12.5" font-family="monospace" text-anchor="middle">FAIL</text>
  <path d="M102 71L122 114H222L242 71" fill="none" stroke="#f0b27a" stroke-width="2.6"/>
  <path d="M102 71L122 114H222L242 71" fill="none" stroke="#ffd296" stroke-width="2.2" class="moving"/>
  <rect x="86" y="92" width="172" height="50" rx="8" fill="#1b150d" stroke="#d98a4e" stroke-dasharray="5 3"/>
  <text x="172" y="113" fill="#f0b27a" font-size="13" font-weight="600" font-family="monospace" text-anchor="middle">${esc(t('pitBay'))}</text>
  <text x="172" y="132" fill="#d9cfc4" font-size="12" text-anchor="middle">${esc(t('pitAction'))}</text>
  <path d="M172 142V162" fill="none" stroke="#8ab89f" stroke-width="1.6" stroke-dasharray="3 3"/>
  <rect x="66" y="162" width="212" height="48" rx="6" fill="#0e1e18" stroke="#538a6d"/>
  <text x="172" y="182" fill="#88ffc1" font-size="12.5" font-family="monospace" text-anchor="middle">AUDIT LOG</text>
  <text x="172" y="200" fill="#9fb3a9" font-size="12" font-family="monospace" text-anchor="middle">time · diff · sha256</text>
  <circle cx="282" cy="62" r="9.5" fill="#0b281b" stroke="#39ff88" stroke-width="2.2" class="pulse"/>
  <text x="282" y="46" fill="#39ff88" font-size="12.5" font-family="monospace" text-anchor="middle">PASS</text>
 </svg>`
}
function localStrip(compact=false){
 return section('localFirst',`<div class="panel local ${compact?'compact':''}"><div class="grid">${['lock','folder','cloud','safe'].map((k,i)=>`<div>${icon(k)}${T('local'+i,'h3')}${T('local'+i+'D','p')}</div>`).join('')}</div>${compact?'':flow(['files','container','result'])}</div>`)
}
function pilotCaption(){
 const r=D.efdp.per_solver.find(r=>r.track==='D4b');
 const rawJv=D.raw?.llm_agent_pilot?.judge_version;
 const jv=typeof rawJv==='string'&&rawJv?esc(rawJv):'—';
 return r?`<p class="pilot-note">${T('pilotScope')} · n=${metric(r.hard_gates_passed)} · ${T('legacyJudgeLabel')} <span class="mono">${jv}</span> · ${T('pilotNote')}</p>`:''
}
// Hero-only home page: no repeated blocks below the fold; two buttons (Challenges + Leaderboard) and concise route guide.
function home(){
 return `<section class="hero hero-only"><div class="heroGrid"><div class="intro" data-fx="calm"><div class="cap eyebrow">${T('caption')}</div>
 <h1>${T('headline')}<br>${T('headline2')}${lang==='en'?'<br>':''}${T('accent','em')}</h1>
 ${T('indexDesc','p','lead')}
 <div class="actions">${btn('enterChallenges','challenges.html','primary')+btn('view','leaderboard.html','secondary')}</div>
 <div class="hero-routes">
  <a href="challenges.html"><span class="mono">01</span><b>${T('routeQ1')}</b><small>${T('routeQ1D')}</small></a>
  <a href="solvers.html"><span class="mono">02</span><b>${T('routeQ2')}</b><small>${T('routeQ2D')}</small></a>
  <a href="leaderboard.html"><span class="mono">03</span><b>${T('routeQ3')}</b><small>${T('routeQ3D')}</small></a>
 </div>
 </div>${heroArt()}</div></section>${heroBelow()}`
}
function heroBelow(){
 const r=D.efdp.per_solver.find(x=>x.track==='D4b'&&x.solver_id==='pcbroute');
 const rate=r?metric(r.rate,'ratio'):'<span class="num">—</span>';
 const tasks=Array.isArray(D.routingTasks)?D.routingTasks:[];
 const tiers=new Set(tasks.map(x=>x?.level).filter(v=>['entry','intermediate','challenge'].includes(v))).size;
 return `<section class="hero-below" aria-label="${esc(t('heroBelowLabel'))}" data-i18n-attr="aria-label:heroBelowLabel">
 <a class="panel ev-card" href="efdp.html#cases"><div class="cap">EFDP · DRC ✓ → ELECTRICAL ✕</div><strong>${T('auditLabel')} ${rate}</strong>${pilotCaption()}<p>${T('heroEv1Desc')}</p></a>
 <a class="panel ev-card" href="challenges.html#routing-tasks"><div class="cap">${T('rtTitle')}</div><strong>${tasks.length||'—'} ${T('heroTasksUnit')} · ${tiers||'—'} ${T('heroTiersUnit')} · ${T('rtPending')}</strong><p>${T('heroEv2Desc')}</p></a>
 <a class="panel ev-card" href="reproduce.html"><div class="cap">${T('judge')}</div><strong class="mono">${esc(D.meta.judge_version||'—')}</strong><p>${T('heroEv3Desc')}</p></a>
 </section>`
}
let solverTagFilter='';
function solvers(){
 const tagBtns=['','rsi','byo'].map(tg=>`<button class="tag-btn" data-solver-tag="${tg}" aria-pressed="${solverTagFilter===tg}">${tg?'#'+t('tag_'+tg):t('allTags')}</button>`).join('');
 const matchTag=r=>!solverTagFilter||(r.tags||[]).includes(solverTagFilter);
 const sections=cats.map((k,i)=>{
  const list=D.solvers.filter(r=>r.category===k&&matchTag(r));
  if(solverTagFilter&&!list.length)return '';
  const badge=i===0?chip('baselineOnly','reference'):chip('agentMain','measured');
  const visual=i===2?`<div class="diagramCard wide-diag">${T('auctionTitle','h3')}${auctionDiagram()}<p class="muted">${T('paperHoldNote')}</p></div>`:`<div class="diagramCard">${T('loop','h3')}${flow(['input','decision','route','judge','feedback'],true)}</div>`;
  const rosterHtml=list.length?`<div class="roster">${list.map(r=>`<div class="row"><div class="roster-name">${T(r.name_key,'b')}<small class="muted">${T(r.subtrack)}</small></div>${chip(r.status)}${(r.tags||[]).map(tg=>`<span class="tag-pill">#${esc(t('tag_'+tg))}</span>`).join('')}${r.links.map(p=>link(p,T(r.id==='pcbroute'?'agentSource':'script'))).join('')}</div>`).join('')}</div>`:`<p class="muted">${T('none')}</p>`;
  return section(k,`<div class="grid ${i===2?'two':'three'} solverBlock"><div>${trackIcon(k)+badge+T(k+'D','p')}</div>${visual}
  ${i===2?'':`<dl class="panel">${[['limits',i===1?`${T('limitAgent')} ${metric(D.solvers.find(s=>s.id==='pcbroute')?.budget?.tokens)} · ${T('override')} ${metric(D.meta.executor_calls)}`:`D2 ${metric(D.meta.budget_s)} · D4 ${metric(D.meta.cf_budget_s)} · 0 tokens`],['tools',T(i?'toolAgent':'toolBase')],['ban',T('banD')],['state',chip(i===1?'pilot':'measured')]].map(([h,v])=>T(h,'dt')+'<dd>'+v+'</dd>').join('')}</dl>`}</div>
  ${rosterHtml}
  ${i===1?`<div class="panel callout-note">${pilotCaption()}${metric(D.meta.api_tokens_spent)} tokens · ${metric(D.meta.api_cost_offpeak_usd)} (${T('offpeak')}) · ${metric(D.meta.api_calls)} API calls · ${raw('D4b')}<p>${T('zeroViaExplain')}</p></div>`:''}`,'',anchors[i],k);
 }).join('');
 const tagSection=section('tagCapabilities',`<p>${T('tagCapabilitiesD')}</p>
 <div class="grid two cards">
  <div class="panel">${trackIcon('rsi')}<div class="row"><h3>#${T('tag_rsi')}</h3>${chip('tagOnly','reference')}</div>${T('rsiTagDesc','p')}</div>
  <div class="panel">${trackIcon('byo')}<div class="row"><h3>#${T('tag_byo')}</h3>${chip('tagOnly','reference')}</div>${T('byoTagDesc','p')}</div>
 </div>
 <div class="panel pit-panel"><h3>${T('pitTitle')}</h3>${pitstopDiagram()}<p class="muted">${T('paperHoldNote')}</p></div>
 <div class="panel trail"><div class="cap">AUDIT LOG · RSI INTERFACE v0</div>${T('auditLog','h3')+T('trace','p')+T('history','p')}<ol>${D.funnel.rsi_records.map(r=>`<li><span class="mono">${r.date} · ${r.stage}</span> ${link('rsi/failure_pool.jsonl',esc(r.case_id))}<p class="mono">${esc(r.original_label)}</p>${r.current_status==='PENDING_HUMAN_REVIEW'?T('candidate'):esc(r.current_status)}</li>`).join('')}</ol></div>`,'','tags');
 return pageHead()+`<div class="solver-filter-bar"><span class="cap">${T('filterByTag')}</span>${tagBtns}</div>`+sections+tagSection+section('join',`<div class="grid three steps">${[1,2,3].map(i=>`<div class="panel">${i===3?btn('join3','reproduce.html#check'):T('join'+i)}</div>`).join('')}</div>`)
}
function table(headers,rows,cl=''){
 return `<div class="tableWrap ${cl}" data-fx="calm" tabindex="0"><table><thead><tr>${headers.map(h=>'<th scope="col">'+h+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map((v,i)=>i?'<td>'+v+'</td>':'<th scope="row">'+v+'</th>').join('')+'</tr>').join('')}</tbody></table></div>`
}
function countCard(k,n,d,extra=''){
 const ok=n?.value!=null&&d?.value!=null&&d.value>0;
 const d3Json=delivery('D3')?.raw_json;
 return `<a class="panel" href="${d3Json?`${cfg.REPO_URL}/blob/${D.meta.commit}/${d3Json}`:'#'}" target="_blank" rel="noopener noreferrer">${T(k,'h3')}<strong>${ok?metric(n)+' / '+metric(d):'<span class="num">—</span>'}</strong>${ok?bar(real(100*n.value/d.value)):''}${T(k+'D','p')}${extra?`<small class="mono muted">${extra}</small>`:''}</a>`
}
function baselineSplit(){
 const c=D.comparison;
 if(!c?.rows?.length)return '';
 const pair=(j,e,extra='')=>`<div class="splitCell"><b>${j}</b><small class="muted">EFDP ${e}${extra?' · '+extra:''}</small></div>`;
 const rows=c.rows.map(r=>{
  const hasHistEfdp=Boolean(r.hist_efdp&&(r.hist_efdp.value!=null||r.hist_efdp.lo!=null));
  return [
   (r.solver_id?T(r.solver_id,'b'):'<b>—</b>')+(r.verification==='reference'?' '+chip('reference'):''),
   pair(metric(r.hist_joint,'ratio'),metric(r.hist_efdp),r.solver_id==='pcbroute'&&hasHistEfdp?T('pilotEfdpBadge'):''),
   pair(`<span class="num">${esc(r.reeval_joint_text)}</span>`,`<span class="num">${esc(r.reeval_efdp_text)}</span>`),
   r.clean_joint.placeholder?chip('pending'):pair(metric(r.clean_joint,'ratio'),metric(r.clean_efdp),`${T('hardCount')} ${metric(r.clean_hard,'ratio')}`)
  ];
 });
 return `<p>${T('splitDesc')} · D2 ${T('flipCount')}: <span class="mono">${c.d2_flips??'—'}</span> · D4 ${T('flipCount')}: <span class="mono">${c.d4_flips??'—'}</span></p>`+
  table([T('solver'),T('colHist'),T('colReeval'),T('colClean')],rows,'splitTable');
}
function humanOraclesSection(){
 const ho=D.human_oracles;
 if(!ho?.admitted?.length)return '';
 const s=ho.screening;
 const summary=`<div class="grid four cards oracle-summary">${[
  ['hoRepos',s.repos_screened],['hoBoards',s.boards_inspected],['hoAdmitted',s.admitted],['hoNear',s.near_miss]
 ].map(([k,m])=>`<div class="panel">${T(k,'div','cap')}<strong>${metric(m,'dash')}</strong></div>`).join('')}</div>`;
 const rows=ho.admitted.map(o=>{
  const nameTxt=o.name?esc(o.name):'—';
  const idTxt=o.id?esc(o.id):'—';
  const cmtTxt=o.commit?esc(o.commit.slice(0,7)):'—';
  const titleHtml=o.repo_url&&o.commit?`<a class="link" href="${esc(o.repo_url)}/tree/${esc(o.commit)}" target="_blank" rel="noopener noreferrer">${nameTxt}${icon('ext')}</a>`:`<b>${nameTxt}</b>`;
  return [
   `<div class="oracleName">${titleHtml}<small class="mono muted">${idTxt} · ${cmtTxt}</small></div>`,
   esc(o.license||'—'),
   o.copper_layers!=null?`${o.copper_layers}L`:'—',
   o.footprint_count!=null?`${o.footprint_count} (${o.ic_count??'—'} IC)`:'—',
   o.fab_tier?T(o.fab_tier):'<span class="num">—</span>',
   o.min_drill_mm!=null?o.min_drill_mm+' mm':'<span class="num">—</span>',
   `${o.schematic_parity_errors!=null?o.schematic_parity_errors:'—'} / ${o.lt135_angle_violations!=null?o.lt135_angle_violations:'—'}`,
   T('hoScopeVal')
  ];
 });
 return section('humanOracles',T('humanOraclesD','p')+summary+
  table([T('hoBoard'),T('hoLicense'),T('hoLayers'),T('hoParts'),T('tier'),T('minDrill'),T('hoGates'),T('hoScope')],rows,'oracleTable'),
  raw('D8'),'human-oracles');
}
function fmtWilson(r){
 if(r?.hard_gates_passed?.value==null||r?.efdp_failures?.value==null||r?.indeterminate?.value==null)return '<span class="num">—</span>';
 if(r.indeterminate.value>0)return `<span class="muted">${T('wilsonNaIndet')}</span>`;
 const w=r?.wilson;
 if(!w)return '<span class="num">N/A</span>';
 return `<span class="num">[${w.lo.toFixed(1)}%, ${w.hi.toFixed(1)}%]</span>`;
}
function audit(){
 const a=D.efdp,b=a.per_solver.find(r=>r.track==='D2'&&r.solver_id==='freerouting');
 const stages=['D4c','D4','D4b','D2'].filter(st=>a.per_solver.some(r=>r.track===st));
 return pageHead(chip('unranked','reference'))+
 section('definition',T('g1d','p')+T('g3d','p')+formula()+`<div class="panel axis" data-fx="calm">${T('tipD2')} · ${metric(b?.rate)}<p>${T('hardCount')} ${metric(b?.hard_gates_passed,'dash')} · ${T('unknown')} ${metric(b?.indeterminate,'dash')} · ${T('d2BoundsNote')}</p>${b?.rate?bar(b.rate,'copper'):''}<div class="row mono"><span>${T('lowerBound')}</span><span>${T('upperBound')}</span></div></div>`)+
 section('antiGaming',`<p>${T('antiGamingD')}</p><div class="grid three cards">${[1,2,3].map(i=>`<div class="panel"><div class="cap">0${i} / AUDIT GUARD</div>${T('ag'+i,'h3')+T('ag'+i+'D','p')}</div>`).join('')}</div>`,'','anti-gaming')+
 section('perSolver',`<p>${T('wilsonNote')}</p>`+stages.map(stage=>`<div class="row subhead"><h3>${stage==='D4c'?'D4-v0.3':stage} · ${T(stage==='D4c'?'clean':stage==='D4'?'counterfactual':stage==='D4b'?'pilot':'canonical')}</h3>${raw(stage)}</div>`+(stage==='D4b'?pilotCaption()+`<p class="muted">${metric(D.meta.api_tokens_spent)} tokens · ${metric(D.meta.api_cost_offpeak_usd)} (${T('offpeak')}) · ${metric(D.meta.api_calls)} API calls</p>`:'')+table(['solver','hardCount','badCount','unknown','auditLabel','wilsonCol'].map(k=>T(k)),a.per_solver.filter(r=>r.track===stage).map(r=>{const hasR=Boolean(r.rate&&(r.rate.value!=null||r.rate.lo!=null));return [(r.solver_id?T(r.solver_id):'<b>—</b>')+(stage==='D4b'&&hasR?` <small class="muted">(${T('pilotEfdpBadge')})</small>`:''),metric(r.hard_gates_passed,'dash'),metric(r.efdp_failures,'dash'),metric(r.indeterminate,'dash'),metric(r.rate)+(r.rate?bar(r.rate,'copper'):''),fmtWilson(r)];}))).join('')+`<div class="panel callout-note"><b>${T('frExplainH')}</b><p>${T('frExplain')}</p><b>${T('zeroViaH')}</b><p>${T('zeroViaExplain')}</p></div>`,'','rates')+
 section('checks',`<div class="grid three cards checks">${a.judge_checks.map(r=>countCard(r.key,r.passed,r.total,r.key==='fixture'&&a.clopper_ub_pct!=null?`Clopper-Pearson 95% UB ≤ ${a.clopper_ub_pct}%`:'')).join('')}</div>`,raw('D3'))+
 section('wall',T('location','p')+`<div class="grid three cards cases">${a.cases.map(r=>`<a class="panel" href="data.html#board=${r.board_id}"><span class="case-art" data-geometry="${r.board_id}"></span><div class="row"><b>${r.case_id}</b>${chip(r.gate_status)}</div><p>${r.track_stage} · ${r.root_cause_key?T(r.root_cause_key):'—'}</p></a>`).join('')}</div>`,'','cases')+
 section('caseTable',table(['Case ID',...['stage','efdp','root','gate'].map(k=>T(k))],a.cases.map(r=>[`<a href="data.html#board=${r.board_id}">${r.case_id}</a>`,r.track_stage,chip(r.efdp),r.root_cause_key?T(r.root_cause_key):'—',chip(r.gate_status)])),raw('D4'))+
 section('method',`<div data-fx="calm">${[1,2,3].map(i=>`<details class="panel"><summary>${T('method'+i)}</summary>${T('method'+i+'D','p')}</details>`).join('')}</div>`)
}
function bankPanel(tasks){
 const list=Array.isArray(tasks)?tasks:[];
 const levels=['entry','intermediate','challenge'];
 const txt=v=>typeof v==='string'&&v.trim()?esc(v):'—';
 const count=v=>Number.isSafeInteger(v)&&v>=1?v:'—';
 const gate=v=>v==='PASS'?T('rtPass'):v==='FAIL'?T('rtFail'):'—';
 const head=()=>[T('rtBoard'),T('rtSpec'),T('rtChecks'),T('rtScore'),T('rtSource')];
 const row=t=>{
  const loc=t?.[lang]||{},o=t?.oracle||{};
  const repo=typeof t?.url==='string'&&/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+$/.test(t.url)?t.url.split('/').slice(3).join('/'):null;
  const src=repo&&typeof t.commit==='string'&&/^[a-f0-9]{40}$/.test(t.commit)?`<a class="link" href="${t.url}/tree/${t.commit}" target="_blank" rel="noopener noreferrer">${esc(repo)} @ ${esc(t.commit.slice(0,10))}</a>`:'—';
  return [
   `<b>${txt(loc.title)}</b><small class="mono muted">${txt(t?.name)}</small>`,
   `${count(t?.layers)}L · ${count(t?.pads)} ${T('rt_pads')} · ${count(t?.nets)} ${T('rt_nets')} · ${count(t?.parts)} ${T('rt_parts')}`,
   `<span>L1 ${gate(o.l1)} · L2 ${gate(o.l2)}</span><span>L3 ${o.l3==='INDETERMINATE'?T('rtIndet'):'—'} · L4 ${o.l4==='NOT_EXECUTED_IN_V0_SIM_ONLY'?T('rtSkip'):'—'}</span>`,
   `— / ${T('rtPending')}`,
   `${src}<small class="mono muted">${txt(t?.license)}</small>`
  ];
 };
 const groups=levels.map(level=>{
  const group=list.filter(t=>t?.level===level);
  return `<h3>${T('rt_'+level)}</h3>${group.length?table(head(),group.map(row),'bankTable'):'<p class="muted">—</p>'}`;
 }).join('');
 const unknown=list.filter(t=>!levels.includes(t?.level));
 const rest=unknown.length?`<h3>—</h3>${table(head(),unknown.map(row),'bankTable')}`:'';
 return `<section class="bank-panel" id="bank">
  <div class="sectHead"><h2>${T('bankTitle')}</h2><span class="chip reference">${T('rtPending')}</span></div>
  <p>${T('bankDesc')}</p>
  ${list.length?groups+rest:`<p class="muted">${T('bankEmpty')}</p>`}
 </section>`;
}
function historyBanner(){
 return `<div class="panel history-banner"><div class="row"><span class="chip reference">${T('histChip')}</span><span class="cap">${T('segHistory')}</span></div><p>${T('histNote')}</p></div>`;
}
function dataPage(){
 const keys=['n','kicad_load','dsn_ready','ref_drc_clean','netlist_ge_08'],fs=D.funnel.datasets,m=D.showcase;
 const hoAdm=D.human_oracles?.admitted?.length,hoTot=D.human_oracles?.screening?.boards_inspected?.value;
 const quickStrip=`<div class="grid four cards data-spec-strip">
  <div class="panel"><div class="cap">${T('paramScope')}</div><strong>${T('routingOnlyShort')}</strong><div class="hint">${T('placementPlanned')}</div></div>
  <div class="panel"><div class="cap">${T('parent')} · ${T('variant')}</div><strong>4L · 62×44 mm</strong><div class="hint">${metric(D.meta.n_variants)} ${T('variant')} · ${T('economy')}</div></div>
  <div class="panel"><div class="cap">${T('hoAdmitted')}</div><strong>${hoAdm!=null&&hoTot!=null?`${hoAdm} / ${hoTot}`:'—'}</strong><div class="hint">${T('hoScopeVal')}</div></div>
  <div class="panel"><div class="cap">${T('quickJump')}</div><div class="actions">${btn('enterChallenges','challenges.html','ghost')}${btn('view','leaderboard.html','ghost')}</div></div>
 </div>`;
 const seg=`<div class="data-seg" role="group" aria-label="${esc(t('segLabel'))}" data-i18n-attr="aria-label:segLabel">
  <button type="button" data-data-view="current" aria-pressed="true">${T('segCurrent')}</button>
  <button type="button" data-data-view="history" aria-pressed="false">${T('segHistory')}</button>
 </div>`;
 const current=`<div class="data-panel" id="data-current">${bankPanel(D.routingTasks)}</div>`;
 const history=`<div class="data-panel" id="data-history" hidden>${historyBanner()}${quickStrip}${D.boards.length?viewer():T('noBoard','p')}
 ${section('splitCompare',baselineSplit(),raw('D4c'),'baseline-compare')}
 ${humanOraclesSection()}
 ${section('funnel',T('funnelD','p')+`<div class="funnel">${table([T('dataset'),T('samplesLabel'),...keys.slice(1).map(k=>T(k))],fs.map(r=>[r.name,...keys.map(k=>metric(r[k],'dash'))]))}<div class="panel">${fs.map(r=>`<b class="mono">${r.name}</b>${keys.map(k=>{const pct=r.n?.value&&r[k]?.value!=null?100*r[k].value/r.n.value:null;return `<div class="row">${k==='n'?T('samplesLabel'):T(k)}${pct!=null?bar(real(pct)):''}${metric(r[k],'dash')}</div>`}).join('')}`).join('')}</div></div>`,raw('D1'))}
 ${section('maze',`<div class="grid two maze"><picture><source type="image/webp" srcset="assets/img/maze.webp"><img width="1440" height="1440" loading="lazy" decoding="async" fetchpriority="low" src="${m.image}" alt="${t('maze')}" data-i18n-attr="alt:maze"></picture><div>${chip('show','reference')}<h3 class="mono">${m.size_mm?m.size_mm.join(' × ')+' mm':'—'} · ${m.layers}L FR4</h3>${T('mazeD','p')+chip(m.status)+T('road','p')+raw('D5')}</div></div>`)}
 ${localStrip(true)}</div>`;
 return pageHead()+seg+current+history;
}
function reproduce(){
 return pageHead()+`<section class="timeline" data-fx="calm">${T('setup','p')}<ol>${D.repro.steps.map((s,i)=>`<li>${T('step'+i,'h3')}${i===1?T('fetchNote','p'):''}<div class="terminal"><pre tabindex="0"><code>${esc(s.command)}</code></pre>${copy(s.command)}</div></li>`).join('')}</ol></section>`+
 section('toolchain',`<div class="grid three cards">${D.repro.toolchain.map(r=>`<div class="panel"><h3>${r.name}</h3>${T(r.note,'p')}</div>`).join('')}</div>`+T('pns','p')+T('pilotRepro','p'))+
 section('delivery',table(['delivery','script','report','source'].map(k=>T(k)),D.repro.deliverables.map(d=>[(d.id==='D4c'?'D4-v0.3':d.id)+' · '+T(d.title_key),link(d.script,T('script')),link(d.report,T('report')),link(d.raw_json,'JSON')])) )+
 section('validator',`<div class="drop panel" id="drop">${icon('folder')+T('drop','h3')}<input type="file" hidden accept=".json,application/json" id="pick"><button class="btn primary" id="choose">${T('choose')}</button>${T('schema','p')}<p class="drop-priv">${T('private')}</p></div><div id="checked" aria-live="polite"></div>`,'','check')+localStrip()
}
function changelogPage(){
 const list=(D.changelog||[]).map(item=>{
  const lines=String(t(item.key)).split('\n').filter(Boolean);
  const cLink=`<a class="link" href="${cfg.REPO_URL}/commit/${esc(item.commit)}" target="_blank" rel="noopener noreferrer">${esc(item.commit)}${icon('ext')}</a>`;
  return `<article class="panel cl-card"><div class="row"><div class="cl-head"><span class="chip measured">${esc(item.ver)}</span><span class="mono muted">${esc(item.date)}</span></div>${cLink}</div><ul class="cl-list">${lines.map(l=>`<li>${esc(l)}</li>`).join('')}</ul></article>`;
 }).join('');
 return pageHead()+`<section class="cl-timeline">${list}</section>`;
}
function target(){
 if(page==='leaderboard'){updateRanks();return}
 if(page==='data'&&D.boards.length&&location.hash.startsWith('#board=')){dataTab('history');if(selected!==location.hash.slice(7))selectBoard(location.hash.slice(7));$('#viewer').scrollIntoView();return}
 const anchor=document.getElementById(location.hash.slice(1));if(anchor)anchor.scrollIntoView()
}
function render(){
 observer?.disconnect();document.body.classList.remove('open');$('main').inert=$('footer').inert=false;head();
 $('main').innerHTML=`<div class="wrap bodyWrap">${degraded?'<div class="banner">'+chip('ph')+T('offline')+'</div>':''}${({index:home,leaderboard:()=>leaderboard(),solvers,efdp:audit,data:dataPage,challenges:()=>challenges(),reproduce,changelog:changelogPage})[page]()}</div>`;
 if(page==='leaderboard')initRanks();
 if(page==='data'){
  viewerStarted=false;
  const wantHistory=(location.hash.startsWith('#board=')&&D.boards.length>0)||dataView==='history';
  dataTab(wantHistory?'history':'current',false);
 }
 if(page==='reproduce')initCheck();
 $$('.drawing path').forEach((p,i)=>p.style.setProperty('--order',(i*.12).toFixed(2)+'s'));
 translate();enhance();progress();observeArt();
}
function popup(open,focus=false){
 $('#preview').hidden=!open;$('.badge').setAttribute('aria-expanded',open);
 if(focus)$('.badge').focus()
}
function drawer(open){
 document.body.classList.toggle('open',open);$('#burger').setAttribute('aria-expanded',open);
 $('#burger').innerHTML=icon(open?'close':'menu');
 $('main').inert=$('footer').inert=open;
 $(open?'#nav a':'#burger').focus({preventScroll:true})
}
async function copyText(btn){
 const text=btn.dataset.copy;
 try{await navigator.clipboard.writeText(text)}catch(e){
  const f=document.createElement('textarea');f.className='clip';document.body.append(f);f.value=text;f.select();
  const ok=document.execCommand('copy');f.remove();btn.focus({preventScroll:true});
  if(!ok){btn.textContent=t('copyFailed');return}
 }
 btn.innerHTML=T('copied');btn.setAttribute('aria-live','polite');setTimeout(()=>btn.innerHTML=icon('copy'),1200)
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');
 if(!$('#preview'))return;
 if(b?.matches('.badge'))popup($('#preview').hidden);
 else if(!e.target.closest('#preview'))popup(false);
 if(b?.id==='burger')drawer(!document.body.classList.contains('open'));
 else if(document.body.classList.contains('open')&&e.target.closest('a,button'))drawer(false);
 if(b?.dataset.lang)setLang(b.dataset.lang);
 if(b?.dataset.copy)copyText(b);
 if(b?.dataset.solverTag!==undefined){solverTagFilter=b.dataset.solverTag;render();$$('section,.cards>.panel').forEach(x=>x.classList.add('shown'))}
 if(b?.dataset.dataView){dataTab(b.dataset.dataView)}
 const tt=e.target.closest('[data-tip]');
 $$('.tipOn').forEach(x=>x.classList.remove('tipOn'));if(tt){tt.classList.add('tipOn');setTimeout(()=>tt.classList.remove('tipOn'),1600)}
});
document.addEventListener('keydown',e=>{
 if(!$('#preview'))return;
 if(e.key==='Escape'){
  $$('.tipOn').forEach(x=>x.classList.remove('tipOn'));
  if(!$('#preview').hidden)popup(false,true);
  else if(document.body.classList.contains('open'))drawer(false)
 }
 if(e.key==='Tab'&&document.body.classList.contains('open')){
  const items=$$('header a,header button').filter(x=>x.offsetWidth);
  if(e.shiftKey&&document.activeElement===items[0]){e.preventDefault();items[items.length-1].focus()}
  else if(!e.shiftKey&&document.activeElement===items[items.length-1]){e.preventDefault();items[0].focus()}
 }
});
addEventListener('resize',()=>{if(innerWidth>1120&&document.body.classList.contains('open'))drawer(false)});
addEventListener('hashchange',target);
let artwork, geometry;
function geometryReady(){
 if(!geometry){
  const script=new Promise((resolve,reject)=>{
   const tag=document.createElement('script');
   tag.onload=resolve;tag.onerror=reject;tag.src='assets/js/board-view.js';document.head.append(tag)
  });
  geometry=Promise.all([loadBoards(),script]).then(([boards])=>syncBoards(D.raw,boards));
 }
 return geometry
}
function observeArt(){
 artwork?.disconnect();
 const targets=$$('[data-geometry],.instrument,.flow');
 if(!targets.length)return;
 artwork=new IntersectionObserver(entries=>{
  for(const {target:x,isIntersecting} of entries){
   if(!x.dataset.geometry){x.classList.toggle('in-view',isIntersecting);continue}
   if(!isIntersecting)continue;
   artwork.unobserve(x);
   geometryReady().then(boards=>{
    if(!x.isConnected)return;
    const b=x.dataset.geometry==='first'?boards[0]:boards.find(b=>b.id===x.dataset.geometry);
    if(!b)throw Error('Missing board');
    x.innerHTML=boardSVG(b);
    if($('#boardSize'))$('#boardSize').textContent=b.layers+'L · '+b.size_mm.join(' × ')+' mm'
   }).catch(()=>{if(x.isConnected)x.textContent=t('noBoard')});
  }
 },{rootMargin:'150px'});
 targets.forEach(x=>artwork.observe(x))
}
function progress(){
 const y=scrollY/(document.documentElement.scrollHeight-innerHeight||1);
 document.documentElement.style.setProperty('--progress',100*y+'%')
}
addEventListener('scroll',progress,{passive:true});
let viewerStarted=false,dataView='current';
function dataTab(which,remember=true){
 const on=which==='history';
 if(remember)dataView=on?'history':'current';
 $$('[data-data-view]').forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.dataView===(on?'history':'current'))));
 const cur=$('#data-current'),hist=$('#data-history');
 if(cur)cur.hidden=on;if(hist)hist.hidden=!on;
 if(on&&D.boards.length&&!viewerStarted){viewerStarted=true;initViewer()}
}
function startEffects(){
 pcbBackground();
 if(page==='index'||page==='challenges')cursorFX();
 document.body.classList.add('effects');
}
document.addEventListener('visibilitychange',()=>document.body.classList.toggle('paused',document.hidden));
document.addEventListener('error',e=>{
 const img=e.target;
 if(!img||img.tagName!=='IMG'||!img.classList?.contains('hero-render'))return;
 img.hidden=true;
 const fb=img.parentElement?.querySelector('.hero-fallback');
 if(fb)fb.hidden=false;
},true);
loadSite().then(()=>{
 render();
 requestAnimationFrame(()=>{
  target();
  if(window.requestIdleCallback)requestIdleCallback(startEffects,{timeout:850});
  else setTimeout(startEffects,50)
 })
}).catch(err=>{console.error(err);if($('.loading'))$('.loading').textContent=t('offline')});
