// node check.mjs [shots|phone]  (phone: only retakes the phone shots) : overlap sweep 360-1800 px, word search, behaviour, icon grid, and with "shots" the screenshots in shots3/
import {spawn} from 'node:child_process';import {mkdtempSync,writeFileSync,mkdirSync,rmSync} from 'node:fs';import {tmpdir} from 'node:os';
const dir=import.meta.dirname,prof=mkdtempSync(tmpdir()+'/kit2-');
const ch=spawn('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',['--headless=new','--remote-debugging-port=0','--no-first-run','--user-data-dir='+prof,'about:blank'],{stdio:['ignore','ignore','pipe']});
const wsu=await new Promise(r=>{let b='';ch.stderr.on('data',d=>{b+=d;const m=b.match(/ws:\/\/\S+/);m&&r(m[0])})});
const ws=new WebSocket(wsu);await new Promise(r=>ws.onopen=r);let n=0;const wait={};ws.onmessage=e=>{const m=JSON.parse(e.data);if(m.id)wait[m.id](m)};
let sid;const cd=(method,params={})=>new Promise((r,j)=>{const id=++n;wait[id]=m=>m.error?j(new Error(method+' '+m.error.message)):r(m.result);ws.send(JSON.stringify({id,method,params,sessionId:sid}))});
const {targetId}=await cd('Target.createTarget',{url:'about:blank'});sid=(await cd('Target.attachToTarget',{targetId,flatten:true})).sessionId;await cd('Page.enable');
const ev=async x=>{const r=await cd('Runtime.evaluate',{expression:x,returnByValue:true,awaitPromise:true});if(r.exceptionDetails)throw new Error(r.exceptionDetails.exception?.description);return r.result.value};
const nap=ms=>new Promise(r=>setTimeout(r,ms));
const size=(w,h=900,s=1)=>cd('Emulation.setDeviceMetricsOverride',{width:w,height:h,deviceScaleFactor:s,mobile:false});
const end=async()=>{ws.close();ch.kill();await nap(500);try{rmSync(prof,{recursive:true,force:true})}catch{}process.exit(0)};
let q=0;const go=async h=>{await cd('Page.navigate',{url:'file://'+dir+'/index.html?'+(++q)+'#'+h});await nap(350)};
const shot=async(name,w,h,s=1,clip)=>{await size(w,w<640?844:900,s);await go(h);await nap(450);mkdirSync(dir+'/shots3',{recursive:true});writeFileSync(dir+'/shots3/'+name+'.png',Buffer.from((await cd('Page.captureScreenshot',{format:'png',...(clip&&{clip:{x:0,y:0,...clip,scale:1}})})).data,'base64'))};
const phone=async()=>{for(const [n,w,h] of [["home-list-390-dark",390,"group=repo&dark"],["home-list-390-light",390,"group=repo&light"],["home-status-390-dark",390,"group=move&dark"],["backlog-forge-390-dark",390,"backlog&repo=forge&dark"],["done-forge-390-dark",390,"done&repo=forge&dark"],["empty-a-backlog-390-dark",390,"demo=backlog&dark"],["empty-c-first-390-dark",390,"demo=first&dark"],["empty-d-repo-390-dark",390,"demo=repo&dark"],["home-needs-390-dark",390,"needs&dark"],["home-list-360-dark",360,"group=repo&dark"],["home-list-520-dark",520,"group=repo&dark"]])await shot(n,w,h,3)};
if(process.argv[2]=='phone'){await phone();await end()}
const probe=()=>{const out=[],clip=(el,r)=>{let [l,t,R,b]=[r.left,r.top,r.right,r.bottom];for(let p=el;p&&p!=document.body;p=p.parentElement){const s=getComputedStyle(p);if(s.overflowX!='visible'||s.overflowY!='visible'){const c=p.getBoundingClientRect();l=Math.max(l,c.left);t=Math.max(t,c.top);R=Math.min(R,c.right);b=Math.min(b,c.bottom)}}return [l,t,R,b]};
 for(const row of document.querySelectorAll('.row,.cols,.gh,.dr,.nil,.nil .do,.sk,.foot,.rl,.nav,.tok,.pool,.fh,.lh,.top,.strip,.wh button,.fs,.fw button,.vb button')){if(!row.getClientRects().length)continue;const it=[];const w=document.createTreeWalker(row,NodeFilter.SHOW_TEXT);
  while(w.nextNode()){const x=w.currentNode;if(!x.data.trim()||x.parentElement.closest('.sr')||getComputedStyle(x.parentElement).visibility=='hidden')continue;const g=document.createRange();g.selectNodeContents(x);for(const r of g.getClientRects()){const c=clip(x.parentElement,r);if(c[2]-c[0]>1&&c[3]-c[1]>1)it.push([x.data.trim(),c,x])}}
  if(!row.matches('.fs'))for(const g of row.querySelectorAll('.trk,.tr,.sw,.gl,.mk')){const r=g.getBoundingClientRect();if(r.width&&r.height)it.push(['<'+g.getAttribute('class')+'>',clip(g,r),g])}
  for(let i=0;i<it.length;i++)for(let j=i+1;j<it.length;j++){if(it[i][2]==it[j][2])continue;const a=it[i][1],b=it[j][1],x=Math.min(a[2],b[2])-Math.max(a[0],b[0]),y=Math.min(a[3],b[3])-Math.max(a[1],b[1]);if(x>1&&y>3)out.push('overlap '+row.className+': '+it[i][0]+' / '+it[j][0]+' '+x.toFixed(0)+'x'+y.toFixed(0))}
  const rr=row.getBoundingClientRect();if(!row.matches('.strip'))for(const k of it)if(k[1][2]>rr.right+1)out.push('outside '+row.className+': '+k[0]);}
 for(const b of document.querySelectorAll('.btn,.tok,.pool')){if(!b.offsetWidth)continue;if(b.scrollWidth>b.clientWidth+1)out.push('spill '+b.className+': '+b.textContent)}
 for(const b of document.querySelectorAll('.tok b,.tok>span,.pool>b')){if(!b.offsetWidth)continue;const g=document.createRange();g.selectNodeContents(b);const L=new Set([...g.getClientRects()].map(r=>Math.round(r.top))).size,W=b.textContent.trim().split(/\s+/).length;if(L>1&&L>=W)out.push('one word per line: '+b.textContent)}
 for(const t of document.querySelectorAll('.row .tt'))if(t.offsetWidth&&t.offsetWidth<110&&t.scrollWidth>t.clientWidth)out.push('title only '+t.offsetWidth+'px: '+t.textContent);
 const fl=document.querySelector('.floor');if(fl&&fl.scrollWidth>fl.clientWidth)out.push('floor scrolls sideways');if(document.documentElement.scrollWidth>innerWidth)out.push('page scrolls sideways');return [...new Set(out)]};
