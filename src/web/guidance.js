// Guidance consumes the existing read-only position and progress snapshots.
// North is +Y. All map, route and radar distances are horizontal metres.
const radarTypes={
 outfit:['服装','base zgw'],box:['宝箱','chest zgwbox inside'],shrine:['神庙','shrine'],
 korok:['克洛格','korok carry friend'],cave:['洞窟与水井','cave well frog'],tower:['鸟望台与根','tower root']
}
function defaultGuideOptions(){
 return {arrival:25,autoEnd:true,deviation:150,radius:500,auto:true,radar:false,filters:Object.keys(radarTypes)}
}
const guideOptions=defaultGuideOptions()
try{Object.assign(guideOptions,prefs(null,'/guidance'))}catch{notify('寻宝偏好读取失败，暂用默认值')}
const guideRun={target:null,player:null,from:null,last:null,arrived:false,arrivalFix:null,off:false,since:null,
 rows:[],near:new Set(),scanned:0,alerted:0,buckets:null,notice:'',lastArrival:'',until:0,barTime:0,sending:false,barKey:'',tabPage:0}
function saveGuide(){
 try{prefs(guideOptions,'/guidance')}catch{notify('本次寻宝偏好未能保存')}
 resetRadar();guidanceTick()
}
function gearAt(p){
 if(!p)return null
 return p.armor||(['chest','zgwbox'].includes(p.t?.id)?byId.get(p.info.split(' · ').at(-1)):null)
}
function accessFor(a,p){
 const first=a?.points[0]
 return first&&first.l===p.l&&lengthOf(first,p)<.1?gearBook[a.id]?.guide:null
}
function stationGoal(a,p,detail=true){
 const gate=accessFor(a,p)
 if(!gate||gate.reference)return p
 return gate.entries[detail&&a===chosen&&p===selected?entryIndex:0]||p
}
// Uphill travel incurs a larger penalty than descent. Cost is only for ranking.
function rankStation(p,exclude=null,stations=navState.stations,open=navState.unlocked){
 let best=null
 for(const q of stations){
  if(q===exclude||q.l!==p.l||!open.has(q.rule))continue
  const d=lengthOf(p,q),rise=Number.isFinite(q.h)&&Number.isFinite(p.h)?p.h-q.h:0
  const cost=d+Math.max(0,rise)*1.5+Math.max(0,-rise)*.32
  if(!best||cost<best.cost)best={p:q,d,cost,unlocked:true}
 }
 if(best)return best
 const ref=nearestStation(p,exclude)
 return ref?{...ref,cost:ref.d}:null
}
function guideReading(p,q){
 if(!p||!q)return {d:null,delta:null,angle:-1,heading:'等待定位',height:'',close:false}
 const d=lengthOf(p,q),rise=Number.isFinite(p.h)&&Number.isFinite(q.h)?q.h-p.h:null
 const delta=rise==null?null:Math.round(rise)
 const az=(Math.atan2(q.x-p.x,q.y-p.y)*180/Math.PI+360)%360
 const relative=Number.isFinite(p.yaw),angle=d<.5?-1:Math.round(az-(relative?p.yaw:0)+360)%360
 const name=['北','东北','东','东南','南','西南','西','西北'][Math.round(az/45)%8]
 const turn=['前方','右前','右侧','右后','后方','左后','左侧','左前'][Math.round(angle/45)%8]
 const heading=angle<0?'水平重合':relative?turn+' · '+name:'北向图 · '+name
 const height=delta==null?'高度未知':delta===0?'同高度':(delta>0?'↑ ':'↓ ')+meters(Math.abs(delta))
 const close=p.l===q.l&&Math.hypot(d,rise??0)<=guideOptions.arrival
 return {d,delta,angle,heading,height,close}
}
function segmentOffset(a,b,p){
 const dx=b.x-a.x,dy=b.y-a.y
 const t=clamp(((p.x-a.x)*dx+(p.y-a.y)*dy)/(dx*dx+dy*dy||1),0,1)
 return Math.hypot(p.x-a.x-dx*t,p.y-a.y-dy*t)
}
function guideAlert(text,duration=3800){
 guideRun.notice=text;guideRun.until=performance.now()+duration
 notify(text)
}
function currentGoal(){const t=guideRun.target;return t?.via?t.entry:t?.p}
function resetSegment(){
 const g=guideRun
 g.from=g.last=g.since=g.arrivalFix=null;g.arrived=g.off=false
}
function guidePlayer(){
 if(!isLinked()||!sync.last||sync.selecting||sync.error==='checking')return null
 return motion.point&&performance.now()-motion.lastAt>=2200?sync.position:activePoint()
}
function guideStartButton(kind){
 return '<button class="beginGuide navPrimary" data-aim="'+kind+'">'+ico('compass')+(kind==='route'?'开始路线导航':'导航到这里')+'</button>'
}
function startGuide(p,a=null,route=false,index=0,context=null,quiet=false){
 if(!p)return
 const g=guideRun,gate=accessFor(a,p),entry=gate?.entries[index]||gate?.entries[0]
 const pos=guidePlayer(),near=pos&&pos===motion.point&&guideReading(pos,p).close
 const name=a?displayGear(a,a===chosen?detailStyle:shelfStyle()).name:p.title||p.name||'自定坐标'
 g.target={p,a,name,route,gate,entry,via:!!(entry&&!gate.reference&&!near),context,
  collected:a?hasMark(a):false,profile:sync.last?.group||null,version:sync.version}
 resetSegment()
 g.notice=g.lastArrival='';g.until=0
 if(!quiet){
  if(!desk.mini){setNav('guide');$('navPanel').scrollTop=0}
  closePop()
  if(mobile())panel('fold')
 }
 if(!quiet)guidanceTick()
 if(desk.mini)fitCompactTarget()
 paint()
}
function stopGuide(message='',arrived=false){
 guideRun.target=null;resetSegment()
 // Keep the outcome visible on return from the game without silencing radar alerts.
 guideRun.lastArrival=arrived?message:''
 guideRun.notice='';guideRun.until=0
 if(message)guideAlert(message)
 updateGuideCard(null);paint()
}
function legAt(i,quiet=false){
 const leg=navState.legs[i]
 if(leg)startGuide(leg.p,leg.a,true,0,null,quiet)
}
function routeIndex(){return navState.legs.findIndex(r=>r.a===guideRun.target?.a)}
function reconcileRoute(){
 const t=guideRun.target
 if(!t?.route)return
 const r=navState.legs[routeIndex()]
 if(!r){stopGuide('当前目标已移出路线');return}
 if(r.p!==t.p)startGuide(r.p,r.a,true,0,null,true)
}
function nextMissing(dir=1){
 const legs=navState.legs,i=routeIndex()
 for(let n=1;n<=legs.length;n++){
  const j=((i<0?(dir>0?-1:0):i)+n*dir+legs.length)%legs.length
  if(!hasMark(legs[j].a))return j
 }
 return -1
}
function stepGuide(dir){
 const g=guideRun,t=g.target
 if(t?.context){
  const list=t.context.rows
  const i=(t.context.at+dir+list.length)%list.length
  startWorldGuide(list[i],{...t.context,rows:list,at:i},true)
  if(t.context.journal!=null)goPoint(list[i])
 }else if(navState.legs.length){
  const i=routeIndex(),n=navState.legs.length
  legAt(i<0?(dir>0?0:n-1):(i+dir+n)%n,true)
 }else if(g.rows.length){
  startRadarGuide(dir>0?0:g.rows.length-1,true)
 }else {guideAlert('请先添加收集路线或选择雷达目标');return}
 guideAlert('导航至 '+g.target.name,1900);guidanceTick()
}
function startWorldGuide(p,context=null,quiet=false){
 const a=gearAt(p)
 const exact=a?.points.find(q=>q.l===p.l&&lengthOf(p,q)<.1)
 startGuide(exact||p,exact?a:null,false,0,context,quiet)
}
function startRadarGuide(i,quiet=false){
 const rows=guideRun.rows.slice(0,100).map(r=>r.p)
 if(rows[i])startWorldGuide(rows[i],{rows,at:i},quiet)
}
function checkCollection(){
 const t=guideRun.target
 if(!t?.route||sync.error||sync.selecting)return
 const collected=hasMark(t.a),profile=sync.last?.group||null
 const switched=t.profile!==profile||t.version!==sync.version
 const acquired=!switched&&collected&&!t.collected
 t.collected=collected;t.profile=profile;t.version=sync.version
 if(switched)resetSegment()
 if(!acquired||!guideOptions.auto)return
 const j=nextMissing()
 if(j<0){stopGuide('路线完成 · 所有服装均已收集');return}
 legAt(j,true);guideAlert('已收集 · 下一站 '+guideRun.target.name)
}
// Count elapsed time between fresh fixes, never timer ticks on a frozen
// position. Collection routes advance on confirmed progress, not proximity.
function atDestination(r,now){
 const g=guideRun,t=g.target,at=motion.lastAt
 if(!guideOptions.autoEnd||t.route||t.via||!r.close||sync.error||!tracking.realtime||
    motion.status!=='live'||now-at>650||(desk.marker&&!motion.markerLive)){
  g.arrivalFix=null
  return false
 }
 if(!g.arrivalFix||at-g.arrivalFix.last>650)g.arrivalFix={start:at,last:at}
 g.arrivalFix.last=at
 return at-g.arrivalFix.start>=1000
}
function checkTravel(p,now){
 const g=guideRun,t=g.target
 let q=currentGoal(),r=guideReading(p,q)
 // Saved positions can be old or stand in for shrine interiors. Never trigger proximity from them.
 if(!p||p!==motion.point||now-motion.lastAt>2200){
  if(g.from||g.arrived||g.arrivalFix){resetSegment();paint()}
  return r
 }
 if(motion.playing===false){
  g.arrivalFix=g.since=null
  return r
 }
 if(t.via&&(r.close||(p.l===t.p.l&&t.entry.l!==t.p.l))){
  t.via=false;resetSegment();q=t.p;r=guideReading(p,q)
  guideAlert('已切换至目标 · '+t.name);paint()
  return r
 }
 const near=q.rough||r.delta==null
 if(atDestination(r,now)){
  stopGuide((near?'已到目标附近':'已抵达')+' · '+t.name+' · 已结束导航',true)
  return null
 }
 if(r.close&&!g.arrived){
  g.arrived=true;g.off=false;g.since=null;paint()
  if(!guideOptions.autoEnd||t.route)guideAlert((near?'已到目标附近 · ':'已抵达 · ')+t.name)
 }else if(!r.close&&(p.l!==q.l||Math.hypot(r.d,r.delta??0)>guideOptions.arrival*1.45)){
  if(g.arrived){g.arrived=false;paint()}
 }
 const limit=guideOptions.deviation
 if(p.l!==q.l||!g.from||!g.last||g.last.l!==p.l||lengthOf(g.last,p)>120){
  g.from=p.l===q.l?p:null;g.off=false;g.since=null
  if(g.from||g.last?.l===q.l)paint()
 }
 g.last=p
 const away=g.from?segmentOffset(g.from,q,p):0
 if(!limit||away<limit*.72||r.close){if(g.off)paint();g.off=false;g.since=null}
 else if(away>limit&&!g.off){
  g.since??=now
  if(now-g.since>=1600){
   g.off=true;paint();guideAlert('偏离参考线 '+meters(away)+' · 可从当前位置重算')
  }
 }else if(away<=limit)g.since=null
 return r
}

