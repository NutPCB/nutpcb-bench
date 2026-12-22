'use strict';
// Accessible PCB image lightbox: wheel / +/- buttons / double-click / double-tap / drag / 2-finger pinch zoom.
// CSP-safe: updates CSS custom properties via style.setProperty only, zero inline HTML styles or handlers.
(function(){
 const MIN_SCALE=1, MAX_SCALE=5, STEP=0.5;
 let root=null, stage=null, imgEl=null, titleEl=null, capEl=null, pctEl=null, lastFocus=null;
 let scale=1, tx=0, ty=0;
 let drag=null, pinch=null, lastTap=0;

 const labelOf=k=>typeof t==='function'?t(k):k;

 function clampPan(){
  if(!stage||!imgEl||scale<=1){tx=0;ty=0;return;}
  const rect=stage.getBoundingClientRect();
  const maxX=Math.max(0,(rect.width*(scale-1))/2);
  const maxY=Math.max(0,(rect.height*(scale-1))/2);
  tx=Math.max(-maxX,Math.min(maxX,tx));
  ty=Math.max(-maxY,Math.min(maxY,ty));
 }

 function apply(){
  if(!stage||!pctEl)return;
  scale=Math.max(MIN_SCALE,Math.min(MAX_SCALE,scale));
  clampPan();
  stage.style.setProperty('--lb-scale',scale.toFixed(3));
  stage.style.setProperty('--lb-x',tx.toFixed(1)+'px');
  stage.style.setProperty('--lb-y',ty.toFixed(1)+'px');
  stage.classList.toggle('is-zoomed',scale>1.01);
  pctEl.textContent=Math.round(scale*100)+'%';
 }

 function resetView(){scale=1;tx=0;ty=0;apply();}

 function zoomBy(delta,cx,cy){
  const prev=scale;
  const next=Math.max(MIN_SCALE,Math.min(MAX_SCALE,Number((scale+delta).toFixed(2))));
  if(next===prev)return;
  if(cx!=null&&cy!=null&&stage){
   const r=stage.getBoundingClientRect();
   const dx=cx-(r.left+r.width/2);
   const dy=cy-(r.top+r.height/2);
   const ratio=next/prev;
   tx=tx*ratio+dx*(1-ratio);
   ty=ty*ratio+dy*(1-ratio);
  }
  scale=next;
  apply();
 }

 function toggleZoomAt(cx,cy){
  if(scale>1.05){resetView();}
  else{zoomBy(1.4,cx,cy);}
 }

 function dist(t1,t2){return Math.hypot(t2.clientX-t1.clientX,t2.clientY-t1.clientY);}

 function ensure(){
  if(root)return root;
  root=document.createElement('div');
  root.id='pcb-lightbox';
  root.className='lb';
  root.setAttribute('role','dialog');
  root.setAttribute('aria-modal','true');
  root.setAttribute('aria-labelledby','lb-title');
  root.hidden=true;
  root.innerHTML=`<div class="lb-backdrop" data-lb-close="1"></div>
   <div class="lb-dialog" role="document">
    <div class="lb-bar">
     <div class="lb-info"><b id="lb-title"></b><small id="lb-cap"></small></div>
     <div class="lb-controls">
      <button type="button" class="lb-btn" data-lb-act="out" aria-label="${esc(labelOf('lbZoomOut'))}">−</button>
      <span class="lb-pct" id="lb-pct">100%</span>
      <button type="button" class="lb-btn" data-lb-act="in" aria-label="${esc(labelOf('lbZoomIn'))}">+</button>
      <button type="button" class="lb-btn lb-reset" data-lb-act="reset">${esc(labelOf('lbReset'))}</button>
      <button type="button" class="lb-btn lb-close" data-lb-close="1" aria-label="${esc(labelOf('lbClose'))}">×</button>
     </div>
    </div>
    <div class="lb-stage" id="lb-stage">
     <img id="lb-img" alt="" draggable="false">
    </div>
    <p class="lb-hint" id="lb-hint"></p>
   </div>`;
  document.body.appendChild(root);
  stage=root.querySelector('#lb-stage');
  imgEl=root.querySelector('#lb-img');
  titleEl=root.querySelector('#lb-title');
  capEl=root.querySelector('#lb-cap');
  pctEl=root.querySelector('#lb-pct');

  root.addEventListener('click',e=>{
   if(e.target.closest('[data-lb-close]')){closePcbLightbox();return;}
   const act=e.target.closest('[data-lb-act]')?.dataset.lbAct;
   if(act==='in')zoomBy(STEP);
   else if(act==='out')zoomBy(-STEP);
   else if(act==='reset')resetView();
  });

  stage.addEventListener('dblclick',e=>{e.preventDefault();toggleZoomAt(e.clientX,e.clientY);});

  stage.addEventListener('wheel',e=>{
   e.preventDefault();
   zoomBy(e.deltaY<0?STEP:-STEP,e.clientX,e.clientY);
  },{passive:false});

  stage.addEventListener('pointerdown',e=>{
   if(e.pointerType==='touch')return;
   if(scale<=1.01)return;
   drag={id:e.pointerId,x:e.clientX,y:e.clientY,tx,ty};
   stage.setPointerCapture?.(e.pointerId);
   stage.classList.add('is-dragging');
  });
  stage.addEventListener('pointermove',e=>{
   if(!drag||drag.id!==e.pointerId)return;
   tx=drag.tx+(e.clientX-drag.x);
   ty=drag.ty+(e.clientY-drag.y);
   apply();
  });
  const endDrag=()=>{drag=null;stage.classList.remove('is-dragging');};
  stage.addEventListener('pointerup',endDrag);
  stage.addEventListener('pointercancel',endDrag);

  stage.addEventListener('touchstart',e=>{
   if(e.touches.length===2){
    drag=null;
    pinch={d:dist(e.touches[0],e.touches[1]),scale,tx,ty};
   }else if(e.touches.length===1){
    const now=Date.now();
    if(now-lastTap<300){
     e.preventDefault();
     toggleZoomAt(e.touches[0].clientX,e.touches[0].clientY);
     lastTap=0;
     return;
    }
    lastTap=now;
    if(scale>1.01){
     drag={id:'touch',x:e.touches[0].clientX,y:e.touches[0].clientY,tx,ty};
    }
   }
  },{passive:false});

  stage.addEventListener('touchmove',e=>{
   if(pinch&&e.touches.length===2){
    e.preventDefault();
    const d=dist(e.touches[0],e.touches[1]);
    if(pinch.d>0){
     const midX=(e.touches[0].clientX+e.touches[1].clientX)/2;
     const midY=(e.touches[0].clientY+e.touches[1].clientY)/2;
     const r=stage.getBoundingClientRect();
     const dx=midX-(r.left+r.width/2);
     const dy=midY-(r.top+r.height/2);
     const next=Math.max(MIN_SCALE,Math.min(MAX_SCALE,pinch.scale*(d/pinch.d)));
     const ratio=next/pinch.scale;
     scale=next;
     tx=pinch.tx*ratio+dx*(1-ratio);
     ty=pinch.ty*ratio+dy*(1-ratio);
     apply();
    }
   }else if(drag&&drag.id==='touch'&&e.touches.length===1){
    e.preventDefault();
    tx=drag.tx+(e.touches[0].clientX-drag.x);
    ty=drag.ty+(e.touches[0].clientY-drag.y);
    apply();
   }
  },{passive:false});

  stage.addEventListener('touchend',e=>{
   if(e.touches.length<2)pinch=null;
   if(e.touches.length===0)drag=null;
  });

  return root;
 }

 function openPcbLightbox({src,alt='',title='',caption=''}){
  if(!src)return;
  ensure();
  lastFocus=document.activeElement;
  imgEl.src=src;
  imgEl.alt=alt||title;
  titleEl.textContent=title||alt;
  capEl.textContent=caption||'';
  capEl.hidden=!caption;
  const hint=root.querySelector('#lb-hint');
  if(hint)hint.textContent=labelOf('lbHint');
  const inBtn=root.querySelector('[data-lb-act="in"]');
  const outBtn=root.querySelector('[data-lb-act="out"]');
  const rstBtn=root.querySelector('[data-lb-act="reset"]');
  const clsBtn=root.querySelector('.lb-close');
  if(inBtn)inBtn.setAttribute('aria-label',labelOf('lbZoomIn'));
  if(outBtn)outBtn.setAttribute('aria-label',labelOf('lbZoomOut'));
  if(rstBtn)rstBtn.textContent=labelOf('lbReset');
  if(clsBtn)clsBtn.setAttribute('aria-label',labelOf('lbClose'));
  resetView();
  root.hidden=false;
  document.body.classList.add('lb-open');
  clsBtn?.focus({preventScroll:true});
 }

 function closePcbLightbox(){
  if(!root||root.hidden)return;
  root.hidden=true;
  document.body.classList.remove('lb-open');
  imgEl.removeAttribute('src');
  if(lastFocus&&typeof lastFocus.focus==='function'){lastFocus.focus({preventScroll:true});lastFocus=null;}
 }

 document.addEventListener('click',e=>{
  const trig=e.target.closest?.('[data-lightbox-src]');
  if(!trig)return;
  e.preventDefault();
  e.stopPropagation();
  openPcbLightbox({
   src:trig.dataset.lightboxSrc,
   alt:trig.dataset.lightboxAlt||'',
   title:trig.dataset.lightboxTitle||'',
   caption:trig.dataset.lightboxCaption||''
  });
 });

 document.addEventListener('keydown',e=>{
  if(!root||root.hidden)return;
  if(e.key==='Escape'){e.stopImmediatePropagation();closePcbLightbox();return;}
  if(e.key==='+'||e.key==='='){e.preventDefault();zoomBy(STEP);return;}
  if(e.key==='-'||e.key==='_'){e.preventDefault();zoomBy(-STEP);return;}
  if(e.key==='0'){e.preventDefault();resetView();return;}
  if(e.key==='Tab'){
   const focusables=Array.from(root.querySelectorAll('button:not([disabled])'));
   if(!focusables.length)return;
   if(e.shiftKey&&document.activeElement===focusables[0]){e.preventDefault();focusables[focusables.length-1].focus();}
   else if(!e.shiftKey&&document.activeElement===focusables[focusables.length-1]){e.preventDefault();focusables[0].focus();}
  }
 });

 window.openPcbLightbox=openPcbLightbox;
 window.closePcbLightbox=closePcbLightbox;
})();
