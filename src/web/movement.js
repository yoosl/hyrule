// Raw fixes drive navigation and recording. Only the marker and camera use
// the interpolated view. Limit the visual delay even after a slow request.
const livePeriod=1000/30
const motion={point:null,view:null,from:null,start:0,end:0,paused:false,pending:false,timer:0,epoch:0,controller:null,
 status:'waiting',lastAt:0,lastMove:0,lastGuide:0,markerLive:false,held:null,room:'',shrineName:''}
const locationMessages={
 live:'实时定位 · 来自运行中的游戏',offline:'游戏未运行，使用存档位置',waiting:'等待读取存档',
 off:'实时定位已关闭，使用存档位置',loading:'正在等待可用的玩家坐标，暂用存档位置',
 shrine:'正在神庙中，离开后自动恢复实时定位',interior:'独立场景暂无实时定位，使用存档位置',
 transition:'正在切换场景，保留上次位置',
 version:'游戏版本不匹配，使用存档位置',profile:'当前存档与运行中的玩家不匹配，使用存档位置',
 pinned:'固定文件或槽位时使用存档位置',denied:'无法只读连接游戏，使用存档位置',
 disconnected:'实时连接中断，使用存档位置'
}
function activePoint(){return motion.point||motion.held||(motion.status==='shrine'?null:sync.position)}
function playerCaption(p){
 return motion.status==='shrine'?'神庙中':motion.held?'上次位置':motion.point?'实时位置':p?.entrance?'神庙入口':'存档位置'
}
function compass(p){
 if(p?.yaw==null)return ''
 return ['北','东北','东','东南','南','西南','西','西北'][Math.round(p.yaw/45)%8]+' '+Math.round(p.yaw)%360+'°'
}
function paintReadout(){
 const p=motion.point||motion.held,strip=$('locationStrip'),inside=motion.status==='shrine'
 strip.hidden=(!p&&!inside)||!isLinked()
 if(inside)strip.textContent=(motion.shrineName||'正在神庙中')+(p?'　'+coords(p):'')
 else if(p){
  const text=coords(p)+'　'+(motion.held?'上次位置':compass(p))
  if(strip.textContent!==text)strip.textContent=text
 }
 if($('modal').open&&$('signalStatus')){
  $('signalStatus').textContent=isLinked()?(locationMessages[motion.status]||locationMessages.waiting):'手动模式 · 连接存档后启用定位'
  $('liveLocation').textContent=p?placeLabel(p)+'　'+coords(p)+'　'+compass(p):''
 }
}
function pauseFollow(){
 if(!(motion.point||motion.held)||!tracking.follow||motion.paused)return
 motion.paused=true
 if(flight?.player)flight=null
 updatePlayerDock()
}
function resetMotion(status='waiting'){
 window.voiceUI?.reset()
 environment.reset(status)
 motion.epoch++
 clearTimeout(motion.timer);motion.controller?.abort();motion.controller=null
 motion.pending=false
 motion.view=motion.point=motion.from=motion.held=null;motion.paused=false
 motion.room=motion.shrineName=''
 motion.status=status;motion.playing=false;motion.markerLive=false;motion.lastAt=motion.lastMove=motion.lastGuide=0
 if(flight?.player)flight=null
}
function refreshSignal(){
 resetMotion(tracking.realtime?'waiting':'off')
 updatePlayerDock()
 if(isLinked()&&tracking.realtime)motion.timer=setTimeout(readPlayer,0)
}
function playerView(now){
 const {point:p,from:q,start,end}=motion
 if(!q||!motionEnabled('smooth')||now>=end)return p
 const t=clamp((now-start)/(end-start),0,1)
 return {...p,x:q.x+(p.x-q.x)*t,y:q.y+(p.y-q.y)*t,
  h:p.l==='sky'&&Number.isFinite(q.h)&&Number.isFinite(p.h)?q.h+(p.h-q.h)*t:p.h,
  yaw:p.yaw==null||q.yaw==null?p.yaw:q.yaw+(((p.yaw-q.yaw)%360+540)%360-180)*t}
}
function advancePlayer(now){
 const p=motion.point
 motion.view=playerView(now)
 motion.pending=motion.view!==p
 if(motion.pending)requestMapFrame()
 if(!tracking.follow||motion.paused||trail.review||layer!==p.l)return false
 const v=motion.view
 if(flight?.player){
  flight.x=v.x;flight.y=v.y
  flight.dx=v.x-flight.x0;flight.dy=v.y-flight.y0
 }else if(!flight&&(cx!==v.x||cy!==v.y||layer==='sky'&&relief.active&&v.h!==relief.anchor)){
  cx=v.x;cy=v.y;forceFit=false
  return true
 }
 return false
}
function receiveSignal(value){
 environment.receive(value)
 const now=performance.now(),p=value.point,old=motion.point,previous=old||motion.held
 const matched=value.group===sync.last?.group
 motion.playing=matched&&value.status==='live'&&value.playing!==false
 motion.markerLive=matched&&value.markerLive===true
 window.voiceUI?.sample(value,matched,now)
 if(value.status!=='live'||!p||!matched){
  let next=value.status
  if(next==='live'||(next==='shrine'&&!matched))next='profile'
  // A scene switch starts with an unresolved name. Do not fly to the
  // last autosave while waiting for the two copies of that name to agree.
  if(next==='loading'&&motion.status==='shrine')return
  if(next==='loading'&&previous&&now-motion.lastAt<30000)next='transition'
  const room=next==='shrine'?(value.room||motion.room):''
  if(motion.status===next&&room===motion.room)return
  motion.status=next;motion.room=room;motion.shrineName=room?value.shrineName||'':''
  motion.point=motion.from=null
  motion.held=next==='shrine'?value.entrance||null:next==='transition'?{...previous,yaw:null}:null
  motion.view=motion.held
  motion.pending=false
  if(next!=='transition'&&(previous||motion.held)){
   const same=previous&&motion.held&&previous.l===motion.held.l&&previous.x===motion.held.x&&previous.y===motion.held.y
   if(!same){
    if(flight?.player)flight=null
    onPlayerSave(previous)
   }
  }
  updatePlayerDock()
  return
 }
 const gap=now-motion.lastAt
 motion.lastAt=now;motion.status='live';motion.held=null;motion.room=motion.shrineName=''
 if(old&&old.x===p.x&&old.y===p.y&&old.l===p.l&&old.h===p.h&&old.yaw===p.yaw&&old.estimated===p.estimated)return
 const jump=!old||p.l!==old.l||gap>750||Math.hypot(p.x-old.x,p.y-old.y)>100
 // At a normal cadence show the path one sample behind real time. If
 // requests bunch up, finish from the interpolated position at receipt,
 // not from a stale frame. Never extrapolate through a turn or a stop.
 motion.from=jump?null:gap>=livePeriod?old:playerView(now)
 motion.point=p;motion.lastMove=now
 motion.start=now+Math.min(0,livePeriod-gap);motion.end=now+livePeriod
 if(jump){
  motion.view=p
  if(!motion.paused&&(!navState.restored||previous||sync.version>1))onPlayerSave(previous)
 }
 motion.pending=true;requestMapFrame()
 if(!old||p.l!==old.l||p.estimated!==old.estimated)updatePlayerDock()
 else paintReadout()
}
async function readPlayer(background=false){
 const ver=motion.epoch
 if(!tracking.realtime||!isLinked()||motion.controller||document.hidden&&!background)return
 const start=performance.now()
 let delay=1200
 if(sync.last&&!sync.selecting&&sync.error!=='checking'){
  const controller=new AbortController(),version=sync.version
  motion.controller=controller
  const timeout=setTimeout(()=>controller.abort(),1300)
  try{
   const res=await fetch('/player',{headers:auth,cache:'no-store',priority:'high',signal:controller.signal})
   if(!res.ok)throw Error()
   const sample=await res.json()
   if(ver===motion.epoch&&version===sync.version){
    const previous=motion.status,plane=motion.point?.l
    receiveSignal(sample)
    const now=performance.now()
    // Keep the heavier radar and navigation panel on their own cadence.
    if(previous!==motion.status||plane!==motion.point?.l||now-motion.lastGuide>=90){
     motion.lastGuide=now;guidanceTick()
    }
    trailTick(sample.trailCursor)
    delay=motion.status==='live'?(now-motion.lastMove<500?livePeriod:70):
     sample.status==='shrine'?250:sample.status==='loading'?350:1200
   }
  }catch{
   if(ver===motion.epoch&&version===sync.version)receiveSignal({status:'disconnected'})
  }finally{
   clearTimeout(timeout)
   if(motion.controller===controller)motion.controller=null
  }
 }else delay=300
 if(ver===motion.epoch&&!document.hidden)motion.timer=setTimeout(readPlayer,Math.max(5,delay-(performance.now()-start)))
}
$('locationStrip').onclick=()=>showSettings('tracking')
document.addEventListener('visibilitychange',()=>{
 if(document.hidden){clearTimeout(motion.timer);return}
 if(isLinked()&&!motion.controller){clearTimeout(motion.timer);readPlayer()}
})
