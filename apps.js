// Opens each company's own app from the MHome app on iPhone and iPad. On the website and the Echo Show these links stay hidden.
// The first five and Tesla open the app itself when it's installed. The other companies publish no such link, so those open the App Store page, which has an Open button.
const appLink=(()=>{
 const page=id=>'https://apps.apple.com/us/app/id'+id
 const list={
 sense:['Sense','https://home.sense.com/'],rheem:['EcoNet','https://www.rheem.com/ios_econet/'],fans:['Bond','https://bondhome.io/'],
 ecobee:['ecobee','https://ecobee.app.link/'],lg:['LG ThinQ','https://thinq.onelink.me/Gqaa/'],tesla:['Tesla','https://www.tesla.com/1/app/home'],govee:['Govee',page(1395696823)],
 lights:['Smart Life',page(1115101477)],mocreo:['Mocreo',page(6479643241)],unifi:['UniFi',page(1057750338)]
 }
 const inApp=/MHomeApp/.test(navigator.userAgent)
 // Returns whether there is a link to show here.
 return (link,id)=>{
 link.hidden=!inApp||!list[id]
 if(link.hidden)return false
 const [name,url]=list[id]
 link.href=url;link.target='_blank';link.rel='noopener noreferrer';link.textContent='Open '+name
 return true
 }
})()
for(const link of document.querySelectorAll('a[data-app]'))appLink(link,link.dataset.app)
