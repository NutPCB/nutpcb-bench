'use strict';
const repeat=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('');
// JLCPCB-standard hollow copper annular ring via & 3-bar descending earth/GND symbol.
const hole=(x,y,r=4)=>`<g class="via-ring"><circle cx="${x}" cy="${y}" r="${r}"/><circle cx="${x}" cy="${y}" r="${(r*.44).toFixed(2)}"/></g>`;
const gndSym=(x,y,s=1)=>`<g class="gnd-symbol" transform="translate(${x} ${y}) scale(${s})" stroke-linecap="round"><path d="M0 0V8M-8 8H8M-5.2 12H5.2M-2.4 16H2.4"/></g>`;
// Static monochrome gray-green PCB texture: off on mobile, reduced motion, and table/reading pages.
// Opacity capped at <=3% (light) / <=4% (dark) via theme CSS tokens; zero animation.
function pcbBackground(){
 const host=$('#pcb');
 if(!host)return;
 const skip=page!=='index'&&page!=='challenges';
 const reduced=typeof matchMedia==='function'&&(matchMedia('(prefers-reduced-motion: reduce)').matches||matchMedia('(max-width:719px)').matches);
 if(skip||reduced){host.innerHTML='';return;}
 const theme=typeof window.opbTheme==='function'?window.opbTheme():'light';
 const stroke=theme==='dark'?'#9BA8A0':'#526058';
 const opacity=theme==='dark'?'.035':'.026';
 host.innerHTML=`<svg width="100%" height="100%" aria-hidden="true"><defs><pattern id="tile" width="640" height="640" patternUnits="userSpaceOnUse"><g fill="none" stroke="${stroke}" stroke-width="1.2" opacity="${opacity}">
 <path d="M0 84H78L154 160H246L276 190V238M110 0V44L182 116H335L375 76V0M640 84H578L512 150H462M110 640V572L166 516V430L120 384H0M375 640V600L478 497H564L620 441H640M640 384H554L478 308H438L414 284V230M300 470H400L485 385"/>
 ${[[276,242],[414,226],[490,380],[406,423],[298,470],[459,150]].map(([x,y])=>hole(x,y,4.5)).join('')}
 ${gndSym(298,475,1)}
 </g></pattern></defs><rect width="100%" height="100%" fill="url(#tile)"/></svg>`;
}
const HERO_BOARD_ID='drum-io';
function heroArt(){
 const task=(D.routingTasks||[]).find(t=>t.id===HERO_BOARD_ID);
 if(!task)return '';
 const title=task[lang]?.title||task.name||'—';
 const levels={entry:'s1BoardEntry',intermediate:'s1BoardIntermediate',challenge:'s1BoardChallenge'};
 const level=Object.hasOwn(levels,task.level)?t(levels[task.level]):'—';
 const pads=Number.isSafeInteger(task.pads)&&task.pads>0?task.pads:'—';
 const theme=typeof window.opbTheme==='function'?window.opbTheme():'light';
 return `<figure class="hero-board" data-hero-board="${esc(task.id)}">
  <div class="hero-stage"><img class="hero-render" src="assets/img/hero-board-${theme}.svg" width="1200" height="616"
    alt="${esc(title)}" decoding="async" fetchpriority="high"></div>
  <figcaption class="cover-caption"><b>${esc(title)}</b><span>${esc(level)} · ${pads} ${T('rt_pads')}</span></figcaption>
 </figure>`;
}
