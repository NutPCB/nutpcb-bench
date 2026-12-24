'use strict';
let checked;
function validateLocal(input){
 const errors=[],groups=[],bool=x=>typeof x==='boolean',valid=x=>bool(x)||x===null;
 function add(name,rows){
  if(!Array.isArray(rows)||!rows.length){errors.push(name);return}
  let hard=0,bad=0,ind=0,pass=0;
  rows.forEach((r,i)=>{
   const at=name+'['+i+']';
   if(!r||typeof r!=='object'){errors.push(at);return}
   const gates=r.gates;
   const fields=['l1_integrity_passed','kicad_raw_drc_passed','l2_fab_rules_passed'];
   if(gates&&fields.some(k=>!bool(gates[k]))){errors.push(at+'.gates');return}
   const h=r.drc_passed,e=r.electrical_passed;
   if(!bool(h)){errors.push(at+'.drc_passed');return}
   if(!valid(e)){errors.push(at+'.electrical_passed');return}
   if((gates&&fields.every(k=>gates[k])!==h)||('joint_passed'in r&&r.joint_passed!==(h&&e))||('efdp_case'in r&&r.efdp_case!==(h&&e===false))){
    errors.push(at+' · '+t('wrong'));return
   }
   if(h){hard++;if(e===null)ind++;else if(e)pass++;else bad++}
  });
  const interval=(a,n)=>!n?real(null,'percent'):!ind?real(a*100/n,'percent',n):{...real(null,'percent',n),lo:a*100/n,hi:(a+ind)*100/n};
  groups.push([name,metric(real(hard)),metric(interval(bad,hard)),metric(interval(pass,rows.length))])
 }
 if(Array.isArray(input))add('verdicts',input);
 else if(input&&typeof input==='object'){
  if(Array.isArray(input.scenarios)){
   if(input.track==='signature_counterfactual_llm_agent_pilot')add(t('pcbroute'),input.scenarios);else for(const r of D.leaderboard.tracks.counterfactual.rows.filter(r=>r.repro_ref==='D4'))add(t(r.solver_id),input.scenarios.map(s=>s?.[r.solver_id]))
  }else if(Array.isArray(input.per_board)){
   for(const k of ['freerouting','kct'])add(k,input.per_board.map(r=>{
    const v=r?.[k+'_judge'],e=v?.layers?.L3_electrical_proxy;
    if(!v||(!v.layers&&v.drc_passed!==false))return;
    return {...v,electrical_passed:!v.layers||e==='INDETERMINATE'?null:e==='PASS'?true:e==='FAIL'?false:undefined}
   }))
  }else if(input.mutation_results||input.known_good_results){
   add(t('goodAll'),input.known_good_results?.map(r=>r?.verdict));
   add(t('mutation'),input.mutation_results?.map(r=>r?.verdict))
  }else if(input.verifications?.valid_board){
   const v=input.verifications.valid_board,ls=v.layers;
   if(!ls||!['PASS','FAIL'].includes(ls.L3_electrical_proxy)||!['L1_integrity','L2_factory_drc'].every(k=>['PASS','FAIL'].includes(ls[k])))errors.push('layers');
   else add('D5',[{...v,drc_passed:ls.L1_integrity==='PASS'&&ls.L2_factory_drc==='PASS',electrical_passed:ls.L3_electrical_proxy==='PASS'}])
  }else add('verdicts','verdicts' in input?input.verdicts:[input])
 }else errors.push('JSON');
 return errors.length?T('invalid','h3','err')+'<ul class="err">'+errors.slice(0,40).map(x=>'<li>'+esc(x)+'</li>').join('')+'</ul>':table([T('result'),T('hardCount'),T('v4ElecFailAfterPass'),T('joint')],groups)
}
function initCheck(){
 const drop=$('#drop'),pick=$('#pick'),out=$('#checked');
 function show(){try{out.innerHTML=validateLocal(JSON.parse(checked))}catch(e){out.innerHTML='<ul class="err">'+T('invalid','li')+'</ul>'}}
 async function read(file){
  if(!file)return;
  try{checked=await file.text()}catch(e){checked=''}
  show()
 }
 if(checked!==undefined)show();
 $('#choose').onclick=()=>pick.click();
 pick.onchange=()=>{read(pick.files[0]);pick.value=''};
 drop.ondragover=e=>{e.preventDefault();drop.classList.add('over')};
 drop.ondragleave=()=>drop.classList.remove('over');
 drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');read(e.dataTransfer.files[0])}
}
