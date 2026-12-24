'use strict';

function cursorFX(){
 const canvas=$('#fx');
 const context=canvas?.getContext('2d');
 if(!context)return;
 const preference=matchMedia('(hover: hover) and (pointer: fine) and (prefers-reduced-motion: no-preference)');
 const lifespan=240;
 let samples=[],frame=0;

 function resize(){
  const scale=Math.min(devicePixelRatio||1,1.5);
  canvas.width=Math.round(innerWidth*scale);
  canvas.height=Math.round(innerHeight*scale);
  context.setTransform(scale,0,0,scale,0,0);
 }
 function clear(){
  if(frame)cancelAnimationFrame(frame);
  frame=0;
  samples=[];
  canvas.hidden=true;
 }
 function draw(now){
  frame=0;
  samples=samples.filter(point=>now-point.time<lifespan);
  if(!samples.length){clear();return}
  context.clearRect(0,0,innerWidth,innerHeight);
  context.lineWidth=1.5;
  for(let i=1;i<samples.length;i++){
   const [a,b]=[samples[i-1],samples[i]];
   context.strokeStyle=`rgba(167,108,66,${0.27*(1-(now-a.time)/lifespan)})`;
   context.beginPath();
   context.moveTo(a.x,a.y);
   context.lineTo((a.x+b.x)/2,b.y);
   context.lineTo(b.x,b.y);
   context.stroke();
  }
  const tip=samples.at(-1);
  context.strokeStyle=`rgba(167,108,66,${0.34*(1-(now-tip.time)/lifespan)})`;
  context.beginPath();
  context.arc(tip.x,tip.y,3,0,2*Math.PI);
  context.stroke();
  frame=requestAnimationFrame(draw);
 }
 addEventListener('pointermove',event=>{
  if(!preference.matches||event.pointerType!=='mouse'||document.hidden)return;
  const {clientX:x,clientY:y}=event;
  const last=samples.at(-1);
  if(last&&Math.hypot(last.x-x,last.y-y)<3)return;
  if(canvas.hidden){
   resize();
   canvas.hidden=false;
  }
  samples.push({x,y,time:performance.now()});
  if(samples.length>10)samples.shift();
  if(!frame)frame=requestAnimationFrame(draw);
 },{passive:true});
 preference.addEventListener('change',clear);
 document.addEventListener('visibilitychange',clear);
 addEventListener('resize',clear);
}
