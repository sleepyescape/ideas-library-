const $=id=>document.getElementById(id),MODEL=new URL('model-ru.tar.gz',location.href).href;
let model=null,base=null,ix=null,mic=null,cur=null,run=0;
// --- хранение базы на телефоне
const idb=()=>new Promise((ok,no)=>{const r=indexedDB.open('assistant',1);r.onupgradeneeded=()=>r.result.createObjectStore('kv');r.onsuccess=()=>ok(r.result);r.onerror=()=>no(r.error)});
async function kv(mode,fn){const d=await idb();return new Promise((ok,no)=>{const t=d.transaction('kv',mode),r=fn(t.objectStore('kv'));t.oncomplete=()=>ok(r.result);t.onerror=()=>no(t.error)})}
const say=t=>{$('status').textContent=t;$('status').hidden=!t};
function show(id){for(const s of ['setup','home','ans'])$(s).hidden=s!==id;$('foot').hidden=id==='setup'}
function ready(){if(base&&model)show('home')}
function setBase(b){if(!b||!Array.isArray(b.t)||!b.t.length||!b.t.every(t=>t.title&&Array.isArray(t.s)&&t.s.every(s=>Array.isArray(s.t))))throw Error('bad');
  base=b;ix=Search.build(b);$('bMsg').textContent='База загружена: '+b.t.length+' тем.';$('bBase').hidden=true;
  $('list').replaceChildren(...b.t.map((t,i)=>{const li=document.createElement('li'),x=document.createElement('button');x.textContent=t.title;x.onclick=()=>answer({ti:i,si:-1},'');li.append(x);return li}));}
$('bBase').onclick=()=>$('file').click();
$('file').onchange=async e=>{const f=e.target.files[0];e.target.value='';if(!f)return;
  try{const b=JSON.parse(await f.text());setBase(b);await kv('readwrite',s=>s.put(b,'base'));ready()}catch{$('bMsg').textContent='Это не файл базы. Нужен baza-biletov.json из чата.'}};
$('reset').onclick=()=>{hush();$('bBase').hidden=false;$('bMsg').textContent='Выберите новый файл базы.';base=null;show('setup');$('bModel').hidden=!!model};
async function loadModel(){$('bModel').disabled=true;$('bar').hidden=false;$('sMsg').textContent='Загружаю распознавание. Не закрывайте страницу.';
  try{model=await Vosk.createModel(MODEL);localStorage.model='1';$('sMsg').textContent='Распознавание готово.';$('bModel').hidden=true;ready()}
  catch{$('sMsg').textContent='Не загрузилось. Проверьте интернет и попробуйте ещё раз.';$('bModel').disabled=false}
  $('bar').hidden=true}
$('bModel').onclick=()=>{navigator.storage?.persist?.();loadModel()};
// --- голос ответа
const voice=()=>{const v=speechSynthesis.getVoices().filter(v=>/^ru/i.test(v.lang));return v.find(v=>v.localService)||v[0]};
function hush(){run++;speechSynthesis.cancel();$('stop').disabled=true;document.querySelector('.now')?.classList.remove('now')}
function speak(ps){hush();const my=run,v=voice();if(!v){say('На телефоне нет русского голоса: ответ можно прочитать. Голос скачивается в настройках озвучивания текста.');return}
  say('');$('stop').disabled=false;let k=0;
  const parts=ps.flatMap(p=>(p.textContent.match(/[^.!?;]+[.!?;]*\s*/g)||[]).reduce((a,s)=>{const l=a[a.length-1];if(l&&(l+s).length<180)a[a.length-1]=l+s;else a.push(s);return a},[]).filter(t=>/[а-яa-z0-9]/i.test(t)).map(t=>({p,t})));
  (function go(){if(my!==run)return;document.querySelector('.now')?.classList.remove('now');if(k>=parts.length){$('stop').disabled=true;return}
    const {p,t}=parts[k++];p.classList.add('now');p.scrollIntoView({block:'center',behavior:'smooth'});
    const u=window._u=new SpeechSynthesisUtterance(t);u.lang='ru-RU';u.voice=v;u.onend=go;u.onerror=e=>{if(my===run&&e.error!=='canceled'&&e.error!=='interrupted'){$('stop').disabled=true;say('Голос не включился. Нажмите «Спросить» ещё раз.')}};speechSynthesis.speak(u)})()}
