// Navigation overlays never change the game or the collection record.
const navState={tab:'',pins:[],stops:[],warp:true,show:true,pick:false,measure:[],measuring:false,
 stations:[],unlocked:new Set(),legs:[],origin:null,originName:'',link:null,restored:false,filterState:'all',
 pinFocus:null,planError:false}
const pinColors=['#84f9d9','#ffdc78','#ff978b','#9dd9ff','#dcafff','#ffadd9']
const pinNames=['青绿','琥珀','朱红','天蓝','藤紫','粉色']
const pinIcons={pin:'图钉',star:'星标',chest:'宝箱',gem:'矿石',leaf:'植物',swords:'战斗',cave:'洞窟',house:'村庄'}
const lengthOf=(p,q)=>Math.hypot(p.x-q.x,p.y-q.y)
const meters=n=>Math.round(n).toLocaleString()+' 米'
function savePlan(){
 const {pins,stops,warp,show}=navState
 if(navState.planError){notify('已有图钉文件无法读取，本次更改仅在当前窗口有效');return false}
 try{prefs({pins,stops,warp,show},'/navigation');return true}
 catch{notify('图钉与路线保存失败，本次更改仅在当前窗口有效');return false}
}
function gearPreview(g){
 const items=g.world?g.points.slice(0,3).map(p=>{
  const a=p.armor||(['chest','zgwbox'].includes(p.t.id)&&byId.get(p.info.split(' · ').at(-1)))
  return a&&a.points.some(q=>q.l===p.l&&lengthOf(p,q)<.1)?{a,p}:null
 }):entries(g)
 if(!items[0])return false
 const el=$('tooltip'),n=g.world?g.points.length:items.length
 const rows=items.slice(0,3).filter(Boolean)
 el.innerHTML=rows.map(({a,p})=>{
  const v=displayGear(a,a===chosen?detailStyle:shelfStyle()),done=hasMark(a)
  return '<div class="gearPeek"><img alt="" src="'+v.image+'"><div><b>'+esc(v.name)+'</b><small>'+layers[p.l]+' · '+coords(p)+'</small><span class="'+(done?'mint':'gold')+'">'+(isLinked()&&!sync.last?'等待读档':done?'已收集':'未收集')+'</span> · '+esc(a.via)+'</div></div>'
 }).join('')+(n>rows.length?'<small>另有 '+(n-rows.length)+' 个附近标记</small>':'')
 position(el,g);return true
}
$('markers').addEventListener('focusin',e=>{
 const i=clicked(e,'m');if(groups[i]&&e.target.matches(':focus-visible'))peek(groups[i])
})
$('markers').addEventListener('focusout',()=>$('tooltip').hidden=true)
function nearestStation(p,exclude=null){
 let open=null,reference=null,best=Infinity,any=Infinity
 for(const q of navState.stations){
  if(q.l!==p.l||q===exclude)continue
  const d=lengthOf(q,p)
  if(d<any){reference=q;any=d}
  if(navState.unlocked.has(q.rule)&&d<best){open=q;best=d}
 }
 return open?{p:open,d:best,unlocked:true}:reference?{p:reference,d:any,unlocked:false}:null
}
function travelCard(p,a=null){
 const via=stationGoal(a,p),t=rankStation(via,p)
 if(!t)return ''
 const tag=t.unlocked?(via!==p?'推荐传送点 · 至入口':'推荐传送点 · 已解锁'):atlasWorld.connected?'同层暂无其他已确认解锁的传送点':'未连接存档 · 位置参考'
 return '<button class="travelCard" data-warp="'+t.p.id+'" data-via="'+(via!==p?'1':'0')+'">'+MapSymbols.glyph(t.p.t.id)+'<span><small>'+tag+'</small><b>'+esc(t.p.name)+'</b> · '+meters(t.d)+'</span>'+ico('right')+'</button>'
}
function showStation(p,q){
 if(!p||!q||p.l!==q.l)return
 visit();setNav('');closePop()
 floatingPanels.reset($('warpInfo'))
 navState.link={p,q}
 if(mobile())panel('fold')
 if(layer!==p.l){relief.selectPlane(p.l);updateList(false)}
 frame([p,q])
 paint()
}
function showPin(p=null){
 const editing=navState.pins.includes(p)
 if(!editing&&navState.pins.length>=200){notify('图钉已达 200 个，请先整理图钉');return}
 const point=p||{x:cx,y:cy,l:layer}
 const loc={x:+clamp(point.x,-6000,6000).toFixed(2),y:+clamp(point.y,-5000,5000).toFixed(2),l:point.l}
 if(loc.l==='sky'&&Number.isFinite(point.h))loc.h=+clamp(point.h,0,4200).toFixed(2)
 let icon=point.icon||'pin',color=point.color??0
 closePop()
 showModal(editing?'编辑图钉':'添加图钉','<form id="pinForm"><div class="pinLocation">'+ico('pin')+layers[loc.l]+'　'+coords(loc)+'</div>'+
  '<label>名称<input id="pinName" maxlength="36" autocomplete="off" placeholder="我的图钉"></label>'+
  '<fieldset><legend>图标</legend><div class="pinChoices">'+Object.entries(pinIcons).map(([id,name])=>'<button type="button" title="'+name+'" aria-label="'+name+'" data-pinicon="'+id+'">'+MapSymbols.stamp(id)+'</button>').join('')+'</div></fieldset>'+
  '<fieldset><legend>颜色</legend><div class="pinChoices">'+pinColors.map((c,i)=>'<button type="button" data-ink="'+i+'" title="'+pinNames[i]+'" aria-label="'+pinNames[i]+'" style="--pin:'+c+'"><i>'+ico('check')+'</i></button>').join('')+'</div></fieldset>'+
  '<label>备注<textarea rows="3" id="pinNote" maxlength="180" placeholder="例如，下次带炸弹花来"></textarea></label>'+
  '<div class="pinFormActions">'+(editing?'<button type="button" id="removePin">删除图钉</button>':'')+'<button type="button" id="cancelPin">取消</button><button type="submit" class="navPrimary" id="savePin">保存图钉</button></div></form>')
 $('pinName').value=point.title||'';$('pinNote').value=point.note||''
 function preview(){
  for(const b of all('#pinForm [data-ink]'))flip(b,+b.dataset.ink===color)
  for(const b of all('#pinForm [data-pinicon]'))flip(b,b.dataset.pinicon===icon)
  $('pinForm').style.setProperty('--ink',pinColors[color])
 }
 preview()
 $('pinForm').onclick=e=>{
  const c=clicked(e,'ink'),sym=clicked(e,'pinicon')
  if(c!=null)color=+c
  if(sym)icon=sym
  if(c!=null||sym)preview()
 }
 $('cancelPin').onclick=()=>$('modal').close()
 if(editing)$('removePin').onclick=()=>{
  if(!$('removePin').dataset.confirm){$('removePin').dataset.confirm='yes';$('removePin').textContent='确认删除';return}
  navState.pins.splice(navState.pins.indexOf(p),1);navState.pinFocus=null
  $('modal').close();savePlan();renderNav();paint()
 }
 $('pinForm').onsubmit=e=>{
  e.preventDefault()
  const item={...loc,title:$('pinName').value.trim()||'我的图钉',note:$('pinNote').value.trim(),icon,color}
  if(editing)navState.pins[navState.pins.indexOf(p)]=item
  else navState.pins.push(item)
  navState.pinFocus=item
  $('modal').close();if(savePlan())notify(editing?'图钉已更新':'已添加图钉 · '+item.title)
  renderNav();paint()
 }
 $('dialogBody').scrollTop=0;$('pinName').focus()
}
$('map').addEventListener('contextmenu',e=>{
 if(!e.target.closest('#terrain,#markers,#navMarks,#guidePins'))return
 e.preventDefault()
 if(trail.open)return
 stopGlide();flight=null;pauseFollow()
 const pin=navState.pins[clicked(e,'pinidx')],g=groups[clicked(e,'m')]
 const p=pin||g?.points?.[0]||g?.entries?.[0]?.p||{...world(...local(e)),l:layer}
 if(p.void){notify('请选择一座空岛。');return}
 showPin(p)
})
function goPoint(p,level=1.45){
 if(!p)return
 visit();closePop()
 if(mobile()){setNav('');panel('fold')}
 if(layer!==p.l){relief.selectPlane(p.l);updateList(false)}
 flyTo(p.x,p.y,Math.max(k,level),false,false,p.h)
}
function addMeasure(p){
 const ar=navState.measure
 if(!navState.measuring)return
 if(ar.length&&ar[0].l!==p.l){notify('请回到'+layers[ar[0].l]+'继续测距，或清空后重新开始');return}
 if(ar.length&&lengthOf(ar.at(-1),p)<.1)return
 if(Math.abs(p.x)>6000||Math.abs(p.y)>5000){notify('请选择地图范围内的点');return}
 ar.push({x:p.x,y:p.y,l:p.l,h:p.h});closePop();renderNav();paint()
}
function measureLength(ar=navState.measure){
 return ar.reduce((sum,p,i)=>i?sum+lengthOf(p,ar[i-1]):0,0)
}
function planControl(a,p){
 if(!gearBook[a.id]||!p)return ''
 const stop=navState.stops.find(s=>s.id===a.id)
 return '<div class="planControl"><button id="toggleStop" aria-pressed="'+!!stop+'">'+ico(stop?'check':'plus')+(stop?stop.pt===a.points.indexOf(p)?'移出路线':'改用此位置':'加入路线')+'</button>'+
  '<button data-nav="route">'+ico('itinerary')+'路线 · '+navState.stops.length+'</button></div>'
}
function addStop(a,p){
 if(!a||!gearBook[a.id]||!a.points.length){notify('此项没有可规划的地图位置');return}
 const n=navState,pt=Math.max(0,a.points.indexOf(p)),i=n.stops.findIndex(s=>s.id===a.id)
 const remove=i>=0&&n.stops[i].pt===pt
 if(i>=0)n.stops.splice(i,1)
 if(!remove){n.stops.push({id:a.id,pt});n.show=true}
 planRoute(true)
 if(savePlan())notify((remove?'已移出路线 · ':'已加入路线 · ')+displayGear(a).name)
 if(!n.tab&&!remove&&!mobile())setNav('route')
}
function startRoute(){
 const player=activePoint()
 navState.origin=player?{x:player.x,y:player.y,l:player.l}:{x:cx,y:cy,l:layer}
 navState.originName=player?playerCaption(player):'地图中心'
}
// Greedy nearest-next order, finishing a layer before switching. Each warp
// has a short fixed penalty to avoid a large number of very small hops.
function planRoute(sort=false){
 const n=navState
 if(sort||!n.origin)startRoute()
 const todo=n.stops.map(stop=>{
  const a=byId.get(stop.id),p=a.points[stop.pt]
  const via=stationGoal(a,p,false),station=n.warp?rankStation(via):null
  return {stop,a,p,via,station}
 })
 let prev=n.origin
 n.legs=[]
 while(todo.length){
  let best=Infinity,index=0
  if(sort)todo.forEach(({p,via,station},i)=>{
   const cross=p.l!==prev.l
   const cost=(cross?50000:0)+lengthOf(via,p)+Math.min(lengthOf(prev,via),station?.unlocked?station.cost+180:Infinity)
   if(cost<best){best=cost;index=i}
  })
  const [next]=todo.splice(index,1),{p,via,station}=next
  const cross=prev.l!==p.l,travel=station?.unlocked&&(cross||station.cost+180<lengthOf(prev,via))
  const from=travel?station.p:cross?null:prev
  n.legs.push({...next,from,cross,travel:!!travel,dist:from?lengthOf(from,via)+lengthOf(via,p):0})
  prev=p
 }
 if(sort)n.stops=n.legs.map(v=>v.stop)
 reconcileRoute()
 renderNav();paint()
 if(chosen)detail(true)
}
function refreshNavigation(){
 const n=navState
 if(n.link)n.link=null
 if(!n.origin||!n.stops.length||n.originName==='地图中心'&&activePoint()||n.profile!==sync.last?.group)startRoute()
 n.profile=sync.last?.group
 planRoute()
}
function routeFit(l){
 const n=navState
 if(!n.legs.length)return
 visit()
 n.show=true
 savePlan()
 const visible=l|| (n.legs.some(v=>v.p.l===layer)?layer:n.legs[0].p.l)
 if(layer!==visible){relief.selectPlane(visible);updateList(false)}
 if(mobile()||w<790){setNav('');if(mobile())panel('fold')}
 const pts=n.legs.filter(leg=>leg.p.l===layer).flatMap(leg=>leg.from?[leg.p,leg.via,leg.from]:[leg.p])
 const left=n.tab?Math.min(w*.44,355):0,margin=85
 const xs=pts.map(p=>p.x),ys=pts.map(p=>p.y)
 const minX=Math.min(...xs),maxX=Math.max(...xs),minY=Math.min(...ys),maxY=Math.max(...ys)
 const scale=clamp(Math.min((w-left-2*margin)/Math.max(1,maxX-minX),(h-2*margin-46)/Math.max(1,maxY-minY)),minK(),2.1)
 if(left&&scale===minK())setNav('')
 closePop();renderNav()
 flyTo((minX+maxX)/2-(n.tab?left/2/scale:0),(minY+maxY)/2,scale)
}
function setNav(tab){
 if(tab&&trail.open)toggleTrail(false)
 const n=navState
 n.tab=tab;n.pick=false;n.measuring=tab==='measure'
 n.link=null
 if(tab){
  closePop()
  if(mobile())panel('fold')
  if(tab==='measure'){pauseFollow();stopGlide();flight=null}
 }
 renderNav();paint()
}
function navButton(id,text,icon,disabled=false,main=false){
 return '<button class="'+(main?'navPrimary':'navSecondary')+'" id="'+id+'" '+(disabled?'disabled':'')+'>'+(icon?ico(icon):'')+text+'</button>'
}
function renderNav(){
 const n=navState,tab=n.tab,target=$('navPanel')
 $('map').classList.toggle('measuring',n.measuring)
 $('map').classList.toggle('navOpen',!!tab)
 document.body.classList.toggle('selectRoute',n.pick)
 $('planCount').textContent=n.stops.length||''
 for(const b of all('[data-nav]'))flip(b,b.dataset.nav===tab)
 if(!tab||target.dataset.tab!==tab)floatingPanels.reset(target)
 target.hidden=!tab
 if(n.pick)highlightStops()
 $('compassCard').hidden=!!tab||!guideRun.target
 if(!tab)return
 const old=target.dataset.tab===tab?$('navList')?.scrollTop:0
 target.dataset.tab=tab
 if(tab==='guide'){renderGuidancePanel(target);return}
 const title={route:'收集路线',pins:'我的图钉',measure:'距离测量'}[tab]
 let head='',body='',actions='',hint=''
 if(tab==='pins'){
  head=n.pins.length+' 个'
  hint='右键地图添加图钉，点击图钉可编辑。'
  body=n.pins.map((p,i)=>'<div class="navEntry"><button data-gopin="'+i+'"><i class="pinDot" style="--pin:'+pinColors[p.color]+'">'+MapSymbols.stamp(p.icon)+'</i>'+
   '<span><b translate="no">'+esc(p.title)+'</b><small>'+layers[p.l]+' · '+coords(p)+'</small>'+(p.note?'<em translate="no">'+esc(p.note)+'</em>':'')+'</span></button>'+
   '<button class="ic" title="导航到图钉" aria-label="导航到图钉" data-guidepin="'+i+'">'+ico('compass')+'</button><button class="ic" data-pinwarp="'+i+'" title="查看附近传送点" aria-label="查看附近传送点">'+ico('temple')+'</button><button class="editPin" data-pinidx="'+i+'">编辑</button></div>').join('')
  actions=navButton('pinCenter','在地图中心添加','plus',false,true)
 }else if(tab==='measure'){
  const ar=n.measure
  head=meters(measureLength())
  hint=!n.measuring?'测量已结束，点击「继续」可追加测点。':'点击地图或标记连续取点，计算同层水平距离。'
  body=ar.map((p,i)=>'<div class="navEntry"><button data-gomeasure="'+i+'"><i>'+(i+1)+'</i><span><b>'+(i?'第 '+i+' 段 · '+meters(lengthOf(p,ar[i-1])):layers[p.l]+'起点')+'</b><small>'+coords(p)+'</small></span>'+ico('right')+'</button></div>').join('')
  actions=navButton('measureUndo','撤销','left',!ar.length)+navButton('measureClear','清空','',!ar.length)+navButton('measureFinish',n.measuring?'结束':'继续','',ar.length<2&&n.measuring,true)
 }else{
  const sum=n.legs.reduce((v,r)=>v+r.dist,0),num=n.legs.filter(r=>r.travel).length
  head=n.legs.length+' 件'
  hint=n.pick?'多选中 · 点击图鉴或单件标记加入，再点一次移除。':'在服装详情中加入目标，或开启多选。仅估算水平距离，未计算地形绕行。'
  let info='<div class="navActions">'+navButton('pickRoute',n.pick?'结束多选':'多选服装',n.pick?'check':'plus',false,true)+navButton('optimize','重新规划','itinerary',!n.legs.length)+'</div>'
  info+='<div class="planOptions"><button id="useWarp" aria-pressed="'+n.warp+'">'+ico(n.warp?'check':'plus')+'使用已解锁传送点</button><button id="showRoute" aria-pressed="'+n.show+'">'+(n.show?'隐藏路线':'显示路线')+'</button></div>'
  if(n.legs.length){
   info+=guideStartButton('route')
   info+='<div class="legStats"><b>'+meters(sum)+'</b> · '+n.originName+'出发 · 传送 '+num+' 次</div>'
   if(n.legs.some(r=>r.cross&&!r.from))info+='<small>换层后无已解锁传送点的首段未计入。</small>'
   if(n.warp&&!n.unlocked.size)info+='<small>暂无已确认解锁的传送点，按同层距离排序。</small>'
   body=n.legs.map((r,i)=>{
    const a=r.a,v=displayGear(a)
    const step=(r.cross?'换层 · ':'')+(r.travel?'从'+r.from.name+'出发 · ':!r.from?'起点待定':'')+(r.from?meters(r.dist):'')
    return '<div class="navEntry"><button data-gostop="'+i+'"><i>'+(i+1)+'</i><img src="'+v.image+'" alt=""><span><b>'+esc(v.name)+(hasMark(a)?' ✓':'')+'</b><small>'+layers[r.p.l]+' · '+esc(step)+'</small></span></button><button class="ic" title="从此站导航" aria-label="从此站导航" data-guideleg="'+i+'">'+ico('compass')+'</button><button class="ic" aria-label="移出路线" title="移出路线" data-dropstop="'+i+'">'+ico('x')+'</button></div>'
   }).join('')
   actions=navButton('clearRoute','清空','')+[...new Set(n.legs.map(r=>r.p.l))].map(l=>'<button class="navSecondary" data-fitplan="'+l+'">'+layers[l]+'</button>').join('')+navButton('fitPlan','总览','fit',false,true)
  }
  hint+=info
 }
 target.innerHTML='<div class="navHeading"><h3>'+title+'</h3><b>'+head+'</b><button class="ic" id="navClose" aria-label="收起导航">'+ico('x')+'</button></div><div class="navHint">'+hint+'</div>'+
  (body?'<div id="navList">'+body+'</div>':'')+(actions?'<div class="navActions">'+actions+'</div>':'')
 if($('navList'))$('navList').scrollTop=tab==='measure'?$('navList').scrollHeight:old||0
}
function highlightStops(){
 const set=new Set(navState.stops.map(r=>r.id))
 for(const node of all('#list [data-row]'))node.classList.toggle('onRoute',set.has(node.dataset.row))
}
function pickItem(e){
 if(!navState.pick)return false
 const id=clicked(e,'go')
 if(id){
  const a=byId.get(id);addStop(a,a.points[+clicked(e,'pt')]||a.points[0]);closePop()
  return true
 }
 const group=groups[clicked(e,'m')]
 if(group&&!group.world){
  const points=entries(group)
  if(points.length===1){addStop(points[0].a,points[0].p);return true}
 }
 return false
}
document.addEventListener('click',e=>{
 const n=navState,button=e.target.closest('button')
 if(!button)return
 const {nav,pinidx,gopin,gomeasure,gostop,dropstop,fitplan,warp,m,travelmark}=button.dataset
 if(n.measuring){
  const g=groups[m]
  const p=g?.points?.[0]||g?.entries?.[0]?.p||n.pins[pinidx]||n.legs[gostop]?.p||atlasWorld.all[button.dataset.spot]
  if(p){e.stopImmediatePropagation();addMeasure(p);return}
 }
 if(pickItem(e)){e.stopImmediatePropagation();return}
 if(nav)setNav(n.tab===nav?'':nav)
 if(pinidx!=null)showPin(n.pins[+pinidx])
 if(button.dataset.pinwarp!=null){
  const p=n.pins[+button.dataset.pinwarp],station=rankStation(p)
  if(station)showStation(p,station.p)
  else notify('正在查找传送点，请稍后重试')
 }
 if(gopin!=null){n.pinFocus=n.pins[+gopin];setNav('');goPoint(n.pinFocus)}
 if(gomeasure!=null)goPoint(n.measure[+gomeasure])
 if(gostop!=null){
  const r=n.legs[+gostop]
  if(button.closest('#navMarks')){visit();setNav('');openItem(r.a,r.p)}
  else{setNav('');goPoint(r.p)}
 }
 if(dropstop!=null){n.stops.splice(+dropstop,1);planRoute();savePlan()}
 if(fitplan)routeFit(fitplan)
 if(warp!=null){
  const p=button.closest('#pop')?popAnchor:selected
  showStation(button.dataset.via==='1'?stationGoal(button.closest('#pop')?gearAt(p):chosen,p):p,atlasWorld.all[+warp])
 }
 if(travelmark!=null&&n.link)goPoint(n.link[travelmark])
 switch(button.id){
  case 'navClose':setNav('');break
  case 'pinCenter':showPin();break
  case 'measureUndo':n.measure.pop();n.measuring=true;renderNav();paint();break
  case 'measureFinish':n.measuring=!n.measuring;renderNav();break
  case 'measureClear':n.measure=[];n.measuring=true;renderNav();paint();break
  case 'toggleStop':if(chosen)addStop(chosen,selected);break
  case 'stopPicking':n.pick=false;panel('fold');renderNav();break
  case 'pickRoute':
   n.pick=!n.pick
   if(n.pick&&(chosen||exploring)){if(chosen)back(true);if(exploring)exploreMode(false)}
   if(n.pick)panel('full')
   renderNav();break
  case 'useWarp':n.warp=!n.warp;planRoute(true);savePlan();break
  case 'optimize':planRoute(true);savePlan();routeFit(n.legs[0].p.l);break
  case 'fitPlan':routeFit();break
  case 'showRoute':n.show=!n.show;renderNav();savePlan();paint();break
  case 'clearRoute':
   if(!button.dataset.confirm){button.dataset.confirm='1';button.textContent='确认清空';break}
   n.stops=[];planRoute();savePlan();break
  case 'dismissWarp':n.link=null;paint();break
 }
},true)
$('navMarks').addEventListener('mouseover',e=>{
 const leg=navState.legs[clicked(e,'gostop')]
 if(!leg||!$('pop').hidden)return
 const [x,y]=screen(leg.p)
 gearPreview({x,y,entries:[leg]})
})
$('navMarks').addEventListener('mouseout',()=>$('tooltip').hidden=true)
// Project pins and numbered stops into the same world transform as the HD tiles.
function drawNavigation(){
 const n=navState,host=$('navMarks')
 host.hidden=trail.open
 if(host.hidden)return
 const markers=[]
 const mark=(p,html)=>{
  const [x,y]=screen(p)
  if(x>=-45&&x<=w+45&&y>=-45&&y<=h+45)markers.push({x,y,html})
 }
 const line=(a,b,ink,dash,caption='')=>{
  const [x,y]=screen(a),[u,v]=screen(b)
  ctx.save();ctx.lineCap='round';ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v)
  ctx.lineWidth=5;ctx.strokeStyle='#051923cc';ctx.stroke()
  ctx.lineWidth=2.5;ctx.strokeStyle=ink;ctx.setLineDash(dash);ctx.stroke();ctx.restore()
  if(caption&&Math.hypot(x-u,y-v)>75)textAt(caption,(x+u)/2,(y+v)/2-10,13,ink)
 }
 const g=guideRun,goal=currentGoal()
 if(goal&&goal.l===layer&&g.from&&g.from.l===layer&&n.tab!=='measure'){
  line(g.from,goal,g.off?'#ffa980':'#96fae5',[3,7])
 }
 if(n.show&&n.tab!=='measure'&&!forgeMapActive()){
  n.legs.forEach((r,i)=>{
   if(r.p.l!==layer||desk.mini&&goal&&r.p!==g.target.p)return
   if(r.from&&!(desk.mini&&goal)){
    if(r.via!==r.p)line(r.via,r.p,'#95f4e0',[4,4])
    line(r.from,r.via,r.travel?'#81eaff':'#ffdb85',r.travel?[5,6]:[])
    if(r.travel)mark(r.from,'<span class="travelStart" title="'+esc(r.from.name)+'">'+MapSymbols.glyph(r.from.t.id)+'</span>')
    else if(i===0)mark(r.from,'<span class="travelStart">起</span>')
   }
   mark(r.p,'<button class="planNumber" data-gostop="'+i+'" title="'+esc(displayGear(r.a).name)+'">'+(i+1)+'</button>')
  })
 }
 n.pins.forEach((p,i)=>{
  if(p.l!==layer||p!==n.pinFocus&&!relief.inScope(p))return
  const name=esc(p.title),more=p.note?' · '+esc(p.note):''
  mark(p,'<button class="userPin" data-pinidx="'+i+'" aria-label="'+name+'" title="'+name+more+'" style="--pin:'+pinColors[p.color]+'">'+MapSymbols.stamp(p.icon)+(n.pinFocus===p||k>.55?'<span>'+name+'</span>':'')+'</button>')
 })
 if(n.tab==='measure'){
  n.measure.forEach((p,i)=>{
   if(p.l!==layer)return
   if(i)line(n.measure[i-1],p,'#97fce6',[],meters(lengthOf(n.measure[i-1],p)))
   mark(p,'<span class="measureNode">'+(i+1)+'</span>')
  })
 }
 if(n.link&&layer===n.link.q.l){
  const {p,q}=n.link
  line(p,q,'#a0eaff',[5,5],meters(lengthOf(p,q)))
  mark(q,'<button class="warpPin" data-travelmark="q">'+MapSymbols.glyph(q.t.id)+'<span>'+esc(q.name)+'</span></button>')
  if(!n.pins.includes(p))mark(p,'<button class="warpPin goalPin" data-travelmark="p">'+MapSymbols.glyph('pin')+'</button>')
 }
 $('warpInfo').hidden=!n.link||n.link.q.l!==layer
 if(!$('warpInfo').hidden){
  const {p,q}=n.link
  $('warpLabel').textContent=(n.unlocked.has(q.rule)?'已解锁 · ':'位置参考 · ')+q.name+'　'+meters(lengthOf(p,q))
 }
 if(goal?.l===layer&&g.target?.context?.journal!=null){
  mark(goal,'<button class="qMarker" data-journal-target aria-label="'+esc(g.target.name)+'">'+MapSymbols.glyph(goal.t?.id==='shrine'?'shrine':'quest')+'</button>')
 }
 gatherLabels(mark)
 const key=markers.map(r=>r.html).join('')
 if(host._key!==key){host._key=key;host.innerHTML=key}
 markers.forEach(({x,y},i)=>{
  const node=host.children[i]
  node.style.left=x+'px';node.style.top=y+'px'
 })
}
function startNavigation(){
 try{Object.assign(navState,prefs(null,'/navigation'))}
 catch{navState.planError=true;notify('图钉与路线文件无法读取，已保留原文件')}
 new ResizeObserver(resize).observe($('map'))
 resize();updateList();fit()
 startView();startSync()
 loadWorld()
 renderNav()
 document.fonts.ready.then(paint)
}
