// The drawing of the house, and the lights along its soffit. Home and the light page share it.
window.house=(()=>{
const art=`<path class="far" d="M0 290Q60 215 150 205Q190 160 250 172Q300 130 365 150Q430 118 490 146Q560 118 615 150Q665 140 700 165V290z"/>
<path d="M163 246l3-128h9l4 128z" fill="#6d5a48"/>
<g class="pine"><ellipse cx="170" cy="92" rx="42" ry="20"/><ellipse cx="146" cy="118" rx="36" ry="17"/><ellipse cx="196" cy="122" rx="36" ry="17"/><ellipse cx="172" cy="142" rx="30" ry="12"/></g>
<path d="M601 240Q605 192.0 602 144h5Q609 192.0 608 240z" fill="#8a7355"/><g class="palm" transform="translate(604 144) scale(1)"><path d="M0 0Q-16 -16 -34 2Q-13 -9 0 0"/><path d="M0 0Q16 -16 34 2Q13 -9 0 0"/><path d="M0 0Q-12 -24 -26 -18Q-10 -17 0 0"/><path d="M0 0Q12 -24 26 -18Q10 -17 0 0"/><path d="M0 0Q-10 -4 -24 16Q-8 3 0 0"/><path d="M0 0Q10 -4 24 16Q8 3 0 0"/><path d="M0 0Q0 -20 4 -32Q0 -13 0 0"/></g><path d="M637 242Q641 211.0 638 180h5Q645 211.0 644 242z" fill="#8a7355"/><g class="palm" transform="translate(640 180) scale(0.85)"><path d="M0 0Q-16 -16 -34 2Q-13 -9 0 0"/><path d="M0 0Q16 -16 34 2Q13 -9 0 0"/><path d="M0 0Q-12 -24 -26 -18Q-10 -17 0 0"/><path d="M0 0Q12 -24 26 -18Q10 -17 0 0"/><path d="M0 0Q-10 -4 -24 16Q-8 3 0 0"/><path d="M0 0Q10 -4 24 16Q8 3 0 0"/><path d="M0 0Q0 -20 4 -32Q0 -13 0 0"/></g>
<path class="grass" d="M40 290Q200 236 420 238T700 236V290z"/>
<path class="fence" d="M128 206H204V244H128z"/><path class="rail" d="M128 206v38M150 206v38M172 206v38M194 206v38M128 210H204"/><path class="fence" d="M590 206H700V240H590z"/><path class="rail" d="M590 206v34M612 206v34M634 206v34M656 206v34M678 206v34M700 206v34M590 210H700"/>
<path d="M420 96h20v36h-20z" fill="#cdbfb0"/><path d="M416 92h28v7h-28z" fill="#39444e"/>
<path class="wall2" d="M360 170H590V238H360z"/>
<path class="roof" d="M246 112H572L608 182H226z"/>
<path class="shade" d="M372 182h90v56h-90z"/>
<path d="M398 192h26v46h-26z" fill="#6b3f2f"/><circle cx="419" cy="217" r="1.8" fill="#e8c77a"/><circle class="lamp" cx="438" cy="202" r="4"/>
<path class="wall" d="M456 184L523 144L590 184V239H456z"/><path class="trim" d="M446 188L523 139L600 188L596 194L523 148L450 194z"/>
<g><path d="M484 196h10v28h-10zM552 196h10v28h-10zM521 196h4v28h-4z" class="shut"/><path class="win" d="M497 196h22v28h-22zM527 196h22v28h-22z"/><path d="M497 210h22M527 210h22M508 196v28M538 196v28" stroke="#fff" stroke-width="1.8"/><path d="M497 196h22v28h-22zM527 196h22v28h-22z" fill="none" stroke="#fff" stroke-width="2.4"/></g>
<path class="wall" d="M206 190L290 136L374 190V248H206z"/><path class="trim" d="M194 194L290 130L386 194L381 201L290 140L199 201z"/>
<path class="door" d="M232 200H348V248H232z"/><path d="M232 212h116M232 224h116M232 236h116M261 200v48M290 200v48M319 200v48" stroke="#b5aa9d" stroke-width="1.4"/>
<path class="lamp" d="M218 203h6v9h-6zM356 203h6v9h-6z"/>
<g class="eaves"></g>
<path class="drive" d="M228 248H352L372 290H176z"/><path class="walk" d="M398 238H424Q424 262 392 268L364 273L359 261L384 258Q399 254 398 238z"/>
<g class="bush"><circle cx="470" cy="236" r="9"/><circle cx="486" cy="238" r="8"/><circle cx="560" cy="238" r="8"/><circle cx="576" cy="236" r="9"/></g>
<path d="M664 262l3-74h9l5 74z" fill="#6d5a48"/><g class="oak"><circle cx="672" cy="150" r="34"/><circle cx="642" cy="172" r="24"/><circle cx="700" cy="176" r="28"/><circle cx="668" cy="190" r="24"/></g>`
const style=document.createElement('style')
style.textContent=`.house .far{fill:#5f8f7c}.house .pine{fill:#2f6b4c}.house .palm{fill:#3f7f4d}.house .oak{fill:#4f8f4a}.house .bush{fill:#356f47}.house .grass{fill:#6f9a58}.house .fence{fill:#f3f1ea}.house .rail{stroke:#cfcdc4;stroke-width:1.5;fill:none}.house .wall{fill:#e3d6c8}.house .wall2{fill:#cfc1b2}.house .roof{fill:#46525d}.house .trim{fill:#262f37}.house .shade{fill:#8f8377}.house .door{fill:#f1ece4}.house .shut{fill:#20262c}.house .win{fill:#a9cbd8}.house .lamp{fill:#e9dfc4}.house .drive{fill:#c9c4ba}.house .walk{fill:#c79f86}.night .house .far{fill:#2c4a55}.night .house .pine{fill:#1d4640}.night .house .palm{fill:#275240}.night .house .oak{fill:#2a5642}.night .house .bush{fill:#214a3d}.night .house .grass{fill:#2c5244}.night .house .fence{fill:#a9b2bb}.night .house .rail{stroke:#8893a0}.night .house .wall{fill:#b9ab9d}.night .house .wall2{fill:#94897f}.night .house .roof{fill:#26323e}.night .house .trim{fill:#141c24}.night .house .shade{fill:#6b5a45}.night .house .door{fill:#c4bdb3}.night .house .win{fill:#ffd874}.night .house .lamp{fill:#ffe28a;filter:drop-shadow(0 0 6px #ffcf5a)}.night .house .drive{fill:#77797c}.night .house .walk{fill:#8a7365}
.house .eaves{display:none}.house .eaves.lit{display:inline;opacity:var(--level,1)}.eaves ellipse{fill:var(--c,#fff1de)}.eaves .wash{opacity:.2}.eaves .halo{opacity:.45}.eaves .bulb{fill:color-mix(in srgb,var(--c,#fff1de) 55%,white)}`
document.head.append(style)
const hex=n=>'#'+n.toString(16).padStart(6,'0')
// A white tone in kelvin, as a close match for the screen.
function tone(kelvin){
 const stops=[[2000,255,179,92],[4500,255,241,222],[6500,250,251,255],[9000,207,225,255]], k=Math.min(9000,Math.max(2000,kelvin)), n=Math.max(1,stops.findIndex(s=>s[0]>=k)), a=stops[n-1], b=stops[n], t=(k-a[0])/(b[0]-a[0])
 return '#'+[1,2,3].map(j=>Math.round(a[j]+(b[j]-a[j])*t).toString(16).padStart(2,'0')).join('')
}
// Govee gives only the name of a scene, so its colors here are a guess from that name.
const guesses=[[/\b(rainbow|colorful|party|carnival)/,''],[/\bfalling leaves/,'ff7a1a c94f00 ffc23d'],[/\b(christmas|xmas|santa|holiday)/,'ff1a1a 00c832 ffffff'],[/\b(halloween|ghost|pumpkin)/,'ff6a00 7a00ff 39ff14'],[/\b(independence|july|patriot|america|flag)/,'ff1a1a ffffff 1a3cff'],[/\b(valentine|love|heart|romantic|sweet|date\b)/,'ff2d6f ff9ac1 ff0033'],[/\b(easter|spring|petal|flower|blossom|cherry)/,'ffb3da b8f2a0 fff3a0'],[/\b(patrick|forest|grass|leaf|leaves|jungle|green)/,'00c832 7ee06a 0a7d2c'],[/\b(thanksgiving|autumn|fall|harvest)/,'ff7a1a c94f00 ffc23d'],[/\b(ocean|sea\b|wave|river|water|lake|rain(ing|y|s)?\b|deep|fish)/,'0066ff 00c2ff 00ffd5'],[/\b(aurora|northern)/,'00ff9d 00b7ff 8a3dff'],[/\b(sunrise|sunset|dusk|dawn|morning|glow|afternoon)/,'ff7a3d ffc23d ff4f6d'],[/\b(fire\b|flame|lava|volcano|candle)/,'ff3300 ff8a00 ffc400'],[/\b(snow|ice\b|winter|frost|cloud|moon)/,'ffffff bfe3ff 7fb8ff'],[/\b(night|star|galaxy|universe|meteor|sky|space)/,'2a3cff 8a3dff ffffff'],[/\b(firefly|sun\b|summer|gold|warm|read|relax|leisure)/,'ffc23d fff0b0 ff9a3d']]
const party=['#ff1a1a','#ff9d00','#ffe600','#19e34b','#00b7ff','#8a3dff']
// What a light shows: its colors in order, whether they move, and whether they're a guess.
function shows(lamp){
 const e=lamp&&lamp.effect, look=lamp&&lamp.look||{}
 if(e&&e.kind==='sections')return {colors:e.colors.map(hex),levels:e.levels}
 if(e&&e.kind==='spots')return {colors:e.colors.map(hex)}
 if(e&&e.kind==='moving')return {colors:e.colors.map(hex),moving:true,move:e.move,speed:e.speed}
 if(e&&e.kind==='music')return {colors:e.auto?party:[hex(e.color)],moving:true,guess:true}
 if(e&&e.kind==='effect'){const g=guesses.find(([word])=>word.test(e.name.toLowerCase()));return {colors:g&&g[1]?g[1].split(' ').map(c=>'#'+c):party,moving:true,guess:true}}
 return {colors:look.kelvin?[tone(look.kelvin)]:look.color?[hex(look.color)]:[]}
}
const moves={slide:'Slide',back:'Slide back',bounce:'Bounce',fill:'Fill and empty',wipe:'Wipe'}
const hue=lamp=>{const c=shows(lamp).colors;return c.find(x=>x!=='#000000')||''}
const strip=lamp=>{const c=shows(lamp).colors;return c.length>1?'linear-gradient(90deg,'+c.map((x,i)=>x+' '+(100*i/c.length)+'% '+(100*(i+1)/c.length)+'%').join(',')+')':c[0]||''}
const says=lamp=>{const e=lamp.effect;return !e?'':e.kind==='moving'?moves[e.move]:e.kind==='sections'||e.kind==='spots'?(new Set(e.colors).size>1?new Set(e.colors).size+' colors':''):e.kind==='music'?'Music: '+e.name:e.name}
// Just under the overhang: the left peak, the stretch over the front door, then the right peak.
const runs=[[207,199,290,143.5],[290,143.5,373,199],[385,185,446,185],[458,192.5,523,151.5],[523,151.5,588,192.5]], long=runs.map(([a,b,c,d])=>Math.hypot(c-a,d-b)), whole=long.reduce((a,b)=>a+b)
// The real number of bulbs, evenly spaced. Past 80 they would run together, so 80 stand in for them.
function place(bulbs){
 const n=Math.max(12,Math.min(80,bulbs||37))
 return Array.from({length:n},(_,i)=>{let at=whole*(i+.5)/n, k=0;while(k<runs.length-1&&at>long[k])at-=long[k++];const [a,b,c,d]=runs[k], t=at/long[k];return [a+(c-a)*t,b+(d-b)*t]})
}
// Which color a moving light shows at one step, or -1 while it's dark.
function spot(at,step,n,size,move){
 const wrap=v=>((v%size)+size)%size
 if(move==='slide')return wrap(at-step)
 if(move==='bounce'){const t=step%(2*n);return wrap(at-(t<n?t:2*n-t))}
 if(move==='fill'){const t=step%(2*n);return t<n?(at<t?-1:wrap(at-t)):(at<=t-n?wrap(at-t):-1)}
 if(move==='wipe')return at<=step%(n+1)?wrap(at):-1
 return wrap(at+step)
}
const calm=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)')
function fill(svg){svg.classList.add('house');svg.innerHTML=art}
function light(svg,lamp){
 const g=svg&&svg.querySelector('.eaves')
 if(!g)return
 const spots=place(lamp&&lamp.bulbs), slim=Math.min(1,37/spots.length)
 if(g.childElementCount!==spots.length*3){g.replaceChildren();delete g.dataset.key;for(const [rx,ry,down,name] of [[7*Math.max(.6,slim),13,9,'wash'],[5*Math.max(.7,slim),5*Math.max(.7,slim),0,'halo'],[2.3*Math.max(.72,slim),2.3*Math.max(.72,slim),0,'bulb']])spots.forEach(([x,y])=>{const c=document.createElementNS('http://www.w3.org/2000/svg','ellipse');c.setAttribute('cx',x.toFixed(1));c.setAttribute('cy',(y+down).toFixed(1));c.setAttribute('rx',rx);c.setAttribute('ry',ry);c.setAttribute('class',name);g.append(c)})}
 const lit=!!lamp&&lamp.on===true, now=lit?shows(lamp):{colors:[]}, key=JSON.stringify([lit,now,lamp&&lamp.flip,spots.length])
 g.classList.toggle('lit',lit)
 g.style.setProperty('--level',(.45+.55*(lit&&lamp.look&&lamp.look.bright||100)/100).toFixed(2))
 if(g.dataset.key===key)return
 g.dataset.key=key;clearInterval(g.timer)
 if(!lit)return
 const n=spots.length, c=now.colors.length?now.colors:['#fff1de'], cells=[...g.children]
 const paint=step=>{for(let i=0;i<n;i++){
 // Sections stretch along the whole roof. A moving effect repeats its colors from bulb to bulb.
 const at=lamp.flip?n-1-i:i, k=now.moving?spot(at,step,n,c.length,now.move):Math.min(c.length-1,Math.floor(at*c.length/n)), dark=k<0||c[k]==='#000000', level=now.levels?.3+.7*now.levels[k]/100:1
 for(let j=0;j<3;j++){const b=cells[i+j*n];b.style.setProperty('--c',dark?'#26303a':c[k]);b.style.display=dark&&j<2?'none':'';b.style.opacity=now.levels&&!dark?(j===0?.2:j===1?.45:1)*level:''}
 }}
 paint(0)
 if(now.moving&&!(calm&&calm.matches)){let step=0;g.timer=setInterval(()=>{if(!svg.isConnected)clearInterval(g.timer);else if(!document.hidden)paint(++step)},now.speed?1000/(now.speed*.55):900)}
}
return {fill,light,hue,strip,says,shows,hex,tone,moves}
})()
