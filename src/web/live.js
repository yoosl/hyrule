const sync={mode:'manual',choice:'auto',origin:'',selecting:false,slots:[],last:null,error:'',busy:false,manual:null,
 owned:new Set(),opened:new Set(),version:0,position:null,recent:[],historyWarning:false}
let tracking={follow:false,autoLayer:true,popup:true,realtime:true,record:true}
let connectionPrefs={mode:'auto',port:7777}
try{
 const saved=prefs(null,'/tracking')
 tracking=saved.options
 if(saved.connection)connectionPrefs=saved.connection
}catch{}
const messages={
 missing:'所选存档暂不可用',empty:'未找到可用存档',busy:'正在保存，稍后重试',format:'存档不完整或版本不匹配',
 offline:'本地服务已断开',denied:'请重新授权存档目录',failed:'暂时无法读取存档',checking:'正在读取存档'
}
const isLinked=()=>sync.mode!=='manual'
function manualMarks(){return sync.manual===null?found:sync.manual}
function linkedBadge(a){
 const worn=hasMark(a,sync.owned),box=hasMark(a,sync.opened)
 const text=!sync.last?'等待读档':worn&&box?'持有 · 已开箱':worn?'背包持有':box?'宝箱已开':'暂无收集记录'
 return '<button class="border linkedBadge '+(worn||box?'held':'')+'" title="查看存档详情" onclick="showSync()">'+ico(worn||box?'check':'collect')+text+'</button>'
}
function saveTime(ms,day=false){
 const d=new Date(ms),two=n=>String(n).padStart(2,'0')
 return (day?two(d.getMonth()+1)+'-'+two(d.getDate())+' ':'')+two(d.getHours())+':'+two(d.getMinutes())+':'+two(d.getSeconds())
}
const slotName=s=>s.slot?s.label+' · 槽 '+s.slot.slice(-2):s.label
function drawStatus(){
 window.levelUI?.update()
 forgeStatus()
 const s=sync.last
 updatePlayerDock()
 $('syncBar').className=!isLinked()?'':sync.error?'warning':'linked'
 $('syncTitle').textContent=!isLinked()?'存档联动':sync.error?messages[sync.error]:slotName(s)
 $('syncInfo').textContent=!isLinked()?'手动模式 · 连接':sync.error?(s?'保留上次进度':'查看详情'):saveTime(s.ms)+' · '+(s.source.startsWith('save-tx')?'暂存档':'同步中')
 if($('modal').open&&$('syncSummary'))fillSync()
 if($('modal').open&&$('backupFacts'))fillBackup()
}
function redrawSync(){
 const focused=document.activeElement
 const marker=focused?.dataset?.go
 updateList(false)
 if(chosen)detail(true)
 if(marker&&!chosen)$('list').querySelector('[data-go="'+CSS.escape(marker)+'"]')?.focus({preventScroll:true})
}
function stopSync(show=true){
 resetPlayer()
 request('/release-player',{}).catch(()=>{})
 window.voiceUI?.profile(null)
 sync.version++;sync.mode='manual';sync.choice='auto';sync.slots=[];sync.error='';sync.last=null;sync.level=null;sync.origin=''
 if(sync.manual!==null)found=sync.manual
 sync.manual=null;sync.owned.clear();sync.opened.clear()
 worldState(null)
 workshopSync(null,'manual')
 drawStatus();redrawSync();if(show){showSync();notify('已恢复手动记录')}
}
function fillSync(){
 const s=sync.last,info=$('syncSummary'),pick=$('saveChoice')
 if(!info)return
 const options=new Map([['auto','跟随所有玩家的最新存档']])
 for(const v of [...sync.slots].sort((a,b)=>a.group.localeCompare(b.group)||a.slot.localeCompare(b.slot))){
  if(!options.has(v.group))options.set(v.group,'跟随'+v.label+'的最新存档')
  options.set(v.id,v.label+' · '+(v.slot||'progress.sav')+'　'+(v.pending?'待读取':saveTime(v.ms,true))+(v.source.startsWith('save-tx')?' · 暂存':''))
 }
 if(!options.has(sync.choice))options.set(sync.choice,'所选存档暂不可用')
 const sig=JSON.stringify([...options])
 if(pick.dataset.sig!==sig&&document.activeElement!==pick){
  pick.innerHTML=[...options].map(([id,label])=>'<option value="'+esc(id)+'">'+esc(label)+'</option>').join('')
  pick.value=sync.choice;pick.dataset.sig=sig
 }
 const error=sync.error?'<p class="warn">'+messages[sync.error]+(s?'，暂时保留上次成功读取的进度。':'。')+(sync.error==='offline'?'请重新启动地图。':'')+(sync.error==='empty'?'请选择 profile、save、save-tx 或存档槽目录。':'')+'</p>':''
 const details=s?'<div class="saveFacts"><div class="spread"><b>'+esc(slotName(s))+'</b><span>'+count(wearable)+' / 312 件</span></div>'+
   '<small>'+esc(sync.origin)+' · '+esc(s.source)+' · '+(s.clock==='game'?'保存于 ':'文件时间 ')+saveTime(s.ms,true)+'</small>'+playerSummary()+'</div>':''
 if(info.dataset.last!==error+details){
  info.innerHTML=error+details
  info.dataset.last=error+details
 }
}

