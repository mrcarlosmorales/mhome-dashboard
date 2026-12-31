// The Model Y in the driveway and the charger on the wall, added to the house drawing.
window.teslaArt=(()=>{
const style=document.createElement('style')
style.textContent=`.car .shadow{fill:#000;opacity:.38}.car .cable{fill:none;stroke:#15191d;stroke-width:2;stroke-linecap:round}.car .flow{fill:none;stroke:#35d07a;stroke-width:1.3;stroke-linecap:round;stroke-dasharray:5 7;display:none}.car.charging .flow{display:inline;animation:carflow 1.4s linear infinite}
.car .led{fill:#8d9aa3}.car.plugged .led{fill:#3d8dff}.car.charging .led{fill:#35d07a}
.car:not(.plugged) .out,.car.plugged .in{display:none}.car .port{display:none}.car.plugged .port{display:inline}
.night .car .bar{filter:drop-shadow(0 0 2.5px #ff3b30)}.car .shine{opacity:.95}.night .car .shine{opacity:.6}
.car .pill{fill:#fff}.car .say{font:700 27px -apple-system,Arial,sans-serif;fill:#162f40}.night .car .pill{fill:#1b2a38}.night .car .say{fill:#f1f6f9}
.car .cell{fill:none;stroke:#546978;stroke-width:2.4}.night .car .cell{stroke:#bcd0dd}.car .nub{fill:#546978}.night .car .nub{fill:#bcd0dd}.car .juice{fill:#1fa35b}.car.low .juice{fill:#d6402b}.car .bolt{fill:#fff;stroke:#0d5a31;stroke-width:1;display:none}.car.charging .bolt{display:block}
@keyframes carflow{to{stroke-dashoffset:-24}}@media(prefers-reduced-motion:reduce){.car .flow{animation:none!important}}`
document.head.append(style)
// Drawn on a 120 by 130 grid from behind and slightly above, then scaled into the driveway.
const body=`<defs>
<linearGradient id="cPaint" x1="0" x2="1"><stop offset="0" stop-color="#8b949b"/><stop offset=".07" stop-color="#3a4147"/><stop offset=".2" stop-color="#15181b"/><stop offset=".5" stop-color="#1d2125"/><stop offset=".8" stop-color="#121518"/><stop offset=".94" stop-color="#363c42"/><stop offset="1" stop-color="#7b848b"/></linearGradient>
<linearGradient id="cLow" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#23282c"/><stop offset=".5" stop-color="#0d0f11"/><stop offset="1" stop-color="#060708"/></linearGradient>
<linearGradient id="cGlass" x1="0" y1="0" x2=".25" y2="1"><stop offset="0" stop-color="#5b7080"/><stop offset=".3" stop-color="#2a3742"/><stop offset=".62" stop-color="#121a20"/><stop offset="1" stop-color="#1c262e"/></linearGradient>
<linearGradient id="cSide" x1="0" x2="1"><stop offset="0" stop-color="#6f8392"/><stop offset="1" stop-color="#1b242b"/></linearGradient>
<linearGradient id="cBar" x1="0" x2="1"><stop offset="0" stop-color="#ff4a3d"/><stop offset=".16" stop-color="#c9241c"/><stop offset=".5" stop-color="#8f9aa2"/><stop offset=".84" stop-color="#c9241c"/><stop offset="1" stop-color="#ff4a3d"/></linearGradient></defs>
<path d="M8 100H25V123Q25 127 21 127H13Q8 127 8 122zM95 100H112V122Q112 127 107 127H99Q95 127 95 123z" fill="#07090a"/>
<path d="M6 27Q7 22 13 22.500L23 27L21 31L16 30.500Q13 33 9 33Q5 32 6 27zM114 27Q113 22 107 22.500L97 27L99 31L104 30.500Q107 33 111 33Q115 32 114 27z" fill="#2b3136" stroke="#7d868d" stroke-width=".9"/>
<path d="M26 9Q31 3 42 2Q60 .5 78 2Q89 3 94 9Q101 24 105 44Q114 54 116 72V104Q116 113 110 116Q86 121 60 121T10 116Q4 113 4 104V72Q6 54 15 44Q19 24 26 9z" fill="url(#cPaint)" stroke="#727c84" stroke-width="1"/>
<path d="M24 14Q17 30 16.500 45Q18 53 25 55Q28 38 29 15Q27 11 24 14zM96 14Q103 30 103.500 45Q102 53 95 55Q92 38 91 15Q93 11 96 14z" fill="url(#cSide)"/>
<path d="M33 8Q46 5 60 5T87 8Q90 32 93 59Q77 63 60 63T27 59Q30 32 33 8z" fill="url(#cGlass)" stroke="#0a0d0f" stroke-width="1"/>
<path d="M31.500 29Q60 26 88.500 29L88.800 31Q60 28 31.200 31z" fill="#0b0e10"/>
<path d="M38 42q1-6 6-6t6 6v9h-12zM70 42q1-6 6-6t6 6v9h-12z" fill="#070a0c" opacity=".65"/>
<path class="shine" d="M36 10Q46 7 54 7L42 57Q35 57 30 56Q33 33 36 10z" fill="#c9dbe6" fill-opacity=".17"/>
<path d="M24 60Q60 67 96 60Q101 62 103 66Q82 72 60 72T17 66Q19 62 24 60z" fill="#0b0d0f"/><path class="shine" d="M25 61Q60 68 95 61" fill="none" stroke="#8d979f" stroke-width="1"/>
<path class="bar" d="M10 73Q14 69 21 70Q40 75 60 75T99 70Q106 69 110 73L108 79Q104 77 98 77Q79 81 60 81T22 77Q16 77 12 79z" fill="url(#cBar)"/>
<path d="M10 73Q14 69 21 70L30 72L29 78.500L22 77Q16 77 12 79zM110 73Q106 69 99 70L90 72L91 78.500L98 77Q104 77 108 79z" fill="#e2261d"/><path d="M13 74Q17 71.500 26 73.500M107 74Q103 71.500 94 73.500" fill="none" stroke="#ffb3a8" stroke-width="1.100"/>
<path d="M16 83Q38 87 60 87T104 83L102 99Q82 102 60 102T18 99z" fill="#0e1113"/><path class="shine" d="M17 84Q60 91 103 84" fill="none" stroke="#5c666e" stroke-width=".9"/>
<path d="M5 100Q12 103 18 101Q38 104 60 104T102 101Q108 103 115 100V105Q115 113 109 116Q86 121 60 121T11 116Q5 113 5 105z" fill="url(#cLow)"/>
<path d="M12 104Q19 102 25 104L22 107Q17 107 13 108zM108 104Q101 102 95 104L98 107Q103 107 107 108z" fill="#a3221b"/>
<path d="M18 114Q30 116 38 116L43 112.500H77L82 116Q90 116 102 114" fill="none" stroke="#b5bdc3" stroke-width="1.500"/>
<rect x="50" y="103" width="20" height="8" rx="1" fill="#e9edf0"/>
<path class="shine" d="M7 66Q5 80 7 98M113 66Q115 80 113 98" fill="none" stroke="#dfe6ea" stroke-width="1.300" stroke-opacity=".7"/>
<g class="port"><circle cx="10.500" cy="74" r="4" fill="#0a0c0e" stroke="#c4ccd1" stroke-width="1"/></g>`
const art=`<g><rect x="212" y="216" width="12.500" height="22" rx="4" fill="#f3f5f6" stroke="#aab4ba" stroke-width=".7"/><rect x="214.200" y="218.400" width="8.100" height="17" rx="2.600" fill="#1a1f23"/><rect class="led" x="217.500" y="220.500" width="1.600" height="9" rx=".8"/><path class="cable in" d="M218.500 238q-7 9 0 10q7-1 1-9"/></g>
<ellipse class="shadow" cx="268" cy="282.500" rx="40" ry="4.500"/>
<g transform="translate(233 208.500) scale(.585)">${body}</g>
<path class="cable out" d="M218.500 237.500Q216 266 227 265.500Q236 264 239 252"/><path class="flow out" d="M218.500 237.500Q216 266 227 265.500Q236 264 239 252"/>
<g class="note" transform="translate(308 250)"><rect class="pill" width="114" height="35" rx="17.500"/><rect class="cell" x="13" y="10.500" width="25" height="14" rx="3.500"/><rect class="nub" x="39.500" y="14.500" width="2.800" height="6" rx="1.200"/><rect class="juice" x="15.500" y="13" height="9" rx="1.500"/><path class="bolt" d="M27.500 7L19.500 19H25L23 28L32 15.500H26.500z"/><text class="say" x="77" y="27" text-anchor="middle"></text></g>`
const set=(svg,car)=>{
 svg.querySelector('.car')?.remove()
 if(!car)return
 const g=document.createElementNS('http://www.w3.org/2000/svg','g'), known=Number.isFinite(car.level)
 g.setAttribute('class','car'+(car.plugged?' plugged':'')+(car.charging?' charging':'')+(known&&car.level<=20?' low':''));g.innerHTML=art
 g.querySelector('.juice').setAttribute('width',known?20*Math.min(100,Math.max(0,car.level))/100:0)
 g.querySelector('.say').textContent=known?Math.round(car.level)+'%':'—'
 svg.append(g)
}
// The car by itself, for the Tesla page.
set.alone=(svg,car)=>{svg.setAttribute('class','car'+(car.plugged?' plugged':''));svg.innerHTML='<ellipse class="shadow" cx="60" cy="127" rx="66" ry="6"/>'+body}
return set
})()
