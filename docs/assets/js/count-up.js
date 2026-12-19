const reduce=matchMedia('(prefers-reduced-motion: reduce)');
const num=(n,p=0)=>Number(n).toFixed(p);
const isRange=m=>m.lo!=null&&m.hi!=null;
const lower=m=>m.lo??m.value, upper=m=>m.hi??m.value;
const real=(v,u='count',n=null)=>({value:v,unit:u,n,lo:null,hi:null,placeholder:false});
function metric(m,opt=''){
 if(!m)return '<span class="num">—</span>';
 const u=m.unit,range=isRange(m), pct=u==='percent',sec=u==='seconds',money=u==='usd';
 if(m.placeholder)return opt==='status'?chip('pending'):'<span class="num" title="'+t('pending')+'">—</span>';
 if(lower(m)==null)return opt==='dash'?'<span class="num">—</span>':'<span class="num" title="'+t('na')+'">N/A</span>';
 const part=v=>{
  const precision=money?(v>0&&v<1?3:4):sec?Number.isInteger(v)?0:2:pct?Number.isInteger(v)?0:2:Math.min(3,(String(v).split('.')[1]||'').length);
  return `<span data-num="${v}" data-p="${precision}">${num(v,precision)}</span>`
 };
 return `<span class="num">${money?'$':''}${range?'['+part(m.lo)+', '+part(m.hi)+']':part(m.value)}${pct?'%':sec?' s':opt==='ratio'&&m.n!=null?'/'+m.n:''}</span>`
}
function bar(m,c=''){
 return m.placeholder||lower(m)==null?'':`<span class="bar ${c}" data-low="${lower(m)}" data-high="${upper(m)}"><i></i></span>`
}
let observer,seen=new Set();
function enhance(el=document){
 $$('.bar',el).forEach(x=>{x.style.setProperty('--low',x.dataset.low+'%');x.style.setProperty('--high',x.dataset.high+'%')});
 $$('[data-heat]',el).forEach(x=>x.style.setProperty('--heat',x.dataset.heat));
 if(!observer)observer=new IntersectionObserver(entries=>entries.forEach(e=>{
  if(!e.isIntersecting)return;
  const x=e.target;observer.unobserve(x);
  if(!x.dataset.num){x.classList.add('shown');return}
  const val=+x.dataset.num,k=x.dataset.countkey;
  if(reduce.matches||seen.has(k)||!val)return;
  seen.add(k);const start=performance.now();
  function step(now){
   const t=reduce.matches||document.hidden?1:Math.min(1,(now-start)/900);
   x.textContent=num(val*(1-(1-t)**3),+x.dataset.p);
   if(t<1&&x.isConnected)requestAnimationFrame(step)
  }requestAnimationFrame(step)
 }),{threshold:0.03});
 $$('[data-num]',el).forEach((x,i)=>{x.dataset.countkey=[page,el.id,i,x.dataset.num].join('-');observer.observe(x)});
 $$('section:not(.hero),.cards>.panel',el).forEach(x=>{
  if(x.classList.contains('shown')||reduce.matches)return;
  x.classList.add('reveal');x.style.setProperty('--delay',(Array.from(x.parentNode.children).indexOf(x)%5)*60+'ms');observer.observe(x);
 });
}