let bad=0,seen=0;const views={repo:'group=repo&dark',move:'group=move&dark','repo+peek':'group=repo&peek=6&dark','move+peek':'group=move&peek=9&dark',floor:'floor&dark','floor+peek':'floor&peek=9&dark',done:'done&dark',backlog:'backlog&dark',dialog:'start&dark','home+repo':'repo=hermes-rc-engineering-intake&dark','backlog+repo':'backlog&repo=forge&dark','done+repo':'done&repo=radicalcandorwebsite&dark','home+needs':'needs&dark'};
const DEMO=['backlog','loading','first','repo','quiet','done','floor','plan','design','pr','issues','chat','search','engine','norepos'];for(const d of DEMO)views['demo '+d]='demo='+d+'&dark';
for(const [k,h] of Object.entries(views)){await size(1000);await go(h);const by={};let form='';for(let w=360;w<=1800;w+=10){await size(w);await ev('new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))');seen++;for(const x of await ev('('+probe+')()'))(by[x]??=[]).push(w);const f=await ev('[!$("#rail").offsetWidth?"no rail":$("#rail").offsetWidth<100?"icon rail":"full rail",$(".floor")?"map":"list",$("#main [data-a=floor]")?"switch":""].join(" ")');if(f!=form){console.log(k,w,f);form=f}}
 for(const [x,w] of Object.entries(by)){bad++;console.log('  BAD',k,x,w[0]+'-'+w.at(-1),'('+w.length+')')}}
