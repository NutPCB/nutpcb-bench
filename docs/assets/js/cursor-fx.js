'use strict';
// Paint a bounded patch around the pointer. All coordinates below are CSS pixels.
function cursorFX(){
 const canvas=$('#fx');
 let ctx;
 const off=matchMedia('(hover:none),(pointer:coarse),(prefers-reduced-motion:reduce),(max-width:719px)');
 const size=512, radius=size/2, limit=210, lifetime=520;
 let frameId=0, point=null, path=[], stamp=0, dirty=false;
 function reset(){
  cancelAnimationFrame(frameId);frameId=0;path=[];point=null;
  canvas.hidden=true;
 }
 function resize(){
  reset();
  if(off.matches)return;
  ctx??=canvas.getContext('2d');
  const ratio=Math.min(devicePixelRatio,1.25);
  canvas.width=canvas.height=Math.round(size*ratio);
  ctx.setTransform(ratio,0,0,ratio,0,0);
  ctx.lineJoin=ctx.lineCap='round';
 }
 function via(p,r,hot){
  const glow=ctx.createRadialGradient(p.x,p.y,r,p.x,p.y,r*3);
  glow.addColorStop(0,hot?'#ffb561ac':'#ff882d66');glow.addColorStop(1,'#ed853000');
  ctx.fillStyle=glow;ctx.fillRect(p.x-3*r,p.y-3*r,6*r,6*r);
  ctx.beginPath();ctx.arc(p.x,p.y,r,0,Math.PI*2);
  ctx.fillStyle='#311d13';ctx.fill();ctx.strokeStyle=hot?'#ffe4a5':'#ffad67';
  ctx.lineWidth=2.4;ctx.stroke();
  if(hot){ctx.beginPath();ctx.arc(p.x,p.y,2,0,Math.PI*2);ctx.fillStyle='#ffcb72';ctx.fill()}
 }
 const distance=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y);
 function draw(now){
  frameId=0;
  const age=Math.max(0,now-stamp);
  if(!point||age>=lifetime){reset();return}
  const fade=Math.min(1,(lifetime-age)/370);
  canvas.style.opacity=fade;
  // A stationary trail fades on the compositor without repainting the canvas.
  if(dirty){
   dirty=false;
   const x=Math.round(point.x)-radius,y=Math.round(point.y)-radius;
   canvas.style.transform='translate3d('+x+'px,'+y+'px,0)';
   ctx.clearRect(0,0,size,size);
   ctx.save();ctx.translate(-x,-y);
   let length=0;
   for(let i=path.length-1;i>=0;i--){
    const a=path[i],b=path[i+1]||point;
    length+=distance(a,b);
    if(length>limit||now-a.time>430){path.splice(0,i+1);break}
    const dx=b.x-a.x,dy=b.y-a.y,k=Math.min(Math.abs(dx),Math.abs(dy));
    ctx.beginPath();ctx.moveTo(a.x,a.y);
    ctx.lineTo(b.x-Math.sign(dx)*k,b.y-Math.sign(dy)*k);
    ctx.lineTo(b.x,b.y);
    ctx.globalAlpha=Math.min(1,(limit-length)/80,(450-now+a.time)/200);
    ctx.strokeStyle='#ff8e334d';ctx.lineWidth=7;ctx.stroke();
    ctx.strokeStyle='#ff994b';ctx.lineWidth=3;ctx.stroke();
    ctx.strokeStyle='#ffdb9b';ctx.lineWidth=1;ctx.stroke();
    if(a.via&&distance(a,point)>14)via(a,4,false);
   }
   ctx.globalAlpha=1;via(point,5.5,true);ctx.restore();
   canvas.hidden=false;
  }
  frameId=requestAnimationFrame(draw);
 }
 let segment=0;
 document.addEventListener('pointermove',e=>{
  if(!ctx||off.matches||document.hidden||e.pointerType!=='mouse')return;
  if(e.target.closest('.stage, #preview')){reset();return}
  dirty=true;stamp=performance.now();
  point={x:e.clientX,y:e.clientY,time:stamp};
  const last=path.at(-1);
  if(!last||distance(last,point)>limit){path=[];segment=0}
  if(!path.length||distance(last,point)>=26){
   point.via=segment++%2===0;
   path.push(point);
   if(path.length>10)path.shift();
  }
  if(!frameId)frameId=requestAnimationFrame(draw);
 },{passive:true});
 document.documentElement.addEventListener('pointerleave',reset);
 document.addEventListener('visibilitychange',reset);
 addEventListener('blur',reset);addEventListener('resize',resize);
 off.addEventListener('change',resize);resize();
}
function progress(){
 const y=scrollY/(document.documentElement.scrollHeight-innerHeight||1);
 document.documentElement.style.setProperty('--progress',100*y+'%')
}
addEventListener('scroll',progress,{passive:true});
