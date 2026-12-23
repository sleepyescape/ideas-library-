const V='assistant-1',F=['./','index.html','search.js','app.js','vosk.js','manifest.json','icon.png'];
self.addEventListener('install',e=>e.waitUntil(caches.open(V).then(c=>c.addAll(F)).then(()=>skipWaiting())));
self.addEventListener('activate',e=>e.waitUntil(caches.keys().then(k=>Promise.all(k.filter(x=>x.startsWith('assistant-')&&x!==V).map(x=>caches.delete(x)))).then(()=>clients.claim())));
self.addEventListener('fetch',e=>{if(e.request.method!=='GET'||e.request.url.includes('model-ru'))return;
  e.respondWith(caches.open(V).then(async c=>{const h=await c.match(e.request,{ignoreSearch:true});return h||fetch(e.request)}))});
