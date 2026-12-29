// Native points carry order and map plane. Only live samples have a local clock.
const trailLayers=['sky','ground','depths']
const trail={open:false,mode:'game',meta:null,generation:0,pending:false,loaded:false,token:null,cursor:0,
 rows:[],index:0,first:0,playing:false,frame:0,speed:1,review:false,pins:false,paths:[],drawn:0,
 error:'',lastFetch:0,retry:false}
function trailStop(){
 trail.playing=false
 cancelAnimationFrame(trail.frame)
 trail.frame=0
}
function trailReview(on){
 trail.review=on
 $('map').classList.toggle('reviewing',on)
 if(on&&flight?.player)flight=null
}
function trailResetData(){
 trailStop();trailReview(false)
 Object.assign(trail,{generation:trail.generation+1,pending:false,loaded:false,cursor:0,token:null,
  rows:[],index:0,first:0,paths:[],drawn:0,error:'',retry:false,slot:''})
 $('trailConfirm').hidden=true
}
function resetTrail(){
 trail.meta=null
 trailResetData()
 if(trail.open)toggleTrail(false)
}
function trailState(meta){
 if(trail.meta?.scope!==meta.scope){
  trailResetData()
  if(trail.open){trailReview(trail.mode==='game');paint()}
 }
 trail.meta=meta
 if(!trail.open)return
 if(!trail.playing&&(!trail.loaded||trail.index>=trail.rows.length-1)&&(!trail.loaded||trail.retry||
   (trail.mode==='game'?meta.token!==trail.token:meta.cursor!==trail.cursor)))loadTrail()
 trailUI()
}
function trailTick(cursor){
 if(!trail.open||trail.mode!=='live'||trail.review||!trail.meta)return
 if(cursor!==undefined&&cursor!==trail.cursor&&performance.now()-trail.lastFetch>480)loadTrail()
}
function toggleTrail(open){
 if(open){setNav('');stopGlide()}
 trail.open=open
 if(!open)floatingPanels.reset($('trailPanel'))
 $('trailPanel').hidden=!open
 $('map').classList.toggle('tracing',open)
 $('map').classList.toggle('hidePins',open&&!trail.pins)
 flip($('trailToggle'),open)
 closePop()
 if(open){
  if(mobile())panel('fold')
  selectTrail(trail.mode)
 }else{
  trailResetData()
  if(mobile())panel('')
  paint()
  if(tracking.follow&&!motion.paused)onPlayerSave(null)
 }
}
function selectTrail(mode){
 trailResetData()
 trail.mode=mode
 trailReview(mode==='game')
 flip($('gameTrail'),mode==='game')
 flip($('liveTrail'),mode==='live')
 if(mode==='live'&&tracking.follow&&!motion.paused)onPlayerSave(null)
 trailUI();paint()
 loadTrail()
}
async function loadTrail(full=false){
 if(!trail.open||trail.pending||!trail.meta)return
 const generation=trail.generation,mode=trail.mode,first=!trail.loaded
 const since=mode==='live'&&!full?trail.cursor:0
 trail.pending=true
 trail.lastFetch=performance.now()
 try{
  const response=await fetch('/trail?mode='+mode+'&since='+since,{headers:auth,cache:'no-store',signal:AbortSignal.timeout(6000)})
  if(!response.ok)throw Error()
  const data=await response.json()
  if(generation!==trail.generation||data.scope!==trail.meta?.scope||trail.playing||
      (trail.loaded&&trail.review&&trail.index<trail.rows.length-1))return
  trail.retry=!!data.retry
  trail.error=data.error||''
  if(data.retry)return
  if(data.append&&trail.first!==data.first){
   trail.pending=false
   return await loadTrail(true)
  }
  if(data.append){
   for(const row of data.rows)trail.rows.push(row)
  }else{
   trail.rows=data.rows
   trail.drawn=0
   trail.paths=[]
  }
  trail.first=data.first||0
  trail.loaded=true
  trail.slot=slotName(sync.last)
  trail.token=data.token
  trail.cursor=data.cursor||0
  trail.index=Math.max(0,trail.rows.length-1)
  if(first&&trail.rows.length&&(mode==='game'||!motion.point||!tracking.follow))trailFit()
  paint()
 }catch(e){
  if(generation===trail.generation){
   trail.error='轨迹读取中断，正在重试'
   trail.retry=true
  }
 }finally{
  if(generation===trail.generation){trail.pending=false;trailUI()}
 }
}
// Cache each plane in world coordinates. Extend the existing paths during playback.
function buildTrail(){
 const n=trail.rows.length?trail.index+1:0
 if(!trail.paths.length||trail.drawn>n){
  trail.paths=trailLayers.map(()=>({path:new Path2D(),dots:new Path2D(),count:0,length:0,last:null}))
  trail.drawn=0
 }
 for(let i=trail.drawn;i<n;i++){
  const row=trail.rows[i],prev=trail.rows[i-1]
  const [x,y,l,cut]=row,part=trail.paths[l]
  if(!i||cut||prev[2]!==l){
   part.path.moveTo(x,y)
   part.dots.moveTo(x,y);part.dots.lineTo(x+.01,y)
  }else{
   part.path.lineTo(x,y)
   part.length+=Math.hypot(x-prev[0],y-prev[1])
  }
  part.count++
  part.last=row
 }
 trail.drawn=n
 return trail.paths[trailLayers.indexOf(layer)]
}
function drawTrail(){
 if(!trail.open)return
 const part=buildTrail()
 if(trail.lastLayer!==layer){trail.lastLayer=layer;trailUI()}
 if(!part.last)return
 ctx.save()
 ctx.translate(w/2-cx*k,h/2+cy*k)
 ctx.scale(k,-k)
 ctx.lineCap='round';ctx.lineJoin='round'
 const width=k<.18?1.9:3
 for(const [color,size] of [['#092723dc',width+2.5],['#77ffcf',width]]){
  ctx.strokeStyle=color;ctx.lineWidth=size/k
  ctx.stroke(part.path);ctx.stroke(part.dots)
 }
 ctx.restore()
 const [x,y]=screen({x:part.last[0],y:part.last[1]})
 ctx.save()
 ctx.beginPath();ctx.arc(x,y,6,0,2*Math.PI)
 ctx.fillStyle='#ffda7f';ctx.fill();ctx.lineWidth=2.5;ctx.strokeStyle='#142520';ctx.stroke()
 ctx.beginPath();ctx.arc(x,y,10,0,2*Math.PI)
 ctx.strokeStyle='#ffecac';ctx.lineWidth=1.5;ctx.stroke()
 ctx.restore()
}
function trailUI(){
 if(!trail.open)return
 const n=trail.rows.length,live=trail.mode==='live',part=buildTrail(),seek=$('trailSeek')
 const play=$('trailPlay')
 if(play.dataset.state!==String(trail.playing)){
  play.dataset.state=String(trail.playing)
  play.innerHTML=ico(trail.playing?'pause':'play')
  play.title=trail.playing?'暂停回放':'播放足迹'
  play.setAttribute('aria-label',play.title)
 }
 play.disabled=seek.disabled=$('trailSpeed').disabled=n<2
 $('trailEnd').disabled=$('trailFit').disabled=!n
 seek.max=Math.max(0,n-1);seek.value=trail.index
 const meters=part.length>=1000?(part.length/1000).toFixed(2)+' km':Math.round(part.length)+' m'
 $('trailStats').textContent=layers[layer]+' · '+(part.count?part.count.toLocaleString()+' 点　约 '+meters:'暂无足迹')
 $('trailStats').title='仅统计本层连续采样点之间的水平距离，不计传送和跨层'
 $('trailStep').textContent=n?(trail.index+1).toLocaleString()+' / '+n.toLocaleString():''
 let msg=''
 if(!trail.meta)msg=isLinked()?'等待读取存档':'请先通过「存档联动」连接存档'
 else if(trail.error)msg=trail.error
 else if(!trail.loaded)msg='正在读取足迹…'
 else if(live&&trail.meta.warning)msg=trail.meta.warning
 else if(!n&&!live)msg='当前存档尚无足迹，试试实时轨迹'
 else if(live){
  const state=!tracking.record?'记录已暂停':!tracking.realtime?'实时定位已关闭':motion.status==='live'?'正在记录':(locationMessages[motion.status]||'等待定位').split('，')[0]
  msg=state+(n?'　'+saveTime(trail.rows[trail.index][4],true):'')
 }else msg=trail.slot+' · '+(trail.playing?'按采样顺序回放':'拖动进度条回看路线')
 $('trailMessage').textContent=msg
 $('trailRecord').hidden=$('trailClear').hidden=!live
 $('trailRecord').textContent=tracking.record?'暂停记录':'继续记录'
 $('trailRecord').title='只记录本机实时位置，关闭面板后仍按此设置执行'
 flip($('trailRecord'),tracking.record)
 $('trailClear').disabled=!n
 flip($('trailPins'),trail.pins)
 $('trailPins').title=(trail.pins?'隐藏':'显示')+(exploring?'分类标记':'服装标记')
 $('trailPins').setAttribute('aria-label',$('trailPins').title)
}
function trailFit(){
 if(!trail.rows.length)return
 const upto=trail.index
 let plane=trailLayers.indexOf(layer)
 if(!buildTrail().count){
  plane=trail.rows[upto][2]
  alignPlane({l:trailLayers[plane]})
 }
 let xmin=Infinity,xmax=-Infinity,ymin=Infinity,ymax=-Infinity
 for(let i=0;i<=upto;i++){
  const [x,y,l]=trail.rows[i]
  if(l!==plane)continue
  xmin=Math.min(xmin,x);xmax=Math.max(xmax,x);ymin=Math.min(ymin,y);ymax=Math.max(ymax,y)
 }
 const zoom=clamp(Math.min((w-132)/Math.max(1,xmax-xmin),Math.max(120,h-310)/Math.max(1,ymax-ymin)),minK(),1.5)
 closePop();flyTo((xmin+xmax)/2,(ymin+ymax)/2-55/zoom,zoom)
}
function trailSeekTo(index,center=false){
 if(!trail.rows.length)return
 trail.index=clamp(index,0,trail.rows.length-1)
 const [x,y,l]=trail.rows[trail.index],plane=trailLayers[l]
 const change=layer!==plane
 if(change)alignPlane({l:plane})
 const [sx,sy]=screen({x,y})
 if(center||change||sx<42||sx>w-65||sy<86||sy>h-210){
  flight=null;forceFit=false;cx=x;cy=y-48/k
 }
 trailUI();paint()
}
function trailPlayback(){
 if(trail.playing){trailStop();trailUI();return}
 if(trail.rows.length<2)return
 trailReview(true);closePop()
 trail.playing=true
 if(trail.index>=trail.rows.length-1)trailSeekTo(0,true)
 else trailSeekTo(trail.index)
 let time=performance.now(),remainder=0
 function advance(now){
  if(!trail.playing)return
  remainder+=clamp(now-time,0,180)*trail.speed*.012
  time=now
  if(remainder>=1){
   const steps=Math.floor(remainder)
   remainder-=steps
   trailSeekTo(trail.index+steps)
   if(trail.index===trail.rows.length-1){
    trailStop()
    trailReview(trail.mode==='game')
    trailUI();return
   }
  }
  trail.frame=requestAnimationFrame(advance)
 }
 trail.frame=requestAnimationFrame(advance)
}
$('trailToggle').onclick=()=>toggleTrail(!trail.open)
$('trailClose').onclick=()=>toggleTrail(false)
$('gameTrail').onclick=()=>selectTrail('game')
$('liveTrail').onclick=()=>selectTrail('live')
$('trailPlay').onclick=trailPlayback
$('trailSeek').oninput=e=>{
 trailStop();trailReview(true);closePop()
 trailSeekTo(Number(e.target.value),true)
}
$('trailSpeed').onclick=()=>{
 trail.speed=trail.speed===8?1:trail.speed*2
 $('trailSpeed').textContent=trail.speed+'×'
}
$('trailEnd').onclick=()=>{
 trailStop();trailReview(trail.mode==='game')
 trailSeekTo(trail.rows.length-1,true)
 loadTrail()
}
$('trailFit').onclick=trailFit
$('trailPins').onclick=()=>{
 trail.pins=!trail.pins
 $('map').classList.toggle('hidePins',!trail.pins)
 closePop();trailUI()
}
$('trailRecord').onclick=()=>{
 setTracking('record')
 $('trailConfirm').hidden=true
 trailUI()
}
$('trailClear').onclick=()=>{
 trailStop();trailUI()
 $('trailConfirm').hidden=false
 $('trailCancel').focus()
}
$('trailCancel').onclick=()=>{$('trailConfirm').hidden=true}
$('trailDelete').onclick=async()=>{
 const generation=trail.generation
 $('trailConfirm').hidden=true
 try{
  await request('/clear-trail',{scope:trail.meta.scope})
  if(generation!==trail.generation)return
  selectTrail('live')
  notify(tracking.record?'已清空本地轨迹，将继续记录新位置':'已清空当前玩家的本地轨迹')
 }catch{notify('未能清空轨迹，请检查当前玩家和目录权限')}
}
$('layers').addEventListener('click',()=>{
 if(!trail.open)return
 if(trail.playing)trailStop()
 if(buildTrail().count)trailFit()
 trailUI()
})
for(const el of [$('playerLocate'),$('followPlayer'),$('showList')]){
 el.addEventListener('click',()=>{if(trail.open)toggleTrail(false)},true)
}
document.addEventListener('click',e=>{
 if(trail.open&&e.target.closest('[data-go],[data-point]')){
  trailStop();trail.pins=true;$('map').classList.remove('hidePins');trailUI()
  if(mobile())toggleTrail(false)
 }
},true)
