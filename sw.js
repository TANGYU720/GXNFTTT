const C='nf-device-v2';
self.addEventListener('install',e=>self.skipWaiting());
self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));
self.addEventListener('fetch',e=>{
  if(e.request.method!=='GET')return;
  e.respondWith(caches.open(C).then(c=>c.match(e.request).then(r=>{
    const net=fetch(e.request).then(resp=>{if(resp.ok)c.put(e.request,resp.clone());return resp;}).catch(()=>r);
    return r||net;
  })));
});
