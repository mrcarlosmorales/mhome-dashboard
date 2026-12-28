// Shared passkey helpers for the login and access pages.
const API='https://mhome-dashboard-mrcarlosmorales.onrender.com'
const toBytes=t=>Uint8Array.from(atob(t.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0))
const toText=b=>btoa(String.fromCharCode(...new Uint8Array(b))).replace(/\+/g,'-').replace(/\//g,'_').replace(/=+$/,'')
const canPasskey=()=>!!(window.PublicKeyCredential&&navigator.credentials)
async function post(path,body,token){
 const ctrl=new AbortController(), limit=setTimeout(()=>ctrl.abort(),70000)
 let res,data=null
 try{
 res=await fetch(API+path,{method:'POST',body:typeof body==='string'?body:JSON.stringify(body||{}),headers:token?{Authorization:'Bearer '+token}:{},cache:'no-store',redirect:'error',signal:ctrl.signal})
 try{data=await res.json()}catch(e){}
 }catch(e){throw Error('Can’t reach the dashboard service. It may be waking up, so try again in a minute.')}
 finally{clearTimeout(limit)}
 if(!res.ok){const problem=Error(data&&data.error||(res.status===401?'Confirm it’s you again.':'Something went wrong. Try again.'));problem.status=res.status;throw problem}
 return data
}
async function ask(run){
 try{return await run()}catch(e){
 if(e.name==='InvalidStateError')throw Error('This device already has a passkey for this account. Use Log in instead.')
 throw Error('The passkey step was canceled or timed out. Try again.')
 }
}
async function usePasskey(admin){
 if(!canPasskey())throw Error('This browser doesn’t support passkeys.')
 const o=(await post('/auth/options')).options
 const c=await ask(()=>navigator.credentials.get({publicKey:{challenge:toBytes(o.challenge),rpId:o.rpId,timeout:o.timeout,userVerification:'required'}}))
 return post('/auth/login',{admin:!!admin,credential:{id:c.id,rawId:toText(c.rawId),type:c.type,response:{clientDataJSON:toText(c.response.clientDataJSON),authenticatorData:toText(c.response.authenticatorData),signature:toText(c.response.signature)}}})
}
const checkInvite=invite=>post('/auth/invite',{invite})
async function makePasskey(invite,o){
 if(!canPasskey())throw Error('This browser doesn’t support passkeys. Open the invitation in Safari or Chrome.')
 const c=await ask(()=>navigator.credentials.create({publicKey:{rp:o.rp,user:{...o.user,id:toBytes(o.user.id)},challenge:toBytes(o.challenge),pubKeyCredParams:o.pubKeyCredParams,timeout:o.timeout,attestation:'none',authenticatorSelection:o.authenticatorSelection,excludeCredentials:(o.excludeCredentials||[]).map(x=>({type:'public-key',id:toBytes(x.id)}))}}))
 return post('/auth/register',{invite,credential:{id:c.id,rawId:toText(c.rawId),type:c.type,response:{clientDataJSON:toText(c.response.clientDataJSON),attestationObject:toText(c.response.attestationObject)}}})
}
