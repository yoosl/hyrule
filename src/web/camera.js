// Only one of a flight, pointer glide or wheel zoom can own the camera.
let glide=null,dragSample=null
function stopGlide(){glide=null}
function wheelZoom(e){
 if(!e.deltaY)return
 visit('wheel')
 let [x,y]=local(e)
 if((motion.point||motion.held)&&tracking.follow&&!motion.paused){x=w/2;y=h/2}
 const base=glide?.type==='wheel'?glide.goal:k
 const delta=clamp(-e.deltaY*(e.deltaMode===1?.035:e.deltaMode===2?.42:.0023),-.65,.65)
 const goal=clamp(base*Math.exp(delta),minK(),9)
 flight=null;closePop()
 if(!motionEnabled('wheel')){zoom(goal/k,x,y);return}
 const anchor=panAnchor(x,y)
 glide={type:'wheel',x,y,anchor,initial:k,goal,time:performance.now()}
 paint()
}
function beginDrag(e){
 stopGlide()
 if(pointers.size){dragSample=null;return}
 const [x,y]=local(e)
 dragSample={x,y,last:e.timeStamp,ox:x,oy:y,vx:0,vy:0,moved:false}
}
function sampleDrag(e){
 const s=dragSample
 if(!s||pointers.size!==1)return
 const [x,y]=local(e)
 if(!s.moved&&Math.hypot(x-s.ox,y-s.oy)>4){s.moved=true;visit()}
 const dt=Math.max(4,e.timeStamp-s.last)
 const mix=dt>65?1:1-Math.exp(-dt/22)
 s.vx+=(clamp((x-s.x)/dt,-2.8,2.8)-s.vx)*mix
 s.vy+=(clamp((y-s.y)/dt,-2.8,2.8)-s.vy)*mix
 s.x=x;s.y=y;s.last=e.timeStamp
}
function finishDrag(e){
 const s=dragSample
 dragSample=null
 if(!s||pointers.size||e.type!=='pointerup'){paint();return}
 if(!s.moved&&Math.hypot(...local(e).map((v,i)=>v-(i?s.oy:s.ox)))<=4){
  if(navState.tab==='measure'){
   const point=world(...local(e))
   if(point.void)notify('请选择一座空岛。')
   else addMeasure({...point,l:layer})
  }
 }else if(motionEnabled('inertia')&&e.timeStamp-s.last<75&&Math.hypot(s.vx,s.vy)>.09){
  glide={type:'pan',vx:s.vx,vy:s.vy,time:performance.now()}
 }
 paint()
}
function stepGlide(now){
 const g=glide
 if(!g)return
 const elapsed=Math.max(0,now-g.time)
 forceFit=false
 if(g.type==='wheel'){
  const t=motionEnabled('wheel')?clamp(elapsed/motionTime(225),0,1):1
  k=t===1?g.goal:g.initial*Math.pow(g.goal/g.initial,1-(1-t)**3)
  placeAt(g.anchor,g.x,g.y)
  if(t===1){forceFit=k===minK();stopGlide()}
 }else{
  if(!motionEnabled('inertia')||elapsed>150){stopGlide();return}
  const f=Math.exp(-elapsed/155),travel=155*(1-f)
  panView(g.vx*travel,g.vy*travel)
  g.vx*=f;g.vy*=f;g.time+=elapsed
  if(Math.hypot(g.vx,g.vy)<.022)stopGlide()
 }
}

