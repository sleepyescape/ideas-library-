const { chromium } = require('playwright');
const path=require('path'),fs=require('fs');
const [src,out,wait='4500',only]=process.argv.slice(2);
(async()=>{fs.mkdirSync(out,{recursive:true});
const b=await chromium.launch();const p=await b.newPage({viewport:{width:1280,height:720},deviceScaleFactor:+(process.env.DSF||1)});
const errs=[];p.on('console',m=>{if(m.type()==='error')errs.push(m.text())});p.on('pageerror',e=>errs.push('PAGEERR '+e.message));
await p.goto('file://'+path.resolve(src));await p.addStyleTag({content:'#ui{display:none!important}'});
await p.waitForTimeout(1500);
const n=await p.evaluate(()=>document.querySelectorAll('.slide').length);
const list=only?only.split(',').map(Number):[...Array(n).keys()].map(i=>i+1);
for(const i of list){await p.evaluate(i=>{location.hash='#'+i;},i);await p.reload();await p.addStyleTag({content:'#ui{display:none!important}'});
 await p.waitForTimeout(+wait);await p.screenshot({path:path.join(out,String(i).padStart(2,'0')+'.png')});}
console.log(errs.join('\n')||'no errors');await b.close();})();
