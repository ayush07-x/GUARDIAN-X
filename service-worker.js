const CACHE_NAME="guardian-x-v43-shell";
const APP_SHELL=["./assets/labels-hi-v43.js?v=43.0","./assets/language-v43.js?v=43.0","./assets/customer-ux-v43.js?v=43.0","./assets/customer-ux-v43.css?v=43.0","./assets/experience-v42.js?v=43.0", "./assets/experience-v42.css?v=43.0", "./assets/icons-v42/ai.svg", "./assets/icons-v42/billing.svg", "./assets/icons-v42/chart.svg", "./assets/icons-v42/checks.svg", "./assets/icons-v42/demo.svg", "./assets/icons-v42/device.svg", "./assets/icons-v42/flame.svg", "./assets/icons-v42/health.svg", "./assets/icons-v42/home.svg", "./assets/icons-v42/incidents.svg", "./assets/icons-v42/live.svg", "./assets/icons-v42/lock.svg", "./assets/icons-v42/map.svg", "./assets/icons-v42/notifications.svg", "./assets/icons-v42/settings.svg", "./assets/icons-v42/smoke.svg", "./assets/icons-v42/support.svg", "./assets/icons-v42/temperature.svg", "./assets/icons-v42/users.svg", "./assets/icons-v42/voice.svg", "./assets/icons-v42/workspace.svg","./assets/safety-v41.js?v=43.0","./assets/safety-v41.css?v=43.0","./assets/customer-home-v39.css?v=43.0","./assets/customer-home-v39.js?v=43.0","./assets/customer-admin-v39.js?v=43.0","./assets/billing-v38.js?v=43.0","./assets/billing-v38.css?v=43.0","./assets/spatial-v37.js?v=43.0","./assets/spatial-v37.css?v=43.0","./assets/overview-v36.css?v=43.0","./assets/overview-v36.js?v=43.0","./assets/operations-ui.js?v=43.0","./assets/operations-ui.css?v=43.0","./assets/guardian-x-icons-v34.png","./assets/motion-ui.js?v=43.0","./assets/premium-ui.css?v=43.0","./assets/premium-ui.js?v=43.0","./assets/guardian-x-icons-v32.png","./assets/guardian-x-brand-v31.png","./assets/fleet-center.js?v=43.0","./assets/fleet-center.css?v=43.0","./","./index.html","./style.css?v=43.0","./script.js?v=43.0","./assets/command-ui.css?v=43.0","./assets/command-ui.js?v=43.0","./assets/guardian-x-shield-v14-transparent.png","./assets/response-center.js?v=43.0","./assets/response-center.css?v=43.0","./manifest.webmanifest","./icons/icon-192.png","./icons/icon-512.png"];
self.addEventListener("install",event=>{event.waitUntil(caches.open(CACHE_NAME).then(c=>c.addAll(APP_SHELL)).then(()=>self.skipWaiting()))});
self.addEventListener("activate",event=>{event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k!==CACHE_NAME).map(k=>caches.delete(k)))).then(()=>self.clients.claim()))});
self.addEventListener("fetch",event=>{
 const req=event.request;const u=new URL(req.url);
 if(u.origin!==self.location.origin||req.method!=="GET")return;
 // Never store authenticated API, incident photographs, floor plans, PDF exports or secrets.
 if(u.pathname.startsWith('/api/')||u.pathname==='/sensor'||u.pathname.startsWith('/deployments/'))return;
 const shell=APP_SHELL.some(p=>new URL(p,self.registration.scope).pathname===u.pathname);
 if(!shell)return;
 event.respondWith(fetch(req,{cache:"no-store"}).then(resp=>{if(resp.ok){const copy=resp.clone();caches.open(CACHE_NAME).then(c=>c.put(req,copy));}return resp;}).catch(()=>caches.match(req).then(x=>x||Response.error())));
});
self.addEventListener('push',event=>{
 let p={title:'GUARDIAN-X ALERT',body:'New incident event',url:'/',tag:'guardian-x-alert'};
 try{p={...p,...event.data.json()};}catch{}
 event.waitUntil(self.registration.showNotification(p.title,{body:p.body,tag:p.tag||'guardian-x',renotify:true,requireInteraction:true,icon:'./icons/icon-192.png',badge:'./icons/icon-192.png',data:{url:p.url||'/'}}));
});
self.addEventListener('notificationclick',event=>{
 event.notification.close();const dest=new URL(event.notification.data?.url||'/',self.location.origin);
 if(dest.origin!==self.location.origin)return;
 event.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(cs=>{for(const c of cs){if(c.url.startsWith(dest.origin)){c.focus();return;}}return clients.openWindow(dest.pathname+dest.search);}));
});
