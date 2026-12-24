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
 search:'M10 3a7 7 0 1 0 .1 0M15 15l6 6',
 sun:'M12 3v2m0 14v2M4.93 4.93l1.41 1.41m11.32 11.32 1.41 1.41M3 12h2m14 0h2M4.93 19.07l1.41-1.41m11.32-11.32 1.41-1.41M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z',
 moon:'M20 14.5A8.5 8.5 0 0 1 9.5 4a8.5 8.5 0 1 0 10.5 10.5z'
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
const nav=()=>navKeys.map(k=>`<a href="${k}.html" ${(page===k||(page==='task'&&k==='challenges'))?'aria-current="page"':''}>${T(k)}</a>`).join('');
function head(){
 $('header').innerHTML=`<div class="wrap top">${brand()}<button class="badge" aria-expanded="false" aria-controls="preview"><i></i>${T('badge')}</button>
 <div id="preview" class="panel" hidden>${T('preview')}</div><nav id="nav" ${label('menu')}>${nav()}</nav>
 <div class="tools"><div class="theme-sw" role="group" ${label('themeLabel')}>${['light','dark'].map(m=>`<button type="button" data-theme-set="${m}" aria-pressed="${(typeof window.opbTheme==='function'?window.opbTheme():'light')===m}" ${label(m==='light'?'themeLight':'themeDark')}>${icon(m==='light'?'sun':'moon')}<span class="theme-lbl">${esc(t(m==='light'?'themeLight':'themeDark'))}</span></button>`).join('')}</div><div class="lang" role="group" ${label('lang')}>${['zh','en'].map((l,i)=>`<button data-lang="${l}" aria-pressed="${l===lang}">${i?'EN':'中'}</button>`).join('')}</div>
 ${cfg.REPO_URL?`<a class="repo" href="${cfg.REPO_URL}" target="_blank" rel="noopener noreferrer" ${label('repo')} data-tip="GitHub"><svg viewBox="0 0 24 24" width="21" height="21" fill="currentColor" aria-hidden="true"><path d="M12 1a11 11 0 0 0-3.48 21.44c.55.1.75-.24.75-.53v-2.08c-3.06.66-3.7-1.3-3.7-1.3-.5-1.27-1.22-1.61-1.22-1.61-1-.68.08-.67.08-.67 1.1.08 1.68 1.14 1.68 1.14.98 1.68 2.58 1.2 3.2.92.1-.71.38-1.2.69-1.48-2.44-.28-5.01-1.22-5.01-5.44 0-1.2.43-2.18 1.13-2.95-.11-.28-.49-1.4.11-2.91 0 0 .92-.3 3.03 1.13a10.6 10.6 0 0 1 5.5 0c2.1-1.43 3.03-1.13 3.03-1.13.6 1.51.22 2.63.11 2.91a4.3 4.3 0 0 1 1.13 2.95c0 4.23-2.57 5.16-5.02 5.43.4.34.74 1.01.74 2.04v3.05c0 .29.2.64.76.53A11 11 0 0 0 12 1Z"/></svg></a>`:''}
 <button id="burger" aria-controls="nav" aria-expanded="false" ${label('menu')}>${icon('menu')}</button></div></div>`;
 const m=D.meta;
 const kicadMin=typeof m.kicad_version==='string'&&/^\d+\.\d+/.test(m.kicad_version)?m.kicad_version.match(/^\d+\.\d+/)[0]:null;
 $('footer').innerHTML=`<div class="wrap"><div class="footgrid"><div><a class="brand" href="index.html">NutPCB</a> <small class="former">${esc(t('formerly'))}</small>${T('motto','p')}<a class="link" href="${cfg.REPO_URL}/blob/main/SUBMISSIONS.md" target="_blank" rel="noopener noreferrer">${T('submissions')}${icon('ext')}</a></div><nav>${nav()}</nav><div>${T('footerGuide','p')}${btn('challenges','challenges.html')}</div></div>
 <p class="boundary">${T('footBoundary')}</p>
 <small class="versions">${esc(typeof m.bench_version==='string'&&m.bench_version?m.bench_version.replace(/^openpcb-/i,'NutPCB '):'—')} · ${esc(D.s1V04?.judge_version||m.judge_version||'—')} · KiCad ≥ ${esc(kicadMin||'—')} · Freerouting ${esc(D.repro.toolchain[1]?.version||'—')} · kct ${esc(D.repro.toolchain[2]?.version||'—')} · ${T('pastJudge')} ${esc(D.raw?.llm_agent_pilot?.judge_version||'—')} · ${esc(t('build'))} ${esc(m.build_date||'—')}</small></div>`
}
function pageHead(extra='',ov={}){
 const eyebrow=ov.eyebrow??(page==='efdp'?T('auditCap'):'NutPCB &nbsp; / &nbsp; '+T(page));
 const h1=ov.h1??T(page==='solvers'?'solversH':page,'h1');
 const lead=ov.desc??T(page+'Desc','p','lead');
 return `<div class="pagehead" data-fx="calm"><p class="cap eyebrow">${eyebrow}</p><div class="row">${h1}${extra}</div>${lead}</div>`
}
function formula(){
 return `<div class="panel formula" data-fx="calm"><p class="cap">${esc(t('formulaCap'))}</p><div class="equation"><b>${T('v4ElecFailAfterPass')}</b> ∈ [ N<sub>bad</sub> / N<sub>hard</sub>, (N<sub>bad</sub> + N<sub>indet</sub>) / N<sub>hard</sub> ]</div>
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
 ${loop?`<path d="M324 65V35L306 17H54L36 35V65M28 55L36 65L44 55" stroke="var(--copper)" fill="none"/>`:`<g transform="translate(224 7) scale(1.4)" fill="none" stroke="var(--text-2)" stroke-width="1.6"><path d="${icons.cloud}"/></g>`}
 <path d="M${w/keys.length/2} ${y}H${w-w/keys.length/2}" stroke="var(--line-hot)"/>
 ${keys.map((k,i)=>`<g transform="translate(${w/keys.length*(i+.5)} ${y})"><circle r="10" fill="var(--bg-1)" stroke="var(--green)"/><circle r="3.5" fill="var(--copper)"/><text y="36" fill="var(--text-1)" font-size="${loop?12:16}" text-anchor="middle" data-i18n="${k}">${t(k)}</text></g>`).join('')}</svg>`
}
function localStrip(compact=false){
 return section('localFirst',`<div class="panel local ${compact?'compact':''}"><div class="grid">${['lock','folder','cloud','safe'].map((k,i)=>`<div>${icon(k)}${T('local'+i,'h3')}${T('local'+i+'D','p')}</div>`).join('')}</div>${compact?'':flow(['files','container','result'])}</div>`)
}
function changelogUrl(){
 return typeof cfg!=='undefined'&&cfg?.REPO_URL?`${cfg.REPO_URL}/blob/main/CHANGELOG.md`:'changelog.html';
}
function reevalPairNote(solverId){
 const row=D?.comparison?.rows?.find(x=>x.solver_id===solverId);
 if(!row)return '';
 const v3j=typeof row.reeval_joint_text==='string'&&row.reeval_joint_text?esc(row.reeval_joint_text):'—';
 const v3e=typeof row.reeval_efdp_text==='string'&&row.reeval_efdp_text?esc(row.reeval_efdp_text):'—';
 return ` · ${esc(t('colReeval'))}: ${T('joint')} <span class="mono">${v3j}</span>, ${T('v4ElecFailAfterPass')} <span class="mono">${v3e}</span>`;
}
function pilotCaption(){
 const r=D.efdp.per_solver.find(r=>r.track==='D4b');
 const rawJv=D.raw?.llm_agent_pilot?.judge_version;
 const jv=typeof rawJv==='string'&&rawJv?esc(rawJv):'—';
 const cl=` · <a class="link" href="${changelogUrl()}" target="_blank" rel="noopener noreferrer">CHANGELOG${icon('ext')}</a>`;
 return r?`<p class="pilot-note">${T('pilotScope')} · n=${metric(r.hard_gates_passed)} · ${T('legacyJudgeLabel')} <span class="mono">${jv}</span>${reevalPairNote('pcbroute')} · ${T('pilotNote')}${cl}</p>`:''
}
// Natural-language labels for historical track codes and RSI root-cause codes.
function stageLabel(s){
 const v=String(s==null?'':s);
 const m=v.match(/^D(2|4c|4b|4)(\s*\/\s*L\d+)?$/);
 if(!m)return esc(v||'—');
 const k=m[1]==='2'?'canonical':m[1]==='4'?'counterfactual':m[1]==='4b'?'pilot':'clean';
 return esc(t(k))+(m[2]?esc(m[2]):'');
}
function rsiStage(s){
 if(s==='L1_integrity')return esc(t('rsiStageL1'));
 if(s==='L2_drc')return esc(t('rsiStageL2'));
 return esc(typeof s==='string'&&s?s:'—');
}
function rsiLabel(s){
 if(typeof s!=='string'||!s.trim())return '—';
 const out=[];
 for(const part of s.split('·').map(x=>x.trim()).filter(Boolean)){
  if(part==='KCT_OK')continue;
  if(part==='FR_OK'){out.push(esc(t('rsiFrOk')));continue}
  let m=part.match(/^DRC_ERR_(\d+)$/);
  if(m){out.push(esc(t('rsiDrcErr').replace('{n}',m[1])));continue}
  m=part.match(/^UNCONN_(\d+)$/);
  if(m){out.push(esc(t('rsiUnconn').replace('{n}',m[1])));continue}
  out.push(esc(part));
 }
 return out.length?out.join(' · '):'—';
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
 const v4=D.s1V04;
 const ref=v4?.solvers?.find(s=>s.role==='reference')||null;
 const n=ref?.n_tasks??null;
 const p=ref?.hard_pass??null;
 const drcStrong=p!=null&&n!=null&&n>0?`<span class="num">${p}/${n}</span> <small class="muted">${(100*p/n).toFixed(1).replace(/\.0$/,'')}%</small>`:'<span class="num">—</span>';
 const bt=ref?.by_tier||{};
 const tierSub=ref?`${lang==='zh'?'入门':'E'} ${bt.entry?.pass??'—'}/${bt.entry?.n??'—'} · ${lang==='zh'?'中档':'I'} ${bt.intermediate?.pass??'—'}/${bt.intermediate?.n??'—'} · ${lang==='zh'?'挑战':'C'} ${bt.challenge?.pass??'—'}/${bt.challenge?.n??'—'}`:'';
 const timeStr=Number.isFinite(ref?.mean_route_seconds)?ref.mean_route_seconds.toFixed(2)+' s':'—';
 const tokStr=Number.isFinite(ref?.tokens)?String(ref.tokens):'—';
 const s2Eval=D.s2Shadow?.summary?.s2_evaluated??v4?.s2_summary?.evaluated??0;
 const s2Tot=D.s2Shadow?.summary?.rules_total??v4?.s2_summary?.total??28;
 const frSub=`${esc(t('v4RefBadge'))} · ${esc(ref?.name||'Freerouting')} · ${esc(tierSub||'9 '+t('heroTasksUnit'))}`;
 return `<section class="hero-below" aria-label="${esc(t('heroBelowLabel'))}" data-i18n-attr="aria-label:heroBelowLabel">
 <a class="panel ev-card" href="leaderboard.html"><div class="cap"><span class="chip measured">${esc(t('s1Badge'))}</span> ${T('v4PassCount')}</div><strong>${drcStrong}</strong><small class="ev-sub">${frSub}</small><p>${T('heroEv1Desc')}</p></a>
 <a class="panel ev-card" href="leaderboard.html"><div class="cap"><span class="chip measured">${esc(t('s1Badge'))}</span> ${T('v4MeanTime')} · ${T('s1MetricToken')}</div><strong><span class="num">${timeStr}</span> · <span class="num">${tokStr}</span> ${esc(t('s1TokUnit'))}</strong><small class="ev-sub">${frSub}</small><p>${T('heroEv2Desc')}</p></a>
 <a class="panel ev-card s2" href="efdp.html"><div class="cap"><span class="chip reference">${esc(t('s2Badge'))}</span> ${T('s2HeroCap')}</div><strong><span class="num">${s2Eval}/${s2Tot}</span></strong><small class="ev-sub">${T('heroS2Sub')}</small><p>${T('heroEv3Desc')}</p></a>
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
  const rosterHtml=list.length?`<div class="roster">${list.map(r=>`<div class="row"><div class="roster-name">${T(r.name_key,'b')}<small class="muted">${T(r.subtrack)}</small></div>${chip(r.status)}${(r.tags||[]).map(tg=>`<span class="tag-pill">#${esc(t('tag_'+tg))}</span>`).join('')}${r.links.map(p=>link(p,T(r.id==='pcbroute'?'agentSource':'script'))).join('')}</div>`).join('')}</div>`:`<p class="muted">${T('none')}</p>`;
  const facts=i===2?'':`<dl class="panel">${[['limits',i===1?`${T('limitAgent')} ${metric(D.solvers.find(s=>s.id==='pcbroute')?.budget?.tokens)} · ${T('override')} ${metric(D.meta.executor_calls)}`:`${esc(t('canonical'))} ${metric(D.meta.budget_s)} · ${esc(t('counterfactual'))} ${metric(D.meta.cf_budget_s)} · 0 ${esc(t('s1TokUnit'))}`],['tools',T(i?'toolAgent':'toolBase')],['ban',T('banD')],['state',chip(i===1?'pilot':'measured')]].map(([h,v])=>T(h,'dt')+'<dd>'+v+'</dd>').join('')}</dl>`;
  return section(k,`<div class="${i===2?'solverIntro':'grid two solverBlock'}"><div>${trackIcon(k)+badge+T(k+'D','p')}</div>${facts}</div>
  ${rosterHtml}
  ${i===1?`<div class="panel callout-note">${pilotCaption()}${metric(D.meta.api_tokens_spent)} ${esc(t('s1TokUnit'))} · ${metric(D.meta.api_cost_offpeak_usd)} (${T('offpeak')}) · ${metric(D.meta.api_calls)} ${esc(t('apiCalls'))} · ${raw('D4b')}<p>${T('zeroViaExplain')}</p></div>`:''}`,'',anchors[i],k);
 }).join('');
 const tagSection=section('tagCapabilities',`<p>${T('tagCapabilitiesD')}</p>
 <div class="grid two cards">
  <div class="panel">${trackIcon('rsi')}<div class="row"><h3>#${T('tag_rsi')}</h3>${chip('tagOnly','reference')}</div>${T('rsiTagDesc','p')}</div>
  <div class="panel">${trackIcon('byo')}<div class="row"><h3>#${T('tag_byo')}</h3>${chip('tagOnly','reference')}</div>${T('byoTagDesc','p')}</div>
 </div>
 <div class="panel callout-note"><p>${T('paperHoldNote')}</p></div>
 <div class="panel trail"><div class="cap">${esc(t('auditLogCap'))}</div>${T('auditLog','h3')+T('trace','p')+T('history','p')}<ol>${D.funnel.rsi_records.map(r=>`<li><span class="mono">${esc(r.date)} · ${rsiStage(r.stage)}</span> ${link('rsi/failure_pool.jsonl',esc(r.case_id))}<p class="mono">${rsiLabel(r.original_label)}</p>${r.current_status==='PENDING_HUMAN_REVIEW'?T('candidate'):esc(r.current_status)}</li>`).join('')}</ol></div>`,'','tags');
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
 const pair=(j,e,extra='')=>`<div class="splitCell"><b>${j}</b><small class="muted">${T('v4ElecFailAfterPass')} ${e}${extra?' · '+extra:''}</small></div>`;
 const rows=c.rows.map(r=>{
  const hasHistEfdp=Boolean(r.hist_efdp&&(r.hist_efdp.value!=null||r.hist_efdp.lo!=null));
  return [
   (r.solver_id?T(r.solver_id,'b'):'<b>—</b>')+(r.verification==='reference'?' '+chip('reference'):''),
   pair(metric(r.hist_joint,'ratio'),metric(r.hist_efdp),r.solver_id==='pcbroute'&&hasHistEfdp?T('pilotEfdpBadge'):''),
   pair(`<span class="num">${esc(r.reeval_joint_text)}</span>`,`<span class="num">${esc(r.reeval_efdp_text)}</span>`),
   r.clean_joint.placeholder?chip('pending'):pair(metric(r.clean_joint,'ratio'),metric(r.clean_efdp),`${T('hardCount')} ${metric(r.clean_hard,'ratio')}`)
  ];
 });
 return `<p>${T('splitDesc')} · ${T('canonical')} ${T('flipCount')}: <span class="mono">${c.d2_flips??'—'}</span> · ${T('counterfactual')} ${T('flipCount')}: <span class="mono">${c.d4_flips??'—'}</span> · <a class="link" href="${changelogUrl()}" target="_blank" rel="noopener noreferrer">CHANGELOG${icon('ext')}</a></p>`+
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
 const s2=D.s2Shadow;
 const v4=D.s1V04;
 const sum=s2?.summary;
 const rules=v4?.s2_summary?.rule_families||[];
 const stages=['planned','developing','shadow_result','gated'];
 const stageChip=st=>`<span class="chip ${st==='developing'?'compare':st==='gated'?'pass':'pending'}">${esc(t('s2Stage_'+st))}</span>`;
 const ladder=`<div class="s2-ladder" role="list" aria-label="${esc(t('s2LadderLabel'))}">${stages.map((st,i)=>`<div class="s2-step${i<2?' is-active':''}" role="listitem"><span class="mono">0${i+1}</span><b>${esc(t('s2Stage_'+st))}</b></div>`).join('')}</div>`;
 const famRows=rules.map(r=>[
  `<b class="mono">${esc(r.code)}</b> · ${esc(lang==='zh'?r.name_zh:r.name_en)}`,
  stageChip(r.stage),
  `<span class="muted">${esc(lang==='zh'?r.note_zh:r.note_en)}</span>`
 ]);
 const famTable=table([t('s2ColFamily'),t('s2ColStage'),t('s2ColNote')],famRows,'s2FamTable');

 const shadowTasks=Array.isArray(s2?.tasks)?s2.tasks:[];
 const shRows=shadowTasks.map(item=>{
  const c=item.contract||{}, r=item.report||{}, s1=item.s1_reference||{};
  const gc=c.threshold_grade_counts||{};
  return [
   `<a class="link" href="task.html?id=${esc(item.task_id)}"><b>${esc(item.task_id)}</b></a>`,
   (c.required_rules||[]).map(x=>`<span class="s2-rule-pill">${esc(x)}</span>`).join(''),
   `<span class="num">${gc.MANUAL??0}/${gc.PROCESS??0}/${gc.INFERRED??0}</span>`,
   `<span class="chip pending">${esc(t('v4Blocked'))}</span>`,
   `<span class="num">${r.coverage_num??0}/${r.coverage_den??0}</span>`,
   s1.hard?`<span class="chip pass">${esc(t('v4Pass'))}</span>`:`<span class="chip fail">${esc(t('v4FailShort'))}</span>`,
   `<span class="num">${s1.craft_score_100??'—'}</span>`
  ];
 });
 const kpis=sum?`<div class="grid four cards s2-kpis">
  <div class="panel"><span class="cap">${T('s2KpiCov')}</span><strong>${sum.s2_evaluated}/${sum.rules_total}</strong><small class="muted">${T('s2KpiCovSub')}</small></div>
  <div class="panel"><span class="cap">${T('s2KpiTasks')}</span><strong>${sum.n_tasks}</strong><small class="muted">${T('s2KpiTasksSub')}</small></div>
  <div class="panel"><span class="cap">${T('s2KpiInf')}</span><strong>${Math.round((sum.inferred_threshold_share_weighted||0)*100)}%</strong><small class="muted">${T('s2InferredLabel')}</small></div>
  <div class="panel"><span class="cap">${T('s2KpiMode')}</span><strong>${T('s2ShadowShort')}</strong><small class="muted">${T('s2KpiModeSub')}</small></div>
 </div>`:'';

 return pageHead(chip('unranked','reference'))+
  `<div class="panel callout-note s2-banner"><p>${T('s2Banner')}</p></div>`+
  kpis+
  section('s2FamTitle',ladder+famTable,'','s2-families')+
  (shRows.length?section('s2TaskTitle',`<p class="muted">${T('s2TaskDesc')}</p>`+table([t('rtBoard'),t('s2ColRules'),t('s2ColGrades'),t('s2ColStatus'),t('s2ColCov'),t('v4MxPass'),t('v4MxCraft')],shRows,'s2TaskTable'),'','s2-tasks'):'')+
  section('s2MethodTitle',`<div class="panel s2-method"><p>${T('efdpMethodDef')}</p><p class="muted">${T('s2MethodMore')}</p></div><div class="actions"><a class="link" href="history.html">${esc(t('history'))} →</a><a class="link" href="leaderboard.html">${esc(t('leaderboard'))} →</a></div>`,'','method');
}
function historyPage(){
 const c=D.comparison;
 const d2Rows=(D.leaderboard.tracks.canonical?.rows||[]).filter(r=>!r.joint_pass?.placeholder).map(r=>[
  T(r.solver_id,'b'),
  `<span class="num">${metric(r.drc_clean,'ratio')}</span> <small class="muted">${T('v4RawDrcShort')}</small>`,
  `<span class="num">${metric(r.hard_gates||r.drc_clean,'ratio')}</span>`,
  `<span class="num">${metric(r.mean_route_time_s,'dash')}</span>`
 ]);
 const d4Rows=(c?.rows||[]).filter(r=>r.solver_id!=='pcbroute').map(r=>[
  (r.solver_id?T(r.solver_id,'b'):'<b>—</b>')+(r.verification==='reference'?' '+chip('reference'):''),
  `<div class="splitCell"><b>${metric(r.hist_joint,'ratio')}</b><small class="muted">${T('v4ElecFailAfterPass')} ${metric(r.hist_efdp)}</small></div>`,
  `<div class="splitCell"><b><span class="num">${esc(r.reeval_joint_text)}</span></b><small class="muted">${T('v4ElecFailAfterPass')} <span class="num">${esc(r.reeval_efdp_text)}</span></small></div>`
 ]);
 const d4bRow=(c?.rows||[]).find(r=>r.solver_id==='pcbroute');
 const d4bRows=d4bRow?[[
  `<b>PCBRouteAgent + DeepSeek</b> <span class="chip reference">${T('s1InHouse')}</span>`,
  `<div class="splitCell"><b>${metric(d4bRow.hist_joint,'ratio')}</b><small class="muted">${T('v4ElecFailAfterPass')} ${metric(d4bRow.hist_efdp)} (${T('pilotEfdpBadge')})</small></div>`,
  `<div class="splitCell"><b><span class="num">${esc(d4bRow.reeval_joint_text)}</span></b><small class="muted">${T('v4ElecFailAfterPass')} <span class="num">${esc(d4bRow.reeval_efdp_text)}</span></small></div>`,
  `${metric(D.meta.api_tokens_spent)} ${esc(t('s1TokUnit'))} · ${metric(D.meta.api_cost_offpeak_usd)}`
 ]]:[];
 const cleanRows=(D.leaderboard.tracks.clean?.rows||[]).map(r=>[
  (r.solver_id?T(r.solver_id,'b'):'<b>—</b>')+(r.verification==='reference'?' '+chip('reference'):''),
  metric(r.raw_drc,'ratio'),
  metric(r.hard_gates,'ratio'),
  metric(r.joint_count,'ratio'),
  metric(r.efdp_rate),
  r.solver_id==='freerouting'?T('reasonFrCleanS'):r.solver_id==='naive_unadapted'?T('reasonNaiveS'):r.solver_id==='physics_oracle'?T('reasonOracle'):T('reasonKctS')
 ]);
 const v4Ref=D.s1V04?.solvers?.[0];
 const v4Comp=v4Ref?[[
  `<b>${esc(v4Ref.name)}</b> <span class="chip reference">${T('v4RefBadge')}</span>`,
  `<span class="num">${v4Ref.legacy_v033_hard_pass??'—'}/${v4Ref.n_tasks}</span> <small class="muted">${T('histV033Cause')}</small>`,
  `<span class="num">${v4Ref.hard_pass}/${v4Ref.n_tasks}</span> <small class="muted">${T('histV040Cause')}</small>`
 ]]:[];

 return pageHead('',{eyebrow:T('histEyebrow'),h1:T('history','h1'),desc:T('historyDesc','p','lead')})+
  `<div class="panel callout-note"><p>${T('histRuleNote')}</p></div>`+
  section('histExp1',`<p class="muted">${T('histExp1Meta')}</p>`+table([T('solver'),T('rawDrc'),T('histThenV022'),T('v4MeanTime')],d2Rows,'histTable'),raw('D2'))+
  section('histExp2',`<p class="muted">${T('histExp2Meta')}</p>`+table([T('solver'),T('histThenV022'),T('histReevalV03')],d4Rows,'histTable'),raw('D4'))+
  (d4bRows.length?section('histExp3',`<p class="muted">${T('histExp3Meta')}</p>`+table([T('solver'),T('histThenV022'),T('histReevalV03'),T('v4TokCost')],d4bRows,'histTable'),raw('D4b')):'')+
  section('histExp4',`<p class="muted">${T('histExp4Meta')}</p>`+table([T('solver'),T('rawDrc'),T('v4MxPass'),T('joint'),T('v4ElecFailAfterPass'),T('failureReason')],cleanRows,'histTable'),raw('D4c'))+
  (v4Comp.length?section('histExp5',`<p class="muted">${T('histExp5Meta')}</p>`+table([T('solver'),T('histThenV033'),T('histReevalV040')],v4Comp,'histTable')):'')+
  `<div class="actions hist-back"><a class="btn primary" href="leaderboard.html">${T('histBackBoard')}${icon('arrow')}</a><a class="link" href="${changelogUrl()}" target="_blank" rel="noopener noreferrer">CHANGELOG${icon('ext')}</a></div>`;
}
function bankPanel(tasks){
 const list=Array.isArray(tasks)?tasks:[];
 const levels=['entry','intermediate','challenge'];
 const fabTiers=['economy','fine'];
 const txt=v=>typeof v==='string'&&v.trim()?esc(v):'—';
 const count=v=>Number.isSafeInteger(v)&&v>=1?v:'—';
 const gate=v=>v==='PASS'?T('rtPass'):v==='FAIL'?T('rtFail'):'—';
 const levelOf=t=>levels.includes(t?.level)?t.level:null;
 const fabOf=t=>fabTiers.includes(t?.fab_tier)?t.fab_tier:null;
 const head=()=>[T('rtBoard'),T('rtSpec'),T('rtChecks'),T('rtScore'),T('rtSource')];
 const row=task=>{
  const loc=task?.[lang]||{},o=task?.oracle||{};
  const idOk=typeof task?.id==='string'&&/^[a-z0-9-]+$/.test(task.id);
  const title=typeof loc.title==='string'&&loc.title.trim()?loc.title:null;
  const thumb=idOk?`<span class="bank-thumb"><img src="assets/img/tasks/${esc(task.id)}.webp" alt="${esc(t('rtImageAlt').replace('{name}',title||task.id))}" width="120" height="90" decoding="async"></span>`:'';
  const repo=typeof task?.url==='string'&&/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+$/.test(task.url)?task.url.split('/').slice(3).join('/'):null;
  const src=repo&&typeof task.commit==='string'&&/^[a-f0-9]{40}$/.test(task.commit)?`<a class="link" href="${task.url}/tree/${task.commit}" target="_blank" rel="noopener noreferrer">${esc(repo)} @ ${esc(task.commit.slice(0,10))}</a>`:'—';
  const cells=[
   `<div class="bank-board">${thumb}<div class="bank-board-txt"><b>${txt(loc.title)}</b><small class="mono muted">${txt(task?.name)}</small></div></div>`,
   `${count(task?.layers)}L · ${count(task?.pads)} ${T('rt_pads')} · ${count(task?.nets)} ${T('rt_nets')} · ${count(task?.parts)} ${T('rt_parts')}`,
   `<span>L1 ${gate(o.l1)} · L2 ${gate(o.l2)}</span><span>L3 ${o.l3==='INDETERMINATE'?T('rtIndet'):'—'} · L4 ${o.l4==='NOT_EXECUTED_IN_V0_SIM_ONLY'?T('rtSkip'):'—'}</span>`,
   `— / ${T('rtPending')}`,
   `${src}<small class="mono muted">${txt(task?.license)}</small>`
  ];
  const level=levelOf(task),fab=fabOf(task);
  const hay=[task?.name,title,task?.author,task?.license,task?.id].filter(v=>typeof v==='string'&&v.trim()).join(' ').toLowerCase();
  return {attrs:` data-rt-item="1" data-rt-level="${level||''}" data-rt-fab="${fab||''}" data-rt-search="${esc(hay)}"`,cells};
 };
 const tableHtml=rows=>`<div class="tableWrap bankTable" data-fx="calm" tabindex="0"><table><thead><tr>${head().map(h=>'<th scope="col">'+h+'</th>').join('')}</tr></thead><tbody>${rows.map(({attrs,cells})=>'<tr'+attrs+'>'+cells.map((v,i)=>i?'<td>'+v+'</td>':'<th scope="row">'+v+'</th>').join('')+'</tr>').join('')}</tbody></table></div>`;
 const presentLevels=levels.filter(lv=>list.some(t=>levelOf(t)===lv));
 const presentFabs=fabTiers.filter(f=>list.some(t=>fabOf(t)===f));
 const cats=[...presentLevels.map(lv=>({k:'lvl:'+lv,label:t('rt_'+lv)})),...presentFabs.map(f=>({k:'fab:'+f,label:t(f)}))];
 const shelf=list.length?`<div class="rt-shelf">
   <div class="rt-tools">
    <label class="rt-search">${icon('search')}<span class="sr-only">${esc(t('rtSearchLabel'))}</span><input class="rt-q" type="search" placeholder="${esc(t('rtSearch'))}" aria-label="${esc(t('rtSearchLabel'))}" autocomplete="off" spellcheck="false"></label>
    <span class="rt-count" aria-live="polite">${list.length} ${esc(t('rtCountUnit'))}</span>
   </div>
   <div class="rt-filters" role="group" ${label('rtShelfLabel')}>
    <button type="button" class="rt-catbtn" data-rt-cat="all" aria-pressed="true">${esc(t('rtShelfAll'))}</button>
    ${cats.map(c=>`<button type="button" class="rt-catbtn" data-rt-cat="${esc(c.k)}" aria-pressed="false">${esc(c.label)}</button>`).join('')}
   </div>
   <p class="rt-empty" hidden>${esc(t('rtShelfEmpty'))}</p>
  </div>`:'';
 const groups=levels.map(level=>{
  const group=list.filter(t=>levelOf(t)===level);
  if(!group.length)return '';
  return `<div class="bank-group" data-rt-group="${level}"><h3 data-i18n="rt_${level}">${esc(t('rt_'+level))}</h3>${tableHtml(group.map(row))}</div>`;
 }).join('');
 const unknown=list.filter(t=>!levelOf(t));
 const rest=unknown.length?`<div class="bank-group" data-rt-group="__other__"><h3>—</h3>${tableHtml(unknown.map(row))}</div>`:'';
 return `<section class="bank-panel" id="bank">
  <div class="sectHead"><h2>${T('bankTitle')}</h2><span class="chip reference">${T('rtPending')}</span></div>
  <p>${T('bankDesc')}</p>
  ${list.length?shelf+groups+rest:`<p class="muted">${T('bankEmpty')}</p>`}
 </section>`;
}
function dataPage(){
 // Public data page shares the unified card shelf (thumbnail zoom + search + click-to-detail).
 return pageHead()+`<div class="data-panel" id="data-current">${typeof routingBank==='function'?routingBank(D.routingTasks):bankPanel(D.routingTasks)}</div>`;
}
let reproPlatform='posix';
const REPRO_PLATFORMS=['posix','win'];
function reproCmd(s){
 return reproPlatform==='win'&&typeof s?.commandWin==='string'&&s.commandWin?s.commandWin:(typeof s?.command==='string'?s.command:'');
}
function reproPlatformSwitch(){
 const btn=(p,lk,sk)=>`<button type="button" class="plat-btn" data-plat="${p}" aria-pressed="${reproPlatform===p}"><b>${esc(t(lk))}</b><small>${esc(t(sk))}</small></button>`;
 return `<div class="plat-bar"><span class="cap">${esc(t('platLabel'))}</span><div class="plat-toggle" role="group" ${label('platLabel')}>${btn('posix','platPosix','platPosixSub')}${btn('win','platWin','platWinSub')}</div></div><p class="plat-note">${esc(t('platNote'))}</p>`;
}
function initRepro(){
 const steps=D.repro?.steps||[];
 const btns=$$('[data-plat]');
 if(!btns.length)return;
 const apply=()=>{
  btns.forEach(b=>b.setAttribute('aria-pressed',String(b.dataset.plat===reproPlatform)));
  $$('.timeline li').forEach((li,i)=>{
   const s=steps[i];if(!s)return;
   const cmd=reproCmd(s);
   const code=li.querySelector('code');if(code)code.textContent=cmd;
   const cp=li.querySelector('.copy');if(cp)cp.dataset.copy=cmd;
  });
 };
 btns.forEach(b=>b.addEventListener('click',()=>{
  const p=b.dataset.plat;
  if(!REPRO_PLATFORMS.includes(p)||p===reproPlatform)return;
  reproPlatform=p;apply();
  const cur=$('[data-plat="'+reproPlatform+'"]');
  if(cur&&typeof cur.focus==='function')cur.focus({preventScroll:true});
 }));
 apply();
}
function reproduce(){
 const steps=D.repro.steps||[];
 return pageHead()+`<section class="timeline" data-fx="calm">${T('setup','p')}${reproPlatformSwitch()}<ol>${steps.map((s,i)=>`<li>${T('step'+i,'h3')}${i===1?T('fetchNote','p'):''}<div class="terminal"><pre tabindex="0"><code>${esc(reproCmd(s))}</code></pre>${copy(reproCmd(s))}</div></li>`).join('')}</ol></section>`+
 section('toolchain',`<div class="grid three cards">${D.repro.toolchain.map(r=>`<div class="panel"><h3>${r.name}</h3>${T(r.note,'p')}</div>`).join('')}</div>`+T('pns','p')+T('pilotRepro','p'))+
 section('delivery',table(['delivery','script','report','source'].map(k=>T(k)),D.repro.deliverables.map(d=>[T(d.title_key),link(d.script,T('script')),link(d.report,T('report')),link(d.raw_json,'JSON')])) )+
 section('validator',`<div class="drop panel" id="drop">${icon('folder')+T('drop','h3')}<input type="file" hidden accept=".json,application/json" id="pick"><button class="btn primary" id="choose">${T('choose')}</button>${T('schema','p')}<p class="drop-priv">${T('private')}</p></div><div id="checked" aria-live="polite"></div>`,'','check')+localStrip()
}
function changelogPage(){
 const list=(D.changelog||[]).map(item=>{
  const lines=String(t(item.key)).split('\n').filter(Boolean);
  const cLink=`<a class="link" href="${cfg.REPO_URL}/commit/${esc(item.commit)}" target="_blank" rel="noopener noreferrer">${esc(item.commit)}${icon('ext')}</a>`;
  const ver=item.ver?t(item.ver):'—';
  const title=item.titleKey?t(item.titleKey):'';
  return `<article class="panel cl-card"><div class="row"><div class="cl-head"><span class="chip measured">${esc(ver)}</span>${title?`<b class="cl-title">${esc(title)}</b>`:''}<span class="mono muted">${esc(item.date)}</span></div>${cLink}</div><ul class="cl-list">${lines.map(l=>`<li>${esc(l)}</li>`).join('')}</ul></article>`;
 }).join('');
 const repoLink=cfg.REPO_URL?`<p class="cl-repo"><a class="link" href="${cfg.REPO_URL}/blob/main/CHANGELOG.md" target="_blank" rel="noopener noreferrer">${esc(t('clChangelogLink'))}${icon('ext')}</a></p>`:'';
 return pageHead()+`<p class="cl-note muted">${esc(t('clChangelogNote'))}</p><section class="cl-timeline">${list}</section>${repoLink}`;
}
function target(){
 if(page==='leaderboard'){
  if(typeof updateRanks==='function')updateRanks();
  const key=location.hash.slice(1);
  if(key){
   const el=document.getElementById(['canonical','clean','counterfactual'].includes(key)?'detail':key);
   if(el&&typeof el.scrollIntoView==='function')el.scrollIntoView();
  }
  return
 }
 const anchor=document.getElementById(location.hash.slice(1));if(anchor)anchor.scrollIntoView()
}
function initShelf(){
 const shelf=$('.rt-shelf');if(!shelf)return;
 const q=shelf.querySelector('.rt-q');
 const count=shelf.querySelector('.rt-count');
 const empty=shelf.querySelector('.rt-empty');
 const btns=$$('[data-rt-cat]');
 const resets=$$('[data-rt-reset]');
 const items=$$('[data-rt-item]');
 const groups=$$('[data-rt-group]');
 let cat='all';
 const apply=()=>{
  const term=(q?.value||'').trim().toLowerCase();
  let shown=0;
  items.forEach(el=>{
   const okCat=cat==='all'||(cat.startsWith('lvl:')?el.dataset.rtLevel===cat.slice(4):cat.startsWith('fab:')?el.dataset.rtFab===cat.slice(4):false);
   const okQ=!term||String(el.dataset.rtSearch||'').includes(term);
   const ok=okCat&&okQ;
   el.hidden=!ok;
   if(ok)shown++;
  });
  groups.forEach(g=>{g.hidden=!Array.from(g.querySelectorAll('[data-rt-item]')).some(el=>!el.hidden)});
  if(count)count.textContent=shown+' '+t('rtCountUnit');
  if(empty)empty.hidden=shown>0;
  const topReset=shelf.querySelector('.rt-tools [data-rt-reset]');
  if(topReset)topReset.hidden=!(term||cat!=='all');
 };
 if(q)q.addEventListener('input',apply);
 btns.forEach(b=>b.addEventListener('click',()=>{
  const v=b.dataset.rtCat;
  if(!v||(v!=='all'&&!v.startsWith('lvl:')&&!v.startsWith('fab:')))return;
  cat=v;
  btns.forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.rtCat===cat)));
  apply();
 }));
 resets.forEach(b=>b.addEventListener('click',()=>{
  cat='all';
  if(q)q.value='';
  btns.forEach(x=>x.setAttribute('aria-pressed',String(x.dataset.rtCat==='all')));
  apply();
  q?.focus({preventScroll:true});
 }));
 apply();
}
function render(){
 observer?.disconnect();document.body.classList.remove('open');$('main').inert=$('footer').inert=false;head();
 $('main').innerHTML=`<div class="wrap bodyWrap">${degraded?'<div class="banner">'+chip('ph')+T('offline')+'</div>':''}${({index:home,leaderboard:()=>typeof leaderboardV04==='function'?leaderboardV04():leaderboard(),solvers,efdp:audit,history:historyPage,data:dataPage,challenges:()=>challenges(),task:()=>taskPage(),reproduce,changelog:changelogPage})[page]()}</div>`;
 if(page==='leaderboard'&&typeof initLeaderboardV04==='function')initLeaderboardV04();
 else if(page==='leaderboard')initRanks();
 if(page==='reproduce'){initCheck();initRepro()}
 if(page==='challenges'||page==='data')initShelf();
 if(page==='task')initTask();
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
 if(b?.dataset.themeSet&&typeof window.opbSetTheme==='function')window.opbSetTheme(b.dataset.themeSet);
 if(b?.dataset.copy)copyText(b);
 if(b?.dataset.solverTag!==undefined){solverTagFilter=b.dataset.solverTag;render();$$('section,.cards>.panel').forEach(x=>x.classList.add('shown'))}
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
function startEffects(){
 pcbBackground();
 if(page==='index'||page==='challenges')cursorFX();
 document.body.classList.add('effects');
}
document.addEventListener('visibilitychange',()=>document.body.classList.toggle('paused',document.hidden));
document.addEventListener('error',e=>{
 const img=e.target;
 if(!img||img.tagName!=='IMG')return;
 if(img.classList?.contains('hero-render')){img.hidden=true;const fb=img.parentElement?.querySelector('.hero-fallback');if(fb)fb.hidden=false;return}
 const wrap=img.parentElement;
 if(wrap&&(wrap.classList?.contains('rt-thumb')||wrap.classList?.contains('bank-thumb')||wrap.classList?.contains('td-img-wrap'))){img.remove();wrap.querySelector('.rt-zoom-btn')?.remove();wrap.classList.add('noimg')}
},true);
function staticFallback(){
 const hd=$('header');
 if(hd)hd.innerHTML=`<div class="wrap top">${brand()}<nav id="nav">${nav()}</nav></div>`;
 return `<div class="wrap bodyWrap"><section class="panel static-fallback"><p class="cap eyebrow">${T('fallbackEyebrow')}</p><h1>${T('fallbackTitle')}</h1><p>${T('fallbackLead')}</p><div class="actions"><a class="btn ghost" href="challenges.html">${T('challenges')}${icon('arrow')}</a><a class="btn ghost" href="leaderboard.html">${T('leaderboard')}${icon('arrow')}</a><a class="btn ghost" href="data.html">${T('data')}${icon('arrow')}</a>${cfg.REPO_URL?`<a class="btn ghost" href="${cfg.REPO_URL}" target="_blank" rel="noopener noreferrer">GitHub${icon('ext')}</a>`:''}</div><p class="muted">${T('offline')}</p></section></div>`;
}
loadSite().then(()=>{
 render();
 requestAnimationFrame(()=>{
  target();
  if(window.requestIdleCallback)requestIdleCallback(startEffects,{timeout:850});
  else setTimeout(startEffects,50)
 })
}).catch(err=>{
 console.warn('NutPCB data unavailable',err?.message||err);
 const main=$('main');
 if(main)main.innerHTML=staticFallback();
 translate();
});
