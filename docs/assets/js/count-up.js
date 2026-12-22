const reduce=matchMedia('(prefers-reduced-motion: reduce)');
const num=(n,p=0)=>Number(n).toFixed(p);
const isRange=m=>m.lo!=null&&m.hi!=null;
const lower=m=>m.lo??m.value, upper=m=>m.hi??m.value;
const real=(v,u='count',n=null)=>({value:v,unit:u,n,lo:null,hi:null,placeholder:false});
function metric(m,opt=''){
 if(!m)return '<span class="num">—</span>';
 const u=m.unit,range=isRange(m), pct=u==='percent',sec=u==='seconds',money=u==='usd';
 if(m.placeholder)return opt==='status'?chip('pending'):'<span class="num" title="'+t('pending')+'">—</span>';
 if(lower(m)==null)return opt==='dash'||opt==='ratio'||m.n===null?'<span class="num">—</span>':'<span class="num" title="'+t('na')+'">N/A</span>';
 // Preserve discrete observations without interpolating scores during animation.
 if(pct&&m.n>0){
  const fraction=v=>(!range&&m.count!=null?m.count:Math.round(v*m.n/100))+'/'+m.n;
  return '<span class="num">'+(range?'['+fraction(m.lo)+', '+fraction(m.hi)+']':fraction(m.value))+'</span>'
 }
 const part=v=>{
  // Unified site-wide single-pass rounding: USD (<1: 3dp, >=1: 2dp); seconds (int: 0dp, float: 2dp); pct (int: 0dp, float: 2dp).
  const precision=money?(v>0&&v<1?3:2):sec?Number.isInteger(v)?0:2:pct?Number.isInteger(v)?0:2:Math.min(3,(String(v).split('.')[1]||'').length);
  return num(v,precision)
 };
 const tokenGrouped=m.unit==='tokens'&&!range&&Number.isInteger(m.value)?String(m.value).replace(/\B(?=(\d{3})+(?!\d))/g,','):null;
 return `<span class="num">${money?'$':''}${range?'['+part(m.lo)+', '+part(m.hi)+']':(tokenGrouped!=null?tokenGrouped:part(m.value))}${pct?'%':sec?' s':opt==='ratio'&&m.n!=null?'/'+m.n:''}</span>`
}
function bar(m,c=''){
 return m.placeholder||lower(m)==null?'':`<span class="bar ${c}" data-low="${lower(m)}" data-high="${upper(m)}"><i></i></span>`
}
let observer;
function enhance(el=document){
 $$('.bar',el).forEach(x=>{x.style.setProperty('--low',x.dataset.low+'%');x.style.setProperty('--high',x.dataset.high+'%')});
 $$('[data-heat]',el).forEach(x=>x.style.setProperty('--heat',x.dataset.heat));
 if(!observer)observer=new IntersectionObserver(entries=>entries.forEach(e=>{
  if(!e.isIntersecting)return;
  const x=e.target;observer.unobserve(x);
  x.classList.add('shown')
 }),{rootMargin:'80px'});
 $$('section:not(.hero),.cards>.panel',el).forEach(x=>{
  if(x.classList.contains('shown')||reduce.matches)return;
  // First-screen content renders immediately; only below-the-fold blocks animate in on scroll.
  if(x.getBoundingClientRect().top<innerHeight+80){x.classList.add('shown');return}
  x.classList.add('reveal');x.style.setProperty('--delay',(Array.from(x.parentNode.children).indexOf(x)%5)*30+'ms');observer.observe(x);
 });
}