function resetRadar(){
 const g=guideRun
 g.scanned=0;g.near.clear();g.rows=[];g.tabPage=0;g.alerted=0
}
function indexRadar(){
 const buckets=new Map()
 for(const [group,[,names]] of Object.entries(radarTypes)){
  for(const id of names.split(' '))for(const p of kinds[id].rows){
   const key=[p.l,Math.floor(p.x/500),Math.floor(p.y/500)].join('/')
   if(!buckets.has(key))buckets.set(key,[])
   buckets.get(key).push({group,p})
  }
 }
 return buckets
}
function radarName(p){
 return p.armor?displayGear(p.armor).name:p.name
}
function scanRadar(p,now){
 const g=guideRun,opt=guideOptions
 if(g.scanned&&now-g.scanned<850)return
 g.scanned=now
 if(!p||!atlasWorld.loaded||sync.error){
  g.rows=[];g.near.clear();g.alerted=0;renderRadar();return
 }
 g.buckets??=indexRadar()
 const size=opt.radius,best=new Map(),near=new Set(),old=g.near
 for(let x=Math.floor((p.x-size-30)/500);x<=Math.floor((p.x+size+30)/500);x++)
 for(let y=Math.floor((p.y-size-30)/500);y<=Math.floor((p.y+size+30)/500);y++){
  for(const {group,p:q} of g.buckets.get([p.l,x,y].join('/'))||[]){
   if(!opt.filters.includes(group)||pointStatus(q)!==false)continue
   const d=lengthOf(p,q)
   if(d>size+30)continue
   const gear=gearAt(q)
   const key=gear&&!hasMark(gear)&&gear.points.some(o=>o.l===q.l&&lengthOf(o,q)<.1)?gear.id:'r'+q.rule
   if(d>size){if(old.has(key))near.add(key);continue}
   near.add(key)
   if(!best.has(key)||d<best.get(key).d)best.set(key,{p:q,d,key})
  }
 }
 g.near=near;g.rows=[...best.values()].sort((a,b)=>a.d-b.d||a.p.id-b.p.id)
 if(opt.radar&&motion.playing!==false&&!$('modal').open&&motion.point&&now-motion.lastAt<2200&&now>=g.until&&now>=g.alerted){
  const fresh=g.rows.find(r=>!old.has(r.key)&&r.p!==g.target?.p&&(!g.target?.a||gearAt(r.p)!==g.target.a))
  if(fresh){
   guideAlert('附近 · '+radarName(fresh.p)+'　'+meters(fresh.d))
   g.alerted=now+10000
  }
 }
 renderRadar()
}
function radarFilterMarkup(){
 return Object.entries(radarTypes).map(([k,[name]])=>'<button data-scan="'+k+'" aria-pressed="'+guideOptions.filters.includes(k)+'">'+name+'</button>').join('')
}
function renderRadar(){
 const el=$('radarRows')
 if(!el)return
 const g=guideRun,rows=g.rows
 const info=!guidePlayer()?'连接存档并取得玩家位置后开始扫描':sync.error?'等待存档恢复':!atlasWorld.loaded?'正在载入地图点位':!rows.length?'范围内没有已确认的未完成目标':''
 $('radarCount').textContent=info?'':(motion.held?playerCaption(motion.held):motion.point?'实时':'存档')+' · '+rows.length+' 处'
 let html=info?'<p class="guideEmpty">'+info+'</p>':''
 const end=Math.min(rows.length,100)
 g.tabPage=Math.min(g.tabPage,Math.max(0,Math.ceil(end/6)-1))
 const first=6*g.tabPage
 for(let i=first;i<Math.min(first+6,end);i++){
  const {p,d}=rows[i]
  html+='<div class="radarRow"><button data-radar="'+p.id+'" title="导航至'+esc(radarName(p))+'">'+worldIcon(p.t,p)+'<span><b>'+esc(radarName(p))+'</b><small>'+esc(p.t.label)+' · '+guideReading(guidePlayer(),p).height+'</small></span><span class="radarGo"><strong>'+meters(d)+'</strong><span>'+ico('compass')+'导航</span></span></button><button data-scout="'+p.id+'" class="ic" title="在地图上查看" aria-label="在地图上查看">'+ico('player')+'</button></div>'
 }
 if(end>6)html+='<div class="radarPages"><button class="ic" id="radarPrev" aria-label="上一页" '+(!first?'disabled':'')+'>'+ico('left')+'</button><span>'+(g.tabPage+1)+' / '+Math.ceil(end/6)+(rows.length>end?' · 最近 100 处':'')+'</span><button class="ic" id="radarNext" aria-label="下一页" '+(first+6>=end?'disabled':'')+'>'+ico('right')+'</button></div>'
 if(el._key!==html&&!el.matches(':active')){el._key=html;el.innerHTML=html}
}
function renderGuidancePanel(target){
 target.innerHTML='<div class="navHeading"><h3>寻宝导航</h3><button id="guidePrefs" class="ic" aria-label="导航设置" title="导航设置">'+ico('settings')+'</button><button class="ic" id="navClose" aria-label="收起导航">'+ico('x')+'</button></div>'+
  '<div id="guideCard"></div><div class="navActions guideTools"><button class="navSecondary" data-strip>'+ico('mini')+'独立悬浮条</button><button class="navSecondary" data-nav="route">'+ico('itinerary')+'路线 · '+navState.legs.length+'</button></div>'+
  '<div class="trackOptions gameCue">'+markerToggle()+'</div>'+
  '<div class="spread radarHeader"><h4>'+ico('radar')+'附近未完成</h4><small id="radarCount"></small></div>'+
  '<div class="spread radarBar"><select id="quickRadius" aria-label="扫描半径">'+[...new Set([100,250,500,1000,guideOptions.radius])].sort((a,b)=>a-b).map(v=>'<option '+(v===guideOptions.radius?'selected':'')+' value="'+v+'">'+meters(v)+'</option>').join('')+'<option value="edit">自定义…</option></select>'+
  '<button data-tune="radar" aria-pressed="'+guideOptions.radar+'">'+ico('bell')+'靠近提醒</button></div>'+
  '<div class="scanSet">'+radarFilterMarkup()+'</div><div id="radarRows"></div>'
 $('quickRadius').onchange=e=>{
  if(e.target.value==='edit'){e.target.value=guideOptions.radius;showSettings('guidance');$('guide-radius').focus();return}
  guideOptions.radius=+e.target.value;saveGuide()
 }
 $('guidePrefs').onclick=()=>showSettings('guidance')
 guideRun.scanned=0
 guidanceTick();renderRadar();syncGuideControls()
}
function guideTuning(key,title,tip){
 return '<button data-tune="'+key+'" aria-pressed="'+guideOptions[key]+'"><span>'+title+'<small>'+tip+'</small></span><i></i></button>'
}
function markerToggle(){
 return '<button data-marker aria-pressed="false"><span>游戏内目标标记<small data-marker-status></small></span><i></i></button>'
}
function guidanceSettings(el){
 el.innerHTML='<div class="miniPromo">'+ico('compass')+'<div><strong>独立导航悬浮条</strong><small>隐藏主地图后继续显示。拖动可移动，双击返回地图。</small></div><button class="navPrimary" data-strip>悬浮条</button></div>'+
 '<div class="trackOptions gameCue">'+markerToggle()+'</div>'+
 '<p>开启实时定位并开始导航，切回游戏即可看到目标。金色菱形标出位置，边缘箭头指示方向，距离按水平直线计算。无高度的目标只显示方位。</p>'+
 '<h4>导航距离</h4><div class="trackOptions">'+
 guideTuning('autoEnd','到达后自动结束导航','在目标范围内停留约一秒后结束单点导航。收集路线仍按收集进度切换。')+'</div>'+
 '<div class="tuneRows">'+
 [['arrival','到达距离',5,100],['deviation','偏离提醒',0,1000],['radius','雷达半径',50,3000]].map(([key,title,min,max])=>'<label>'+title+'<small>'+min+' – '+max+' 米</small><input id="guide-'+key+'" aria-label="'+title+'（米）" type="number" min="'+min+'" max="'+max+'" value="'+guideOptions[key]+'"> 米</label>').join('')+'</div>'+
 '<p>偏离距离设为 0 可关闭提醒。重算以当前位置为新起点。距离按水平直线计算，到达判断会计入已知高度差。</p>'+
 '<div class="trackOptions">'+guideTuning('auto','自动切换路线目标','当前服装确认收集后，跳过已收集的站点')+
 guideTuning('radar','雷达靠近提醒','仅在实时定位时提示新进入范围的目标')+'</div>'+
 '<h4>扫描类别</h4><div class="scanSet">'+radarFilterMarkup()+'</div>'+
 '<p>只显示同层、进度明确的未完成目标。同一洞窟或护送任务取最近的点。列表最多展示最近 100 处。</p>'+
 '<div class="settingsFoot"><button class="link" id="guideKeys">'+ico('keyboard')+'目标切换快捷键</button><button class="link" id="guideDefaults">恢复默认</button></div>'
 for(const key of ['radius','arrival','deviation']){
  const el=$('guide-'+key)
  el.onchange=()=>{
   if(!el.value||!el.checkValidity()){el.value=guideOptions[key];notify('请输入范围内的整数米数');return}
   if(key==='arrival')guideRun.arrivalFix=null
   guideOptions[key]=+el.value;saveGuide();syncGuideControls()
  }
 }
 $('guideKeys').onclick=()=>showSettings('keys')
 $('guideDefaults').onclick=()=>{
  Object.assign(guideOptions,defaultGuideOptions())
  if(desk.marker)desktopChange('marker',false)
  saveGuide();showSettings('guidance')
  if(navState.tab==='guide')renderNav()
 }
 syncGuideControls()
}
function syncGuideControls(){
 syncMarkerControls()
 for(const b of all('[data-strip]')){
  flip(b,desk.beacon);b.disabled=!desk.ready
  b.innerHTML=ico('mini')+(desk.beacon?'关闭悬浮条':'独立悬浮条')
 }
 for(const b of all('[data-scan]'))flip(b,guideOptions.filters.includes(b.dataset.scan))
 for(const b of all('[data-tune]'))flip(b,guideOptions[b.dataset.tune])
 if($('quickRadius')&&+$('quickRadius').value!==guideOptions.radius&&navState.tab==='guide')renderNav()
}