// The viewport is saved separately from the session-only back/forward stacks.
const cameraPrefs={remember:true,mini:true,fold:false}
const visits={back:[],ahead:[],batch:'',time:0}
let viewTimer=0,viewSent='',viewReady=false
function sceneState(){
 const a=atlasWorld
 return {x:cx,y:cy,l:layer,k,fit:forceFit,relief:relief.camera,views:relief.views,mode:catalogMode,library,route,source,slot,state:$('state').value,
  onlyHere,favs,q:$('search').value.slice(0,240),exploring,category:a.category,worldQ:$('worldSearch').value.slice(0,240),
  here:a.here,expanded:[...a.expanded],page:a.page}
}
function captureView(){
 const s=sceneState()
 if(flight)Object.assign(s,{x:flight.x,y:flight.y,k:flight.goal,fit:flight.overview})
 return {s,chosen,selected,detailStyle,entryIndex,custom:custom&&{...custom},lastCamera,lastId,scrollAt,
  top:$('list').scrollTop,worldTop:$('worldList').scrollTop,detailTop:$('details')?.scrollTop||0,
  stack:historyStack.slice(),spot:exploring&&!$('pop').hidden&&popAnchor?.t?.id?popAnchor:null,
  enabled:[...atlasWorld.enabled],hide:atlasWorld.hide}
}
function syncArrows(){
 $('navPrev').disabled=!visits.back.length
 $('navNext').disabled=!visits.ahead.length
}
function visit(batch=''){
 if(!viewReady||trail.open)return
 const now=performance.now(),elapsed=now-visits.time
 visits.time=now
 if(batch&&visits.batch===batch&&elapsed<560)return
 visits.batch=batch
 const state=captureView()
 const key=JSON.stringify([state.s,state.chosen?.id,state.chosen?.points.indexOf(state.selected),entryIndex,detailStyle,state.spot?.id,state.enabled,state.hide,state.custom])
 if(visits.back.at(-1)?.key!==key){
  visits.back.push({...state,key})
  if(visits.back.length>70)visits.back.shift()
 }
 visits.ahead.length=0;syncArrows()
}
function restoreScene(s,record=null){
 stopGlide();flight=null;closePop()
 if(trail.open)toggleTrail(false)
 if(navState.tab)setNav('')
 navState.link=null
 const a=atlasWorld
 relief.selectPlane(s.l,s.views?.[s.l]?.enabled);relief.restore(s.relief,s.views);catalogMode=s.mode;library=s.library;source=s.source;slot=s.slot;route=s.route;onlyHere=s.onlyHere;favs=s.favs
 $('search').value=s.q;$('state').value=s.state
 $('worldSearch').value=s.worldQ;a.category=s.category;a.here=s.here;a.expanded=new Set(s.expanded);a.page=s.page
 if(record){
  a.enabled=new Set(record.enabled);a.hide=record.hide;saveLayers()
 }
 chosen=null;selected=null;custom=record?.custom||null;historyStack=[];lastCamera=null
 $('record').hidden=true;hoverId=null
 exploreMode(s.exploring)
 updateList()
 if(record){
  $('list').scrollTop=record.top;$('worldList').scrollTop=record.worldTop
  if(record.chosen){
   chosen=record.chosen;selected=record.selected;detailStyle=record.detailStyle;entryIndex=record.entryIndex
   historyStack=record.stack;lastCamera=record.lastCamera;lastId=record.lastId;scrollAt=record.scrollAt
   $('browser').hidden=true;$('record').hidden=false;detail();$('details').scrollTop=record.detailTop
   updateMap()
  }else if(record.spot)inspectPlace(record.spot)
 }
 flight=null;cx=s.x;cy=s.y;forceFit=s.fit;k=s.fit?minK():s.k
 bounds();paint()
}
function historyMove(ahead){
 const stack=ahead?visits.ahead:visits.back
 if(!stack.length||$('modal').open)return
 visits.batch=''
 const target=stack.pop()
 ;(ahead?visits.back:visits.ahead).push(captureView())
 pauseFollow()
 restoreScene(target.s,target)
 syncArrows()
}
$('navPrev').onclick=()=>historyMove(false)
$('navNext').onclick=()=>historyMove(true)
document.addEventListener('keydown',e=>{
 if(e.altKey&&['ArrowLeft','ArrowRight'].includes(e.key)&&!$('modal').open){
  e.preventDefault();historyMove(e.key==='ArrowRight')
 }
})
document.addEventListener('click',e=>{
 if(e.target.closest('[data-go],[data-m],[data-point],[data-guide],[data-layer],[data-spot],[data-browse],[data-page],[data-family],[data-kind],[data-lib],[data-mode],[data-route],[data-special],[data-profile],[data-recent],#back,#fit,#reset,#stars,#here,#erase,#worldErase,#worldBack,#worldView,#wardrobeView,#worldHere,#hideDone,#worldAdd,#offWorld,#pairJump,#closer,#clMore,#playerLocate,[data-action="unpin"],[data-action="list"],[data-action="expand"],[data-action="recenter"]')){
  if(!navState.pick||!e.target.closest('[data-go],[data-m]'))visit()
 }else if(e.target.closest('#plus,#minus'))visit('zoom')
},true)
for(const id of ['slots','source','state','gateChoice']){
 document.addEventListener('change',e=>{
  if(e.target.id!==id)return
  if(id==='state'){
   const cur=e.target.value;e.target.value=navState.filterState
   visit();e.target.value=cur
  }else visit()
 },true)
}
for(const id of ['search','worldSearch'])$(id).addEventListener('beforeinput',()=>visit(id))
function saveView(){
 clearTimeout(viewTimer);viewTimer=0
 if(!viewReady||trail.open||!w||!h)return
 const {remember,mini}=cameraPrefs
 const payload={remember,mini,scene:remember?sceneState():null},next=JSON.stringify(payload)
 if(next===viewSent)return
 try{prefs(payload,'/view');viewSent=next}catch{notify('本次视野未保存')}
}
function queueView(){
 if(!viewReady||viewTimer||!cameraPrefs.remember)return
 viewTimer=setTimeout(saveView,motion.point&&tracking.follow&&!motion.paused?2500:260)
}
function startView(){
 let view={}
 try{view=prefs(null,'/view')}catch{notify('上次视野无法读取，已打开全图')}
 cameraPrefs.remember=view.remember!==false;cameraPrefs.mini=view.mini!==false
 if(view.scene&&cameraPrefs.remember){
  navState.restored=true
  restoreScene(view.scene)
  if(tracking.follow){motion.paused=true;updatePlayerDock()}
 }
 viewReady=true
}
function viewOptions(parent){
 for(const [key,name,hint] of [['remember','记忆上次视野','下次启动恢复图层、缩放、位置和筛选。关闭后清除上次视野。'],['mini','显示全局小地图','放大地图后显示，点击或拖动可快速移动。']]){
  const btn=document.createElement('button')
  btn.dataset.view=key
  btn.innerHTML='<span>'+name+'<small>'+hint+'</small></span><i></i>'
  flip(btn,cameraPrefs[key])
  btn.onclick=()=>{
   cameraPrefs[key]=!cameraPrefs[key]
   if(cameraPrefs.fold)$('miniFold').click()
   flip(btn,cameraPrefs[key]);saveView();paint()
  }
  parent.append(btn)
 }
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)saveView()})
window.addEventListener('pagehide',()=>{
 if(!viewReady||!cameraPrefs.remember||trail.open||!w)return
 const body=JSON.stringify({remember:true,mini:cameraPrefs.mini,scene:sceneState()})
 if(body!==viewSent)fetch('/view',{method:'POST',headers:{...auth,'Content-Type':'application/json'},body,keepalive:true}).catch(()=>{})
})

