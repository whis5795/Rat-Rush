const version='rata-rush-wifi-3'
const files=['./','manifest.webmanifest','iconos/miel-48.png','iconos/miel-180.png','iconos/miel-192.png','iconos/miel-512.png','iconos/miel-seguro.png']
self.addEventListener('install',e=>e.waitUntil(caches.open(version).then(c=>c.addAll(files)).then(()=>self.skipWaiting())))
self.addEventListener('activate',e=>e.waitUntil((async()=>{
 for(const key of await caches.keys())if(key!==version&&key.startsWith('rata-rush-wifi-'))await caches.delete(key)
 await self.clients.claim()
})()))
self.addEventListener('fetch',e=>{
 const req=e.request
 if(req.method!=='GET'||!files.some(path=>new URL(path,self.registration.scope).href===req.url))return
 e.respondWith((async()=>{
  const cache=await caches.open(version)
  try{
   const res=await fetch(req)
   if(res.ok)await cache.put(req,res.clone())
   return res
  }catch{return (await cache.match(req))||Response.error()}
 })())
})
