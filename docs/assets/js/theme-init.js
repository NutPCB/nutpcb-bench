'use strict';
// Synchronous theme bootstrap (strict CSP safe, loaded in <head> before paint).
// Priority: saved manual choice (localStorage opb.theme) -> system prefers-color-scheme -> light fallback.
(function(){
 var KEY='opb.theme';
 function valid(v){return v==='light'||v==='dark';}
 function readSaved(){
  try{var v=localStorage.getItem(KEY);return valid(v)?v:null;}catch(e){return null;}
 }
 function systemTheme(){
  try{
   if(typeof window.matchMedia!=='function')return 'light';
   return window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';
  }catch(e){return 'light';}
 }
 function applyTheme(theme){
  var next=valid(theme)?theme:'light';
  document.documentElement.dataset.theme=next;
  document.documentElement.style.colorScheme=next;
  var meta=document.querySelector('meta[name="theme-color"]');
  if(meta)meta.content=next==='dark'?'#121614':'#F6F7F4';
  document.querySelectorAll('.hero-render').forEach(function(img){
   img.src='assets/img/hero-board-'+next+'.svg';
  });
  document.querySelectorAll('[data-theme-set]').forEach(function(b){
   b.setAttribute('aria-pressed',String(b.dataset.themeSet===next));
  });
  if(typeof window.pcbBackground==='function')window.pcbBackground();
 }
 function setTheme(theme){
  var next=valid(theme)?theme:'light';
  try{localStorage.setItem(KEY,next);}catch(e){}
  applyTheme(next);
 }
 window.opbTheme=function(){
  return valid(document.documentElement.dataset.theme)?document.documentElement.dataset.theme:'light';
 };
 window.opbSetTheme=setTheme;
 window.opbApplyTheme=applyTheme;

 var initial=readSaved()||systemTheme();
 applyTheme(initial);

 try{
  if(typeof window.matchMedia==='function'){
   var mq=window.matchMedia('(prefers-color-scheme: dark)');
   var onChange=function(e){if(!readSaved())applyTheme(e.matches?'dark':'light');};
   if(typeof mq.addEventListener==='function')mq.addEventListener('change',onChange);
   else if(typeof mq.addListener==='function')mq.addListener(onChange);
  }
 }catch(e){}
})();
