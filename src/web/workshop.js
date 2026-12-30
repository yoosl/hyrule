// Inventory is a read-only save snapshot. Plans are scoped to the save source and player.
const forgeData=read('forgeData')
forgeData.materials.sort((a,b)=>a.localeCompare(b,'zh-CN'))
const forge={open:false,tab:'plan',bag:null,scope:'',plan:{gear:{},extra:{}},signature:'',bad:false,
 query:'',held:true,shortOnly:false,item:'',type:'all',limit:8,route:[],page:0,resource:null,
 map:{points:new Map(),pins:[],focus:null,loaded:true},sites:[],hotspots:[],siteLayer:''}
const forgeMapActive=()=>forge.open&&forge.tab==='sites'&&!!forge.item
const forgeNum=n=>n==null?'—':n.toLocaleString('zh-CN')
const ownedMaterial=name=>forge.bag?.stock==null?null:forge.bag.stock[name]??0
const currentRank=id=>forge.bag?.ranks?.[id]??null
const rankLabel=id=>!forge.bag?'等待读档':currentRank(id)==null?'背包未持有':currentRank(id)?currentRank(id)+' 星':'未强化'
const forgeCost=(need,own)=>own==null?'未读取':own>=need?'已满足':'缺 '+forgeNum(need-own)
const forgeItem=i=>forgeData.materials[+i]
function workshopSync(inventory,scope){
 const signature=JSON.stringify([scope,inventory])
 if(forge.signature===signature){
  if(forgeMapActive()&&forge.worldSig!==atlasWorld.status)prepareSites(false)
  return
 }
 const changed=scope!==forge.scope
 forge.signature=signature;forge.bag=inventory;forge.scope=scope
 if(changed){
  forge.bad=false;forge.plan={gear:{},extra:{}}
  if(scope)try{forge.plan=prefs({scope},'/workplan')}catch{forge.bad=true}
  if(guideRun.target?.context?.gather)stopGuide()
  forge.route=[];forge.resource=null;forge.siteLayer=''
 }
 document.dispatchEvent(new CustomEvent('bookinventory',{detail:{changed}}))
 if(chosen)detail(true)
 if($('upgradeSheet')&&$('modal').open&&chosen)upgradePanel()
 if($('modal').open){
  if(changed&&($('equipPicker')||$('extraForm')||$('equipList')))$('modal').close()
  else if($('equipPicker'))$('equipPicker').refresh?.()
  else if($('equipList'))$('equipQuery').oninput()
 }
 if(forge.open){
  if(forgeMapActive())prepareSites(false)
  else renderForge(true)
 }
}
function saveForge(plan){
 if(forge.bad||!forge.scope||sync.error==='checking'||sync.selecting){notify('请先确认存档和清单可用');return false}
 try{forge.plan=prefs({...plan,scope:forge.scope},'/workplan');return true}
 catch{notify('清单未能保存，已保留原来的内容');return false}
}
function forgeStatus(){
 if(!forge.open)return
 const b=forge.bag,unknown=!b||b.stock==null||b.rupees==null
 const status=forge.bad?'清单异常 · 已保护原文件':!isLinked()?'手动模式 · 仅估算需求':
  sync.error?(sync.error==='checking'?'正在切换存档':'存档暂不可用 · 保留上次数据'):unknown?'部分背包数据未读取':slotName(sync.last)+' · '+saveTime(sync.last.ms)
 $('forgeState').innerHTML='<span>'+esc(status)+'</span><b>'+forgeNum(b?.rupees)+' 卢比</b>'
}
function forgeGearControl(a,style){
 if(!gearBook[a.id]?.[style]?.levels.length)return ''
 const goal=forge.plan.gear[a.id]
 return '<button class="forgeEdit" data-equip="'+a.id+'" data-style="'+style+'">'+ico('enhance')+
  '<span>'+rankLabel(a.id)+'</span><b>'+(goal?'目标 '+goal[1]+' 星 · 编辑':'加入强化清单')+'</b>'+ico('right')+'</button>'
}
function calculateForge(plan=forge.plan,bag=forge.bag){
 const items=new Map(),parts=[]
 let cost=0
 for(const [id,[style,goal]] of Object.entries(plan.gear)){
  const a=byId.get(id),current=bag?.ranks?.[id]??0
  let sum=0
  for(const level of gearBook[id][style].levels.slice(current,goal)){
   sum+=level.price
   for(const [name,n] of level.items)items.set(name,(items.get(name)||0)+n)
  }
  parts.push({a,style,goal,current,sum})
  cost+=sum
 }
 for(const [name,n] of Object.entries(plan.extra))items.set(name,(items.get(name)||0)+n)
 const rows=[...items].map(([name,need])=>{
  const own=bag?.stock==null?null:bag.stock[name]??0
  return {name,need,own,missing:own==null?null:Math.max(0,need-own)}
 }).sort((a,b)=>(b.missing??0)-(a.missing??0)||a.name.localeCompare(b.name,'zh-CN'))
 return {parts,cost,rows}
}
function equipPicker(a,style){
 const profile=gearBook[a.id]?.[style]
 if(!profile?.levels.length)return
 const v=displayGear(a,style),parts=membersOf(a,style)
 const family=(parts.length?parts:[a]).filter(p=>gearBook[p.id][style]?.levels.length)
 let goal=forge.plan.gear[a.id]?.[1]||4
 const picked=new Set([a.id])
 showModal('设定强化目标','<div id="equipPicker"></div>')
 const el=$('equipPicker')
 function render(){
  const gear=Object.fromEntries([...picked].map(id=>[id,[style,goal]]))
  const {cost,rows}=calculateForge({gear,extra:{}})
  el.innerHTML='<div class="forgeTitle"><div><small>'+(style==='base'?'原版':'ZGW')+' · '+esc(v.set||v.name)+'</small><h3>目标等级</h3></div>'+
    (family.length>1?'<button class="border" id="pickSet">'+(picked.size===family.length?'仅选此件':'选择整套')+'</button>':'')+'</div>'+
   '<div class="tabs forgeStars">'+[1,2,3,4].map(n=>'<button data-goal="'+n+'" aria-pressed="'+(n===goal)+'">'+n+' 星</button>').join('')+'</div>'+
   family.map(p=>{
    const view=displayGear(p,style)
    return '<button class="forgePiece" data-piece="'+p.id+'" aria-pressed="'+picked.has(p.id)+'"><img src="'+view.image+'" alt=""><span>'+esc(view.name)+'<small>'+rankLabel(p.id)+' · '+p.slot+'</small></span>'+ico(picked.has(p.id)?'check':'plus')+'</button>'
   }).join('')+
   '<p class="forgeNote">只计算已选部件尚未强化的等级。未持有或未读档的部件从基础等级估算。重复加入会更新原目标。</p>'+
   '<div class="forgeTitle"><b>本次所选 · '+picked.size+' 件</b><strong>'+forgeNum(cost)+' 卢比</strong></div>'+
   forgeTable(rows,false)+
   '<div class="forgeActions"><button class="navSecondary" id="cancelGoal">取消</button><button class="navPrimary" id="applyGoal">保存到清单</button></div>'
  $('applyGoal').onclick=()=>{
   if(!saveForge({gear:{...forge.plan.gear,...gear},extra:forge.plan.extra}))return
   $('modal').close();openForge('plan')
  }
  $('cancelGoal').onclick=()=>$('modal').close()
 }
 el.refresh=render
 el.onclick=e=>{
  const goalText=clicked(e,'goal'),piece=clicked(e,'piece')
  if(goalText)goal=+goalText
  else if(piece){
   if(!picked.has(piece))picked.add(piece)
   else if(picked.size>1)picked.delete(piece)
  }else if(e.target.closest('#pickSet')){
   const single=picked.size===family.length
   picked.clear()
   for(const p of single?[a]:family)picked.add(p.id)
  }else return
  render()
 }
 render();$('dialogBody').scrollTop=0
}
function forgeTable(rows,links=true){
 const row=(v,head=false)=>'<div class="stockRow'+(head?' stockHead':'')+'">'+v.map(x=>'<span>'+x+'</span>').join('')+'</div>'
 return '<div class="stockTable">'+row(['材料','需要','持有','还差'],true)+rows.map(({name,need,own,missing})=>{
  const label=links?'<button class="stockName" data-findmat="'+forgeData.materials.indexOf(name)+'">'+esc(name)+ico('right')+'</button>':esc(name)
  return row([label,forgeNum(need),forgeNum(own),missing==null?'—':missing?'<b>'+forgeNum(missing)+'</b>':'<i>满足</i>'])
 }).join('')+'</div>'
}
function renderPlan(){
 const {parts,cost,rows}=calculateForge(),money=forge.bag?.rupees
 const enough=rows.filter(r=>r.missing===0).length
 const extra=Object.entries(forge.plan.extra)
 const header='<div class="forgeActions"><button class="navPrimary" id="addEquipment">'+ico('plus')+'添加装备</button><button class="navSecondary" data-work="bag">追加材料</button></div>'
 if(!parts.length&&!extra.length)return header+'<div class="forgeEmpty">'+ico('enhance')+'<h3>选一件要强化的装备</h3><p>选择单件或整套，指定目标星级。清单会合并相同的材料，并扣除背包已有数量。</p></div>'
 return '<section class="forgeBudget"><div class="spread"><span>还需支付</span><strong>'+forgeNum(cost)+' 卢比</strong></div><div class="spread"><small>材料满足 '+enough+' / '+rows.length+' 种</small><b>卢比'+forgeCost(cost,money)+'</b></div><div class="forgeMeter"><i style="width:'+(rows.length?100*enough/rows.length:100)+'%"></i></div></section>'+
   header+'<div class="forgeTitle"><b>强化目标 · '+parts.length+' 件</b><button id="clearWork">清空清单</button></div>'+
   parts.map(({a,style,goal,current,sum})=>{
    const v=displayGear(a,style)
    return '<div class="forgeLine"><button class="forgePiece" data-equip="'+a.id+'" data-style="'+style+'"><img src="'+v.image+'" alt=""><span>'+esc(v.name)+'<small>'+(style==='base'?'原版':'ZGW')+' · '+rankLabel(a.id)+' → '+goal+' 星</small></span><b>'+(current>=goal?'已达标':forgeNum(sum)+' 卢比')+'</b></button><button class="ic" data-detach="'+a.id+'" title="移除目标">'+ico('x')+'</button></div>'
   }).join('')+
   (parts.some(({a})=>currentRank(a.id)==null)?'<p class="forgeNote">未持有或未读档的装备按基础等级估算。</p>':'')+
   (extra.length?'<div class="forgeTitle"><b>额外采集</b></div>'+extra.map(([name,n])=>'<button class="extraGoal" data-amount="'+forgeData.materials.indexOf(name)+'">'+esc(name)+'<b>+'+n+'</b>'+ico('right')+'</button>').join(''):'')+
   '<div class="forgeTitle"><b>材料合计 · '+rows.length+' 种</b><button id="shortOnly" aria-pressed="'+forge.shortOnly+'">'+(forge.shortOnly?'显示全部':'只看缺口')+'</button></div>'+
   forgeTable(forge.shortOnly?rows.filter(r=>r.missing!==0):rows)+
   '<p class="forgeNote">点击材料名称查看采集点。额外数量会累加到配方需求中。横线表示未读到数据。</p>'
}
function pickEquipment(){
 showModal('选择装备','<div class="forgeSearch"><input type="search" id="equipQuery" placeholder="搜索服装、套装或 ID" aria-label="搜索装备"><select id="equipStyle"><option value="zgw">ZGW</option><option value="base">原版</option></select></div><div id="equipList"></div>')
 $('equipStyle').value=shelfStyle()
 const filter=()=>{
  const query=norm($('equipQuery').value),style=$('equipStyle').value
  const ar=wearable.filter(a=>gearBook[a.id][style]?.levels.length&&a.text.includes(query))
  ar.sort((a,b)=>Number(currentRank(b.id)!=null)-Number(currentRank(a.id)!=null))
  $('equipList').innerHTML=ar.map(a=>{const v=displayGear(a,style)
   return '<button class="forgePiece" data-equip="'+a.id+'" data-style="'+style+'"><img loading="lazy" src="'+v.image+'" alt=""><span>'+esc(v.name)+'<small>'+rankLabel(a.id)+' · '+a.slot+'</small></span>'+ico('right')+'</button>'
  }).join('')||'<p>没有匹配的可强化装备</p>'
 }
 $('equipQuery').oninput=$('equipStyle').onchange=filter
 $('dialogBody').scrollTop=0;filter();$('equipQuery').focus()
}
function setExtra(i){
 const name=forgeItem(i),old=forge.plan.extra[name]
 showModal('额外采集目标','<form id="extraForm"><h3>'+esc(name)+'</h3><p>背包持有 '+forgeNum(ownedMaterial(name))+' 件。以下数量会加到强化需求中，已有材料只抵扣一次。</p><label>额外需要<input id="extraInput" type="number" required min="1" max="99999" step="1" value="'+(old||1)+'"></label><div class="forgeActions">'+(old?'<button type="button" id="removeExtra" class="navSecondary">移除</button>':'')+'<button class="navPrimary" type="submit">保存目标</button></div></form>')
 function submit(n){
  const extra={...forge.plan.extra}
  if(n)extra[name]=n;else delete extra[name]
  if(saveForge({gear:forge.plan.gear,extra})){$('modal').close();openForge('plan')}
 }
 $('extraForm').onsubmit=e=>{e.preventDefault();submit(+$('extraInput').value)}
 if(old)$('removeExtra').onclick=()=>submit(0)
 $('extraInput').select()
}
function showStock(){
 const q=norm(forge.query),rows=forgeData.materials.map((name,i)=>({name,i,n:ownedMaterial(name)}))
  .filter(r=>norm(searchNames(r.name)).includes(q)&&(!forge.held||r.n>0||r.n==null)).sort((a,b)=>(b.n??0)-(a.n??0))
 const other=Object.entries(forge.bag?.stock||{}).filter(([name])=>name.startsWith('ID · ')&&norm(name).includes(q))
 $('bagResults').innerHTML=rows.map(({name,i,n})=>'<div class="forgeLine"><button class="bagItem" data-findmat="'+i+'">'+ico('gem')+'<span>'+esc(name)+'</span><b>× '+forgeNum(n)+'</b></button><button class="ic" title="设定额外需求" data-amount="'+i+'">'+ico(forge.plan.extra[name]?'check':'plus')+'</button></div>').join('')+other.map(([name,n])=>'<div class="forgeLine"><div class="bagItem"><span>'+esc(name)+'</span><b>× '+forgeNum(n)+'</b></div></div>').join('')||'<p class="forgeNote">没有匹配的材料。可以切换至全部材料。</p>'
}
function renderBag(){
 const owned=forge.bag?.stock
 return '<div class="forgeSearch"><input type="search" id="matQuery" aria-label="搜索材料" placeholder="搜索材料" value="'+esc(forge.query)+'"><button id="heldOnly" class="border">'+(forge.held&&owned?'查看全部':'仅看持有')+'</button></div>'+
  '<p class="forgeNote">'+(owned?'已持有 '+Object.keys(owned).length+' 种材料':'未读到背包，显示材料目录')+' · 点击名称找位置，点右侧加号设定目标。</p><div id="bagResults"></div>'
}

