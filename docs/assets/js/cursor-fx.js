function cursorFX(){
 const can=$('#fx'),ctx=can.getContext('2d');
 const off=matchMedia('(hover:none),(pointer:coarse),(prefers-reduced-motion:reduce),(max-width:719px)');
 let x=-900,y=-900,a=x,b=y,c=x,d=y,id=0,stamp=0,w,h,rings=[];
 function resize(){
  const q=Math.min(devicePixelRatio,2);w=innerWidth;h=innerHeight;
  can.hidden=off.matches;
  if(can.hidden){cancelAnimationFrame(id);id=0;return}
  can.width=w*q;can.height=h*q;ctx.setTransform(q,0,0,q,0,0);
  can.style.setProperty('--dots','url("data:image/svg+xml,'+encodeURIComponent('<svg xmlns="http://www.w3.org/2000/svg" width="28" height="28"><circle cx="14" cy="14" r="1.2" fill="#39ff88" opacity=".06"/></svg>')+'")');
  start()
 }
 function spot(x,y,r,col){
  const g=ctx.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,col);g.addColorStop(.6,'transparent');
  ctx.fillStyle=g;ctx.fillRect(x-r,y-r,r*2,r*2)
 }
 function start(){if(!id&&!document.hidden&&!off.matches)id=requestAnimationFrame(frame)}
 function frame(n){
  id=0;if(document.hidden||off.matches)return;
  ctx.clearRect(0,0,w,h);
  a+=(x-a)*.14;b+=(y-b)*.14;c+=(x-c)*.08;d+=(y-d)*.08;
  spot(a,b,260,'rgba(57,255,136,.10)');spot(c,d,140,'rgba(217,138,78,.07)');
  const tail=Math.max(0,1-(n-stamp)/120);
  let lines=0;
  for(let i=-5;i<=5;i++)for(let j=-5;j<=5;j++){
   let u=28*(Math.floor(x/28)+i)+14,v=28*(Math.floor(y/28)+j)+14,dist=Math.hypot(u-x,v-y);
   if(dist>140)continue;
   const z=(1-dist/140)**2;
   ctx.beginPath();ctx.arc(u,v,1.2+1.2*z,0,Math.PI*2);ctx.fillStyle='rgba(57,255,136,'+(.49*z)+')';ctx.fill();
   if(dist<90&&lines<24&&tail){
    let dir=(i+j)%2===0?1:0;
    if(Math.hypot(u+28-x,v+28*dir-y)<=90){
     ctx.beginPath();ctx.moveTo(u,v);ctx.lineTo(u+28,v+28*dir);
     ctx.strokeStyle='rgba(57,255,136,'+.35*tail+')';ctx.lineWidth=1;ctx.stroke();lines++;
    }
   }
  }
  rings=rings.filter(o=>n-o.n<400);rings.forEach(o=>{
   const f=(n-o.n)/400;ctx.strokeStyle='rgba(217,138,78,'+(1-f)+')';
   for(const r of [24,21]){ctx.beginPath();ctx.arc(o.x,o.y,r+24*f,0,Math.PI*2);ctx.stroke()}
  });
  if(rings.length||tail||Math.abs(c-x)+Math.abs(d-y)>.2)start()
 }
 document.addEventListener('pointermove',e=>{
  if(off.matches)return;
  x=e.clientX;y=e.clientY;stamp=performance.now();
  if(a<0){a=c=x;b=d=y}
  can.classList.toggle('calm',!!e.target.closest('[data-fx="calm"]'));
  let card=e.target.closest('.panel');
  if(card){let rect=card.getBoundingClientRect();card.style.setProperty('--mx',x-rect.left+'px');card.style.setProperty('--my',y-rect.top+'px')}
  start()
 });
 document.documentElement.addEventListener('pointerleave',()=>{x=y=a=b=c=d=-900;start()});
 document.addEventListener('pointerdown',e=>{if(!off.matches){rings.push({x:e.clientX,y:e.clientY,n:performance.now()});start()}});
 document.addEventListener('visibilitychange',()=>{document.body.classList.toggle('paused',document.hidden);if(document.hidden){cancelAnimationFrame(id);id=0}else start()});
 addEventListener('resize',resize);off.addEventListener('change',resize);resize();
}
function progress(){
 const y=scrollY/(document.documentElement.scrollHeight-innerHeight||1);
 document.documentElement.style.setProperty('--progress',100*y+'%')
}
addEventListener('scroll',progress,{passive:true});
