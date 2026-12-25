'use strict';
const $=(q,el=document)=>el.querySelector(q), $$=(q,el=document)=>Array.from(el.querySelectorAll(q));
const esc=s=>String(s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const page=document.body.dataset.page, cfg=window.OPB_CONFIG;
const navKeys=['challenges','leaderboard','reproduce'];
let lang='zh';
function language(){
 let saved;try{saved=localStorage.getItem('opb.lang')}catch(e){}
 const q=new URLSearchParams(location.search).get('lang');
 const locale=typeof navigator==='undefined'?[]:(navigator.languages?.length?navigator.languages:[navigator.language]);
 const supported=locale.map(l=>String(l).toLowerCase().split('-')[0]).find(l=>['zh','en'].includes(l));
 lang=[q,saved,supported,'en'].find(l=>['zh','en'].includes(l));
 if(q&&['zh','en'].includes(q)){try{localStorage.setItem('opb.lang',q)}catch(e){}}
}
language();
function t(k){
 const d=window['OPB_'+lang];
 if(Object.hasOwnProperty.call(d,k))return d[k];
 console.warn('Missing translation',k);return (lang==='zh'?OPB_en:OPB_zh)[k]||k;
}
const T=(k,tag='span',c='')=>`<${tag} class="${c}" data-i18n="${k}">${esc(t(k))}</${tag}>`;
const label=k=>`data-i18n-attr="aria-label:${k}" aria-label="${esc(t(k))}"`;
function langURL(href){
 if(!href||/^(?:[a-z][a-z0-9+.-]*:|\/\/|#)/i.test(href))return href;
 const u=new URL(href,location.href);
 if(u.origin!==location.origin||!/\.html?$/i.test(u.pathname))return href;
 u.searchParams.set('lang',lang);
 return u.pathname.split('/').pop()+u.search+u.hash;
}
function localizeLinks(){$$('a[href]').forEach(a=>{const h=a.getAttribute('href');const n=langURL(h);if(n!==h)a.setAttribute('href',n)})}
function translate(){
 document.documentElement.lang=lang==='zh'?'zh-CN':'en';
 const titleKey=({index:'homeQuestion',leaderboard:'publicBoardTitle',challenges:'navBank',changelog:'navHistory',reproduce:'navMethods',task:'taskTitle'})[page]||page;
 document.title=t(titleKey)+(lang==='zh'?' · NutPCB · 板栗':' · NutPCB');
 $('meta[property="og:title"]').content=document.title;
 for(const m of $$('meta[name="description"],meta[property="og:description"]'))m.content=t(page+'Desc');
 $$('[data-i18n]').forEach(e=>e.textContent=t(e.dataset.i18n));
 $$('[data-i18n-attr]').forEach(e=>{let [a,k]=e.dataset.i18nAttr.split(':');e.setAttribute(a,t(k))});
 localizeLinks();
}
function setLang(l){
 lang=l;try{localStorage.setItem('opb.lang',l)}catch(e){}
 const u=new URL(location.href);u.searchParams.set('lang',l);
 try{history.replaceState(null,'',u)}catch(e){}
 render(); $('[data-lang="'+l+'"]').focus({preventScroll:true});
}
