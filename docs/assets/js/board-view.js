'use strict';
let uid=0,selected='',boardList=[],boardTerm='',zoom=1,cx,cy,active,selNet='',pointerMap=new Map(),dragged=false;
const copperLayer=s=>s==='F.Cu'?'front':s==='B.Cu'?'back':'inner';
const defaultLayer=v=>v!=='inner'&&v!=='back';
const pathD=pts=>'M'+pts.map(p=>p.join(' ')).join('L');
function componentPackages(pads,large){
 const byRef=new Map();
 for(const p of pads||[]){
  if(!p.ref)continue;
  let g=byRef.get(p.ref);
  if(!g){g={ref:p.ref,minX:Infinity,maxX:-Infinity,minY:Infinity,maxY:-Infinity,count:0};byRef.set(p.ref,g)}
  g.minX=Math.min(g.minX,p.x-p.w/2);g.maxX=Math.max(g.maxX,p.x+p.w/2);
  g.minY=Math.min(g.minY,p.y-p.h/2);g.maxY=Math.max(g.maxY,p.y+p.h/2);
  g.count++;
 }
 const boxes=[],labels=[];
 for(const g of byRef.values()){
  const m=.55,x=g.minX-m,y=g.minY-m,w=g.maxX-g.minX+m*2,h=g.maxY-g.minY+m*2;
  const cx=(g.minX+g.maxX)/2,cy=(g.minY+g.maxY)/2,isIc=g.count>=4&&g.maxY-g.minY>=3;
  boxes.push(`<g class="pkg" data-ref="${esc(g.ref)}" pointer-events="none"><rect x="${x.toFixed(2)}" y="${y.toFixed(2)}" width="${w.toFixed(2)}" height="${h.toFixed(2)}" rx=".35" fill="#0d2219" fill-opacity=".68" stroke="#8ab89f" stroke-width=".18"/>${isIc?`<circle cx="${(x+.65).toFixed(2)}" cy="${(y+.65).toFixed(2)}" r=".26" fill="#cde8d8"/>`:''}</g>`);
  if(large){
   const ly=isIc?cy+.45:(y>=2.2?y-.42:y+h+1.15);
   labels.push(`<text class="pkg-ref" data-ref-label="${esc(g.ref)}" x="${cx.toFixed(2)}" y="${ly.toFixed(2)}" fill="#cde8d8" font-size="${isIc?'1.35':'1.05'}" font-weight="600" font-family="monospace" text-anchor="middle" pointer-events="none">${esc(g.ref)}</text>`);
  }
 }
 return {boxes:boxes.join(''),labels:labels.join('')};
}
function boardSVG(b,large=false){
 const [w,h]=Array.isArray(b?.size_mm)&&b.size_mm.length===2&&b.size_mm.every(isNum)?b.size_mm:[62,44];
 const id='grid'+(++uid),groups=new Map();
 (b?.tracks||[]).forEach(r=>{
  const k=r.layer+'_'+r.width;
  if(!groups.has(k))groups.set(k,{layer:r.layer,width:r.width,pts:[]});
  groups.get(k).pts.push(pathD(r.pts))
 });
 const outline=Array.isArray(b?.outline)&&b.outline.length?pathD(b.outline)+'Z':'';
 const pkg=componentPackages(b?.pads||[],large);
 return `<svg class="board" role="img" viewBox="-3 -3 ${w+6} ${h+6}" ${large?'tabindex="0"':''}>
 <title>${esc(b?.name||b?.id||'—')}</title><desc>${t('svgDesc')} ${(b?.nets||[]).map(esc).join(', ')}</desc>
 <defs><pattern id="${id}" width="1" height="1" patternUnits="userSpaceOnUse"><path stroke="#fff" stroke-width=".07" opacity=".03" d="M0 1V0H1" fill="none"/></pattern></defs>
 <path fill="#07120D" d="${outline}"/><path fill="url(#${id})" d="${outline}"/>
 <g data-layer="inner" class="off">${(b?.zones||[]).map(z=>`<path d="${pathD(z.pts)}Z" fill="${z.cut?'#07120d':'#3de0ff'}" fill-opacity="${z.cut?1:.065}" stroke="#3de0ff" stroke-opacity=".48" stroke-width=".1" stroke-dasharray=".5 .4"/>`).join('')}</g>
 <path data-layer="outline" stroke="#92bd9d" fill="none" stroke-width=".2" d="${outline}"/>
 ${Array.from(groups.values()).reverse().map(r=>{const ly=copperLayer(r.layer);return `<path class="wire${defaultLayer(ly)?'':' off'}" data-layer="${ly}" d="${r.pts.join('')}" stroke-width="${r.width}"/>`}).join('')}
 <g data-layer="pads">${pkg.boxes}${(b?.pads||[]).map(p=>`<rect data-net="${esc(p.net)}" x="${p.x-p.w/2}" y="${p.y-p.h/2}" width="${p.w}" height="${p.h}" rx="${p.shape==='rect'?.08:Math.min(p.w,p.h)/2}" fill="#ebad70" stroke="#ffdc9d" stroke-width=".08"/>`).join('')}${pkg.labels}</g>
 <g data-layer="vias">${(b?.vias||[]).map(p=>`<circle data-net="${esc(p.net)}" cx="${p.x}" cy="${p.y}" r="${(p.dia+p.drill)/4}" fill="#07120d" stroke="#f0b27a" stroke-width="${(p.dia-p.drill)/2}"/>`).join('')}</g>
 <g class="hl"></g>
 ${b?.demo?'<text x="2" y="4" fill="#9fb3a9" font-size="2">PLACEHOLDER BOARD</text>':''}
 <g data-layer="markers">${(b?.failure_markers||[]).map((p,i)=>`<g transform="translate(${p.x} ${p.y})" class="marker" data-mark="${i}" ${large?'tabindex="0" role="button" '+label(p.msg_key):''}><circle r="3.2" fill="transparent" stroke="transparent" stroke-width="23" vector-effect="non-scaling-stroke"/><circle r="2.4" class="pulse" fill="#ff4d5e33" stroke="#ff4d5e" stroke-width=".23"/><circle r="1.1" fill="#571d22" stroke="#ff4d5e" stroke-width=".25"/><path d="M-.4 -.4L.4 .4M-.4 .4L.4 -.4" stroke="#fff" stroke-width=".18"/></g>`).join('')}</g></svg>`
}
function viewer(){
 boardList=D.boards;
 return `<section class="viewer" id="viewer"><aside class="panel library"><input type="search" id="boardSearch" data-i18n-attr="placeholder:searchB" aria-label="${t('searchB')}" placeholder="${t('searchB')}" value="${esc(boardTerm)}"><div id="boards"></div></aside>
 <div class="panel stage"><div class="layers">${['front','inner','back','vias','pads','outline','markers'].map((v,i)=>`<button aria-pressed="${defaultLayer(v)}" data-show="${v}">${i===0?'F.Cu':i===2?'B.Cu':T(v)}</button>`).join('')}</div>
 <div id="canvas"></div><div id="netTip" role="status" hidden></div>
 <div class="toolbar"><select id="net" ${label('network')}></select>${['fit','plus','minus','full'].map(k=>`<button data-action="${k}" ${label(k)} data-tip="${t(k)}">${icon(k)}</button>`).join('')}</div>
 ${T('viewerTip','p')}</div><div id="boardStats"></div></section>`
}
let thumbObserver;
function boardRows(){
 thumbObserver?.disconnect();
 const list=boardList.filter(b=>((b?.name||'')+' '+(b?.id||'')+' '+(b?.source||'')).toLowerCase().includes(boardTerm.toLowerCase()));
 const itemChip=b=>{
  if(b?.demo)return chip('ph');
  const jv=b?.stats?.joint_pass?.value;
  return chip(typeof jv==='number'?(jv?'pass':'fail'):'review');
 };
 $('#boards').innerHTML=list.map(b=>`<a class="boardItem" href="#board=${b.id}" data-board="${b.id}" aria-current="${b.id===selected}"><span class="thumb"></span><span>${esc(b.name||b.id||'—')}<small>${b.demo?t('demo'):'D4 · v0.2.2'}</small></span>${itemChip(b)}</a>`).join('')||T('none','p','empty');
 const io=thumbObserver=new IntersectionObserver(es=>es.forEach(e=>{if(e.isIntersecting){const x=e.target;$('.thumb',x).innerHTML=boardSVG(list.find(b=>b.id===x.dataset.board));io.unobserve(x)}}),{root:$('#boards'),rootMargin:'100px'});
 $$('.boardItem').forEach(x=>io.observe(x))
}
function boardStats(b){
 if(!b)return '<span class="num">—</span>';
 if(b.demo)return chip('ph');
 const s=b.stats||{},rv=b.v030_reeval;
 const sizeOk=Array.isArray(b.size_mm)&&b.size_mm.length===2&&b.size_mm.every(isNum);
 const sha=typeof b.sha256==='string'&&b.sha256?b.sha256:null;
 const rules=Array.isArray(s.rules)?s.rules:[];
 const hasDrill=Boolean(s.min_drill_mm&&isNum(s.min_drill_mm.value));
 const hasLen=Boolean(s.track_len_mm&&isNum(s.track_len_mm.value));
 const efdpChip=s.efdp_status==='ok'?'pass':(['fail','outside','review'].includes(s.efdp_status)?s.efdp_status:'review');
 const rvValid=Boolean(rv&&typeof rv.joint_passed==='boolean');
 const cards=[
 ['dimensions',sizeOk?b.size_mm.map(n=>metric(real(n))).join(' × '):'<span class="num">—</span>',(sizeOk?'mm · ':'')+(Number.isInteger(b.layers)?metric(real(b.layers))+'L':'—')],
 ['origin',link(b.source,'D4')+(sha?copy(sha):''),sha?'SHA-256 · '+sha.slice(0,7)+'…':'—'],
 ['connect',metric(s.nets)+' / '+metric(s.unconnected),'NET / '+t('unconnected')],
 ['violations',metric(s.drc_violations),raw('D4')],
 ['electric',typeof s.electrical==='boolean'?chip(s.electrical?'pass':'fail'):chip('review'),rules.filter(k=>typeof k==='string'&&k.startsWith('E')).join(' · ')||raw('D4','evidence')],
 ['tier',s.fab_tier?T(s.fab_tier):'<span class="num">—</span>',T('minDrill')+' '+metric(s.min_drill_mm)+(hasDrill?' mm':'')],
 ['cost',metric(s.bom_cost_usd),T('frozen')],['vias',metric(s.via_count),T('length')+' '+metric(s.track_len_mm)+(hasLen?' mm':'')],
 ['histVerdict',metric(s.joint_pass),T('v4ElecFailAfterPass')+' '+chip(efdpChip)],
 ['v030Reeval',rvValid?chip(rv.joint_passed?'pass':'fail'):`<span class="num">—</span> ${chip('review')}`,rvValid&&Array.isArray(rv.failed_rules)&&rv.failed_rules.length?rv.failed_rules.join(' · '):raw('D4','evidence')]
 ];
 return `<div class="row"><b>${esc(b.name||b.id||'—')}</b>${raw('D4','evidence')}</div><div class="stats">${cards.map(([k,v,m])=>`<div class="panel">${T(k,'div','cap')}<strong>${v}</strong><div class="hint">${m}</div></div>`).join('')}</div>`
}
function position(){
 const [w,h]=Array.isArray(active?.size_mm)&&active.size_mm.length===2&&active.size_mm.every(isNum)?active.size_mm:[62,44];
 const sw=(w+6)/zoom,sh=(h+6)/zoom;
 cx=Math.max(0,Math.min(w,cx));cy=Math.max(0,Math.min(h,cy));
 $('#canvas svg').setAttribute('viewBox',[cx-sw/2,cy-sh/2,sw,sh].join(' '))
}
function fitBoard(){
 zoom=1;
 const sz=Array.isArray(active?.size_mm)&&active.size_mm.length===2&&active.size_mm.every(isNum)?active.size_mm:[62,44];
 [cx,cy]=sz.map(n=>n/2);
 position()
}
function visible(layer){return $('[data-show="'+layer+'"]').getAttribute('aria-pressed')==='true'}
let lastHighlight;
function refreshLayers(){
 lastHighlight=null;
 $$('#canvas [data-layer]').forEach(x=>x.classList.toggle('off',!visible(x.dataset.layer)));
 highlight(selNet)
}
function highlight(net,mark){
 const g=$('#canvas svg');
 if(lastHighlight?.g===g&&lastHighlight.net===net&&lastHighlight.mark===mark)return;
 lastHighlight={g,net,mark};
 g.classList.toggle('selectedNet',!!net);
 $$('#canvas [data-net]').forEach(x=>x.classList.toggle('hot',x.dataset.net===net));
 $('.hl',g).innerHTML=net?active.tracks.filter(r=>r.net===net&&visible(copperLayer(r.layer))).map(r=>`<path class="wire" d="${pathD(r.pts)}" stroke="#aeffd0" stroke-width="${r.width+.15}"/>`).join(''):'';
 const tip=$('#netTip');tip.hidden=!net&&!mark;tip.textContent=mark?mark.type+' · '+t(mark.msg_key)+' · '+t('location'):net
}
function selectBoard(id){
 active=boardList.find(b=>b.id===id)||boardList[0];selected=active.id;selNet='';pointerMap.clear();
 $$('.boardItem').forEach(r=>r.setAttribute('aria-current',r.dataset.board===selected));
 $('#canvas').innerHTML=boardSVG(active,true);$('#boardStats').innerHTML=boardStats(active);
 $('#net').innerHTML=`<option value="">${t('network')}</option>`+(active.nets||[]).map(n=>`<option>${esc(n)}</option>`).join('');
 fitBoard();refreshLayers();enhance($('#boardStats'));
 const chosen=$('.boardItem[aria-current=true]');
 if(chosen){const list=$('#boards');if(innerWidth>960)list.scrollTop=chosen.offsetTop-list.offsetTop-6;else list.scrollLeft=chosen.offsetLeft-list.offsetLeft-6}
}
function initViewer(){
 const canvas=$('#canvas'),stage=$('.stage');
 document.onfullscreenchange=()=>{if(!document.fullscreenElement)$('[data-action=full]').focus({preventScroll:true})};
 selected=location.hash.startsWith('#board=')?location.hash.slice(7):selected;
 boardRows();selectBoard(selected);
 $('#boardSearch').oninput=e=>{boardTerm=e.target.value;boardRows()};
 $('#net').onchange=e=>highlight(selNet=e.target.value);
 const pt=e=>new DOMPoint(e.clientX,e.clientY).matrixTransform($('#canvas svg').getScreenCTM().inverse());
 function magnify(f,p={x:cx,y:cy}){
  const z=Math.min(14,Math.max(.65,zoom*f));cx=p.x+(cx-p.x)*zoom/z;cy=p.y+(cy-p.y)*zoom/z;zoom=z;position()
 }
 function probe(e,pin=false){
  const mark=e.target.closest('[data-mark]');
  const marker=mark&&active.failure_markers[+mark.dataset.mark];
  let net=marker?marker.type:e.target.dataset.net;
  if(!net){
   const {x,y}=pt(e);let best=Infinity;
   for(const tr of active.tracks){
    if(!visible(copperLayer(tr.layer)))continue;
    for(let i=1;i<tr.pts.length;i++){
     const [a,b]=tr.pts[i-1],[c,d]=tr.pts[i],u=c-a,v=d-b;
     const f=Math.max(0,Math.min(1,((x-a)*u+(y-b)*v)/(u*u+v*v||1)));
     const dist=Math.hypot(x-a-f*u,y-b-f*v);
     if(dist<best&&dist<tr.width/2+.52/zoom){net=tr.net;best=dist}
    }
   }
  }
  if(pin)$('#net').value=selNet=net||'';
  highlight(net||selNet,marker)
 }
 stage.onclick=e=>{
  const b=e.target.closest('button');if(!b)return;
  if(b.dataset.show){b.setAttribute('aria-pressed',b.getAttribute('aria-pressed')!=='true');refreshLayers();return}
  switch(b.dataset.action){
   case 'plus':magnify(1.35);break;
   case 'minus':magnify(1/1.35);break;
   case 'fit':fitBoard();break;
   case 'full':
    if(document.fullscreenElement)document.exitFullscreen();
    else if(stage.requestFullscreen)stage.requestFullscreen().catch(()=>stage.classList.toggle('expanded'));
    else stage.classList.toggle('expanded')
  }
 };
 canvas.onwheel=e=>{e.preventDefault();magnify(Math.exp(-e.deltaY*.002),pt(e))};
 canvas.ondblclick=fitBoard;
 canvas.onpointerdown=e=>{if(!e.target.closest('svg'))return;dragged=false;pointerMap.set(e.pointerId,e);canvas.setPointerCapture(e.pointerId)};
 const dist=()=>{const [a,b]=pointerMap.values();return Math.hypot(a.clientX-b.clientX,a.clientY-b.clientY)};
 canvas.onpointermove=e=>{
  const prev=pointerMap.get(e.pointerId);
  if(!prev){if(e.pointerType==='mouse'&&!selNet)probe(e);return}
  if(pointerMap.size===2){let d=dist();pointerMap.set(e.pointerId,e);if(d)magnify(dist()/d);dragged=true;return}
  if(!dragged&&Math.hypot(e.clientX-prev.clientX,e.clientY-prev.clientY)<3)return;
  dragged=true;const p=pt(prev),q=pt(e);cx+=p.x-q.x;cy+=p.y-q.y;position();pointerMap.set(e.pointerId,e)
 };
 canvas.onpointerup=e=>{if(!dragged&&pointerMap.has(e.pointerId))probe(pointerMap.get(e.pointerId),true);pointerMap.delete(e.pointerId)};
 canvas.onpointercancel=e=>pointerMap.delete(e.pointerId);
 canvas.onpointerleave=e=>{if(e.pointerType==='mouse'&&!dragged&&!selNet)highlight(selNet)};
 canvas.onkeydown=e=>{
  if(['Enter',' '].includes(e.key)&&e.target.closest('[data-mark]')){e.preventDefault();probe(e,true);return}
  if(e.key.startsWith('Arrow')){e.preventDefault();cx+=3/zoom*((e.key==='ArrowRight')-(e.key==='ArrowLeft'));cy+=3/zoom*((e.key==='ArrowDown')-(e.key==='ArrowUp'));position()}
  if(e.key==='+'||e.key==='-')magnify(e.key==='+'?1.3:1/1.3);
  if(e.key==='0')fitBoard()
 };
 document.onkeydown=e=>{if(e.key==='Escape'){if(stage.classList.contains('expanded'))$('[data-action=full]').focus();stage.classList.remove('expanded');$('#net').value=selNet='';highlight('')}}
}