console.log(seen,'layouts checked,',bad,'faults');
// behaviour: what must be true after a click or a key
const is=async(name,x)=>{const ok=await ev(x);ok||bad++;console.log(ok?'ok  ':'BAD ',name)},press=k=>ev('document.dispatchEvent(new KeyboardEvent("keydown",{key:"'+k+'",bubbles:true}));new Promise(r=>setTimeout(r,700))'),click=s=>ev('$('+JSON.stringify(s)+').click();new Promise(r=>setTimeout(r,700))');
await size(1650);await go('group=repo&dark');await ev('document.activeElement.blur()');await press('f');await is('f shows the Floor, no Group switch','!!$(".floor")&&!$("[data-a=group]")');
await click('.nav[data-r="forge"]');await is('the repo filter holds in the Floor','$$(".lane").length==1');
await size(1000);await nap(300);await is('narrowed: list, no View switch','!$(".floor")&&!!$(".row")&&!$("#main [data-a=floor]")&&S.floor');
await size(1650);await nap(300);await is('widened: the Floor again','!!$(".floor")');await press('f');await is('f goes back to the list','!!$(".row")&&!$(".floor")');
for(const [w,where,h] of [[1650,'Backlog','backlog&repo=forge'],[820,'Backlog, icon rail','backlog&repo=forge'],[1280,'Done this week','done&repo=forge'],[1650,'the Floor','floor'],[1650,'a Track page','track=3']]){await size(w);await go(h+'&dark');await click('#rail .logo');await is('logo goes Home from '+where+' at '+w,'S.view=="home"&&!S.repo&&!S.floor&&!S.peek&&!!$(".row")&&$("#main h1").textContent=="Home"')}
await size(1650);await go('repo=forge&dark');await click('.nav[data-v="back"]');await is('the repo stays when the view changes','S.repo=="forge"&&$("#main h1").textContent=="Backlog · forge"&&$("[aria-current=page]").dataset.v=="back"&&$("#rail .pick").dataset.r=="forge"');
for(const w of [360,390]){await size(w,844);for(const h of ['group=repo','group=move','done','backlog','needs']){await go(h+'&dark');await is('phone '+w+' '+h+': the last row ends above the bars','(()=>{const l=$(".list");l.scrollTop=1e6;return [...$$(".row,.dr,.idle")].pop().getBoundingClientRect().bottom<=$("#bar").getBoundingClientRect().top})()')}
 await is('phone '+w+': bar targets are 44 px or more','$$("#bar button").every(b=>b.offsetWidth>=44&&b.offsetHeight>=44)');await is('phone '+w+': the filter row scrolls and fades','$(".flt").scrollWidth>$(".flt").clientWidth&&$("#bar").matches(".fl1:not(.fl0)")')}
