'use strict';
const repeat=(n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('');
// JLCPCB-standard hollow copper annular ring via & 3-bar descending earth/GND symbol.
const hole=(x,y,r=4)=>`<g class="via-ring"><circle cx="${x}" cy="${y}" r="${r}"/><circle cx="${x}" cy="${y}" r="${(r*.44).toFixed(2)}"/></g>`;
const gndSym=(x,y,s=1)=>`<g class="gnd-symbol" transform="translate(${x} ${y}) scale(${s})" stroke-linecap="round"><path d="M0 0V8M-8 8H8M-5.2 12H5.2M-2.4 16H2.4"/></g>`;
function pcbBackground(){
 $('#pcb').innerHTML=`<svg width="100%" height="100%"><defs><pattern id="tile" width="640" height="640" patternUnits="userSpaceOnUse"><g fill="none" stroke="#39ff88" stroke-width="1.5" opacity=".06">
 <path d="M0 84H78L154 160H246L276 190V238M0 96H72L148 172H238L264 198V238M110 0V44L182 116H335L375 76V0M640 84H578L512 150H462M640 96H584L518 162H462M110 640V572L166 516V430L120 384H0M375 640V600L478 497H564L620 441H640M640 384H554L478 308H438L414 284V230M0 441H45L93 489V530M300 470H400L485 385M324 244V380L367 423H406"/>
 ${[[276,242],[264,242],[414,226],[490,380],[93,535],[406,423],[298,470],[459,150],[459,162]].map(([x,y])=>hole(x,y,5)).join('')}
 ${gndSym(93,540,1.05)+gndSym(298,475,1.05)}
 ${repeat(6,i=>repeat(6,j=>`<rect x="${40+i*12}" y="${226+j*12}" width="4.4" height="4.4" rx="1"/>`))}
 ${repeat(8,i=>`<rect x="${418+i*12}" y="538" rx="3" width="6" height="20"/>`)}
 </g><g opacity=".07" fill="none" stroke="#D98A4E" stroke-width="1.5"><path d="M0 354H122L188 420H236L264 448V590M640 354H560L486 280V245M450 0V40L408 82V118M450 640V594L528 516"/><rect x="481" y="234" width="10" height="10"/>${hole(264,596,6)+hole(408,124,6)+hole(532,512,6)+gndSym(408,130,1.05)}</g></pattern></defs><rect width="100%" height="100%" fill="url(#tile)"/></svg>`
}
function symbol(){
 return `<svg viewBox="0 0 36 36" fill="none" stroke="currentColor" stroke-width="2.7" aria-hidden="true"><path d="M15 4H9L3 10V25L10 32H25L32 25V13L27 8H23M11 23V15L15 11H18M17 25H22L25 22V18"/><circle cx="21" cy="5.8" r="3.2" fill="#07120D" stroke="#D98A4E"/><circle cx="11" cy="25" r="2.6" fill="#07120D"/><circle cx="24" cy="16" r="2.6" fill="#07120D"/></svg>`
}
function heroArt(){
 const paths=[],pads=[];
 function route(d,x,y,b=false){
 const c=b?'#D98A4E':'#39FF88';
 paths.push(`<path d="${d}" stroke="${c}" stroke-width="${b?2:1.8}" pathLength="100"/>`);
 pads.push(`<g class="via-ring"><circle cx="${x}" cy="${y}" r="3.9" fill="#06130e" stroke="${c}" stroke-width="2.0"/><circle cx="${x}" cy="${y}" r="1.5" fill="#05080a" stroke="#1d352a" stroke-width=".45"/></g>`);
 }
 for(let i=0;i<12;i++){
  const y=103+9*i,l=132-i*4,r=301+i*4;
  let off=i<6?-42+i*4:20+(i-6)*4;
  route(`M164 ${y}H${l}l-${Math.abs(off)} ${off}H${28+i%3*11}`,28+i%3*11,y+off,i%4===1);
  route(`M286 ${y}H${r}l${Math.abs(off)} ${off}H${420-i%3*11}`,420-i%3*11,y+off,i%4===0);
 }
 for(let i=0;i<13;i++){
  let x=171+i*9,off=i<6?-28+i*2:14+(i-6)*2;
  route(`M${x} 92V${64+Math.abs(i-6)*2}l${off} -${Math.abs(off)}V${18+8*(i%2)}`,x+off,18+8*(i%2),i%4===1);
  route(`M${x} 215V${234-Math.abs(i-6)*2}l${off} ${Math.abs(off)}V${279-9*(i%2)}`,x+off,279-9*(i%2),i%4===0);
 }
 const part=(x,y,w,h)=>`<g transform="translate(${x} ${y})"><rect y="3" width="${w}" height="${h}" rx="2" fill="#030607"/><rect width="${w}" height="${h}" rx="2" fill="#182127" stroke="#586466"/><path d="M0 0h${w}v2H0Z" fill="#808785" opacity=".45"/>${repeat(2,i=>`<rect x="${i*(w-5)}" width="5" height="${h}" rx="1" fill="url(#gold)"/>`)}</g>`;
 const ic=(x,y)=>`<g transform="translate(${x} ${y})">${repeat(7,i=>`<path d="M${i*6} 0v42" stroke="url(#gold)" stroke-width="3"/>`)}<rect x="-5" y="5" width="46" height="33" rx="2" fill="#080c10" stroke="#52644e"/><rect x="-5" y="4" width="46" height="30" rx="2" fill="url(#die)" stroke="#56635e"/><circle cx="2" cy="11" r="2" fill="#67766a"/></g>`;
 const shell='M12 0H438L450 12V288L438 300H12L0 288V12Z';
 return `<div class="instrument">
 <svg class="art" role="img" viewBox="-8 -15 632 460"><title>${t('heroTitle')}</title><desc>${t('heroText')}</desc>
 <defs>
 <linearGradient id="base" x2="1" y2="1"><stop stop-color="#143c30"/><stop offset=".48" stop-color="#07120D"/><stop offset="1" stop-color="#10362a"/></linearGradient>
 <linearGradient id="die" x2=".55" y2="1"><stop stop-color="#354342"/><stop offset=".48" stop-color="#172124"/><stop offset="1" stop-color="#0a1014"/></linearGradient>
 <linearGradient id="gold" x2=".6" y2="1"><stop stop-color="#905526"/><stop offset=".4" stop-color="#fcc585"/><stop offset="1" stop-color="#bc7437"/></linearGradient>
 <pattern id="micro" width="5" height="5" patternUnits="userSpaceOnUse"><path d="M5 0H0V5" stroke="#aeffb5" stroke-opacity=".08" fill="none"/></pattern>
 <filter id="glow" x="-30%" y="-30%" width="160%" height="160%"><feGaussianBlur stdDeviation="3"/></filter>
 <g id="wires">${paths.join('')}</g></defs>
 <g class="register" fill="none" stroke="#60937a" stroke-width=".9" opacity=".62"><path d="M8 28V12H24M572 12H588V28M8 374V390H24M588 374V390H572"/><path stroke-dasharray="2 6" d="M16 170L483 24M136 409L604 263M8 134L177 407M417 0L605 298"/></g>
 <g transform="matrix(.95 -.29 .50 .82 8 146)">
 ${repeat(11,i=>`<path d="${shell}" transform="translate(${(11-i)*-.66} ${11-i})" fill="#06190f" stroke="${i===4||i===9?'#bf7742':'#236048'}" stroke-width="1.5"/>`)}
 <path d="${shell}" fill="#07120D" stroke="#62bd8c" stroke-width="2"/>
 <path d="${shell}" fill="url(#base)" opacity=".85"/><path d="${shell}" fill="url(#micro)"/>
 <rect x="7" y="7" width="436" height="286" rx="10" fill="none" stroke="#7bc594" opacity=".45" stroke-width=".8"/>
 <g fill="none" stroke-linejoin="round"><use href="#wires" opacity=".31"/><use href="#wires" class="haze" filter="url(#glow)" opacity=".42"/><use href="#wires" opacity=".86"/><g class="drawing">${paths.filter((_,i)=>i%5===0).join('')}</g>
 <path d="M24 123H58L98 163H119L147 191V246L122 271H78 M24 134H54L90 170H116L139 193V242L118 263H78 M336 40V60L355 79M327 40V62L351 86 M389 241V257L377 269H335L312 246V226" stroke="#eea667" stroke-width="2.1"/>
 <path d="M50 26H85L124 65V81L143 100M50 34H81L116 69V85L138 107 M35 262L74 223H113M324 195L365 154H427M331 199L370 160H427 M66 285H104L122 267" stroke="#51ed98" stroke-width="1.6"/></g>
 <g class="lit">${pads.join('')}</g>
 ${[[22,22],[428,22],[428,278],[22,278]].map(([x,y])=>`<g transform="translate(${x} ${y})"><circle r="14" fill="none" stroke="#88a797"/><circle r="10" fill="url(#gold)"/><circle r="6" fill="#030908" stroke="#643922" stroke-width="2"/></g>`).join('')}
 ${repeat(2,j=>repeat(9,i=>`<rect x="${316+i*9}" y="${14+j*12}" width="6" height="8" rx="2" fill="url(#gold)"/>`))}
 ${repeat(2,j=>repeat(9,i=>`<circle cx="${46+i*10}" cy="${273+j*10}" r="3.3" fill="#07120D" stroke="#e6a465" stroke-width="2.4"/>`))}
 ${repeat(6,i=>repeat(5,j=>`<rect x="${336+i*7.2}" y="${211+j*7}" width="4" height="4" rx="1" fill="url(#gold)"/>`))}
 ${ic(66,92)+ic(361,102)+ic(78,202)}
 ${repeat(5,i=>part(51+i*15,41,11,6)+part(340+i*16,172,12,6)+part(165+i*24,282,16,6))}
 ${repeat(4,i=>part(13,159+i*13,24,8)+part(126,117+i*15,18,8)+part(292,122+i*14,16,7))}
 <g fill="none" stroke="#9fcab2" stroke-width="1.4" opacity=".82">${gndSym(139,255,.72)+gndSym(408,42,.72)}</g>
 <g fill="#badbc6" font-family="monospace" font-size="8" opacity=".88"><text x="62" y="88">U2</text><text x="359" y="98">U3</text><text x="150" y="86">U1</text><text x="333" y="257">J4</text><text x="316" y="44">J1</text><text x="48" y="263">J2</text><text x="316" y="285" letter-spacing="1.5">OPENPCB</text></g>
 <g transform="translate(225 153)">${repeat(4,j=>`<g transform="rotate(${90*j})">${repeat(20,i=>`<rect x="${-57+6*i}" y="-73" width="3.6" height="20" rx=".8" fill="url(#gold)" stroke="#724122" stroke-width=".4"/>`)}</g>`)}
 <rect x="-62" y="-61" width="124" height="124" rx="5" fill="#040709" stroke="#7e8f89"/>
 <rect x="-59" y="-67" width="124" height="124" rx="5" fill="url(#die)" stroke="#81968b" stroke-width="1.4"/>
 <rect x="-53" y="-61" width="112" height="112" rx="4" fill="none" stroke="#536659" opacity=".45"/>
 <circle cx="-45" cy="-53" r="3" fill="#99b9a6"/><g transform="translate(-21 -39) scale(1.35)" color="#88ffc1">${symbol().replace('<svg ','<svg width="36" height="36" ')}</g>
 <text x="3" y="29" fill="#b2c7bc" font-family="monospace" text-anchor="middle" letter-spacing="1.8" font-size="10">OPENPCB</text></g>
 <path class="break" d="M328 190H370L401 221H427" fill="none" stroke="#39ff88" stroke-width="4"/>
 </g>
 <g class="sym-key" transform="translate(22 332)" fill="none" stroke="#8ab89f" stroke-width="1.5" opacity=".78">
  <path d="M0 10H14L20 4"/>
  <circle cx="23" cy="1" r="4.2" fill="#06130e" stroke="#e6a465" stroke-width="2.1"/>
  <circle cx="23" cy="1" r="1.6" fill="#05080a" stroke="#1d352a" stroke-width=".45"/>
  <text x="33" y="5" fill="#9fb3a9" stroke="none" font-family="monospace" font-size="9">VIA</text>
  <g stroke="#39ff88">${gndSym(74,-2,.9)}</g>
  <text x="88" y="5" fill="#9fb3a9" stroke="none" font-family="monospace" font-size="9">GND</text>
 </g>
 <g transform="translate(465 200)" class="fault"><circle class="pulse" r="23" fill="#ff4d5e" fill-opacity=".15" stroke="#ff4d5e"/><circle r="11" fill="#390e16" stroke="#ff4d5e" stroke-width="2"/><path d="M-4 -4L4 4M4 -4L-4 4" stroke="#ff727d" stroke-width="2"/></g>
 </svg><a class="signal" href="efdp.html#cases" ${label('evidence')}><b>DRC ✓</b><span>→</span><b>ELECTRICAL ✕</b></a>
 <span class="diagram cap">${T('illustration')} · F.Cu / B.Cu</span></div>`
}