// Mosaic of the lowest resolution tiles, cached independently of the main canvas.
const miniMap=$('overviewMap'),miniCtx=miniMap.getContext('2d'),miniTiles=new Map()
let miniDrag=false
function drawOverview(){
 const wrap=$('miniWrap')
 wrap.hidden=!cameraPrefs.mini||k<minK()*2.65||trail.open
 if(wrap.hidden||cameraPrefs.fold)return
 const c=miniCtx,f=miniMap.width/12000,dx=(cx+6000)*f,dy=(5000-cy)*f
 c.fillStyle='#142824';c.fillRect(0,0,336,280)
 for(let x=0;x<6;x++)for(let y=0;y<5;y++){
  const id=layer+'/3/'+x+'_'+y,img=cached(miniTiles,id,tiles[id],90)
  if(img)c.drawImage(img,x*2048*f,y*2048*f,2048*f+.4,2048*f+.4)
 }
 const rw=w/k*f,rh=h/k*f
 const viewport=new Path2D()
 if(relief.active){
  for(const [x,y] of [[0,0],[w,0],[w,h],[0,h]]){
   const p=layer==='sky'?panAnchor(x,y):world(x,y)
   viewport.lineTo((p.x+6000)*f,(5000-p.y)*f)
  }
  viewport.closePath()
 }else viewport.rect(dx-rw/2,dy-rh/2,rw,rh)
 const shade=new Path2D(viewport);shade.rect(0,0,336,280)
 c.fillStyle='#05161666';c.fill(shade,'evenodd')
 c.strokeStyle='#ffffdf';c.lineWidth=3;c.stroke(viewport)
 if(rw<15||rh<15){c.beginPath();c.arc(dx,dy,9,0,Math.PI*2);c.stroke()}
 const p=activePoint()
 if(p?.l===layer){
  c.fillStyle='#299cff';c.beginPath();c.arc((p.x+6000)*f,(5000-p.y)*f,6,0,Math.PI*2);c.fill();c.stroke()
 }
}
function miniPan(e){
 const r=miniMap.getBoundingClientRect()
 cx=(e.clientX-r.left)/r.width*12000-6000;cy=5000-(e.clientY-r.top)/r.height*10000
 forceFit=false;bounds();paint()
}
miniMap.onpointerdown=e=>{
 if(e.button!==0)return
 visit();pauseFollow();stopGlide();flight=null;closePop()
 miniDrag=true;miniMap.setPointerCapture(e.pointerId);miniPan(e)
}
miniMap.onpointermove=e=>{if(miniDrag)miniPan(e)}
miniMap.onpointerup=miniMap.onlostpointercapture=miniMap.onpointercancel=()=>{miniDrag=false}
$('miniFold').onclick=()=>{
 cameraPrefs.fold=!cameraPrefs.fold
 $('miniWrap').classList.toggle('folded',cameraPrefs.fold)
 $('miniFold').innerHTML=ico(cameraPrefs.fold?'map':'minus')
 $('miniFold').title=cameraPrefs.fold?'展开小地图':'收起小地图'
 $('miniFold').setAttribute('aria-label',$('miniFold').title)
 paint()
}