function answer(r,q){show('ans');$('heard').textContent=q?'Вы спросили: '+q:'';$('text').replaceChildren();cur=r;
  if(!r){hush();$('title').textContent='В базе такого не нашёл';const p=document.createElement('p');p.textContent=q?'Попробуйте спросить другими словами.':'';$('text').append(p);$('next').disabled=true;return}
  const t=base.t[r.ti];$('title').textContent=t.title;const ps=[];
  (r.si<0?t.s:[t.s[r.si]]).forEach(s=>{const h=document.createElement('h3');h.textContent=s.h;$('text').append(h);if(r.pi===undefined)ps.push(h);
    s.t.forEach((x,i)=>{const p=document.createElement('p');p.textContent=x;$('text').append(p);if(i>=(r.pi||0))ps.push(p)})});
  $('next').disabled=r.si>=0&&r.si>=t.s.length-1||r.si<0&&r.ti>=base.t.length-1;scrollTo(0,0);speak(ps)}
$('next').onclick=()=>{if(cur)answer(cur.si<0?{ti:cur.ti+1,si:-1}:{ti:cur.ti,si:cur.si+1},'')};
function ask(q){q=q.trim();if(!q)return;
  if(/^(стоп|хватит|замолчи)$/.test(q)){hush();return}
  if(/^(дальше|продолжай|следующий)$/.test(q)&&cur&&!$('next').disabled){$('next').click();return}
  answer(Search.find(ix,q),q)}
// --- микрофон: слушает только после нажатия, до конца фразы
async function listen(){hush();let st;try{st=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:true,noiseSuppression:true,channelCount:1}})}
  catch{say('Нет доступа к микрофону. Разрешите его в настройках браузера.');return}
  const C=window.AudioContext||window.webkitAudioContext,ctx=new C();await ctx.resume();
  const rec=new model.KaldiRecognizer(ctx.sampleRate),src=ctx.createMediaStreamSource(st),pr=ctx.createScriptProcessor(4096,1,1);
  mic={stop(){if(!mic)return;mic=null;clearTimeout(tm);pr.disconnect();src.disconnect();st.getTracks().forEach(t=>t.stop());ctx.close();rec.remove();$('ask').textContent='Спросить';$('ask').classList.remove('rec')},
    finish(){rec.retrieveFinalResult()}};
  const me=mic,done=t=>{if(mic!==me)return;me.stop();if(t){say('');ask(t)}else say('Не расслышал. Нажмите «Спросить» и повторите.')};
  const tm=setTimeout(()=>me.finish(),15000);
  rec.on('partialresult',m=>{if(mic===me&&m.result.partial)say(m.result.partial)});
  rec.on('result',m=>{if(m.result.text||ending)done(m.result.text)});let ending=false;me.finish=()=>{ending=true;rec.retrieveFinalResult();setTimeout(()=>done(''),3000)};
  pr.onaudioprocess=e=>{if(mic===me&&!ending)rec.acceptWaveform(e.inputBuffer)};src.connect(pr);pr.connect(ctx.destination);
  $('ask').textContent='Слушаю. Нажмите, когда закончите';$('ask').classList.add('rec');say('Говорите')}
let busy=false;$('ask').onclick=async()=>{if(mic){mic.finish();return}if(busy)return;busy=true;try{speechSynthesis.speak(new SpeechSynthesisUtterance(''));await listen()}catch(e){console.error(e);mic?.stop();say('Микрофон не запустился. Попробуйте ещё раз.')}busy=false};
$('stop').onclick=hush;$('homeB').onclick=()=>{hush();mic?.stop();say('');show('home')};
$('f').onsubmit=e=>{e.preventDefault();mic?.stop();ask($('typed').value);$('typed').value='';$('typed').blur()};
speechSynthesis.getVoices();
(async()=>{show('setup');if('serviceWorker'in navigator)navigator.serviceWorker.register('sw.js').catch(()=>{});
  try{const b=await kv('readonly',s=>s.get('base'));if(b)setBase(b)}catch{}
  if(localStorage.model)loadModel()})();