function updateGuideCard(r){
 const g=guideRun,t=g.target,p=guidePlayer()
 const large=$('guideCard'),compact=$('compassCard'),mini=$('compactCompass')
 const now=performance.now()
 compact.hidden=!t||!!navState.tab
 mini.hidden=!t
 const msg=now<g.until?g.notice:''
 const step=t?.route?(routeIndex()+1)+'/'+navState.legs.length:t?.context?(t.context.at+1)+'/'+t.context.rows.length:''
 const title=t?t.name:'寻宝导航'
 const phase=t?.via?(t.gate.reference?'参考':'')+t.gate.kind+' · '+title:title
 const q=currentGoal(),sub=t?.via?t.entry.name:t?.p.rough?'参考区域':q?layers[q.l]:''
 const d=r?.d==null?'—':meters(r.d),angle=r?.angle??-1
 const live=!!p&&p===motion.point
 const state=!t?'':!p?'等待定位':!live?(motion.held?playerCaption(p):'存档位置'):p.l!==q.l?'换层至'+layers[q.l]:g.off?'偏离路线':g.arrived?'目标附近':'实时'
 const hint=t?[state,r?.heading,r?.height].filter(Boolean).join(' · '):'从地图、图鉴或下方清单选择目标'
 const dial='<span class="bearing">'+(angle<0?ico('player'):'<svg viewBox="0 0 36 36" style="transform:rotate('+angle+'deg)"><path d="M18 3 29 31 18 25 7 31Z" fill="currentColor"/><path d="M18 4V24L8 29Z" fill="#145449" opacity=".45"/></svg>')+'</span>'
 const heading=details=>dial+'<span class="aimText"><b>'+esc(phase)+'</b><small>'+esc(details)+'</small></span>'
 const head=heading(hint)+'<strong>'+d+'</strong>'
 const replace=(el,key)=>{
  if(!el||el._key===key||el.matches(':active'))return
  const focused=document.activeElement
  const restore=el.contains(focused)&&focused.matches('[data-step],#gateStep')
  el._key=key;el.innerHTML=key
  if(restore)el.querySelector(focused.id==='gateStep'?'#gateStep':'[data-step="'+focused.dataset.step+'"]')?.focus({preventScroll:true})
 }
 if(large&&t){
  // Moving the camera changes the readout frequently. Keep the actions mounted
  // so focus and a pointer-down survive the next position sample.
  if(!large.querySelector('.aimActive')){
   replace(large,'<div class="aimActive"><button class="aimHead" data-aim="look" title="在地图上查看目标"></button>'+
    '<div class="aimSub"></div><div class="aimOptions"></div>'+
    '<div class="aimActions"><button data-aim="rebase">'+ico('reset')+'重算参考线</button>'+
    '<button data-aim="stop">'+ico('stop')+'结束导航</button></div></div>')
  }
  const direction=[state,r?.heading].filter(Boolean).join(' · ')
  replace(large.querySelector('.aimHead'),heading(direction)+'<span class="aimReading"><strong>'+d+'</strong>'+
   (r?.height?'<small>'+esc(r.height)+'</small>':'')+'</span>')
  const reason=!live?'重算需实时定位':p.l!==q.l?'到达目标图层后可重算':''
  replace(large.querySelector('.aimSub'),'<span>'+esc(sub)+(t.via?' → '+esc(t.name):'')+'</span>'+
   (reason?'<span id="aimReason">'+reason+'</span>':''))
  const rebase=large.querySelector('[data-aim=rebase]')
  if(rebase&&rebase.dataset.reason!==reason){
   rebase.dataset.reason=reason
   rebase.disabled=!!reason
   rebase.title=reason||'从当前位置重新计算参考线'
   if(reason)rebase.setAttribute('aria-describedby','aimReason')
   else rebase.removeAttribute('aria-describedby')
  }
  const item=step?'<div class="aimSteps"><button data-step="-1" aria-label="上一个目标" title="上一个目标">'+ico('left')+'</button><small>'+step+'</small><button data-step="1" aria-label="下一个目标" title="下一个目标">'+ico('right')+'</button></div>':''
  const gate=t.gate?'<button id="gateStep">'+ico('itinerary')+(t.via?'跳过入口':'先去'+(t.gate.reference?'参考':'')+t.gate.kind)+'</button>':''
  replace(large.querySelector('.aimOptions'),item+gate)
 }else if(large)replace(large,'<p class="guideEmpty">'+esc(msg||g.lastArrival||hint)+'</p>')
 if(!compact.hidden)replace(compact,'<button class="aimHead" data-nav="guide" title="寻宝导航">'+head+ico('right')+'</button>')
 if(desk.mini&&t)replace(mini,head)
 const barHint=msg||[step,hint].filter(Boolean).join(' · ')
 sendStrip([phase,d,barHint,angle])
 sendMarker()
}
const markerLink={key:'null',time:0,sending:null,status:''}
// A save may be busy for several polls. Keep the last verified player while
// it is being rewritten. The native feed rechecks the live profile per frame.
function markerLinked(){
 return isLinked()&&!sync.selecting&&(!sync.error||sync.error==='busy')&&sync.last?.group
}
function syncMarkerControls(){
 const hint=!desk.marker?'在游戏画面中跟随当前导航目标':
  !tracking.realtime?'请先开启实时定位':!guideRun.target?'请先选择导航目标':
  !markerLinked()?'等待存档联动':!motion.point?(locationMessages[motion.status]||'等待实时定位'):
  markerLink.status==='retry'?'正在重新连接目标标记':
  markerLink.status==='interface'?'返回大世界后显示':
  markerLink.status==='camera'?'等待游戏镜头':currentGoal()?.h==null?'仅方位 · 切回游戏查看':'已开启 · 切回游戏查看'
 for(const b of all('[data-marker]')){
  if(b.getAttribute('aria-pressed')!==String(desk.marker))flip(b,desk.marker)
  if(b.disabled===desk.ready)b.disabled=!desk.ready
  const el=b.querySelector('small'),text=languageUI.text(hint)
  if(el.textContent!==text)el.textContent=text
 }
}
function sendMarker(){
 syncMarkerControls()
 const m=markerLink,q=currentGoal(),t=guideRun.target,now=performance.now()
 if(!desk.ready)return
 const enabled=desk.marker&&tracking.realtime&&markerLinked()
 const name=t?.via?t.entry.name||t.gate.kind:t?.name
 const value=enabled&&q?{x:q.x,y:q.y,h:Number.isFinite(q.h)?q.h:null,group:sync.last.group,
  name:Array.from(languageUI.text(name||'自定坐标').replace(/[\u0000-\u001f]/g,' ')).slice(0,80).join('')}:null
 const key=JSON.stringify(value)
 if(m.sending){
  // An occluded WebView can throttle setTimeout, but still receives native pulses.
  if(m.sending.key!==key||now-m.time>=1600)m.sending.controller.abort()
  return
 }
 if(key===m.key&&(!value||now-m.time<1250))return
 const controller=new AbortController()
 const timeout=setTimeout(()=>controller.abort(),1600)
 m.sending={key,controller};m.time=now
 request('/desktop',{key:'markerGoal',value},controller.signal).then(res=>{
  m.key=key;m.status=res.status
 }).catch(()=>{m.key='';m.status='retry'}).finally(()=>{
  clearTimeout(timeout);m.sending=null
  if(m.key||controller.signal.aborted)sendMarker()
 })
}
function sendStrip(data){
 const g=guideRun,now=performance.now()
 if(!desk.beacon||g.sending)return
 data=data.map((v,i)=>i===3?v:languageUI.text(v).replace(/[\u0000-\u001f]/g,' ').slice(0,100))
 const key=JSON.stringify(data)
 if(key===g.barKey&&now-g.barTime<1200)return
 g.sending=true;g.barTime=now
 request('/desktop',{key:'beaconData',value:data}).then(()=>g.barKey=key).catch(()=>g.barKey='').finally(()=>g.sending=false)
}
function projectGuidance(){
 const q=currentGoal(),el=$('guideHalo')
 el.hidden=!q||q.l!==layer||trail.open
 if(el.hidden)return
 const [x,y]=screen(q)
 el.style.transform='translate('+x+'px,'+y+'px)'
 el.classList.toggle('atGoal',guideRun.arrived)
}
function guidanceTick(){
 const g=guideRun,now=performance.now()
 if(!g.target&&navState.tab!=='guide'&&!guideOptions.radar&&!desk.beacon&&!desk.marker&&markerLink.key==='null')return
 const p=guidePlayer(),profile=sync.last?.group
 if(profile&&profile!==g.player){
  g.player=profile;g.lastArrival='';resetRadar();resetSegment()
 }
 checkCollection()
 const target=g.target,r=target?checkTravel(p,now):null
 if(navState.tab==='guide'||guideOptions.radar)scanRadar(p,now)
 if(!target||g.target)updateGuideCard(r) // stopGuide already cleared both overlays.
}
function guidanceDesktop(){
 guideRun.barKey='';syncGuideControls();guidanceTick()
}
let pulseRead=0,pulseSave=0
function backgroundGuide(){
 if(!(desk.beacon||desk.marker&&guideRun.target||markerLink.key!=='null'||window.voiceUI?.watching))return
 const now=performance.now()
 if(!document.hidden&&now-motion.lastGuide<350)return
 if(now>=pulseRead){
  pulseRead=now+(motion.point?95:950)
  clearTimeout(motion.timer);readPlayer(true)
 }
 if(now>=pulseSave){pulseSave=now+2000;poll()}
 guidanceTick()
}
document.addEventListener('click',e=>{
 const b=e.target.closest('button')
 if(!b)return
 const d=b.dataset,g=guideRun,t=g.target
 if(d.aim==='gear'&&selected)startGuide(selected,chosen,false,entryIndex)
 if(d.aim==='world'&&popAnchor)startWorldGuide(popAnchor)
 if(d.aim==='custom'&&custom)startGuide({...custom})
 if(d.aim==='route')legAt(Math.max(0,nextMissing()))
 if(d.aim==='stop')stopGuide('已结束导航')
 if(d.aim==='rebase'){
  if(!t||!motion.point||guidePlayer()!==motion.point){notify('实时定位连接后可重算参考线');return}
  if(motion.point.l!==currentGoal().l){notify('到达目标图层后可重算');return}
  resetSegment();guidanceTick();paint();guideAlert('已从当前位置重算参考线')
 }
 if(d.aim==='look'&&t){setNav('');goPoint(currentGoal())}
 if(d.guidepin!=null)startGuide({...navState.pins[+d.guidepin]})
 if(d.guideleg!=null)legAt(+d.guideleg)
 if(d.radar!=null){const i=g.rows.findIndex(r=>r.p.id===+d.radar);if(i>=0)startRadarGuide(i)}
 if(d.scout!=null){const p=atlasWorld.all[+d.scout];setNav('');goPoint(p)}
 if(d.step)stepGuide(+d.step)
 if(b.id==='gateStep'&&t?.entry){
  t.via=!t.via;resetSegment();guidanceTick();paint()
 }
 if(b.id==='radarPrev'||b.id==='radarNext'){g.tabPage+=b.id==='radarPrev'?-1:1;renderRadar()}
 if(b.id==='compactCompass')desktopChange('mini',false).then(()=>setNav('guide'))
 if(d.marker!=null)desktopChange('marker',!desk.marker)
 if(d.strip!=null)desktopChange('beacon',!desk.beacon)
 if(d.scan){
  const filters=new Set(guideOptions.filters)
  if(filters.has(d.scan))filters.delete(d.scan);else filters.add(d.scan)
  if(!filters.size){notify('至少保留一种扫描类别');return}
  guideOptions.filters=[...filters];saveGuide();syncGuideControls()
 }
 if(d.tune){
  guideOptions[d.tune]=!guideOptions[d.tune];saveGuide();syncGuideControls()
 }
})
setInterval(guidanceTick,450)