function connect(choice='auto'){
 resetPlayer()
 worldState(null)
 if(!isLinked())sync.manual=found
 sync.mode='service'
 workshopSync(null,'')
 sync.version++
 sync.choice=choice;sync.slots=[];sync.error='checking';sync.last=null;sync.level=null
 sync.owned.clear();sync.opened.clear();found=new Set()
 drawStatus();redrawSync();poll();refreshSignal()
}
async function selectSource(mode){
 if(sync.selecting)return
 sync.selecting=true
 const status=$('sourceResult')
 const buttons=all('#settingsCenter button,#saveChoice')
 buttons.forEach(b=>b.disabled=true)
 try{
  const r=await request('/select',{mode})
  if(!r.cancelled){
   sync.selecting=false
   connect()
   if(status.isConnected&&$('modal').open)showSync()
  }
 }catch(e){
  status.textContent=e.message
 }finally{
  sync.selecting=false
  buttons.forEach(b=>b.disabled=false)
 }
}
function showSync(){showSettings('save')}
$('syncBar').onclick=showSync
async function poll(){
 if(!isLinked()||sync.busy||sync.selecting)return
 const ver=sync.version
 sync.busy=true
 const controller=new AbortController()
 const timeout=setTimeout(()=>controller.abort(),5000)
 try{
  const response=await fetch('/state?slot='+encodeURIComponent(sync.choice),{headers:auth,cache:'no-store',signal:controller.signal})
  if(!response.ok)throw Error('offline')
  const res=await response.json()
  if(ver!==sync.version)return
  if(res.slots)sync.slots=res.slots
  if(res.origin)sync.origin=res.origin
  if(res.error){sync.error=res.error;journal.receive(null);return}
  const own=validIds(res.owned),opened=validIds(res.opened),next=new Set([...own,...opened])
  const same=(a,b)=>a.size===b.size&&[...a].every(k=>b.has(k))
  const prior=sync.last,oldPosition=sync.position
  const changed=!prior||prior.id!==res.active.id||!same(sync.owned,own)||!same(sync.opened,opened)
  sync.owned=own;sync.opened=opened;sync.last=res.active;sync.level=res.level;sync.error=''
  sync.position=res.position;sync.recent=res.recent;sync.historyWarning=res.historyWarning
  trailState(res.trail)
  if(prior?.group!==sync.last.group){
   clearGains()
   if($('modal').open&&$('activityList'))showActivity()
  }
  if(changed){
   found=next;redrawSync()
  }
  worldState(res)
  workshopSync(res.inventory,res.workScope)
  window.voiceUI?.profile(res.workScope)
  if(prior&&prior.group!==sync.last.group)refreshSignal()
  if(!motion.point&&!motion.held&&motion.status!=='shrine'&&(!prior||prior.id!==sync.last.id||prior.ms!==sync.last.ms||JSON.stringify(oldPosition)!==JSON.stringify(sync.position))){
   if(!navState.restored||prior||sync.version>1)onPlayerSave(oldPosition)
  }
  if(prior&&res.gained.length)announceGains(res.gained,res.active.ms)
 }catch(e){
  if(ver===sync.version){sync.error='offline';journal.receive(null)}
 }finally{
  clearTimeout(timeout);sync.busy=false
  if(ver!==sync.version)poll()
  else drawStatus()
 }
}
let gainTimer,queuedGains=[],gainTime=0
function positionPlayer(){
 const p=motion.view||activePoint(),dot=$('playerDot')
 const heading=!!motion.point&&p?.yaw!=null
 dot.classList.toggle('live',heading)
 dot.classList.toggle('shrine',motion.status==='shrine')
 dot.classList.toggle('spatial',heading&&relief.active)
 if(!isLinked()||!p||p.l!==layer){dot.hidden=true;return}
 const [x,y]=screen(p)
 const outside=x<0||x>w||y<0||y>h
 if(dot.hidden!==outside)dot.hidden=outside
 if(!outside){
  dot.style.transform='translate('+x+'px,'+y+'px)'
  if(heading){
   const angle=p.yaw-(relief.active?relief.yaw:0)
   dot.style.setProperty('--yaw',angle+'deg')
   if(relief.active)drawPlayerArrow(angle,relief.pitch)
  }
 }
}
function playerSummary(){
 const p=sync.position
 return '<div class="savedPosition">'+ico('player')+'<span>'+(p?'存档 · '+placeLabel(p)+'　'+coords(p):'当前存档暂无大地图定位')+'</span></div>'
}
function placeLabel(p){
 return (p.entrance?'神庙入口 · ':'')+layers[p.l]+(p.estimated?'（估算）':'')
}
function updatePlayerDock(){
 const p=activePoint()
 paintReadout()
 $('playerDock').hidden=$('activityTool').hidden=!isLinked()
 $('playerDock').classList.toggle('live',!!motion.point)
 $('playerLocate').disabled=!p
 $('playerPlane').textContent=p?layers[p.l]+(p.estimated?'*':''):'暂无定位'
 $('playerLocate').querySelector('span').textContent=playerCaption(p)
 $('playerLocate').title=locationMessages[motion.status]+(p?' · '+placeLabel(p)+' · '+coords(p)+'，点击定位':'')
 const paused=tracking.follow&&motion.paused
 flip($('followPlayer'),tracking.follow&&!paused)
 $('followPlayer').lastChild.textContent=paused?'继续':'跟随'
 $('followPlayer').title=paused?'继续跟随玩家':tracking.follow?'关闭自动跟随':'开启自动跟随'
 all('[data-track]').forEach(n=>flip(n,tracking[n.dataset.track]))
 positionPlayer()
}
function trackSwitch(key,title,info){
 return '<button type="button" data-track="'+key+'" aria-pressed="'+tracking[key]+'"><span>'+title+'<small>'+info+'</small></span><i></i></button>'
}
function setTracking(key){
 tracking[key]=!tracking[key]
 try{
  if(prefs(tracking,'/tracking').warn)throw Error()
 }catch{notify('设置仅在本次运行有效')}
 if(key==='record'||key==='realtime')trailUI()
 if(key==='popup'&&!tracking.popup)dismissGain()
 if(key==='realtime'){refreshSignal();if(!tracking.realtime)onPlayerSave(null)}
 if(key==='follow'){
  motion.paused=false
  if(tracking.follow)locatePlayer(false)
  else if(flight?.player)flight=null
 }
 if(key==='autoLayer'&&tracking.autoLayer)onPlayerSave(null)
 updatePlayerDock()
}
function alignPlane(p){
 if(layer===p.l)return
 relief.selectPlane(p.l)
 if(custom)custom=null
 updateList(false)
}
function locatePlayer(explicit){
 const p=activePoint()
 if(!p){if(explicit)notify('这个存档暂无大地图定位');return}
 if(!explicit&&layer!==p.l&&!tracking.autoLayer){
  if(!$('modal').open)notify('玩家在'+layers[p.l]+'，点击「玩家位置」可切换图层')
  return
 }
 if(explicit&&chosen)back(true)
 if(explicit)motion.paused=false
 if(custom){custom=null;updateList(false)}
 alignPlane(p);closePop()
 flyTo(p.x,p.y,Math.max(k,1.2),false,true,p.h)
 if(explicit){panel('');updatePlayerDock();notify(playerCaption(p)+' · '+placeLabel(p)+' · '+coords(p))}
}
function onPlayerSave(old){
 if(motion.paused||trail.review)return
 const p=activePoint()
 if(p&&tracking.follow)locatePlayer(false)
 else if(p&&tracking.autoLayer&&old?.l!==p.l)alignPlane(p)
 paint()
}
function resetPlayer(){
 resetMotion()
 resetTrail()
 sync.position=null;sync.recent=[];sync.historyWarning=false
 clearGains();paint()
}
function dismissGain(){
 clearTimeout(gainTimer);queuedGains=[];$('gainCard').hidden=true
}
function clearGains(){dismissGain();$('activity').querySelector('i').hidden=true}
function announceGains(ids,ms){
 $('activity').querySelector('i').hidden=false
 if($('modal').open&&$('activityList')){renderActivity();return}
 if(!tracking.popup)return
 gainTime=ms
 queuedGains=[...new Set([...queuedGains,...ids])]
 presentGains()
}
function presentGains(){
 if(!queuedGains.length||$('modal').open||document.hidden)return
 const entries=queuedGains.map(id=>byId.get(id)).filter(Boolean)
 if(!entries.length)return
 const a=entries[0],n=entries.length
 $('gainOpen').innerHTML='<img alt="" src="'+esc(a.image)+'"><span><small>新收集'+(n>1?' · '+n+' 件':'')+'　'+saveTime(gainTime)+'</small><strong>'+esc(a.name)+(n>1?' 等':'')+'</strong></span>'+ico('right')
 $('gainCard').hidden=false
 clearTimeout(gainTimer);gainTimer=setTimeout(dismissGain,5800)
}
function renderActivity(){
 const el=$('activityList')
 if(!el)return
 const rows=sync.recent.filter(v=>byId.has(v.id))
 let html=sync.historyWarning?'<p class="warn">本次记录暂未保存到本机。</p>':''
 if(!rows.length)html+='<div class="empty">暂无新增服装<br>首次连接只读取进度。获得服装并保存后，新增记录会显示在这里。</div>'
 for(const v of rows){
  const a=byId.get(v.id)
  html+='<button class="gainRow" data-recent="'+esc(a.id)+'"><img alt="" loading="lazy" src="'+esc(a.image)+'"><span><strong>'+esc(a.name)+'</strong><small>'+esc(named(a))+' · '+saveTime(v.ms,true)+(v.slot?' · 槽 '+esc(v.slot.slice(-2)):'')+'</small></span>'+ico('right')+'</button>'
 }
 el.innerHTML=html
}
function showActivity(){
 clearGains()
 showModal('收集动态','<p id="activityScope"></p><div id="activityList"></div>')
 $('activityScope').textContent=(sync.last?.label||'存档联动')+' · 显示本机联动期间新收集的服装，时间取自首次发现该服装的存档。'
 $('dialogBody').scrollTop=0
 renderActivity()
 $('activityList').onclick=e=>{
  const id=clicked(e,'recent')
  if(id){$('modal').close();openItem(byId.get(id))}
 }
}
$('activity').onclick=$('gainOpen').onclick=showActivity
$('dismissGain').onclick=dismissGain
$('playerLocate').onclick=()=>locatePlayer(true)
$('followPlayer').onclick=()=>motion.paused&&tracking.follow?locatePlayer(true):setTracking('follow')
$('modal').addEventListener('close',presentGains)
document.addEventListener('visibilitychange',presentGains)
function startSync(){
 startupGuide.begin()
 setInterval(poll,2000)
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()})
}
