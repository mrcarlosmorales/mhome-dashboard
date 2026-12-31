// Keeps a page current. MHome's service says when something changed, and the page then reads it again.
// The page's own timer still runs, so nothing depends on this line staying open.
function follow(token,load){
 let line=null
 if(!token||!window.ReadableStream||!window.AbortController)return
 async function listen(){
 if(line||document.hidden)return
 const ctrl=line=new AbortController(), limit=setTimeout(()=>ctrl.abort(),195000);let opened=false
 try{
 const res=await fetch(api+'/events',{headers:{Authorization:'Bearer '+token},signal:ctrl.signal,cache:'no-store',redirect:'error'})
 if(res.ok&&res.body){
 opened=true
 const reader=res.body.getReader(), text=new TextDecoder();let rest=''
 while(!ctrl.signal.aborted){
 const part=await reader.read();if(part.done)break
 rest+=text.decode(part.value,{stream:true})
 const packets=rest.split('\n\n');rest=packets.pop()
 if(packets.some(p=>p.startsWith('event: news')))load()
 }
 }
 }catch(e){}finally{clearTimeout(limit);if(line===ctrl){line=null;setTimeout(listen,opened?3000:60000)}}
 }
 document.addEventListener('visibilitychange',()=>{if(document.hidden){if(line)line.abort();line=null}else{load();listen()}})
 listen()
}