// Existing resources, unopened chests and drop sites share the same map transform.
// A site is never counted as a collected item merely because the player got close.
function materialSites(name){
 const sites=[],seen=new Set()
 function add(p,kind,desc,symbol,color,note){
  const key=[p.l,p.x,p.y,p.h].join('/')
  if(seen.has(key))return
  seen.add(key)
  const t={id:'material',symbol,color,label:kind,verb:'开箱'}
  sites.push({id:'s'+sites.length,l:p.l,x:p.x,y:p.y,h:p.h,rule:p.rule||0,forage:true,
   name:name+(desc&&desc!==name?' · '+desc:''),info:note,near:p.near||'',t})
 }
 for(const k of ['rare','bomb','smoke','confuse','light','herb','fruit','mushroom','fish','bug','animal','chest','inside']){
  for(const p of kinds[k].rows){
   if(p.name!==name&&p.name!==name+'（组合装）')continue
   const box=k==='chest'||k==='inside'
   if(box&&pointStatus(p)===true)continue
   add(p,box?'宝箱':'采集',box?p.near:'',box?'chest':'leaf',box?'#f5d78f':'#8aebce',
       box?p.info+' · '+(pointStatus(p)===false?'未开箱':'开箱状态未知'):'地图分布参考，刷新状态和具体数量以游戏为准。')
  }
 }
 const tips={'采集':'固定分布参考，刷新状态以游戏为准。','矿床':'矿床可能产出此材料，掉落随机。','怪物':'初始怪物配置，等级和掉落可能随游戏进度变化。','狩猎':'猎物可能移动，掉落以游戏为准。','植物':'植物分布参考，可能掉落此材料。',
  '等级变化参考':'初始等级较低，只有随进度升级后才可能遇到特等魔像。','飞行路线参考':'龙的飞行路线控制点。飞行高度和位置随时间或进度变化，未读取龙的实时位置。','兑换参考':'魔人像位置参考，请在游戏中确认兑换条件和库存。'}
 for(const s of forgeData.sources){
  if(!s.items.includes(name))continue
  const combat=['怪物','狩猎','等级变化参考'].includes(s.kind)
  for(const [i,x,y,h] of s.points){
   add({l:planes[i],x,y,h},s.kind,s.title,combat?'swords':s.kind==='采集'?'leaf':'gem',combat?'#ffb59e':'#a8defc',tips[s.kind])
  }
 }
 return sites
}
function denseAreas(points,radius=200){
 const grid=new Map(),groups=[]
 const cell=(x,y)=>x+','+y
 for(const p of points){
  const id=cell(Math.floor(p.x/radius),Math.floor(p.y/radius))
  if(!grid.has(id))grid.set(id,[])
  grid.get(id).push(p)
 }
 for(const p of points){
  const x=Math.floor(p.x/radius),y=Math.floor(p.y/radius)
  let count=0
  for(let a=x-1;a<=x+1;a++)for(let b=y-1;b<=y+1;b++){
   const ar=grid.get(cell(a,b))
   if(ar)for(const q of ar)if((p.x-q.x)**2+(p.y-q.y)**2<=radius**2)count++
  }
  if(count>1)groups.push({p,count})
 }
 const picks=[]
 for(const g of groups.sort((a,b)=>b.count-a.count)){
  if(!picks.some(o=>lengthOf(o.p,g.p)<=radius*2))picks.push(g)
  if(picks.length===3)break
 }
 return picks
}
function nearestPath(pts,start,limit){
 let p=start
 const taken=new Set(),output=[]
 while(output.length<limit){
  let best=Infinity,point
  for(const q of pts){
   if(taken.has(q)||q.l!==p.l)continue
   const lift=p.h!=null&&q.h!=null?q.h-p.h:0
   const d=lengthOf(p,q)+Math.max(0,lift)*1.15+Math.max(0,-lift)*.25
   if(d<best){best=d;point=q}
  }
  if(!point)break
  taken.add(point);output.push(point);p=point
 }
 return output
}
function prepareSites(focus){
 const f=forge
 if(!f.item)return
 f.worldSig=atlasWorld.status
 const all=f.entry?handbook.sites(f.entry):materialSites(f.item)
 f.sites=all;f.map.points=new Map(all.map(p=>[p.id,p]))
 if(!all.some(p=>p.t.label===f.type))f.type='all'
 if(focus){
  if(guideRun.target?.context?.gather)stopGuide()
  f.route=[];f.map.focus=null;f.page=0
  const current=guidePlayer()
  const want=current?.l||layer
  const shown=all.filter(p=>p.l===want)
  if(all.length)relief.selectPlane(shown.length?want:all[0].l)
 }else{
  const index=new Map(all.map(p=>[[p.x,p.y,p.h,p.l].join('/'),p]))
  const find=p=>index.get([p.x,p.y,p.h,p.l].join('/'))
  f.route=f.route.map(find).filter(Boolean)
  if(guideRun.target?.context?.gather){
   const t=guideRun.target,p=find(t.p)
   if(!p||!f.route.includes(p))stopGuide('采集点已变化，请重新规划')
   else{t.p=p;t.context={gather:true,rows:f.route,at:f.route.indexOf(p)}}
  }
  f.map.focus=f.map.focus?find(f.map.focus):null
 }
 f.siteLayer=''
 refreshSitesLayer()
 if(focus&&f.map.pins.length)frame(f.map.pins)
}
function refreshSitesLayer(){
 const f=forge
 if(f.siteLayer!==layer){
  f.siteLayer=layer;f.map.focus=null
  f.map.pins=f.sites.filter(p=>p.l===layer&&(f.type==='all'||p.t.label===f.type))
  f.hotspots=f.type==='飞行路线参考'||f.map.pins[0]?.t.label==='飞行路线参考'||f.map.pins[0]?.t.label==='Flight path'?[]:denseAreas(f.map.pins)
  f.page=0
  if(f.route.length&&f.route[0].l!==layer){
   if(guideRun.target?.context?.gather)stopGuide()
   f.route=[]
  }
  renderForge(true)
 }
 for(const n of all('#layers button'))flip(n,layer===n.dataset.layer)
 $('legend').innerHTML='<span>'+ico('gem')+esc(f.entry?.[languageUI.locale]||f.item)+'</span><span>'+layers[layer]+' · '+f.map.pins.length+' 处参考</span>'
 lastSignature='';closePop();paint()
}
function siteDistance(p,start){
 return start&&start.l===p.l?meters(lengthOf(p,start)):coords(p)
}
function renderSites(){
 const f=forge,points=f.map.pins,start=guidePlayer(),value=ownedMaterial(f.item)
 const demand=calculateForge().rows.find(r=>r.name===f.item),tags=[...new Set(f.sites.map(p=>p.t.label))]
 const sell=f.entry?handbook.siteHeading(f.entry):'<div class="forgeTitle"><h3>'+esc(f.item)+'</h3><button data-amount="'+forgeData.materials.indexOf(f.item)+'">'+ico('plus')+'采集目标</button></div>'+
   '<p class="forgeNote">持有 '+forgeNum(value)+(demand?' · 需要 '+demand.need+' · '+forgeCost(demand.need,value):'')+'</p>'
 const layersRow='<div class="tabs siteLayers">'+planes.map(l=>{
  const n=f.sites.filter(p=>p.l===l&&(f.type==='all'||f.type===p.t.label)).length
  return '<button data-terrain="'+l+'" aria-pressed="'+(l===layer)+'">'+layers[l]+' '+n+'</button>'
 }).join('')+'</div>'
 const filters=tags.length>1?'<div class="siteSources">'+['all',...tags].map(t=>'<button data-sitekind="'+t+'" aria-pressed="'+(f.type===t)+'">'+esc(t==='all'?'全部来源':t)+'</button>').join('')+'</div>':''
 const sourceInfo=!atlasWorld.loaded?'正在读取地图…':!f.sites.length?'离线地图暂无可靠位置。':!points.length?'本层暂无对应点位，请切换图层。':
  tags.includes('飞行路线参考')?'龙的路线控制点仅作位置参考，不代表实时龙位。':
  tags.includes('等级变化参考')?'仅列可能随进度升级的地点，无法确认当前等级。':
  '分布与产出供参考，刷新和掉落以游戏为准。'
 let html=sell+layersRow+filters+'<p class="forgeNote">'+sourceInfo+'</p>'
 if(points.length){
  const ar=f.route,ref=start?.l===layer?start:{x:cx,y:cy,l:layer}
  html+='<div class="forgeActions"><select id="gatherStops" aria-label="建议路线站数">'+[3,5,8,12,20].map(n=>'<option '+(f.limit===n?'selected':'')+' value="'+n+'">最多 '+n+' 站</option>').join('')+'</select><button class="navPrimary" id="plotGather">'+ico('itinerary')+(ar.length?'重算路线':'规划采集路线')+'</button></div>'
  if(ar.length){
   html+='<div class="forgeTitle"><b>采集路线 · '+ar.length+' 站</b><button id="dropGather">清除路线</button></div>'+
    '<button class="navPrimary beginGuide" id="guideGather">'+ico('compass')+'开始采集导航</button>'+
    '<p class="forgeNote">从'+f.origin+'出发 · 水平约 '+meters(lengthOf(f.originPoint,ar[0])+measureLength(ar))+'。到站后用切换目标快捷键前往下一站。</p>'+
    ar.map((p,i)=>'<button class="fieldStop" data-site="'+p.id+'"><i>'+(i+1)+'</i><span>'+esc(p.name)+'<small>'+coords(p)+'</small></span>'+ico('right')+'</button>').join('')
  }else{
   html+='<p class="forgeNote">将从'+(ref===start?playerCaption(start):'地图中心')+'出发，优先选择同层邻近点位。</p>'
  }
  if(f.hotspots.length){
   html+='<div class="forgeTitle"><b>密集区域</b><small>半径 200 米</small></div>'+
   f.hotspots.map(({p,count},i)=>'<button class="hotspot" data-zone="'+i+'"><span>'+esc(closestLandmark(p))+'<small>'+coords(p)+'</small></span><b>'+count+' 处</b>'+ico('right')+'</button>').join('')
  }
  const closest=[...points].sort((a,b)=>lengthOf(a,ref)-lengthOf(b,ref))
  const page=f.page
  html+='<div class="forgeTitle"><b>采集点 · '+points.length+' 处</b><button id="showGather">本层总览</button></div>'+
   closest.slice(page*15,page*15+15).map(p=>'<button class="fieldStop" data-site="'+p.id+'">'+worldIcon(p.t,p)+'<span>'+esc(p.name)+'<small>'+esc(p.t.label)+' · '+siteDistance(p,ref)+'</small></span>'+ico('right')+'</button>').join('')
  if(points.length>15)html+='<div class="forgeActions"><button data-fieldpage="-1" '+(page?'':'disabled')+'>上一页</button><small>'+(page+1)+' / '+Math.ceil(points.length/15)+'</small><button data-fieldpage="1" '+(page*15+15<points.length?'':'disabled')+'>下一页</button></div>'
 }
 return html
}
function closestLandmark(p){
 let d=1600,name=layers[p.l]+'采集区'
 for(const [x,y,,n] of nearNames[p.l]){
  const distance=Math.hypot(x-p.x,y-p.y)
  if(distance<d){d=distance;name=n+'附近'}
 }
 return name
}
function drawGathering(){
 if(!forgeMapActive()||trail.open||!forge.route.length||navState.measuring)return
 const ar=forge.route
 ctx.save();ctx.beginPath()
 for(const [i,p] of ar.entries()){
  const [x,y]=screen(p)
  if(i)ctx.lineTo(x,y);else ctx.moveTo(x,y)
 }
 ctx.lineWidth=5;ctx.strokeStyle='#142e30';ctx.stroke()
 ctx.lineWidth=2.6;ctx.strokeStyle='#ffda76';ctx.stroke()
 ctx.restore()
}
function gatherLabels(mark){
 if(!forgeMapActive()||!forge.route.length||navState.measuring||desk.mini)return
 const placed=[],spots=forge.route.map(screen)
 for(const [i,p] of forge.route.entries()){
  const [x,y]=spots[i]
  if(x<0||y<0||x>w||y>h)continue
  let loc
  for(let r=0;r<6&&!loc;r++){
   const distance=32+r*28
   for(let step=0;step<12;step++){
    const u=x+Math.sin(step*Math.PI/6)*distance,v=y-Math.cos(step*Math.PI/6)*distance
    if(u<16||v<16||u>w-16||v>h-16)continue
    if(placed.some(([a,b])=>Math.hypot(a-u,b-v)<30)||spots.some(([a,b])=>Math.hypot(a-u,b-v)<30))continue
    loc=[u,v];break
   }
  }
  if(!loc)continue
  const [u,v]=loc;placed.push(loc)
  ctx.save();ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v)
  ctx.lineWidth=3.5;ctx.strokeStyle='#142e30';ctx.stroke()
  ctx.lineWidth=1.4;ctx.strokeStyle='#ffe098';ctx.stroke();ctx.restore()
  mark(world(u,v),'<button class="planNumber gatherNumber" data-site="'+p.id+'" title="第 '+(i+1)+' 站 · '+esc(p.name)+'">'+(i+1)+'</button>')
 }
}

