// All scene data stays local. The sidebar uses the same camera as the clothing catalog.
Object.assign(paths,{
 temple:'M4 21h16M6 17l2-8 4-6 4 6 2 8M10 17v-3a2 2 0 0 1 4 0v3M12 3v5',
 root:'M12 3c-7 4-7 10 0 11 7-1 7-7 0-11Zm0 11v7m-7 0 3-5 4-2 4 2 3 5M6 12l-3 3m15-3 3 3',
 tower:'M4 6h16l-4 5H8ZM12 2v4M9 11 7 21m8-10 2 10m-9-5h8M5 21h14',
 leaf:'M4 20c9 3 17-4 16-17C7 3 1 10 4 20Zm0 0L15 9M9 15l1-6m2 3h5',
 cave:'M2 20 5 9l6-6 6 4 5 13h-6l-1-6-3-3-3 3-1 6Z',
 frog:'M4 14V9a4 4 0 0 1 7-3h2a4 4 0 0 1 7 3v5c2 2 1 6-8 6S1 16 4 14ZM8 9v1m8-1v1M8 15h8',
 well:'M2 9l10-6 10 6H2Zm3 0v6m14-6v6M4 15h16v6H4Zm8-6v3',
 house:'M2 11 12 3l10 8M5 9v12h14V9m-9 12v-7h4v7',
 npc:'M16 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0ZM4 21v-2c0-8 16-8 16 0v2Z',
 swords:'M3 3l5 1 12 14-2 2L4 8ZM14 20l6-6M4 14l6 6m-5-2-2 3m16-3 2 3M9 15l-3 3m9-10 3-4 3-1-1 5-3 3',
 gem:'M3 10l4-6h10l4 6-9 11ZM3 10h18m-13 0 4-6 4 6-4 11Z',
 tear:'M12 2C10 6 5 11 5 15a7 7 0 0 0 14 0c0-4-5-9-7-13ZM9 15q0 3 3 3',
 device:'M19 9A7 7 0 1 1 5 9a7 7 0 1 1 14 0ZM7 14l-3 7h16l-3-7M9 9l3-3 3 3-3 3Z',
 paw:'M12 12q2 0 5 4c3 5-2 5-5 4-3 1-8 1-5-4q3-4 5-4ZM5 9a1.5 2 0 1 1-3 0 1.5 2 0 1 1 3 0Zm17 0a1.5 2 0 1 1-3 0 1.5 2 0 1 1 3 0ZM11 6a2 3 0 1 1-4 0 2 3 0 1 1 4 0Zm6 0a2 3 0 1 1-4 0 2 3 0 1 1 4 0Z'
})
const families=[
 ['探索设施','temple','#83e4d2',[
  ['shrine','神庙','temple','通关'],['root','破魔之根','root','点亮'],['tower','鸟望台','tower','启用']]],
 ['洞窟与水井','cave','#99cdf2',[
  ['cave','洞窟与洞口','cave','探索'],['frog','魔犹伊','frog','收集'],['well','水井','well','探索']]],
 ['克洛格','leaf','#c6e589',[
  ['korok','隐藏解谜','leaf','收集'],['carry','护送起点','npc','护送'],['friend','朋友营地','house','护送']]],
 ['城镇与人物','house','#f4cca0',[
  ['stable','驿站'],['town','村庄与城镇'],['shop','商店与旅馆','shop'],['important','重要角色','npc'],['sign','卡邦达','npc'],['npc','其他角色','npc']]],
 ['精英怪与首领','swords','#ffa595',[
  ['lynel','莱尼尔（人马）'],['gleeok','古栗欧克'],['talus','岩石巨人'],['hinox','西诺克斯与骷髅'],['frox','巨霸迦马'],['flux','方块魔像'],['molduga','莫尔德拉吉克'],['gloom','瘴气之手'],['wizard','长袍魔法师'],['boss','神殿首领']]],
 ['宝箱与物品','chest','#f5d78f',[
  ['chest','大地图宝箱','chest','开箱'],['inside','神庙内部宝箱','temple','开箱'],['zgwbox','ZGW 特制宝箱','chest','开箱']]],
 ['矿石与材料','gem','#8edbd7',[
  ['ore','矿床'],['rare','材料与稀有物品'],['bomb','炸弹花','leaf'],['smoke','烟雾蘑菇','leaf'],['confuse','混乱花','leaf'],['light','光亮花的种子','leaf']]],
 ['动植物','paw','#aeda94',[
  ['herb','花草与药材','leaf'],['fruit','果实','leaf'],['mushroom','蘑菇','leaf'],['animal','鸟兽'],['fish','鱼类'],['bug','小动物与妖精']]],
 ['文献与回忆','book','#dbbbef',[
  ['tablet','古代文献'],['tear','龙之泪','tear'],['memory','剧情回忆']]],
 ['左纳乌装置','device','#a1deb9',[['device','装置制造机']]],
 ['服装收集','collect','#f6d68c',[['base','原版服装','collect','收集'],['zgw','ZGW 服装','collect','收集']]]
]
const kinds={},planes=['ground','sky','depths']
families.forEach(([title,icon,color,list],group)=>list.forEach(([id,label,symbol=icon,verb])=>{
 kinds[id]={id,label,symbol,color,group,title,verb,rows:[],total:0,num:0}
}))
const atlasWorld={loaded:false,loading:false,done:new Set(),missing:new Set(),connected:false,status:null,
 enabled:new Set(['shrine','tower','root']),hide:false,here:false,expanded:new Set([0,1,2]),category:'',query:'',page:0,
 pins:[],matches:[],all:[],lastLayer:null,focus:null,historyTop:0}