// mouse on the filter row: wheel, drag, Tab
const wheel='(d=>{const e=new WheelEvent("wheel",{deltaY:d,bubbles:true,cancelable:true});$(".flt .press").dispatchEvent(e);return e.defaultPrevented})';
const mouse=(type,x,y,buttons)=>cd('Input.dispatchMouseEvent',{type,x,y,button:'left',buttons,clickCount:1});
await size(520,844);await go('group=repo&dark');
await is('wheel scrolls the row, not the page','(()=>{const l=$(".list").scrollTop,p=scrollY;return '+wheel+'(120)&&$(".flt").scrollLeft>0&&$(".list").scrollTop==l&&scrollY==p})()');
await is('wheel at the row end is left to the page','($(".flt").scrollLeft=1e6,!'+wheel+'(120))');
await is('Needs you stays put while the repos scroll','$(".fw>button").getBoundingClientRect().left<30&&!$(".flt [data-a=only]")');
await ev('$(".flt").scrollLeft=0');let [x,y]=await ev('(r=>[r.right-60,r.top+24])($(".flt").getBoundingClientRect())');
await mouse('mousePressed',x,y,1);await mouse('mouseMoved',x-120,y,1);await mouse('mouseReleased',x-120,y,0);
await is('drag scrolls and picks no chip','$(".flt").scrollLeft>60&&!S.repo');
[x,y]=await ev('(r=>[r.left+20,r.top+20])($(".flt [data-r=forge]").getBoundingClientRect())');await ev('$(".flt").scrollLeft=0');[x,y]=await ev('(r=>[r.left+20,r.top+20])($(".flt [data-r=forge]").getBoundingClientRect())');
await mouse('mousePressed',x,y,1);await mouse('mouseMoved',x-3,y,1);await mouse('mouseReleased',x-3,y,0);await nap(700);
await is('a 3px slip still clicks','S.repo=="forge"');
await size(360,844);await go('group=repo&dark');for(let i=0;i<60&&!await ev('document.activeElement.dataset.r=="hermes-rc-engineering-intake"&&!!document.activeElement.closest(".flt")');i++)await cd('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});
await is('Tab reaches the last chip and shows it','(()=>{const a=document.activeElement.getBoundingClientRect(),f=$(".flt").getBoundingClientRect();return !!document.activeElement.closest(".flt")&&a.right<=f.right+1&&$(".flt").scrollLeft>0})()');
await go('backlog&dark');await click('.flt [data-r="hermes-rc-engineering-intake"]');await is('phone: a repo filters the open view and comes into view','S.view=="back"&&$("#main h1").textContent=="Backlog · hermes-rc-engineering-intake"&&$(".flt .pick").getBoundingClientRect().right<=378&&$(".flt .pick").getBoundingClientRect().left>=12&&$("#bar").matches(".fl0")');
await go('dark');await click('.fw [data-a=only]');await is('phone: Needs you filters the list','S.only&&$$(".row").length==6&&$(".fw [data-a=only]").ariaPressed=="true"');await click('.fw [data-a=only]');await is('phone: a second tap clears it','!S.only&&$$(".row").length==S.T.length');
await click('.vb [data-v=back]');await is('phone: the view bar changes the view','S.view=="back"&&$(".vb [aria-current=page]").dataset.v=="back"');await click('#bar .btn');await is('phone: Start work covers the screen, bars hidden','$("#dlg").open&&$("#dlg").offsetHeight==innerHeight&&!$("#bar").offsetWidth');await go('peek=6&dark');await is('phone: a track hides the bars','!$("#bar").offsetWidth');
await go('backlog&dark');await click('.logo2');await is('logo goes Home from Backlog at 390','S.view=="home"&&!!$(".row")');
await size(1650);await go('backlog&dark');await cd('Input.dispatchKeyEvent',{type:'keyDown',key:'Tab',code:'Tab',windowsVirtualKeyCode:9});await is('logo has a focus ring and a name','document.activeElement.matches(".logo")&&getComputedStyle(document.activeElement).outlineStyle=="solid"&&document.activeElement.ariaLabel=="Forge, go to Home"');
await go('demo=engine&dark');await ev('$("[data-a=retry]").click();new Promise(r=>setTimeout(r,1700))');await is('Try again brings Home back','!!$(".row")');
// icons: one grid, one stroke, no fill, 18 units across, centred
for(const w of [1650,820]){await size(w);await go('group=repo&dark');const r=await ev('$$("#rail .nav svg").map(s=>{const b=s.getBBox(),c=getComputedStyle(s);return [s.parentNode.title,s.getAttribute("viewBox"),c.strokeWidth,c.strokeLinecap,c.strokeLinejoin,s.getBoundingClientRect().width,b.width+2,b.height+2,b.x+b.width/2,b.y+b.height/2,s.querySelectorAll("[fill],[stroke-width]").length]})');
 for(const i of r)if(i[1]!='0 0 24 24'||i[2]!='2px'||i[3]!='round'||i[4]!='round'||i[5]!=24||Math.max(i[6],i[7])!=18||Math.min(i[6],i[7])<13||Math.abs(i[8]-12)>.6||Math.abs(i[9]-12)>.6||i[10]){bad++;console.log('BAD icon',i.join(' '))}console.log(r.length,'rail icons measured at',w)}
// words: every view, every track, every tab
let txt='';const grab='document.body.innerText+"\\n"+[...document.querySelectorAll("[aria-label],[title],[placeholder],[data-tip]")].map(e=>[e.ariaLabel,e.title,e.placeholder,e.dataset.tip].join(" | ")).join("\\n")';
for(const w of [390,1280]){await size(w);for(const h of Object.values(views)){await go(h);txt+=await ev(grab)}for(let i=1;i<=11;i++)for(const t of ['over','chat','plan','design','pr','iss']){await go('peek='+i+'&dark');txt+=await ev('S.tab="'+t+'";render();document.querySelectorAll("details").forEach(d=>d.open=true);'+grab)}}
const fill=[...new Set(txt.match(/.*(\byet\b|!$).*/gim)||[])];console.log('filler words:',JSON.stringify(fill));console.log('visible words found:',JSON.stringify([...new Set(txt.match(/.*(relay|\bmov(e|es|ed|ing)\b).*/gi)||[])]),'in',txt.length,'chars');
if(process.argv[2]){
 for(const w of [1650,1280,1000,820])await shot('home-list-'+w+'-dark',w,'group=repo&dark');await phone();for(const w of [1650,1340,1280])await shot('home-floor-'+w+'-dark',w,'floor&dark');for(const w of [2200,1650,1400])await shot('home-floor-peek-'+w+'-dark',w,'floor&peek=9&dark');await shot('home-floor-1650-light',1650,'floor&light');
 for(const w of [1280,820]){await shot('backlog-forge-'+w+'-dark',w,'backlog&repo=forge&dark');await shot('done-forge-'+w+'-dark',w,'done&repo=forge&dark')}await shot('home-status-1280-dark',1280,'group=move&dark');
 for(const t of ['dark','light']){await shot('rail-full-2x-'+t,1650,'group=repo&'+t,2,{width:232,height:440});await shot('rail-icons-2x-'+t,820,'group=repo&'+t,2,{width:56,height:440})}
 for(const t of ['dark','light'])await shot('home-list-1280-'+t,1280,'group=repo&'+t);
 const L={backlog:'a',loading:'b',first:'c',repo:'d',quiet:'e',done:'f',floor:'g',plan:'h',design:'h',pr:'h',issues:'h',chat:'h',search:'i',engine:'j',norepos:'j'};
 for(const k in L){const w=k=='floor'?1340:1280;await shot('empty-'+L[k]+'-'+k+'-'+w+'-dark',w,'demo='+k+'&dark')}
 for(const k of ['backlog','first','repo']){await shot('empty-'+L[k]+'-'+k+'-1280-light',1280,'demo='+k+'&light')}}
await end()
