// Поиск ответа: сравнение начал слов с весом редких слов. Работает и в браузере, и в node (для тестов).
(function(root){
const STOP=new Set('и в во на о об обо по с со к ко у за из от до для не ни а но или что чём чем как какой какая какие каков это мне мной меня ты расскажи рассказать расскажите скажи объясни про прошу пожалуйста вопрос билет тема такое такой такая есть был была были быть ли же бы то том там его её их всё все почему зачем когда где кто можешь хочу знаешь знать давай ответь нужно слушай ну вот разных разные'.split(' '));
const NUM=['перв','втор','трет','четв','пят','шест','седьм','восьм','девят','десят','одиннадцат','двенадцат','тринадцат'];
const CARD=['один','два','три','четыре','пять','шесть','семь','восемь','девять','десять','одиннадцать','двенадцать','тринадцать'];
const SYN={'эан':'экономически активное население','опж':'продолжительность жизни','скр':'суммарный коэффициент рождаемости','мот':'международная организация труда','ввп':'валовой внутренний продукт','маткапитал':'материнский капитал','студенты':'студентов','китае':'китай','китая':'китай'};
const words=t=>t.toLowerCase().replace(/ё/g,'е').match(/[а-яa-z0-9]+/g)||[];
const stem=w=>w.length>7?w.slice(0,w.length-3).slice(0,9):w.length>4?w.slice(0,w.length-(w.length>5?2:1)):w;
function toks(t,q){let r=[];for(const w of words(t)){if(q&&SYN[w])r.push(...words(SYN[w]));else r.push(w)}
  return [...new Set(r.filter(w=>w.length>2&&!STOP.has(w)).map(stem))]}
const same=(a,b)=>a===b||(a.length>3&&b.length>3&&(a.startsWith(b)||b.startsWith(a))&&Math.abs(a.length-b.length)<4);
function build(base){const docs=[];
  base.t.forEach((t,ti)=>t.s.forEach((s,si)=>docs.push({ti,si,h:toks(s.h),b:toks(s.t.join(' ')),d:s.t.map(x=>{const m=x.match(/^([^—:.(]{3,60}?)\s*(?:\([^)]*\))?\s*(?:—|:)/);return m?toks(m[1]):[]})})));
  const titles=base.t.map(t=>toks(t.title));
  const idf=w=>{let n=0;for(const d of docs)if(d.h.some(x=>same(x,w))||d.b.some(x=>same(x,w)))n++;for(const l of titles)if(l.some(x=>same(x,w)))n++;return n?Math.log(1+docs.length/n):0};
  const vocab=[...new Set(base.t.flatMap(t=>[t.title,...t.s.flatMap(s=>[s.h,...s.t])]).flatMap(words).filter(w=>w.length>=8&&/^[а-я]+$/.test(w)))];
  return {base,docs,titles,idf,vocab,known:new Set(vocab.map(stem))}}
function number(q){const w=words(q);if(!w.some(x=>/^билет/.test(x)))return 0;
  for(const x of w){if(/^\d+$/.test(x))return +x;const c=CARD.indexOf(x);if(c>=0)return c+1}
  for(let i=NUM.length-1;i>=0;i--)if(w.some(x=>x.startsWith(NUM[i])))return i+1;return 0}
// Редкие термины распознаватель слышит как похожие слова или рвёт на куски: подбираем ближайшее слово базы.
function dist(a,b){let p=[...Array(b.length+1).keys()];for(let i=1;i<=a.length;i++){let c=[i];for(let j=1;j<=b.length;j++)c[j]=Math.min(p[j]+1,c[j-1]+1,p[j-1]+(a[i-1]!==b[j-1]));p=c}return p[b.length]}
function repair(ix,q){const w=words(q),out=[];for(let i=0;i<w.length;){let best=null;
    for(let n=3;n>=1;n--){if(i+n>w.length)continue;const part=w.slice(i,i+n),s=part.join('');if(s.length<7||(n===1&&(ix.known.has(stem(s))||ix.idf(stem(s))))||(n>1&&part.some((x,k)=>STOP.has(x)&&!(k===0&&(x==='про'||x==='от'))||x.length>2&&!STOP.has(x)&&(ix.known.has(stem(x))||ix.idf(stem(x))))))continue;
      for(const v of ix.vocab){if(Math.abs(v.length-s.length)>4)continue;const r=1-dist(s,v)/Math.max(s.length,v.length);if(r>=(n===1?.68:.72)&&(!best||r>best.r+.02))best={r,v,n}}}
    if(best){out.push(best.v);i+=best.n}else out.push(w[i++])}return out.join(' ')}
// Частые ослышки распознавателя на терминах базы.
const HEAR=[[/(?:про )?про ?(?:на ?тал|анатом|натур)\S*(?: и?ст\S*)?(?: скую| ская)?/g,'про пронаталистская'],[/от ?куда чувств\S*|от ?ход ?н[иеа]\S*(?: (?:чест|чувств)\S*)?/g,'отходничество'],[/(?:меж|лишь|между) ?по ?(?:кол|ка лен)\S*(?: ?\S*ски\S*)?/g,'межпоколенческие'],[/(?:по )?(?:рода|рада|продаю|родо) ?(?:его|р?ев\S*)/g,'радаеву'],[/эмиграц/g,'миграц'],[/фтор(?:а|ой|ый)?(?= |$)/g,'второй']];
function find(ix,q0){let h=words(q0).join(' ');for(const[a,b]of HEAR)h=h.replace(a,b);const q=repair(ix,h);
  const n=number(q);if(n&&ix.base.t.some(t=>+t.n===n))return{ti:ix.base.t.findIndex(t=>+t.n===n),si:-1,score:1};
  const Q=toks(q,true).map(w=>({w,v:ix.idf(w)}));const all=Q.reduce((a,x)=>a+(x.v||3),0);if(!all)return null;
  const cov=l=>Q.reduce((a,x)=>a+(l.some(y=>same(y,x.w))?x.v:0),0)/all;
  // вопрос совпал с определением «термин — …»: отвечаем прямо с него
  let bd=null;for(const d of ix.docs)d.d.forEach((l,pi)=>{if(!l.length||l.length>4)return;const c=cov(l),bk=l.filter(y=>Q.some(x=>same(x.w,y))).length/l.length;
    if(c>=.95&&bk>=.95&&!bd)bd={ti:d.ti,si:d.si,pi,score:1}});
  // насколько вопрос закрывает название билета и насколько название закрыто вопросом
  let bt=null;ix.titles.forEach((l,ti)=>{const c=cov(l),tot=l.reduce((a,w)=>a+ix.idf(w),0)||1,
    back=l.reduce((a,y)=>a+(Q.some(x=>same(x.w,y))?ix.idf(y):0),0)/tot,s=.6*c+.4*back;if(!bt||s>bt.s)bt={ti,c,back,s}});
  let bs=null;for(const d of ix.docs){const h=cov(d.h),b=cov(d.b),t=cov(ix.titles[d.ti]);
    const u=Q.reduce((a,x)=>a+([d.h,d.b,ix.titles[d.ti]].some(l=>l.some(y=>same(y,x.w)))?x.v:0),0)/all;
    const s=.45*h+.3*b+.25*u+.0*t;if(!bs||s>bs.s)bs={ti:d.ti,si:d.si,s,u,h}}
  if(bd&&(/что (такое|значит|это)|кто так|определени/i.test(q)||bt.c<.95))return bd;
  if(bt.c>=.95&&!/что (такое|значит)|кто так/i.test(q))return{ti:bt.ti,si:-1,score:bt.s};
  if(bt.c>=.6&&(bt.s>=.5||bt.c>=.95)&&!(bs.h>=.95&&bt.back<.5))return{ti:bt.ti,si:-1,score:bt.s};
  const hit=Q.filter(x=>x.v&&[ix.docs.find(d=>d.ti===bs.ti&&d.si===bs.si)].some(d=>[d.h,d.b,ix.titles[d.ti]].some(l=>l.some(y=>same(y,x.w))))).length;
  if(bs.u>=.55&&(hit>1||Q.every(x=>x.v)))return{ti:bs.ti,si:bs.si,score:bs.s};
  if(bt.c>=.5)return{ti:bt.ti,si:-1,score:bt.s};
  return null}
root.Search={build,find,repair};if(typeof module!=='undefined')module.exports=root.Search;
})(typeof window!=='undefined'?window:globalThis);