function renderForge(keep=false){
 if(!forge.open)return
 for(const b of all('#forgeTabs [data-work]'))flip(b,b.dataset.work===forge.tab)
 forgeStatus()
 const el=$('forgeBody'),y=keep?el.scrollTop:0
 const focus=keep&&document.activeElement===$('matQuery')&&$('matQuery')
 const selection=focus?[focus.selectionStart,focus.selectionEnd]:null
 el.innerHTML=forge.tab==='plan'?renderPlan():forge.tab==='bag'?renderBag():forge.item?renderSites():
  '<div class="forgeEmpty">'+ico('gem')+'<h3>选择要采集的材料</h3><p>在强化清单或材料背包中点击材料名，查看分布、密集区域与建议路线。</p><button class="border" data-work="bag">打开材料背包</button></div>'
 if(forge.tab==='bag'){
  showStock()
  $('matQuery').oninput=e=>{forge.query=e.target.value;showStock()}
  if(selection){$('matQuery').focus();$('matQuery').setSelectionRange(...selection)}
 }
 if($('gatherStops'))$('gatherStops').onchange=e=>forge.limit=+e.target.value
 el.scrollTop=y
}
function closeForge(){
 forge.open=false
 $('forgePanel').hidden=true;$('side').classList.remove('forging')
 $('browser').hidden=exploring||!!chosen
 flip($('forgeView'),false);flip($('wardrobeView'),!exploring)
 $('showList').lastChild.textContent=' 服装图鉴'
 lastSignature='';closePop();updateMap()
}
function openForge(tab=forge.tab,name=null,entry=null){
 sidebar.reveal()
 if(trail.open)toggleTrail(false)
 if(navState.tab)setNav('')
 if(exploring)exploreMode(false)
 if(chosen)back(true)
 custom=null;closePop()
 forge.open=true;forge.tab=tab
 $('side').classList.add('forging');$('forgePanel').hidden=false;$('browser').hidden=true
 flip($('forgeView'),true);flip($('wardrobeView'),false)
 $('showList').lastChild.textContent=' 强化助手'
 if(name){forge.entry=entry;forge.item=name;forge.type='all';forge.siteLayer=''}
 if(forgeMapActive()){
  if(!atlasWorld.loaded)loadWorld()
  prepareSites(!!name)
 }else updateMap()
 renderForge()
 if(mobile())panel(tab==='sites'?'':'full')
}
function switchGatherLayer(l){
 pauseFollow();relief.selectPlane(l)
 forge.siteLayer=''
 refreshSitesLayer()
 if(forge.map.pins.length)frame(forge.map.pins)
 else fit()
}
function startGather(p=null){
 const ref=guidePlayer()
 const start=p||(ref?.l===layer?ref:{x:cx,y:cy,l:layer})
 forge.origin=p?'密集区域':start===ref?playerCaption(start):'地图中心'
 forge.originPoint=start
 forge.route=nearestPath(forge.map.pins,start,forge.limit)
 if(guideRun.target?.context?.gather)stopGuide()
 const xs=forge.route.map(p=>p.x),ys=forge.route.map(p=>p.y)
 const scale=Math.min(5,Math.max(120,w-210)/Math.max(1,Math.max(...xs)-Math.min(...xs)),Math.max(100,h-260)/Math.max(1,Math.max(...ys)-Math.min(...ys)))
 renderForge();frame(forge.route,scale);paint()
 if(mobile())panel('fold')
}
$('forgeView').onclick=()=>openForge()
document.addEventListener('click',e=>{
 const b=e.target.closest('button')
 if(!b)return
 const d=b.dataset,f=forge
 if(d.work)openForge(d.work)
 if(d.equip)equipPicker(byId.get(d.equip),d.style)
 if(d.findmat!=null)openForge('sites',forgeItem(d.findmat))
 if(d.amount!=null)setExtra(d.amount)
 if(d.detach){
  const gear={...f.plan.gear};delete gear[d.detach]
  if(saveForge({gear,extra:f.plan.extra}))renderForge(true)
 }
 if(d.terrain)switchGatherLayer(d.terrain)
 if(d.sitekind){
  if(guideRun.target?.context?.gather)stopGuide()
  f.type=d.sitekind;f.route=[]
  switchGatherLayer(f.sites.some(p=>p.l===layer&&(f.type==='all'||p.t.label===f.type))?layer:f.sites.find(p=>p.t.label===f.type)?.l||layer)
 }
 if(d.zone!=null){
  const point=f.hotspots[+d.zone]?.p
  if(point)startGather(point)
 }
 if(d.site){const p=f.map.points.get(d.site);if(p){inspectPlace(p);if(mobile())panel('fold')}}
 if(d.fieldpage){f.page+=+d.fieldpage;renderForge(true)}
 switch(b.id){
  case 'addEquipment':pickEquipment();break
  case 'shortOnly':f.shortOnly=!f.shortOnly;renderForge(true);break
  case 'heldOnly':f.held=!f.held;renderForge();break
  case 'clearWork':
   if(!b.dataset.confirm){b.dataset.confirm='yes';b.textContent='确认清空';break}
   if(saveForge({gear:{},extra:{}}))renderForge()
   break
  case 'plotGather':startGather();break
  case 'showGather':frame(f.map.pins);if(mobile())panel('fold');break
  case 'dropGather':
   if(guideRun.target?.context?.gather)stopGuide()
   f.route=[];renderForge();paint();break
  case 'guideGather':
   if(f.route.length)startWorldGuide(f.route[0],{rows:f.route,at:0,gather:true})
   break
 }
})
