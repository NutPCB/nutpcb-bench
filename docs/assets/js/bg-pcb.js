'use strict';
const repeat=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('');
// JLCPCB-standard hollow copper annular ring via & 3-bar descending earth/GND symbol.
const hole=(x,y,r=4)=>`<g class="via-ring"><circle cx="${x}" cy="${y}" r="${r}"/><circle cx="${x}" cy="${y}" r="${(r*.44).toFixed(2)}"/></g>`;
const gndSym=(x,y,s=1)=>`<g class="gnd-symbol" transform="translate(${x} ${y}) scale(${s})" stroke-linecap="round"><path d="M0 0V8M-8 8H8M-5.2 12H5.2M-2.4 16H2.4"/></g>`;
function pcbBackground(){
 $('#pcb').innerHTML=`<svg width="100%" height="100%"><defs><pattern id="tile" width="640" height="640" patternUnits="userSpaceOnUse"><g fill="none" stroke="#39ff88" stroke-width="1.5" opacity=".04">
 <path d="M0 84H78L154 160H246L276 190V238M0 96H72L148 172H238L264 198V238M110 0V44L182 116H335L375 76V0M640 84H578L512 150H462M640 96H584L518 162H462M110 640V572L166 516V430L120 384H0M375 640V600L478 497H564L620 441H640M640 384H554L478 308H438L414 284V230M0 441H45L93 489V530M300 470H400L485 385M324 244V380L367 423H406"/>
 ${[[276,242],[264,242],[414,226],[490,380],[93,535],[406,423],[298,470],[459,150],[459,162]].map(([x,y])=>hole(x,y,5)).join('')}
 ${gndSym(93,540,1.05)+gndSym(298,475,1.05)}
 ${repeat(6,i=>repeat(6,j=>`<rect x="${40+i*12}" y="${226+j*12}" width="4.4" height="4.4" rx="1"/>`))}
 ${repeat(8,i=>`<rect x="${418+i*12}" y="538" rx="3" width="6" height="20"/>`)}
 </g><g opacity=".035" fill="none" stroke="#D98A4E" stroke-width="1.5"><path d="M0 354H122L188 420H236L264 448V590M640 354H560L486 280V245M450 0V40L408 82V118M450 640V594L528 516"/><rect x="481" y="234" width="10" height="10"/>${hole(264,596,6)+hole(408,124,6)+hole(532,512,6)+gndSym(408,130,1.05)}</g></pattern></defs><rect width="100%" height="100%" fill="url(#tile)"/></svg>`
}
const HERO_BOARD_ID='drum-io';
function heroArt(){
 const tasks=Array.isArray(D?.routingTasks)?D.routingTasks:[];
 const task=tasks.find(x=>x?.id===HERO_BOARD_ID)||null;
 const num=v=>Number.isSafeInteger(v)&&v>0?v:'—';
 const txt=v=>typeof v==='string'&&v.trim()?esc(v):'—';
 const gate=v=>v==='PASS'?T('rtPass'):v==='FAIL'?T('rtFail'):'—';
 const pads=tasks.map(x=>x?.pads).filter(v=>Number.isSafeInteger(v)&&v>0);
 const lo=pads.length?Math.min(...pads):null,hi=pads.length?Math.max(...pads):null;
 const tiers=new Set(tasks.map(x=>x?.level).filter(v=>['entry','intermediate','challenge'].includes(v))).size;
 const strip=`${tasks.length||'—'} ${T('heroTasksUnit')} · ${tiers||'—'} ${T('heroTiersUnit')} · ${lo!=null?lo+'–'+hi:'—'} ${T('rt_pads')} · ${T('heroJudge')}`;
 const fallback=(hidden)=>`<div class="hero-fallback"${hidden?' hidden':''}>
  <div class="panel"><div class="cap">${T('heroFb1Cap')}</div><b>${task?txt(task.name)+' · '+txt((task[lang]||{}).title):'—'}</b><p>${T('heroFb1Desc')}</p></div>
  <div class="panel"><div class="cap">${T('heroFb2Cap')}</div><b>${task?`${num(task.layers)} ${T('rt_layers')} · ${num(task.pads)} ${T('rt_pads')} · ${num(task.nets)} ${T('rt_nets')} · ${num(task.parts)} ${T('rt_parts')}`:'—'}</b><p>${T('heroFb2Desc')}</p></div>
  <div class="panel"><div class="cap">${T('heroFb3Cap')}</div><b><a class="link" href="challenges.html#routing-tasks">${T('rtTitle')}</a></b><p>${T('heroFb3Desc')}</p></div>
 </div>`;
 if(!task){
  return `<figure class="hero-board" data-hero-board="none">
   <div class="hero-stage is-fallback">${fallback(false)}</div>
   <div class="hero-strip"><span class="mono">${strip}</span></div>
  </figure>`
 }
 const tierKey=['entry','intermediate','challenge'].includes(task.level)?'rt_'+task.level:null;
 const loc=task[lang]||{};
 const o=task.oracle||{};
 const repo=typeof task.url==='string'&&/^https:\/\/github\.com\/[\w.-]+\/[\w.-]+$/.test(task.url)?task.url.split('/').slice(3).join('/'):null;
 const srcUrl=repo&&typeof task.commit==='string'&&/^[a-f0-9]{40}$/.test(task.commit)?`${task.url}/tree/${task.commit}`:null;
 const l3=o.l3==='INDETERMINATE'?T('rtIndet'):'—';
 const l4=o.l4==='NOT_EXECUTED_IN_V0_SIM_ONLY'?T('rtSkip'):'—';
 return `<figure class="hero-board" data-hero-board="${esc(task.id)}">
 <div class="hero-stage">
  <img class="hero-render" src="assets/img/hero-board.svg" width="1200" height="616" alt="${esc(t('heroAlt'))}" data-i18n-attr="alt:heroAlt" decoding="async" fetchpriority="high">
  ${fallback(true)}
 </div>
 <figcaption class="titleblock">
  <div class="tb-head"><b class="mono">${txt(task.name)}</b><span>${txt(loc.title)}</span>${tierKey?`<span class="chip reference">${T(tierKey)}</span>`:''}</div>
  <dl class="tb-grid">
   <div><dt>${T('rt_layers')}</dt><dd>${num(task.layers)}</dd></div>
   <div><dt>${T('rt_pads')}</dt><dd>${num(task.pads)}</dd></div>
   <div><dt>${T('rt_nets')}</dt><dd>${num(task.nets)}</dd></div>
   <div><dt>${T('rt_parts')}</dt><dd>${num(task.parts)}</dd></div>
  </dl>
  <div class="tb-gate"><span class="cap">${T('rtRef')}</span> L1 ${gate(o.l1)} · L2 ${gate(o.l2)} · <span class="cap">${T('heroElectrical')}</span> L3 ${l3} · L4 ${l4}</div>
  <div class="tb-src">${srcUrl?`<a class="link" href="${srcUrl}" target="_blank" rel="noopener noreferrer">${esc(repo)} @ ${esc(task.commit.slice(0,10))}</a>`:'—'} · ${txt(task.license)}</div>
  <p class="tb-note">${T('heroNote')}</p>
 </figcaption>
 <div class="hero-strip">
  <span class="hero-legend"><i class="sw-fc"></i>F.Cu <i class="sw-bc"></i>B.Cu <i class="sw-via"></i>${T('heroVia')}</span>
  <span class="mono">${strip}</span>
 </div>
</figure>`;
}
