'use strict';
const cats=['traditional','single_agent','multi_agent_economy','self_improving'],anchors=['traditional','single','economy','self'];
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
const btn=(k,href,cl='ghost',i='arrow')=>`<a class="btn ${cl}" href="${href}">${T(k)}${i?icon(i):''}</a>`;
const brand=()=>`<a class="brand" href="index.html">${symbol()}OpenPCB Bench</a>`;
const chip=(k,c=k)=>`<span class="chip ${c}">${({pass:'✓ ',fail:'✕ ',pending:'◌ ',review:'◌ ',reference:'◇ ',measured:'✓ ',local:'✓ ',outside:'— ',pending_bench_test:'◌ '})[k]||''}${T(k)}</span>`;
const section=(k,body,action='',id='',cl='')=>`<section class="${cl}" ${id?'id="'+id+'"':''}><div class="sectHead">${T(k,'h2')}${action}</div>${body}</section>`;
const link=(path,body)=>path&&cfg.REPO_URL?`<a class="link" href="${cfg.REPO_URL}/blob/${D.meta.commit}/${esc(path)}" target="_blank" rel="noopener noreferrer">${body}${icon('ext')}</a>`:'<span class="muted">'+(path?body:'—')+'</span>';
const delivery=id=>D.repro.deliverables.find(d=>d.id===id);
const raw=(id,k='source')=>link(delivery(id).raw_json,T(k));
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
 $('footer').innerHTML=`<div class="wrap"><div class="footgrid"><div>${brand()}${T('motto','p')}<a class="link" href="${cfg.REPO_URL}/blob/main/SUBMISSIONS.md" target="_blank" rel="noopener noreferrer">${T('submissions')}${icon('ext')}</a></div><nav>${nav()}</nav><div>${T('footerGuide','p')}${btn('challenges','challenges.html')}</div></div>
 <small class="versions">${m.bench_version} · ${m.judge_version} · KiCad ${m.kicad_version} · Freerouting ${D.repro.toolchain[1].version} · kct ${D.repro.toolchain[2].version} · ${T('pastJudge')} ${esc(D.raw.llm_agent_pilot?.judge_version||'—')} · build ${m.build_date}</small></div>`
}
function pageHead(extra=''){
 return `<div class="pagehead" data-fx="calm"><p class="cap eyebrow">${page==='efdp'?T('auditCap'):'OpenPCB Bench &nbsp; / &nbsp; '+T(page)}</p><div class="row">${T(page==='solvers'?'solversH':page,'h1')}${extra}</div>${T(page+'Desc','p','lead')}</div>`
}
function formula(){
 return `<div class="panel formula" data-fx="calm"><p class="cap">Electrical Failure rate after DRC Pass</p><div class="equation"><b>EFDP</b> ∈ [ N<sub>efdp</sub> / N<sub>hard</sub>, (N<sub>efdp</sub> + N<sub>indet</sub>) / N<sub>hard</sub> ]</div>
 <div class="grid three">${['hard','bad','indet'].map((k,i)=>`<div><b class="mono">N<sub>${['hard','efdp','indet'][i]}</sub></b>${T(k,'p')}</div>`).join('')}</div></div>`
}
function traceIcon(i){
 const ds=['M3 10H17L28 21H49M3 22H13L24 33H49','M3 21H18L28 11H48M18 21L28 31H48','M4 10H16L27 21H47M4 32H16L27 21M27 21V5','M5 30H34L46 18V12L42 8H18L7 19H29M24 13L30 19L24 25'];
 return `<svg viewBox="0 0 54 42" class="trace" aria-hidden="true"><path d="${ds[i]}"/>${[[[4,10],[4,22],[49,21],[49,33]],[[4,21],[48,11],[48,31]],[[4,10],[4,32],[47,21],[27,5]],[[5,30],[42,8]]][i].map(([x,y])=>`<circle cx="${x}" cy="${y}" r="3"/>`).join('')}</svg>`
}
function flow(keys,loop=false){
 const w=loop?360:480,y=loop?65:85;
 return `<svg class="flow" role="img" viewBox="0 0 ${w} ${y+60}"><title>${t(loop?'loop':'localFirst')}</title><desc>${keys.map(t).join(' → ')}</desc>
 ${loop?`<path d="M324 65V35L306 17H54L36 35V65M28 55L36 65L44 55" stroke="#d98a4e" fill="none"/>`:`<g transform="translate(224 7) scale(1.4)" fill="none" stroke="#9fb3a9" stroke-width="1.6"><path d="${icons.cloud}"/></g>`}
 <path d="M${w/keys.length/2} ${y}H${w-w/keys.length/2}" stroke="#2b5942"/><path d="M${w/keys.length/2} ${y}H${w-w/keys.length/2}" class="moving"/>
 ${keys.map((k,i)=>`<g transform="translate(${w/keys.length*(i+.5)} ${y})"><circle r="10" fill="#07120d" stroke="#39ff88"/><circle r="4" fill="#d98a4e"/><text y="36" fill="#e6f1ea" font-size="${loop?12:16}" text-anchor="middle" data-i18n="${k}">${t(k)}</text></g>`).join('')}</svg>`
}
function localStrip(compact=false){
 return section('localFirst',`<div class="panel local ${compact?'compact':''}"><div class="grid">${['lock','folder','cloud','safe'].map((k,i)=>`<div>${icon(k)}${T('local'+i,'h3')}${T('local'+i+'D','p')}</div>`).join('')}</div>${compact?'':flow(['files','container','result'])}</div>`)
}
function pilotCaption(){
 const r=D.efdp.per_solver.find(r=>r.track==='D4b');
 return r?`<p class="pilot-note">${T('pilotScope')} · EFDP n=${metric(r.hard_gates_passed)} · ${T('pilotNote')}</p>`:''
}
function home(){
 const pilot=D.leaderboard.tracks.counterfactual.rows.find(r=>r.solver_id==='pcbroute');
 const auditRow=D.efdp.per_solver.find(r=>r.track==='D4b');
 return `<section class="hero"><div class="heroGrid"><div class="intro" data-fx="calm"><div class="cap eyebrow">${T('caption')}</div>
 <h1>${T('headline')}<br>${T('headline2')}${lang==='en'?'<br>':''}${T('accent','em')}</h1>
 ${T('indexDesc','p','lead')}<div class="actions">${btn('view','leaderboard.html','primary')+btn('audit','efdp.html','secondary','audit')}</div>
 ${pilot&&auditRow?`<div class="pilot-readout">
 <div class="pilot-title">${T('pilotScope')} <span class="mono">PCBRouteAgent × deepseek-flash</span></div>
 <div class="pilot-values">
 <a href="leaderboard.html#counterfactual">${T('joint')}<strong>${metric(pilot.joint_count,'ratio')}</strong></a>
 <a href="efdp.html#rates">EFDP <small>n=${metric(auditRow.hard_gates_passed)}</small><strong>${metric(auditRow.rate)}</strong></a></div>
 ${T('notice','small')}</div>`:''}
 </div>${heroArt()}</div>
 <a class="challenge-link" href="challenges.html">${traceIcon(0)}${T('challengeIntro','b')}${T('challengeList')}${icon('arrow')}</a></section>
 ${section('principle',`<div class="grid cards three steps">${[1,2,3].map((i)=>`<div class="panel"><div class="cap">0${i} / ${['','DRC','ELECTRICAL','AUDIT'][i]}</div>${T('g'+i,'h3')+T('g'+i+'d','p')}</div>`).join('')}</div>`+formula(),btn('audit','efdp.html'))}
 ${section('four',`<div class="grid four cards">${cats.map((k,i)=>`<a class="panel ${k}" href="solvers.html#${anchors[i]}">${traceIcon(i)}${T(k,'h3')+T(k+'D','p')+chip(i===1?'pilot':i?'pending':'measured')}${icon('arrow')}</a>`).join('')}</div>`)}
 ${localStrip()}
 ${section('rankPreview',rankingPreview(),btn('allRanks','leaderboard.html'))}
 ${section('boardPreview',`<div class="previewGrid"><a href="data.html" class="panel mini" data-geometry="first" ${label('openData')}></a><div class="grid">${[[D.meta.n_parent,'parent'],[D.meta.n_variants,'variant']].map(([m,k])=>`<a class="panel" href="data.html">${cal(m,k)}</a>`).join('')}<a class="panel" href="data.html">${T('dimensions','div','cap')}<strong id="boardSize">—</strong></a></div></div>`,btn('openData','data.html'))}
 ${section('cta',`<div class="actions">${btn('reproduce','reproduce.html','primary')+btn('data','data.html','secondary')}</div>`,'','','cta')}`
}
function solvers(){
 return pageHead()+cats.map((k,i)=>section(k,`<div class="grid three solverBlock"><div>${traceIcon(i)+T(k+'D','p')+chip(i===1?'pilot':i?'pending':'measured')}</div><div class="diagramCard">${T('loop','h3')}${flow(['input','decision','route','judge','feedback'],true)}</div>
 <dl class="panel">${[['limits',i===1?`${T('limitAgent')} ${metric(D.solvers.find(s=>s.id==='pcbroute').budget.tokens)} · ${T('override')} ${metric(D.meta.executor_calls)}`:i?chip('pending'):`D2 ${metric(D.meta.budget_s)} · D4 ${metric(D.meta.cf_budget_s)} · ${metric(D.leaderboard.tracks.canonical.rows[0].api_tokens)} tokens`],['tools',T(i?'toolAgent':'toolBase')],['ban',T('banD')],['state',chip(i===1?'pilot':i?'pending':'measured')]].map(([h,v])=>T(h,'dt')+'<dd>'+v+'</dd>').join('')}</dl></div>
 <div class="roster">${D.solvers.filter(r=>r.category===k).map(r=>`<div class="row">${T(r.name_key,'b')+chip(r.status)}${r.links.map(p=>link(p,T(r.id==='pcbroute'?'agentSource':'script'))).join('')}</div>`).join('')}</div>
 ${i===1?`<div class="panel">${pilotCaption()}${metric(D.meta.api_tokens_spent)} tokens · ${metric(D.meta.api_cost_offpeak_usd)} (${T('offpeak')}) · ${metric(D.meta.api_calls)} API calls · ${raw('D4b')}</div>`:''}${i!==3?'':`<div class="panel trail"><div class="cap">AUDIT LOG</div>${T('auditLog','h3')+T('trace','p')+T('history','p')}<ol>${D.funnel.rsi_records.map(r=>`<li><span class="mono">${r.date} · ${r.stage}</span> ${link('rsi/failure_pool.jsonl',esc(r.case_id))}<p class="mono">${esc(r.original_label)}</p>${r.current_status==='PENDING_HUMAN_REVIEW'?T('candidate'):esc(r.current_status)}</li>`).join('')}</ol></div>`}`,'',anchors[i],k)).join('')+section('join',`<div class="grid three steps">${[1,2,3].map(i=>`<div class="panel">${i===3?btn('join3','reproduce.html#check'):T('join'+i)}</div>`).join('')}</div>`)
}
function table(headers,rows,cl=''){
 return `<div class="tableWrap ${cl}" data-fx="calm" tabindex="0"><table><thead><tr>${headers.map(h=>'<th scope="col">'+h+'</th>').join('')}</tr></thead><tbody>${rows.map(row=>'<tr>'+row.map((v,i)=>i?'<td>'+v+'</td>':'<th scope="row">'+v+'</th>').join('')+'</tr>').join('')}</tbody></table></div>`
}
function countCard(k,n,d){
 return `<a class="panel" href="${cfg.REPO_URL}/blob/${D.meta.commit}/${delivery('D3').raw_json}" target="_blank" rel="noopener">${T(k,'h3')}<strong>${metric(n)} / ${metric(d)}</strong>${bar(real(100*n.value/d.value))}${T(k+'D','p')}</a>`
}
function baselineSplit(){
 const c=D.comparison;
 if(!c?.rows?.length)return '';
 const pair=(j,e,extra='')=>`<div class="splitCell"><b>${j}</b><small class="muted">EFDP ${e}${extra?' · '+extra:''}</small></div>`;
 const rows=c.rows.map(r=>[
  T(r.solver_id,'b')+(r.verification==='reference'?' '+chip('reference'):''),
  pair(metric(r.hist_joint,'ratio'),metric(r.hist_efdp)),
  pair(`<span class="num">${esc(r.reeval_joint_text)}</span>`,`<span class="num">${esc(r.reeval_efdp_text)}</span>`),
  r.clean_joint.placeholder?chip('pending'):pair(metric(r.clean_joint,'ratio'),metric(r.clean_efdp),`${T('hardCount')} ${metric(r.clean_hard,'ratio')}`)
 ]);
 return `<p>${T('splitDesc')} · D2 ${T('flipCount')}: <span class="mono">${c.d2_flips}</span> · D4 ${T('flipCount')}: <span class="mono">${c.d4_flips}</span></p>`+
  table([T('solver'),T('colHist'),T('colReeval'),T('colClean')],rows,'splitTable');
}
function humanOraclesSection(){
 const ho=D.human_oracles;
 if(!ho?.admitted?.length)return '';
 const s=ho.screening;
 const summary=`<div class="grid four cards oracle-summary">${[
  ['hoRepos',s.repos_screened],['hoBoards',s.boards_inspected],['hoAdmitted',s.admitted],['hoNear',s.near_miss]
 ].map(([k,m])=>`<div class="panel">${T(k,'div','cap')}<strong>${metric(m)}</strong></div>`).join('')}</div>`;
 const rows=ho.admitted.map(o=>[
  `<div class="oracleName"><a class="link" href="${esc(o.repo_url)}/tree/${esc(o.commit)}" target="_blank" rel="noopener noreferrer">${esc(o.name)}${icon('ext')}</a><small class="mono muted">${esc(o.id)} · ${esc(o.commit.slice(0,7))}</small></div>`,
  esc(o.license),
  `${o.copper_layers}L`,
  `${o.footprint_count} (${o.ic_count} IC)`,
  T(o.fab_tier),
  o.min_drill_mm!=null?o.min_drill_mm+' mm':'—',
  `0 / ${o.schematic_parity_errors==null?'—':o.schematic_parity_errors} / ${o.lt135_angle_violations}`
 ]);
 return section('humanOracles',T('humanOraclesD','p')+summary+
  table([T('hoBoard'),T('hoLicense'),T('hoLayers'),T('hoParts'),T('tier'),T('minDrill'),T('hoGates')],rows,'oracleTable'),
  raw('D8'),'human-oracles');
}
function audit(){
 const a=D.efdp,b=a.per_solver.find(r=>r.track==='D2'&&r.solver_id==='freerouting');
 const stages=['D4c','D4','D4b','D2'].filter(st=>a.per_solver.some(r=>r.track===st));
 return pageHead(chip('unranked','reference'))+
 section('definition',T('g1d','p')+T('g3d','p')+formula()+`<div class="panel axis" data-fx="calm">${T('tipD2')} · ${metric(b.rate)}<p>${T('hardCount')} ${metric(b.hard_gates_passed)} · ${T('unknown')} ${metric(b.indeterminate)}</p>${bar(b.rate,'copper')}<div class="row mono"><span>${T('lowerBound')}</span><span>${T('upperBound')}</span></div></div>`)+
 section('perSolver',stages.map(stage=>`<div class="row subhead"><h3>${stage==='D4c'?'D4-v0.3':stage} · ${T(stage==='D4c'?'clean':stage==='D4'?'counterfactual':stage==='D4b'?'pilot':'canonical')}</h3>${raw(stage)}</div>`+(stage==='D4b'?pilotCaption()+`<p class="muted">${metric(D.meta.api_tokens_spent)} tokens · ${metric(D.meta.api_cost_offpeak_usd)} (${T('offpeak')}) · ${metric(D.meta.api_calls)} API calls</p>`:'')+table(['solver','hardCount','badCount','unknown','auditLabel'].map(k=>T(k)),a.per_solver.filter(r=>r.track===stage).map(r=>[T(r.solver_id),metric(r.hard_gates_passed),metric(r.efdp_failures),metric(r.indeterminate),metric(r.rate)+bar(r.rate,'copper')]))).join(''),'','rates')+
 section('checks',`<div class="grid three cards checks">${a.judge_checks.map(r=>countCard(r.key,r.passed,r.total)).join('')}</div>`,raw('D3'))+
 section('wall',T('location','p')+`<div class="grid three cards cases">${a.cases.map(r=>`<a class="panel" href="data.html#board=${r.board_id}"><span class="case-art" data-geometry="${r.board_id}"></span><div class="row"><b>${r.case_id}</b>${chip(r.gate_status)}</div><p>${r.track_stage} · ${T(r.root_cause_key)}</p></a>`).join('')}</div>`,'','cases')+
 section('caseTable',table(['Case ID',...['stage','efdp','root','gate'].map(k=>T(k))],a.cases.map(r=>[`<a href="data.html#board=${r.board_id}">${r.case_id}</a>`,r.track_stage,chip(r.efdp),T(r.root_cause_key),chip(r.gate_status)])),raw('D4'))+
 section('method',`<div data-fx="calm">${[1,2,3].map(i=>`<details class="panel"><summary>${T('method'+i)}</summary>${T('method'+i+'D','p')}</details>`).join('')}</div>`)
}
function dataPage(){
 const keys=['n','kicad_load','dsn_ready','ref_drc_clean','netlist_ge_08'],fs=D.funnel.datasets,m=D.showcase;
 return pageHead()+(D.boards.length?viewer():T('noBoard','p'))+
 section('splitCompare',baselineSplit(),raw('D4c'),'baseline-compare')+
 humanOraclesSection()+
 section('funnel',T('funnelD','p')+`<div class="funnel">${table([T('dataset'),'N',...keys.slice(1).map(k=>T(k))],fs.map(r=>[r.name,...keys.map(k=>metric(r[k]))]))}<div class="panel">${fs.map(r=>`<b class="mono">${r.name}</b>${keys.map(k=>`<div class="row">${k==='n'?'N':T(k)}${bar(real(100*r[k].value/r.n.value))}${metric(r[k])}</div>`).join('')}`).join('')}</div></div>`,raw('D1'))+
 section('maze',`<div class="grid two maze"><picture><source type="image/webp" srcset="assets/img/maze.webp"><img width="1440" height="1440" loading="lazy" decoding="async" fetchpriority="low" src="${m.image}" alt="${t('maze')}" data-i18n-attr="alt:maze"></picture><div>${chip('show','reference')}<h3 class="mono">${m.size_mm.join(' × ')} mm · ${m.layers}L FR4</h3>${T('mazeD','p')+chip(m.status)+T('road','p')+raw('D5')}</div></div>`)+localStrip(true)
}
function reproduce(){
 return pageHead()+`<section class="timeline" data-fx="calm">${T('setup','p')}<ol>${D.repro.steps.map((s,i)=>`<li>${T('step'+i,'h3')}${i===1?T('fetchNote','p'):''}<div class="terminal"><pre tabindex="0"><code>${esc(s.command)}</code></pre>${copy(s.command)}</div></li>`).join('')}</ol></section>`+
 section('toolchain',`<div class="grid three cards">${D.repro.toolchain.map(r=>`<div class="panel"><h3>${r.name}</h3>${T(r.note,'p')}</div>`).join('')}</div>`+T('pns','p')+T('pilotRepro','p'))+
 section('delivery',table(['delivery','script','report','source'].map(k=>T(k)),D.repro.deliverables.map(d=>[(d.id==='D4c'?'D4-v0.3':d.id)+' · '+T(d.title_key),link(d.script,T('script')),link(d.report,T('report')),link(d.raw_json,'JSON')])) )+
 section('validator',`<div class="drop panel" id="drop">${icon('folder')+T('drop','h3')}<input type="file" hidden accept=".json,application/json" id="pick"><button class="btn primary" id="choose">${T('choose')}</button>${T('schema','p')}</div>${T('private','p')}<div id="checked" aria-live="polite"></div>`,'','check')+localStrip()
}
function target(){
 if(page==='leaderboard'){updateRanks();return}
 if(page==='data'&&D.boards.length&&location.hash.startsWith('#board=')){if(selected!==location.hash.slice(7))selectBoard(location.hash.slice(7));$('#viewer').scrollIntoView();return}
 const anchor=document.getElementById(location.hash.slice(1));if(anchor)anchor.scrollIntoView()
}
function render(){
 observer?.disconnect();document.body.classList.remove('open');$('main').inert=$('footer').inert=false;head();
 $('main').innerHTML=`<div class="wrap bodyWrap">${degraded?'<div class="banner">'+chip('ph')+T('offline')+'</div>':''}${({index:home,leaderboard:()=>leaderboard(),solvers,efdp:audit,data:dataPage,challenges:()=>challenges(),reproduce})[page]()}</div>`;
 if(page==='leaderboard')initRanks();
 if(page==='data'&&D.boards.length)initViewer();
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
addEventListener('resize',()=>{if(innerWidth>1100&&document.body.classList.contains('open'))drawer(false)});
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
function startEffects(){
 pcbBackground();
 document.body.classList.add('effects');
 cursorFX()
}
document.addEventListener('visibilitychange',()=>document.body.classList.toggle('paused',document.hidden));
loadSite().then(()=>{
 render();
 requestAnimationFrame(()=>{
  target();
  if(window.requestIdleCallback)requestIdleCallback(startEffects,{timeout:850});
  else setTimeout(startEffects,50)
 })
}).catch(err=>{console.error(err);if($('.loading'))$('.loading').textContent=t('offline')});
