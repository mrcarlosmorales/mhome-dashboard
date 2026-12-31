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
// The colors in Govee's own scenes for these roof lights, then how the main layer moves and how fast. Looked up by name.
const library=new Map(`dracarys:ff3907 ff4b07 ff4707 ff4007 ff4a1c ff1707
greenreign:14aa32 1e9632 f3ff8b ffe611,k10
fireblood:ff3615 ff2614 ffa45a,s10
forest:ffff00 00ffff ffffff 94ff00 04ff00 b4ff00 47ffff e3ff00,f1
rustlingleaves:00ff00 01ff96 ffff00
universea:0000ff 00aaff 00ffff ffffff,b1
meteor:00aaff 00ffff ffffff
meteorshower:00dbff 00ffff ffffff 0000ff
auroraa:00ff00 00ffff aaff00 7fff00 ffff00 a0ffff,f10
aurorab:0fff08 0b07ff 07f8ff ff06e9 ffd372 cb85ff 0d4bff 52ff99,k2
lightninga:ffffff,b1
lightningb:ffffff,w2
lightningc:0000ff ffffff
starrysky:0000ff 007eff ffffff 00ecff
star:ffffff 6fffff
snowflakeb:fff9f7 6991ff fbfffb ffffff 8398ff ff80fd a2b1ff bd7fff,f10
spring:ff3800 ff7f00 00ff00 00ffff 8b00ff f1001d ff7500 ffc000
summer:33ffff 0000ff 00ffff ffc000 ffff00 0005ff
fall:ff3800 f1001d ff7500 ffc000 ff4b00 ff0000,s3
winter:ffffff b7ffff a6ffff 77ffff,f2
rainbowb:ff0000 ff7f00 ffff00 00ff00 00ffff 0000ff,s10
fireb:ff5907 ffffff ff6d07 ff4d07 ff0e07 ff0809 ff1507 ff2907,k10
firec:ff3e00 ff2800 ff5b00 ff6500 ff5100 ff7d00 ff5130 ff4700,s1
ripple:ffffff 42ffff 00a0ff 00b5ff 80ffff,f10
wavea:0000ff 007eff 00ecff
waveb:ff07fd 00ffff ff07ff ffa378,f10
deepsea:0064ff 0000ff 00ff96
desert:c87800 ffff00 ff6f00 ffa000 ff7300 ffc200 faff00,f10
karstcavea:bd00ff ff4900 ff9600 9eff00 14ffff 04ff00 00ff00 8b00ff
karstcaveb:8b00ff ff0000 ff7f00 00ff00 0000ff ffff00,b3
karstcavec:ff0000 ff7f00 ffff00 00ff00 0000ff 8b00ff,k10
glacier:0000ff 00ffff ffffff,f10
gobidesert:963200 c83c00 d23200 ff7f00 ffb400
moonlighta:ffff00 ffffa0 ffffff 000050 001ea0
moonlightb:ffffff ff8100 ff4907
cornfield:ff4100 ff8200 ff6300 ff9600 3c2300,b7
flowerfielda:d1005e ff0300 ff6c00 ffff00 ff7f00 ff0000 f500ff cf0062
flowerfieldb:0000ff ff0000 00ffff 00ff00 8b00ff ff7f00 ffff00,s10
volcanoa:ff0000 c80000 960000 320000,f10
volcanob:ff0000 ff2b06 ff5107 ff2a07 ff5907 ff1107 ff4507 ff3a07,k9
sunnya:00ffff 0000ff ffffff
sunnyb:ffff00 ffe700 c5fffd 2ac9ff
desertb:ff1e07 ff3707 ff5a07 ff3207 ff3107,f10
sandgrains:ff8330 ff7115 ff631a
watermelon:00ff00 ff5149 ff0000
sky:063efe b9d9ff 064efe 0743ff,k10
sailboat:1351fe ffffff 064efe 0c42ff ff960d 1947be,k10
newyears:00aaff 00ffff ffffff 8b00ff bb00ff ff3bff ff0000 ff3c50
christmasa:ff3800 ff7f00 00ff00 00ffff ff0000 f1001d ffffff,f10
christmasb:ff0000 00ff00,f10
halloweenb:8b00ff ff7f00,w10
valentinesday:ff2cff d800ff f500ff ff2000 f1001d a300ff ff4eff ffa5ff,s3
fireworksa:ff0000 0000ff 00ffff ffffff ffff00 8b00ff ff72ff,f10
fireworksb:ff0000 8b00ff 0000ff 00ffff ffffff ffff00,f10
ghosta:8b00ff ff74ff 00ffff ffffff dc00ff ff1dff e000ff ff52ff,f10
ghostb:0000ff ffffff,s10
partya:ff0000 00ffff 0000ff ffffff 8b00ff 00ff00 ff13ff ff7f00,f2
partyb:ff0000 ff7f00 ffff00 00ff00 00ffff 8b00ff,f10
partyc:ff0000 00ff00,b10
dancepartya:ff0000 00ffff 0000ff ffffff 8b00ff
dancepartyb:00ffff 8b00ff ffffff ff0000 ffff00,w10
discoa:ff0000 00ffff 0000ff ffffff 8b00ff
discob:ff0000 00ffff ffff00 00ff00,f10
carnival:ff0000 ff7f00 ffff00 7fff00 00ff00,b10
mothersday:ff0b00 e900ff cc00ff ff7fff ff3f00 ffffff
fathersday:0000ff 00ffff ffffff
christmastree:00c81e 00ff00 ffff00 ff3f42 0781ff ff7f00 ff0000 ff5d07
sled:96f1fe 5adffe 3cc8fe ff0000 500a00 ffffff ffac08 ff7f00,s10
christmasgift:ff0000 ff7f00 ffff00 00ff00 00ffff 8b00ff 07ff1e
easter:ff0000 00ff00 ffffff ff4f0f ffff00 ff0e07 bafe15,f10
thanksgiving:97fe08 ff2f07 ff9007 7bfe09 ff3107 ff8007 11fe07 ff0625,f10
whitelight:f4ffa5
sports:ff0000 0000ff 00ffff ffff00
sirena:ff0000 0000ff ffffff 00ffff,s2
sirenb:0000ff ff0000 ffffff,s10
gamea:8b00ff 0000ff ff13ff ff7f00 ff0000 ffffff 00ffff
gameb:ff0000 0000ff ffffff,b10
gamec:00ff41 00ff00 000bff 00b9ff f700ff ffffff a3ffff
gamed:8b00ff 00ff00 ffffff,s10
nighta:0000ff 9c00c8 8b00ff
nightb:254ffe ff06fd ffffff,s10
sleepa:ff7f00 ff4100 ffb000
sleepb:5a0cfe 0000ff 2cc0ff 3f63ff 5742fe,k1
sleepc:00ffff 8b00ff 0000ff 00ff00
morning:ffffff 00ffff 00ff96
afternoon:ffffff 00ffff 00c5ff
study:ffffff 7cffff b6ffff
business:ffffff 60ffff d0ffff
reading:ff7f00 ffb000 ffba00
work:ffffff 8fffff
leisurea:ff0000 ff6c00 ff7f00 ff5000 ec0026
leisureb:ff0000 00ff00 0b0bff ff7f00 0000ff 8b00ff ffffff,b10
meditationa:000078 003278 0000ff 007bff 000050
meditationc:00ff52
carea:501200 ff0000 ff2100 ff2300,f10
careb:ff0000 0000ff
fight:ff0000 00ffff ffff00 00ff00,f10
dreamlikea:1253fe 8b00ff 314eff ffffff 00ffff 36c9fe
dreamlikeb:1d53fe 6d37fe ff7947 ff485c ff61c2 591cff
underseaking:ffe308 ffcc2d 003c00 004600 c89600,k10
deepseab:000050 002850 7affda 0cfec0 08fff9 0654fe 1c81fe 0796ff,b10
awakena:ffd45a 07fec6 3c98fe aea1ff
awakenb:73ffba 82e4fe ffdd6f ffb150
awakenc:73ffba 82e4fe ffdd6f ffb150
dreamlanda:00ffff ffbbff cd00ff ffffff b900ff 00e0ff 0011ff 8b00ff,b10
dreamlandb:da07ff ffb707 ff3907 ff06d9 ff4007 ff078d,w10
dreamlandc:ff0000 ff6507 00ff00 0000ff 8b00ff ff3107 ff3907,f10
dreamlandd:00ff00 ffff00 0000ff 8b00ff 00ffff,w2
dreamlande:ff07cf de06fe 9607fe 4f07ff 0806ff 0717ff ff0000,k1
dreamlandf:f911ff 047aff 7700ff 00ff81 ff0096 ff0000 fff700 0065ff
energeticb:0000ff c300ff 00ffba 00ffe2 e700ff,f10
energeticc:0b07fe fff4f5 ff060e,w2
energeticd:ff0000 ff7f00 ffff00 00ff00 0000ff 8b00ff ffffff,s10
exciteda:ff0000 8b00ff ff2c00 ffff00 ff7f00 00ff00 00ffff ffffff,b1
excitedb:8b00ff 0000ff 00ffff 00ff00 ffff00 ff7f00,b10
excitedc:ff0000 00ff00 0000ff,f10
happya:ff0000 ff7f00 ffff00 00ffff 0000ff 00ff00 8b00ff,k10
happyb:ffe335 ffd700 ffde00 ffb500 ffff00,f10
enthusiastic:ff0000 ff7f00 ffff00 0000ff 7fff00 00ffff c700ff 00ff00,s10
profound:0000ff 007aff 00c7ff 00ffff 0071ff 00b2ff,s10
mysteriousa:ff0000 00ff00 0000ff ff7f00 ffff00 8b00ff ff70ff 00ffff,k10
mysteriousb:0000ff ffe5ee ffdfe6 ffafe3
quieta:6eff00 d5ff00,b1
longing:0000ff 007aff b3009b ff33ff 8c00ff 0071ff 8b00ff ff49ff,f1
warma:ff0000 ff5a00 ff7800 e50036 f2001c ff81ff,s10
warmb:ff5407 ff6a07,w10
stacking:ff0000 00ff00 0000ff,f2
releasea:0000ff 00ffff 00ff00 ffff00 ff7f00,f10
releaseb:ff0000 ff7f00 ffff00 00ff00 00ffff 0000ff ffffff
flowa:00ffff 00a3ff 0074ff
flowb:00ffff 004cff 0000ff
flash:548c47 449032 b79f32
swing:ff4100 ff8200 d40057 ff9600 ff6300 e30039 ffb900 de0044,b10
tensiona:500000 c80000 ff0000,b10
tensionb:ff0000 8b00ff 0000ff
rush:8b00ff 0000ff 00ffff f807fe,k10
heartbeata:ff0000
heartbeatb:ff0000 0000ff ff06e9 ffffff,s3
crazy:ff9100 ff0084 a700ff 2fff90,w10
poppina:ffff00 00ff00,f10
poppinb:ff0000 ffff00 00ff00 00ffff 8b00ff ff06d3
poppind:00ffff cc00ff ffffff 00ff00 00ffae 7500ff ff5900,k10
poppine:ff0000 0000ff 00ffff,s10
poppinf:34ffe9 0000ff da07ff,s6
popping:ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff ffffff,s4
poppinh:ff0000 ff4b07 ffff00 00ff00 0000ff 8b00ff ff0681 07f9ff,s2
poppini:ff0021 ff00fe 1600ff ffffff 00fff7 15ff00 ffed00 ff0600,b2
electrodancea:ff0000 00ff00 0000ff ff2f07 00ffff 8b00ff
electrodanceb:ff0000 00ff00 0000ff,f10
electrodancec:00ffff 005eff 00ffda 2aff00 00ff4c eb00ff 6800ff e800ff,f10
electrodanced:ff0000 ff7f00 ffff00 00ff00 0000ff 8b00ff ffffff 00ffff,f10
electrodancee:ff001b ff008c 9100ff e000ff f900ff ff0083 ff00dc dc00ff,s10
tango:00ffff 0000ff ff0000 ff7f00 f7ff8c,f9
chachaa:0000ff ff5407 ff0000 07ff5e 00ff00
chachab:ff0000 ff07f4 090eff 08fefc 08ff0a
waltza:ff0000 ffff00 0000ff 00ff9a ff76fb 00b0ff ffffff,b4
waltzb:ff0000 ff7f00
balleta:ff49cb 8b4efe fd06ff 8b00ff 2c07fe
balletb:fb98ff b837ff 2affed,k10
breakinga:00ffff 8b00ff 0000ff ff0000 00ff00 0008ff,s10
breakingb:00ffff ff0000 0000ff 00ff00 ff00e9,w10
latindance:8b00ff ff0089 df00ff ec25ff ffb4f5 ffffff ff0000,w10
jazza:ff0000 ff7f00 8b00ff 00fffe
jazzb:ff0000 ff7f00 0000ff 00ff00 8b00ff ff0cfd,w10
poledancea:00fff1 ff00d9 ff00ea 00fffc 00fff2 ffffff,s10
poledanceb:1768ff ff0000 0cff00 ff00fe fdff00 ffffff fcfbff,w10
streetdancea:ff0000 ff7f00 ffff00 00ff00 0000ff 00ffff
streetdanceb:ff0000 ff7f00 ffff00 00ff00 0000ff 8b00ff,f10
comedies:ff0000 ff7f00 ffff00 00ff00 0000ff 8b00ff ffffff
dramas:0000ff ff0000 00ffff ff00f8 00ffe2 0100ff 8b00ff,s10
romancea:00ffff ff00fa
romanceb:0000ff ff00ec 00ffff f000ff,s9
documentaries:99ff09 56fe76 00ff00 2afe2b 0000ff 357aff 103cfe,s3
sciencefictiona:ff0000 ff7f00 ffff00 00ff00 0000ff 8b00ff,b10
sciencefictionb:00ffff 0000ff
suspense:00ffff ff0000 00ff00 0000ff fe00ff,s9
warfilmsa:07ff25 ffe907 ff1307 ffffff
warfilmsb:0000ff ff0000 00ffff ffff00,w10
actiona:f800df ffffff 0000ff
actionb:0000ff ffff00 0908fe ff0b07 ff0000 00ff00,s5
actionc:ff0007 0003ff ff0004 ffc500 ff7f00 ff5300
actiond:8b00ff 00ff00,b10
high:ff0000 0014ff,w10
dancinga:0300ff 6700ff ff00dd 00ffda,s1
dancingb:8b00ff 0000ff 00ff00 ffff00 ff7f00 ff0000,f10
soothinga:00ffff 60c2fe 4cdffe,k1
soothingb:40affe 396dff 4a9aff 7bb4fe
shootinggamea:ff6e00 ffe400 ffac02 ffff00 ffe949 ff8e00 ff0003 ff0000
shootinggamec:00b2ff ff008b ff0000 ff4000 ffff00 ff3d00,s10
cardsgame:0300ff 2cff00 ff0700 ffd500 ffffff
racinggamea:ff7f00 0000ff 00ffff ff0000 00ff00 ff00f9 1100ff ffff00,s10
racinggameb:ff0000 ff4000 ffff00 ff00a0 ff00c3 8b00ff 0000ff 00ffff,f10
cosplay:0000ff 00ffff ff0000 8b00ff,b10
fightinggamea:ffffff ff0000 ff7f00 fff508,b10
fightinggameb:00b4ff ff006c ff0a00 ff5d00,s10
adventuregamea:ff0000 8b00ff,s10
adventuregameb:00ff00 ffff00 ffffff ff0000 0000ff
puzzlegamea:0000ff ff0000 ff07ff 07fdff,b10
puzzlegameb:ff0000 6e00ff ffffff 22ff00 ffff00,b10
puzzlegamec:ffff00 ff0000 0000ff 00ff00 8b00ff,f2
puzzlegamed:00ffff 8b00ff ff00ff 001fff ff00fb ff00e2 ff0000 ff00e8,k10
puzzlegamee:ffe021 ff2a03 03ff00 ffff00 ff0900 0dff00 b800ff 302eff
daze:d5ff27 ff8925 f8ff27 ff64c5 403afe c45dff ffffff
awaken:096eff 489eff fffdf5 ffffff
mdl:ffffff ff3e00 0aff98
gary:0000ff 2e7cfe 2e8aff,f10
zdpduo:ff5207 0000ff ff570c ff5809,b10
zdptrio:0000ff 3298ff ff3f09 ff5593 5b11fe ff7f00`.split('\n').map(r=>r.split(':')))
const ways={s:'slide',k:'back',b:'bounce',f:'fill',w:'wipe'}
// What a scene looks like. real means the colors are Govee's own. Without it they are guessed from the name, or null.
function scene(name){
 const key=name.toLowerCase().replace(/[^a-z0-9]/g,''), row=library.get(key)
 if(row){const [list,way]=row.split(',');return {colors:list.split(' ').map(c=>'#'+c),real:true,...(way?{move:ways[way[0]],speed:+way.slice(1)}:{})}}
 // A plain name such as Aurora is close to Aurora A.
 const near=library.get(key+'a')||library.get(key+'b');if(near)return {colors:near.split(',')[0].split(' ').map(c=>'#'+c)}
 const g=guesses.find(([word])=>word.test(name.toLowerCase()));return g?{colors:g[1]?g[1].split(' ').map(c=>'#'+c):party}:null
}
const party=['#ff1a1a','#ff9d00','#ffe600','#19e34b','#00b7ff','#8a3dff']
// What a light shows: its colors in order, whether they move, and whether they're a guess.
function shows(lamp){
 const e=lamp&&lamp.effect, look=lamp&&lamp.look||{}
 if(e&&e.kind==='sections')return {colors:e.colors.map(hex),levels:e.levels}
 if(e&&e.kind==='spots')return {colors:e.colors.map(hex)}
 if(e&&e.kind==='moving')return {colors:e.colors.map(hex),moving:true,move:e.move,speed:e.speed}
 if(e&&e.kind==='music')return {colors:e.auto?party:[hex(e.color)],moving:true,guess:true}
 if(e&&e.kind==='effect'){const s=['diy','snapshots'].includes(e.group)?null:scene(e.name);return {colors:party,...s,moving:true,guess:!s||!s.real}}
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
 // Runs the whole length of the roof, then back.
 if(move==='bounce'){const t=step%(2*n);return wrap(at-(t<n?t:2*n-t))}
 if(move==='fill'){const t=step%(2*n);return t<n?(at<t?-1:wrap(at-t)):(at<=t-n?wrap(at-t):-1)}
 if(move==='wipe')return at<=step%(n+1)?wrap(at):-1
 return wrap(at+step)
}
const calm=window.matchMedia&&matchMedia('(prefers-reduced-motion: reduce)')
function fill(svg){svg.classList.add('house');svg.innerHTML=art}
// Time between steps. At the lights' own speed a bounce takes up to two minutes to reach the end of the roof and looks like a slide,
// so the drawing crosses in about 4 to 9 seconds. No bulb goes through its colors more than 2.5 times a second, to avoid flashing.
function pace(now,n){
 if(!now.speed)return 900
 return 1000/(now.move==='bounce'?Math.min(n/(9-.5*now.speed),2.5*now.colors.length):now.speed*.55)
}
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
 if(now.moving&&!(calm&&calm.matches)){let step=0;g.timer=setInterval(()=>{if(!svg.isConnected)clearInterval(g.timer);else if(!document.hidden)paint(++step)},pace(now,n))}
}
// Send a look to the lights over the home Wi-Fi, then tell the service what they show now.
// Home runs this for the light page, so it still finishes when that page is closed early.
async function send(api,token,name,raw){
 const look=JSON.parse(raw);let why='away'
 try{why=await window.webkit.messageHandlers.roof.postMessage({step:look.kind==='spots'?'paint':'move',colors:look.colors,...(look.kind==='moving'?{move:look.move,speed:look.speed}:{}),...(look.bright?{bright:look.bright}:{})})}catch(e){}
 if(why!=='ok')return {ok:false,why}
 for(const wait of [0,2000,5000]){
 if(wait)await new Promise(r=>setTimeout(r,wait))
 const ctrl=new AbortController(), limit=setTimeout(()=>ctrl.abort(),30000)
 try{const r=await fetch(api+'/govee',{method:'POST',headers:{Authorization:'Bearer '+token},body:JSON.stringify({light:name,step:'shown',look}),cache:'no-store',redirect:'error',signal:ctrl.signal});if(r.ok){const data=await r.json();if(data.ok)return data}}catch(e){}finally{clearTimeout(limit)}
 }
 return {ok:false,why:'unsaved'}
}
return {fill,light,hue,strip,says,shows,hex,tone,moves,send,scene}
})()