try{
 const pref=prefs(null,'/layers')
 if(Array.isArray(pref.show))atlasWorld.enabled=new Set(pref.show.filter(k=>k in kinds))
 atlasWorld.hide=pref.hide===true
}catch{}
function saveLayers(){
 try{prefs({show:[...atlasWorld.enabled],hide:atlasWorld.hide},'/layers')}
 catch{notify('未能保存图层偏好，本次选择仍然生效')}
}
function worldState(data){
 const w=atlasWorld
 const sig=data?JSON.stringify([data.world,data.unknown,data.warps,data.owned,data.opened,data.active.id]):''
 if(w.status===sig){journal.receive(data);return}
 w.status=sig;w.connected=!!data
 w.done=new Set(data?.world||[]);w.missing=new Set(data?.unknown||[])
 journal.receive(data)
 navState.unlocked=new Set(data?.warps||[])
 refreshNavigation()
 if(exploring)worldRefresh()
}
function pointStatus(p){
 if(p.armor)return hasMark(p.armor)
 return !p.rule||!atlasWorld.connected||atlasWorld.missing.has(p.rule)?null:atlasWorld.done.has(p.rule)
}
function worldIcon(t,p){return '<span class="worldIcon">'+MapSymbols.glyph(MapSymbols.kind(t.id,p?.info))+'</span>'}
const nearNames=Object.fromEntries(planes.map(l=>[l,land.filter(p=>p[2]===l&&p[4]<=3)]))
function indexPlace(t,l,x,y,h,name,info,rule,armor=null){
 const p={id:atlasWorld.all.length,t,l,x,y,h,name,info,rule,armor,near:''}
 let min=1400*1400
 for(const loc of nearNames[l]){
  const d=(loc[0]-x)**2+(loc[1]-y)**2
  if(d<min&&loc[3]!==name){min=d;p.near=loc[3]}
 }
 t.rows.push(p);atlasWorld.all.push(p)
}
async function loadWorld(){
 const w=atlasWorld
 if(w.loaded||w.loading)return
 w.loading=true
 $('worldList').innerHTML='<p class="worldNote">正在读取离线点位…</p>'
 try{
  const res=await fetch('/world',{headers:auth,cache:'no-store'})
  if(!res.ok)throw Error()
  const {rows,strings}=await res.json()
  // The v1.0 offline pack has one damaged label shared by two chests.
  const damaged=strings.indexOf('戒心长刀\ucd29')
  if(damaged>=0)strings[damaged]='戒心长刀'
  for(const t of Object.values(kinds)){
   if(['base','zgw'].includes(t.id)){
    const lib=t.id==='base'?baseItems:zgwItems
    for(const a of lib)for(const p of a.points)indexPlace(t,p.l,p.x,p.y,p.h,a.name,p.k+' · '+p.t,0,a)
    t.lib=lib;t.total=lib.length
   }else{
    for(const [l,x,y,h,n,i,r] of rows[t.id])indexPlace(t,planes[l],x,y,h,strings[n],strings[i],r)
    t.total=t.id==='cave'?new Set(t.rows.map(p=>p.rule)).size:t.rows.length
   }
  }
  w.loaded=true
  if(forgeMapActive())prepareSites(false)
  navState.stations=[...kinds.shrine.rows,...kinds.root.rows,...kinds.tower.rows]
  refreshNavigation()
 }catch(error){
  w.all=[];for(const t of Object.values(kinds))t.rows=[]
  $('worldList').innerHTML='<p class="worldNote">离线点位读取失败。<button class="link" id="retryWorld">重新读取</button></p>'
  $('retryWorld').onclick=loadWorld
 }finally{w.loading=false}
 if(exploring&&w.loaded)worldRefresh()
}
function exploreMode(on){
 if(forge.open)closeForge()
 if(on&&chosen)back(true)
 exploring=on
 $('side').classList.toggle('exploring',on)
 $('map').classList.toggle('exploring',on)
 $('browser').hidden=on||!!chosen
 $('worldPanel').hidden=!on
 flip($('worldView'),on);flip($('wardrobeView'),!on)
 $('showList').lastChild.textContent=on?' 地图分类':' 服装图鉴'
 atlasWorld.focus=null
 lastSignature='';closePop()
 if(on){loadWorld();worldRefresh()}
 else updateMap()
 if(trail.open)trailUI()
}
// Most of the 60,000 points share the same material, place or category.
// Translate each distinct field once, keeping boundaries for exact matches.
const placeTerms=new Map()
function placeWords(value){
 if(!value)return ''
 if(!placeTerms.has(value))placeTerms.set(value,'|'+searchFold(searchNames(value))+'|')
 return placeTerms.get(value)
}
function worldRefresh(reset=false){
 const a=atlasWorld
 if(!exploring)return
 if(!a.loaded){groups=[];$('markers').replaceChildren();$('legend').textContent='地图分类';return}
 if(reset){a.page=0;a.focus=null}
 const typed=$('worldSearch').value.trim()
 a.query=typed
 const key=searchFold(typed),terms=key.split(/\s+/).filter(Boolean),exact='|'+key+'|'
 const matches=[],active=a.enabled
 for(const t of Object.values(kinds)){
  if(t.verb){
   t.num=t.lib?count(t.lib):new Set(t.rows.filter(p=>pointStatus(p)).map(p=>p.rule)).size
   t.known=!!t.lib||a.connected&&!t.rows.some(p=>a.missing.has(p.rule))
  }
  if(a.category?t.id!==a.category:!typed&&!active.has(t.id))continue
  const category=typed&&placeWords(t.label).includes(exact)
  for(const p of t.rows){
   if(a.hide&&pointStatus(p)===true||a.here&&layer!==p.l)continue
   if(typed){
    const name=placeWords(p.name)
    p.search??=name+placeWords(t.label)+placeWords(t.title)+placeWords(p.info)+
     placeWords(p.armor?.id)+placeWords(p.armor?.set)+placeWords(layers[p.l])+coords(p)
    // A nearby landmark is useful for searching within a region, but must
    // never displace a direct hit on the requested name or category.
    if(terms.every(q=>p.search.includes(q))){
     p.rank=name.includes(exact)?0:category||terms.every(q=>name.includes(q))?1:2
    }else{
     if(!p.near||!terms.every(q=>p.search.includes(q)||placeWords(p.near).includes(q)))continue
     p.rank=3
    }
   }
   matches.push(p)
  }
 }
 const browsing=a.category||typed
 if(browsing){
  const origin=activePoint()||{x:cx,y:cy,l:layer}
  for(const p of matches)p.dist=Math.hypot(p.x-origin.x,p.y-origin.y)
  matches.sort((p,q)=>(typed?p.rank-q.rank:0)||(q.l===layer)-(p.l===layer)||p.dist-q.dist)
 }
 a.matches=matches
 a.pins=matches.filter(p=>p.l===layer)
 if(a.focus&&!a.pins.includes(a.focus))a.focus=null
 a.lastLayer=layer
 const status=active.size+' 项已开启'
 $('legend').innerHTML='<span>'+layers[layer]+' · '+a.pins.length.toLocaleString()+' 个点位</span><span class="mint">'+(typed?'搜索结果':a.category?kinds[a.category].label:status)+'</span>'+
   (custom?'<button data-action="unpin">清除坐标</button>':'')
 flip($('hideDone'),a.hide);flip($('worldHere'),a.here)
 $('worldErase').hidden=!typed
 const list=$('worldList'),top=reset?0:list.scrollTop
 const prev=document.activeElement?.dataset?.control
 if(browsing)worldResults()
 else worldGroups()
 list.scrollTop=top
 if(prev)list.querySelector('[data-control="'+prev+'"]')?.focus({preventScroll:true})
 closePop();lastSignature='';paint()
}
function badge(t){
 if(!t.verb)return t.total.toLocaleString()
 if(!t.known)return '— / '+t.total
 return '<strong>'+t.num+'</strong> / '+t.total
}
function worldGroups(){
 const a=atlasWorld
 $('worldHead').innerHTML='<span>地图图层 · '+a.enabled.size+' 项开启</span><button id="offWorld" class="link">全部关闭</button>'
 $('offWorld').onclick=()=>{a.enabled.clear();saveLayers();worldRefresh()}
 $('worldList').innerHTML=families.map(([label,icon,color,children],i)=>{
  const on=children.filter(([id])=>a.enabled.has(id)).length,open=a.expanded.has(i)
  const caption=i===2&&kinds.korok.known&&kinds.carry.known?(kinds.korok.num+kinds.carry.num*2)+' / 1,000 颗':on?on+' 项开启':''
  return '<section class="family"><button class="familyTitle" data-family="'+i+'" data-control="f'+i+'" aria-expanded="'+open+'">'+
    '<span style="color:'+color+'">'+ico(icon)+'</span>'+label+'<small>'+caption+'</small>'+ico(open?'down':'right')+'</button>'+
    (open?children.map(([id])=>{
     const t=kinds[id],enabled=a.enabled.has(id)
     return '<div class="kindRow"><button aria-label="显示'+t.label+'" class="kindBox" data-control="t'+id+'" data-kind="'+id+'" aria-pressed="'+enabled+'">'+ico('check')+'</button>'+
      '<button class="kindLabel" data-browse="'+id+'" data-control="b'+id+'" title="浏览'+t.label+'点位">'+worldIcon(t)+t.label+'<small>'+badge(t)+'</small>'+ico('right')+'</button></div>'
    }).join(''):'')+'</section>'
 }).join('')+'<p class="worldNote">勾选可叠加显示，点击名称单独浏览。洞窟按名称计数，多处入口共享进度。护送每组奖励两颗种子。'+
  (a.connected?'':'连接存档后显示探索进度。')+'</p>'
}
function worldRow(p){
 const done=pointStatus(p)
 return '<button class="worldRow" data-spot="'+p.id+'">'+worldIcon(p.t,p)+'<span><b>'+esc(p.name)+'</b><small>'+layers[p.l]+(p.near?' · '+esc(p.near):'')+' · '+coords(p)+'</small></span>'+
   (done?'<span class="tick">'+ico('check')+'</span>':'')+ico('right')+'</button>'
}
function worldResults(){
 const a=atlasWorld,ar=a.matches,t=kinds[a.category],size=50
 a.page=Math.min(a.page,Math.max(0,Math.ceil(ar.length/size)-1))
 $('worldHead').innerHTML='<button class="link" id="worldBack">'+ico('left')+'分类</button><b>'+(t?.label||'全分类搜索')+' · '+ar.length.toLocaleString()+'</b>'+
  (t?'<button class="link" id="worldAdd">'+(a.enabled.has(t.id)?'取消叠加':'叠加到地图')+'</button>':'')
 $('worldBack').onclick=()=>worldBack(true)
 if(t)$('worldAdd').onclick=()=>toggleKind(t.id)
 let info=t?.id==='cave'?'每个洞口单独列出，同一洞窟共享探索状态。':t?.lib?'仅列出有地图位置的服装。全部条目请查看服装图鉴。':
  t?.id==='inside'?'点位标在神庙入口，点击后查看室内坐标。':t?.id==='tablet'?'包含监视堡垒的起始碑及 12 块文献，部分另标坠落位置。':''
 $('worldList').innerHTML=(info?'<p class="worldNote">'+info+'</p>':'')+
  (ar.length?ar.slice(a.page*size,(a.page+1)*size).map(worldRow).join(''):'<p class="worldNote">没有匹配点位，请更换关键字或检查底部筛选。</p>')+
  (ar.length>size?'<div class="worldPages"><button data-page="-1" '+(!a.page?'disabled':'')+'>上一页</button>'+(a.page+1)+' / '+Math.ceil(ar.length/size)+'<button data-page="1" '+((a.page+1)*size>=ar.length?'disabled':'')+'>下一页</button></div>':'')
}
function toggleKind(id){
 const a=atlasWorld
 if(a.enabled.has(id))a.enabled.delete(id)
 else a.enabled.add(id)
 saveLayers();worldRefresh()
}
function worldBack(all=false){
 const a=atlasWorld
 if(!a.category&&!$('worldSearch').value)return false
 if(all||!$('worldSearch').value)a.category=''
 $('worldSearch').value=''
 worldRefresh(true)
 if(!a.category)$('worldList').scrollTop=a.historyTop
 return true
}
function inspectPlace(p){
 if(!p)return
 navState.link=null
 const a=atlasWorld
 if(trail.open&&!trail.pins)$('trailPins').click()
 if(trail.playing)trailStop()
 pauseFollow();closePop()
 if(layer!==p.l){relief.selectPlane(p.l);updateList(false)}
 if(p.forage)forge.map.focus=p
 else a.focus=p
 const done=pointStatus(p)
 const status=done===null?(p.rule?'进度未知':''):(done?'已':'未')+p.t.verb
 const info=p.info||p.t.label
 // Use the matching clothing record for navigation only. The chest keeps its own open flag.
 const gear=p.armor||(['chest','zgwbox'].includes(p.t.id)?byId.get(info.split(' · ').at(-1)):null)
 const index=gear?gear.points.findIndex(o=>o.l===p.l&&Math.hypot(o.x-p.x,o.y-p.y)<.1):-1
 const link=gear&&(p.armor||index>=0)
 const note=p.t.group===6||p.t.group===7?'固定分布点，当前是否刷新取决于游戏状态。':''
 const pop=$('pop')
 pop.innerHTML='<div class="spread"><h3>'+worldIcon(p.t,p)+esc(p.name)+'</h3><button class="ic" data-action="close" aria-label="关闭">'+ico('x')+'</button></div>'+
  '<div class="placeMeta">'+layers[p.l]+' · '+p.t.label+(status?'　<b>'+status+'</b>':'')+(p.near?'<br>附近地标 · '+esc(p.near):'')+'</div><div class="placeInfo">'+esc(info)+(note?'<small>'+note+'</small>':'')+'</div>'+
  '<div class="placeFoot"><span>'+coords(p)+'</span><button data-copy="'+coords(p)+'">'+ico('copy')+' 复制</button></div>'+
  (link?'<button class="link" data-go="'+gear.id+'" data-pt="'+index+'">'+(index===0&&gearBook[gear.id]?.guide?'查看服装和入口指引':'查看服装详情')+'</button>':'')+guideStartButton('world')+travelCard(p,link?gear:null)
 if(p.t.id==='shrine'){
  const code=/^Dungeon(\d{3})/.exec(p.info)
  if(code){
   const button=document.createElement('button')
   button.className='link';button.id='shrineWalkthrough'
   button.innerHTML=ico('book')+languageUI.text('神庙攻略')+ico('right')
   button.onclick=()=>journal.returnTo(+code[1])
   pop.append(button)
  }
 }
 const pair={carry:'friend',friend:'carry'}[p.t.id]
 if(pair){
  const other=kinds[pair].rows.find(v=>v.rule===p.rule)
  pop.insertAdjacentHTML('beforeend','<button class="link" id="pairJump">查看'+kinds[pair].label+ico('right')+'</button>')
  $('pairJump').onclick=()=>{a.category=pair;$('worldSearch').value='';worldRefresh(true);inspectPlace(other)}
 }
 popAnchor=p
 const [x,y]=screen(p)
 position(pop,{x,y})
 flyTo(p.x,p.y,Math.max(k,.96),false,false,p.h)
 if(mobile()){
  panel('fold')
  requestAnimationFrame(()=>{if(popAnchor===p)position(pop,{x:w/2,y:h/2})})
 }
}
function drawWorld(a=atlasWorld){
 if(!a.loaded){groups=[];return}
 const bins=new Map(),result=[],cell=47
 if(custom&&custom.l===layer){
  const [x,y]=screen(custom)
  result.push({x,y,entries:[{a:null,p:custom}],focus:true})
 }
 // Grid lookup only examines nearby bins. Pin count is bounded by the viewport.
 const add=p=>{
  if(p!==a.focus&&!relief.inScope(p))return
  const [x,y]=screen(p)
  if(x< -25||y< -25||x>w+25||y>h+25)return
  const bx=Math.floor(x/cell),by=Math.floor(y/cell)
  let hit
  for(let j=by-1;j<=by+1&&!hit;j++)for(let i=bx-1;i<=bx+1;i++){
   const q=bins.get(j*10000+i)
   if(q&&(q.x-x)**2+(q.y-y)**2<cell*cell){hit=q;break}
  }
  if(hit){hit.points.push(p);if(hit.done&&pointStatus(p)!==true)hit.done=false;return}
  const g={world:true,x,y,points:[p],done:pointStatus(p)===true,focus:p===a.focus}
  bins.set(by*10000+bx,g);result.push(g)
 }
 if(a.focus)add(a.focus)
 if(!desk.mini||!a.focus&&!currentGoal())for(const p of a.pins)if(p!==a.focus)add(p)
 groups=result
 const el=$('markers')
 if(!lastSignature.startsWith('W')){el.replaceChildren();lastSignature='W'}
 while(el.children.length>result.length)el.lastChild.remove()
 result.forEach((g,i)=>{
  let node=el.children[i]
  if(!node){node=document.createElement('button');node.dataset.m=i;el.append(node)}
  const p=g.points?.[0],t=p?.t,n=g.points?.length||0
  const symbol=MapSymbols.kind(t?.id,p?.info)
  const key=[p?.id,symbol,n,g.done,g.focus].join(':')
  if(node.dataset.key!==key){
   node.dataset.key=key
   node.className='mk worldMark'+(g.done?' complete':'')+(g.focus?' target':'')
   node.style.setProperty('--ink',g.done?'#a5c0b5':t?.color||'#f6d68c')
   node.innerHTML=MapSymbols.glyph(symbol)+(n>1?'<i>'+n+'</i>':'')
   node.setAttribute('aria-label',(p?.name||'自定坐标')+(n>1?'等 '+n+' 个点位':''))
  }
  node.style.left=g.x+'px';node.style.top=g.y+'px'
 })
}
function peekWorld(g){
 const el=$('tooltip'),ar=g.points
 el.innerHTML=esc(ar.slice(0,3).map(p=>p.name).join('、'))+(ar.length>3?' 等 '+ar.length+' 个点位':'')+
  '<small>'+esc(ar[0].t.label)+' · '+coords(ar[0])+'</small>'
 position(el,g)
}
function chooseWorld(g){
 if(g.points.length===1)return inspectPlace(g.points[0])
 const ar=g.points,p=ar[0],pop=$('pop')
 let page=0
 closePop()
 const render=()=>{
  pop.innerHTML='<div class="spread"><h3>附近有 '+ar.length+' 个点位</h3><button data-action="close" class="ic" aria-label="关闭">'+ico('x')+'</button></div>'+
    '<div class="poplist">'+ar.slice(page*30,(page+1)*30).map(worldRow).join('')+'</div>'+
    '<div class="worldPages">'+(ar.length>30?'<button id="clPrev" '+(!page?'disabled':'')+'>上一页</button>':'')+
    '<button class="link" id="clMore">放大查看</button>'+(ar.length>30?'<button id="clNext" '+((page+1)*30>=ar.length?'disabled':'')+'>下一页</button>':'')+'</div>'
  if($('clNext')){
   $('clNext').onclick=()=>{page++;render()}
   $('clPrev').onclick=()=>{page--;render()}
  }
  $('clMore').onclick=()=>{closePop();flyTo(p.x,p.y,Math.min(9,k*3),false,false,p.h)}
  popAnchor=p;position(pop,g)
 }
 render()
 flyTo(p.x,p.y,Math.max(k,Math.min(k*1.6,1.6)),false,false,p.h)
}
$('worldView').onclick=()=>exploreMode(true)
$('wardrobeView').onclick=()=>exploreMode(false)
$('worldList').addEventListener('click',e=>{
 const a=atlasWorld
 const group=clicked(e,'family'),id=clicked(e,'kind'),browse=clicked(e,'browse'),page=clicked(e,'page')
 if(group!=null){
  const i=+group
  if(a.expanded.has(i))a.expanded.delete(i);else a.expanded.add(i)
  worldRefresh()
 }else if(id)toggleKind(id)
 else if(browse){
  a.historyTop=$('worldList').scrollTop;a.category=browse;worldRefresh(true)
  if(a.matches.length&&!a.pins.length){relief.selectPlane(a.matches[0].l);fit();updateList(false)}
 }else if(page){a.page+=Number(page);worldResults();$('worldList').scrollTop=0}
})
document.addEventListener('click',e=>{
 const id=clicked(e,'spot')
 if(id!=null&&forgeMapActive())inspectPlace(forge.map.points.get(id))
 else if(id!=null&&exploring)inspectPlace(atlasWorld.all[+id])
})
$('hideDone').onclick=()=>{atlasWorld.hide=!atlasWorld.hide;saveLayers();worldRefresh(true)}
$('worldHere').onclick=()=>{atlasWorld.here=!atlasWorld.here;worldRefresh(true)}
bindSearchInput('worldSearch',()=>atlasWorld.query,()=>worldRefresh(true),()=>{
 if(atlasWorld.query||atlasWorld.category)inspectPlace(atlasWorld.matches[0])
})
$('worldErase').onclick=()=>{$('worldSearch').value='';worldRefresh(true);$('worldSearch').focus()}
