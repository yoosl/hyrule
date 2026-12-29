'use strict'
const mapTypeface=getComputedStyle(document.documentElement).getPropertyValue('--font').trim()
const $=id=>document.getElementById(id),canvas=$('map'),ctx=canvas.getContext('2d')
const paths={
 search:'M18 18l4 4M19 10.5a8.5 8.5 0 1 1-17 0 8.5 8.5 0 1 1 17 0',
 expand:'M4 9V4h5m6 0h5v5m0 6v5h-5m-6 0H4v-5',plus:'M4 12h16M12 4v16',minus:'M4 12h16',
 locate:'M20 12a8 8 0 1 1-16 0 8 8 0 1 1 16 0M12 1v5m0 12v5M1 12h5m12 0h5M12 11v2',
 close:'M5 5l14 14M5 19L19 5',pin:'M12 22S4 14 4 9a8 8 0 0 1 16 0c0 5-8 13-8 13M15 9a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 arrow:'M12 2l8 19-8-5-8 5Z'
}
for(const e of document.querySelectorAll('[data-icon]'))e.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+paths[e.dataset.icon]+'"/></svg>'
const locales=['zh-CN','en','ja'],preferred=navigator.language.toLowerCase().split('-')[0]
let key=location.hash.slice(1),locale=preferred==='zh'?'zh-CN':preferred==='ja'?'ja':'en'
try{
 if(key)sessionStorage.setItem('key',key)
 else key=sessionStorage.getItem('key')
 const saved=sessionStorage.getItem('lang')
 if(saved==='zh')locale='zh-CN'
 else if(locales.includes(saved))locale=saved
}catch{}
history.replaceState(null,'','/')
const t=(cn,en,ja)=>locale==='ja'?(ja??cn):locale==='en'?en:cn
const floors=['ground','sky','depths'],level=i=>t(['地表','天空','地底'],['Surface','Sky','Depths'],['地上','空','地底'])[i]
const categories={all:['全部','All','すべて'],town:['城镇','Towns','町'],stable:['驿站','Stables','馬宿'],tower:['鸟望台','Towers','鳥望台'],shrine:['神庙','Shrines','祠'],root:['树根','Lightroots','根'],well:['水井','Wells','井戸'],cave:['洞窟','Caves','洞窟'],device:['制造机','Dispensers','製造機']}
const names={follow:['跟随玩家','Follow','プレイヤーに追従'],overview:['全图','Overview','全体'],plus:['放大','Zoom in','拡大'],minus:['缩小','Zoom out','縮小'],focus:['查看目标','View pin','目的地を見る'],dismiss:['结束导航','End guidance','案内終了'],lookup:['搜索地点','Search places','場所を検索'],close:['关闭','Close','閉じる'],lang:['切换语言','Language','言語切替']}
let w,h,dpr,x=0,y=0,k=.2,floor=0,following=true,player=null,goal=null,source='wait',hasFix=false
let places=[],drawn=[],filter='all',queued=false,expired=!key,busy=false,toastId=0,loaded=false
const dist=(a,b)=>Math.hypot(a.x-b.x,a.y-b.y)
const metres=v=>v>=1000?(v/1000).toFixed(2)+' km':Math.round(v)+' m'
const coord=v=>(v<0?'-':'')+String(Math.abs(Math.round(v))).padStart(4,'0')
const coords=p=>[p.x,p.y,p.h].filter(n=>n!=null).map(coord).join('  ')
const clamp=(v,a,b)=>Math.max(a,Math.min(b,v))
function hint(msg,stay=false){
 clearTimeout(toastId);$('notice').hidden=!msg;$('notice').textContent=msg
 if(!stay)toastId=setTimeout(()=>{$('notice').hidden=true},3800)
}
function lang(){
 document.documentElement.lang=locale
 $('brand').textContent=t('海拉鲁大陆','hyrule','ハイラル大陸')
 document.title=$('brand').textContent+t(' · 手机地图',' · Mobile map',' · スマホマップ')
 $('lang').textContent=t('EN','日本語','中文')
 $('query').placeholder=t('地名或坐标，如 350, -980','Place or coordinates, e.g. 350, -980','地名や座標（例 350, -980）')
 for(const [id,v] of Object.entries(names))$(id).setAttribute('aria-label',t(...v))
 for(const b of document.querySelectorAll('[data-floor]'))b.textContent=level(+b.dataset.floor)
 ui()
}
let environmentReading=null
function ui(){
 const env=$('mobileEnvironment')
 env.hidden=!environmentReading
 if(environmentReading)env.innerHTML=weatherArt.strip(environmentReading,locale)
 const sig=$('signal')
 sig.className=source==='live'?'live':''
 sig.lastElementChild.textContent=({live:t('实时定位','Live','現在地'),shrine:t('神庙中','In shrine','祠の中'),save:t('存档位置','Save','セーブ位置'),wait:t('等待定位','Waiting','位置待ち'),lost:t('连接中断','Offline','切断'),ended:t('链接失效','Expired','期限切れ')})[source]
 for(const b of document.querySelectorAll('[data-floor]'))b.setAttribute('aria-pressed',+b.dataset.floor===floor)
 $('follow').setAttribute('aria-pressed',following)
 $('coords').textContent=player?level(player.floor)+'  ·  '+coords(player):t('轻触地图设定目标','Tap the map to choose a target','地図をタップして目的地を設定')
 $('guide').hidden=!goal
 if(goal){
  $('goalType').textContent=level(goal.floor)+'  ·  '+coords(goal)
  $('goalName').textContent=goal.names?t(...goal.names):t('自定目标','Dropped pin','指定地点')
  const d=player&&dist(player,goal),same=player&&goal.floor===player.floor
  const angle=player?Math.atan2(goal.x-player.x,goal.y-player.y)*180/Math.PI:0
  const dir=t(['北','东北','东','东南','南','西南','西','西北'],['N','NE','E','SE','S','SW','W','NW'],['北','北東','東','南東','南','南西','西','北西'])[(Math.round(angle/45)+8)%8]
  const arrived=same&&d<15&&(goal.h==null||player.h==null||Math.abs(goal.h-player.h)<20)
  $('arrow').hidden=!player||arrived
  $('arrow').style.transform='rotate('+angle+'deg)'
  $('distance').textContent=!player?t('等待玩家位置','Waiting for position','現在地を取得中'):arrived?t('已到达目标附近','Near destination','目的地付近です'):
   dir+' · '+metres(d)+(same?(goal.h!=null&&player.h!=null&&Math.abs(goal.h-player.h)>15?' · '+(goal.h>player.h?'↑ ':'↓ ')+metres(Math.abs(goal.h-player.h)):''):t(' · 跨层直线',' · Other layer',' · 別階層の直線距離'))
 }
 if(expired)hint(t('请扫描电脑端当前显示的二维码。','Scan the current QR code on your PC.','PCに表示されている最新のQRコードを読み取ってください。'),true)
 paint()
}
async function get(path){
 const r=await fetch(path,{cache:'no-store',headers:{'X-Hyrule-Key':key}})
 if(r.status===403)throw Error('expired')
 if(!r.ok)throw Error('offline')
 return r
}
async function catalog(){
 if(loaded)return
 loaded=true
 try{
  const rows=await (await get('/places')).json()
  places=rows.map(([floor,x,y,h,type,cn,en,ja])=>({floor,x,y,h,type,names:[cn,en,ja]}))
  if($('searchBox').open)results()
  paint()
 }catch{loaded=false}
}
async function poll(){
 if(busy||expired||document.hidden)return
 busy=true
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),4000)
 try{
  const r=await fetch('/position',{signal:controller.signal,cache:'no-store',headers:{'X-Hyrule-Key':key}})
  if(r.status===403)expired=true
  if(!r.ok)throw Error()
  const message=await r.json()
  if(source==='lost')hint('')
  source=message.source;player=message.point;environmentReading=message.environment||null
  if(player){
   player.floor=floors.indexOf(player.l)
   if(following){x=player.x;y=player.y;floor=player.floor;if(!hasFix)k=.65}
   hasFix=true
  }
  catalog()
 }catch{
  environmentReading=null;player=null;source=expired?'ended':'lost'
  hint(t('检查电脑共享与无线网络，若已刷新请重新扫码。','Check Wi-Fi and sharing on the PC. Scan again if the link changed.','PCの共有設定とWi-Fiを確認し、更新後は再度読み取ってください。'),true)
 }finally{
  clearTimeout(timer);busy=false;ui()
  if(!expired&&!document.hidden)nextPoll=setTimeout(poll,source==='live'||source==='shrine'?320:1350)
 }
}
let nextPoll
document.addEventListener('visibilitychange',()=>{clearTimeout(nextPoll);if(!document.hidden)poll()})
const zmin=()=>Math.min(w/12000,h/10000)
const screen=p=>[w/2+(p.x-x)*k,h/2+(y-p.y)*k]
const world=(sx,sy)=>({x:x+(sx-w/2)/k,y:y-(sy-h/2)/k})
function bounds(){
 k=clamp(k,zmin(),5);x=clamp(x,-6000,6000);y=clamp(y,-5000,5000)
}
function resize(){
 w=canvas.clientWidth;h=canvas.clientHeight;dpr=Math.min(devicePixelRatio||1,2)
 canvas.width=w*dpr;canvas.height=h*dpr
 ctx.setTransform(dpr,0,0,dpr,0,0);bounds();paint()
}
const cache=new Map()
let fetching=0
function tile(path){
 let item=cache.get(path)
 if(item){
  cache.delete(path);cache.set(path,item)
  if(!item.retry||Date.now()<item.retry)return item.image
  cache.delete(path)
 }
 if(fetching>=7||expired||source==='lost')return
 const record={}
 cache.set(path,record);fetching++
 while(cache.size>128)cache.delete(cache.keys().next().value)
 get(path).then(r=>r.blob()).then(async blob=>{
  const url=URL.createObjectURL(blob),im=new Image()
  try{im.src=url;await im.decode();record.image=im}finally{URL.revokeObjectURL(url)}
 }).catch(()=>record.retry=Date.now()+5000).finally(()=>{fetching--;paint()})
}
function base(){
 ctx.fillStyle=['#233833','#354b52','#111e20'][floor];ctx.fillRect(0,0,w,h)
 const ox=w/2-(6000+x)*k,oy=h/2-(5000-y)*k,layer=floors[floor]
 const hd=k*dpr>=1.25&&(Math.ceil(w/k/200)+1)*(Math.ceil(h/k/200)+1)<50
 const z=clamp(Math.ceil(Math.log2(k*dpr)+6),3,floor===1?5:6)
 ctx.save();ctx.beginPath();ctx.rect(ox,oy,12000*k,10000*k);ctx.clip()
 const px=n=>Math.round(n*dpr)/dpr
 function draw(size,folder){
  const step=size*k
  for(let i=Math.max(0,Math.floor(-ox/step));i*size<12000&&ox+i*step<w;i++){
   for(let j=Math.max(0,Math.floor(-oy/step));j*size<10000&&oy+j*step<h;j++){
    const im=tile(folder+i+'_'+j+'.webp')
    if(im){
     const a=px(ox+i*step),b=px(oy+j*step)
     ctx.drawImage(im,a,b,px(ox+(i+1)*step)-a,px(oy+(j+1)*step)-b)
    }
   }
  }
 }
 draw(256*2**(6-z),'/image/tiles/'+layer+'/'+z+'/')
 if(hd)draw(200,'/hd/'+layer+'/')
 ctx.restore()
 const amount=[1,2,5,10,20,50,100,200,500,1000,2000,5000].filter(n=>n*k<112).pop()||1
 $('scale').style.width=amount*k+'px';$('scale').textContent=metres(amount)
}
function paint(){if(!queued){queued=true;requestAnimationFrame(draw)}}
function dot(a,b,r,ink,edge){
 ctx.beginPath();ctx.arc(a,b,r,0,2*Math.PI);ctx.fillStyle=ink;ctx.fill()
 ctx.strokeStyle=edge;ctx.lineWidth=2;ctx.stroke()
}
const markerImages=new Map()
function drawPlace(type,x,y,size){
 if(!markerImages.has(type)){
  const img=new Image()
  img.onload=paint
  img.src=MapSymbols.source(type)
  markerImages.set(type,img)
 }
 const img=markerImages.get(type)
 if(img.complete&&img.naturalWidth)ctx.drawImage(img,x-size/2,y-size/2,size,size)
 else dot(x,y,4,'#f2da91','#142828')
}
function draw(){
 queued=false;bounds();base()
 drawn=[];ctx.font='600 12px '+mapTypeface;ctx.textAlign='center';ctx.lineJoin='round'
 for(const p of places){
  if(p.floor!==floor||filter!=='all'&&p.type!==filter)continue
  const [a,b]=screen(p),main=['town','tower','stable'].includes(p.type)
  if(a<4||a>w-4||b<5||b>h-5||!main&&filter==='all'&&k<.085)continue
  if(drawn.some(d=>Math.abs(d.a-a)<(k<.12?34:64)&&Math.abs(d.b-b)<28))continue
  drawn.push({a,b,p})
  drawPlace(p.type,a,b,main?24:21)
  if(k>.16||main||filter!=='all'){
   if(goal===p||(p.type==='shrine'&&filter==='all'))continue
   const text=t(...p.names)
   const labelWidth=Math.min(ctx.measureText(text).width,145)
   if(a<labelWidth/2+3||a>w-labelWidth/2-3||b<30)continue
   ctx.lineWidth=3;ctx.strokeStyle='#0a221e';ctx.fillStyle='#fffbea'
   ctx.strokeText(text,a,b-15,145);ctx.fillText(text,a,b-15,145)
  }
 }
 if(goal&&goal.floor===floor){
  const [a,b]=screen(goal)
  if(player&&player.floor===floor){
   ctx.save();ctx.beginPath();ctx.moveTo(...screen(player));ctx.lineTo(a,b)
   ctx.strokeStyle='#fff0a3';ctx.lineWidth=3;ctx.setLineDash([7,6]);ctx.stroke();ctx.restore()
  }
  dot(a,b,11,'#3c2816','#fff5aa');dot(a,b,4,'#ffdc83','#ffdc83')
  if(goal.names&&a>48&&a<w-48&&b>30){
   ctx.lineWidth=4;ctx.strokeStyle='#191e15';ctx.fillStyle='#ffe4a8'
   ctx.strokeText(t(...goal.names),a,b-18,140);ctx.fillText(t(...goal.names),a,b-18,140)
  }
 }
 if(player&&player.floor===floor){
  const [a,b]=screen(player)
  ctx.save();ctx.translate(a,b)
  if(player.yaw!=null){
   ctx.rotate(player.yaw*Math.PI/180);ctx.beginPath();ctx.moveTo(0,-15);ctx.lineTo(12,14);ctx.lineTo(0,9);ctx.lineTo(-12,14)
   ctx.closePath();ctx.fillStyle='#ffde43';ctx.fill();ctx.strokeStyle='#322910';ctx.lineWidth=2.5;ctx.stroke()
  }else dot(0,0,9,source==='live'?'#38cfb3':'#e39c37','#ffffff')
  ctx.restore()
 }
}
function center(p){floor=p.floor;x=p.x;y=p.y;k=Math.max(k,.5);ui()}
function recenter(){
 following=true
 if(player)center(player)
 else hint(t('请在电脑端连接存档并开启实时定位。','Link a save and enable live tracking on the PC.','PCでセーブを連携してリアルタイム位置情報を有効にしてください。'))
 ui()
}
function target(p){goal=p;following=false;center(p)}
function zoom(f,a=w/2,b=h/2){
 const p=world(a,b);k=clamp(k*f,zmin(),5)
 x=p.x-(a-w/2)/k;y=p.y+(b-h/2)/k;bounds();paint()
}
$('lang').onclick=()=>{locale=locales[(locales.indexOf(locale)+1)%locales.length];try{sessionStorage.setItem('lang',locale)}catch{}lang()}
$('coords').onclick=$('signal').onclick=$('follow').onclick=recenter
$('focus').onclick=()=>{if(goal)target(goal)}
$('dismiss').onclick=()=>{goal=null;ui()}
$('overview').onclick=()=>{x=y=0;k=zmin();following=false;ui()}
$('plus').onclick=()=>zoom(1.6)
$('minus').onclick=()=>zoom(1/1.6)
for(const b of document.querySelectorAll('[data-floor]'))b.onclick=()=>{following=false;floor=+b.dataset.floor;ui()}
const fingers=new Map()
let gesture,tap
function pointers(){
 const [a,b]=fingers.values()
 return b?{x:(a.x+b.x)/2,y:(a.y+b.y)/2,d:dist(a,b)}:a
}
canvas.onpointerdown=e=>{
 if(e.button!==0)return
 canvas.setPointerCapture(e.pointerId)
 fingers.set(e.pointerId,{x:e.clientX,y:e.clientY});gesture=pointers()
 tap=fingers.size===1?gesture:null
}
canvas.onpointermove=e=>{
 if(!fingers.has(e.pointerId))return
 fingers.set(e.pointerId,{x:e.clientX,y:e.clientY})
 const p=pointers()
 if(tap&&dist(p,tap)<6)return
 tap=null
 if(following){following=false;ui()}
 if(gesture.d&&p.d)zoom(p.d/gesture.d,gesture.x,gesture.y)
 x-=(p.x-gesture.x)/k;y+=(p.y-gesture.y)/k;gesture=p;bounds();paint()
}
canvas.onpointercancel=canvas.onpointerup=e=>{
 if(!fingers.delete(e.pointerId))return
 if(e.type==='pointerup'&&tap&&!fingers.size){
  const p=world(tap.x,tap.y),near=drawn.filter(d=>Math.hypot(d.a-tap.x,d.b-tap.y)<22).sort((a,b)=>dist(a.p,p)-dist(b.p,p))[0]
  if(near)target(near.p)
  else if(Math.abs(p.x)<=6000&&Math.abs(p.y)<=5000){goal={...p,floor};ui()}
 }
 tap=null;gesture=pointers()
}
canvas.onwheel=e=>{e.preventDefault();following=false;zoom(e.deltaY<0?1.25:.8,e.clientX,e.clientY);ui()}
const searchFold=v=>v.normalize('NFKC').toLowerCase().replace(/[ぁ-ゖ]/g,c=>String.fromCharCode(c.charCodeAt(0)+96))
function results(){
 const q=searchFold($('query').value.trim()),match=q.match(/^(-?\d{1,4})[，,\s]+(-?\d{1,4})$/)
 const rows=places.filter(p=>(filter==='all'||p.type===filter)&&p.names.some(n=>searchFold(n).includes(q)))
 rows.sort((a,b)=>(b.floor===floor)-(a.floor===floor)||dist(a,player||{x,y})-dist(b,player||{x,y}))
 if(match&&Math.abs(+match[1])<=6000&&Math.abs(+match[2])<=5000)rows.unshift({x:+match[1],y:+match[2],floor,names:[q,q,q]})
 const el=$('matches')
 el.replaceChildren()
 if(!rows.length)el.textContent=t('没有匹配地点','No matching places','該当する場所なし')
 for(const p of rows.slice(0,80)){
  const b=document.createElement('button'),info=document.createElement('small')
  b.textContent=t(...p.names);info.textContent=level(p.floor)+(player&&p.floor===player.floor?' · '+metres(dist(p,player)):'')
  b.append(info);b.onclick=()=>{$('searchBox').close();target(p)}
  el.append(b)
 }
}
$('lookup').onclick=()=>{
 $('types').replaceChildren()
 for(const [id,v] of Object.entries(categories)){
  const b=document.createElement('button');b.textContent=t(...v);b.setAttribute('aria-pressed',id===filter)
  b.onclick=()=>{filter=id;for(const a of $('types').children)a.setAttribute('aria-pressed',a===b);results();paint()}
  $('types').append(b)
 }
 results();$('searchBox').showModal();$('query').focus()
}
$('query').oninput=results
$('close').onclick=()=>$('searchBox').close()
window.addEventListener('resize',resize)
resize();lang();poll()
document.fonts.ready.then(paint)
