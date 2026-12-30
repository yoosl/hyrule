// A short interpolation between telemetry samples. The save reader owns sync.position.
const motion={point:null,view:null,from:null,start:0,end:0,paused:false,frame:0,timer:0,epoch:0,controller:null,
 status:'waiting',lastAt:0,held:null,room:'',shrineName:''}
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
 else if(p)strip.textContent=coords(p)+'　'+(motion.held?'上次位置':compass(p))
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
 environment.reset(status)
 motion.epoch++
 clearTimeout(motion.timer);motion.controller?.abort();motion.controller=null
 cancelAnimationFrame(motion.frame);motion.frame=0
 motion.view=motion.point=motion.from=motion.held=null;motion.paused=false
 motion.room=motion.shrineName=''
 motion.status=status;motion.lastAt=0
 if(flight?.player)flight=null
}
function refreshSignal(){
 resetMotion(tracking.realtime?'waiting':'off')
 updatePlayerDock()
 if(isLinked()&&tracking.realtime)motion.timer=setTimeout(readPlayer,0)
}
function playerFrame(now){
 motion.frame=0
 const p=motion.point
 if(!p)return
 const q=motion.from
 const t=!motionEnabled('smooth')||!q||motion.end<=motion.start?1:clamp((now-motion.start)/(motion.end-motion.start),0,1)
 motion.view=t>=1?p:{...p,x:q.x+(p.x-q.x)*t,y:q.y+(p.y-q.y)*t,
  h:p.l==='sky'&&Number.isFinite(q.h)&&Number.isFinite(p.h)?q.h+(p.h-q.h)*t:p.h,
  yaw:p.yaw==null||q.yaw==null?p.yaw:q.yaw+(((p.yaw-q.yaw)%360+540)%360-180)*t}
 if(tracking.follow&&!motion.paused&&!trail.review&&layer===p.l){
  if(flight?.player){
   flight.x=motion.view.x;flight.y=motion.view.y
   flight.dx=flight.x-flight.x0;flight.dy=flight.y-flight.y0
  }else if(!flight&&(cx!==motion.view.x||cy!==motion.view.y||layer==='sky'&&relief.active&&motion.view.h!==relief.buildings?.anchor)){
   cx=motion.view.x;cy=motion.view.y;forceFit=false;paint()
  }
 }
 positionPlayer()
 if(t<1)motion.frame=requestAnimationFrame(playerFrame)
}
function receiveSignal(value){
 environment.receive(value)
 const now=performance.now(),p=value.point,old=motion.point,previous=old||motion.held
 const matched=value.group===sync.last?.group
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
  cancelAnimationFrame(motion.frame);motion.frame=0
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
 motion.from=jump?null:motion.view
 motion.point=p
 motion.start=now;motion.end=now+clamp(gap,55,160)
 if(jump){
  motion.view=p
  if(!motion.paused&&(!navState.restored||previous||sync.version>1))onPlayerSave(previous)
 }
 if(!motion.frame)motion.frame=requestAnimationFrame(playerFrame)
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
   const res=await fetch('/player',{headers:auth,cache:'no-store',signal:controller.signal})
   if(!res.ok)throw Error()
   const sample=await res.json()
   if(ver===motion.epoch&&version===sync.version){
    receiveSignal(sample);guidanceTick()
    trailTick(sample.trailCursor)
    delay=sample.status==='live'?100:sample.status==='shrine'?250:sample.status==='loading'?350:1200
   }
  }catch{
   if(ver===motion.epoch&&version===sync.version)receiveSignal({status:'disconnected'})
  }finally{
   clearTimeout(timeout)
   if(motion.controller===controller)motion.controller=null
  }
 }else delay=300
 if(ver===motion.epoch&&!document.hidden)motion.timer=setTimeout(readPlayer,Math.max(12,delay-(performance.now()-start)))
}
$('locationStrip').onclick=()=>showSettings('tracking')
document.addEventListener('visibilitychange',()=>{
 if(document.hidden){clearTimeout(motion.timer);return}
 if(isLinked()&&!motion.controller){clearTimeout(motion.timer);readPlayer()}
})
