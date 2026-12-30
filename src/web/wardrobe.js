// Catalog profiles are separate from save IDs. Overrides never create a second collection target.
const gearBook=read('wardrobeData')
const specials=['modbox','draw','swap','addon']
let catalogMode='list',detailStyle='zgw',entryIndex=0
const shelfStyle=()=>library==='base'?'base':'zgw'
const displayGear=(a,style=shelfStyle())=>style==='base'?a.base||a:a.current||a
const inShelf=(a,s)=>s==='addon'?a.status==='addon':s==='swap'?!!a.base:inLib(a,library)
const outfitIndex={base:new Map(),zgw:new Map()}
for(const [style,lib] of [['base',baseItems],['zgw',wearable]]){
 const index=outfitIndex[style]
 for(const a of lib){
  const v=displayGear(a,style)
  if(!v.group)continue
  if(!index.has(v.group))index.set(v.group,[])
  index.get(v.group).push(a)
 }
 for(const [id,parts] of index){
  // Headpieces from the same family do not form a wearable outfit on their own.
  if(new Set(parts.map(a=>a.slot)).size<2)index.delete(id)
  else parts.sort((a,b)=>slots.indexOf(a.slot)-slots.indexOf(b.slot)||a.id.localeCompare(b.id))
 }
}
function membersOf(a,style=shelfStyle()){
 if(!gearBook[a.id])return []
 return outfitIndex[style].get(displayGear(a,style).group)||[]
}
for(const a of wearable){
 const record=gearBook[a.id]
 if(record.guide)a.text+='|'+norm(searchNames(record.guide.entries.map(p=>p.name).join('|')))
 a.materialText={}
 for(const style of ['zgw','base']){
  if(!record[style])continue
  const materials=record[style].levels.flatMap(l=>l.items.map(m=>m[0]))
  a.materialText[style]=norm(searchNames([...new Set(materials)].join('|')))
 }
}
function useSpecial(id){
 library='zgw';source=id;route=id==='modbox'?'box':id==='draw'?'other':'all'
 if(slot==='特殊')slot='全部'
 if(id==='addon'||id==='draw'){custom=null;onlyHere=false}
 if(id==='addon'){$('state').value='all';favs=false}
 doFilter(true)
}
function updateSpecial(){
 const extra=source==='addon'
 $('zgwFilters').hidden=library!=='zgw'
 for(const b of all('#zgwFilters button'))flip(b,b.dataset.special===source)
 for(const id of ['state','stars','here'])$(id).disabled=extra
 $('routes').hidden=extra
}
$('zgwFilters').onclick=e=>{
 const id=clicked(e,'special')
 if(id)useSpecial(id===source?'all':id)
}
function scopeNotice(){
 if(source==='addon')return '<div class="callout">ZGW Wardrobe 扩展对照 · 本机未安装，6 件不计入进度，也不标注本机位置。</div>'
 if(source==='swap')return '<div class="callout">ZGW 替换的原版装备。共用物品 ID 和进度，点开可对照两种外观与强化配方。</div>'
 if(source==='draw')return '<div class="callout catalogHint">这 18 件没有独立宝箱。点开可查看「海拉鲁衣柜」卡池。</div>'
 return ''
}
function card(a,style,compact=false){
 const view=displayGear(a,style),profile=gearBook[a.id]?.[style],done=hasMark(a)
 const points=getPoints(a),label=esc(view.name),selectedPoint=custom?localPoints(a)[0]:points.find(p=>p.l===layer)||points[0]
 const tag=profile?(done?'已收集':'未收集'):'仅供对照'
 const flag=profile?'<span class="gearFlags">'+(profile.dye?ico('dye'):'')+(profile.levels.length?ico('enhance'):'')+'</span>':''
 return '<div class="gearCard'+(done?' acquired':'')+'" data-row="'+a.id+'"><button data-go="'+a.id+'" data-pt="'+a.points.indexOf(selectedPoint)+'" title="'+
  label+' · '+tag+(profile?' · '+(profile.dye?'可染色':'不可染色')+' · '+(profile.levels.length?'可强化':'不可强化'):'')+'">'+
  thumb(a,view)+'<strong>'+label+'</strong><small>'+(compact?a.slot+' · '+tag:a.status==='addon'?'额外服装':a.via)+(!compact?flag:'')+'</small></button>'+
  (compact||a.status==='addon'?'':starBtn(a))+'</div>'
}
function setRow(parts,name,style,detail=false){
 const absent=parts.filter(i=>!hasMark(i))
 const missing=absent.map(a=>parts.filter(b=>b.slot===a.slot).length>1?displayGear(a,style).name:a.slot)
 const alternate=new Set(parts.map(a=>a.slot)).size!==parts.length
 const caption=missing.length?'缺 '+missing.join('、'):'全部已收集'
 const progress=parts.length-absent.length
 return '<article class="outfit'+(!absent.length?' complete':'')+'"><div class="spread"><h3>'+esc(name)+(detail?' · 同套服装':'')+'</h3><b>'+progress+' / '+parts.length+'</b></div>'+
  '<div class="missing">'+(absent.length?ico('search'):ico('check'))+esc(caption)+'</div>'+
  '<div class="pieces">'+parts.map(a=>card(a,style,true)).join('')+'</div>'+
  (alternate?'<small>同部位可替换穿戴，收集进度逐件计算。</small>':'')+'</article>'
}
function renderCatalogue(){
 const style=shelfStyle()
 const grouped=catalogMode==='sets'&&source!=='addon'&&source!=='extras'
 $('list').dataset.mode=catalogMode
 document.querySelector('.ts-directory').classList.toggle('visualGear',catalogMode!=='list')
 all('#catalogModes button').forEach(b=>flip(b,catalogMode===b.dataset.mode))
 if(catalogMode==='list')return visible.map(itemRow).join('')
 if(!visible.length)return ''
 if(!grouped)return '<div class="gearGrid">'+visible.map(a=>card(a,style)).join('')+'</div>'
 const families=new Map(),singles=[]
 for(const a of visible){
  const parts=membersOf(a,style)
  if(!parts.length)singles.push(a)
  else families.set(parts,displayGear(a,style).set||displayGear(a,style).group)
 }
 $('summary').innerHTML='<b>'+families.size+'</b>套'+(singles.length?' · '+singles.length+' 单件':'')
 const filtered=visible.length!==(style==='base'?baseItems:wearable).length
 return (filtered&&families.size?'<div class="setNote">按匹配部件筛选，套装内展示全部成员。</div>':'')+
  [...families].map(([parts,title])=>setRow(parts,title,style)).join('')+
  (singles.length?'<h3 class="soloHeading">独立装备 · '+singles.length+'</h3><div class="gearGrid">'+singles.map(a=>card(a,style)).join('')+'</div>':'')
}
$('catalogModes').onclick=e=>{
 const mode=clicked(e,'mode')
 if(!mode||mode===catalogMode)return
 catalogMode=mode
 if(mobile())panel('full')
 updateList()
}
function gearControls(a){
 const row=gearBook[a.id],profile=row?.[detailStyle]
 if(!profile)return ''
 const dye=profile.dye,upgrade=profile.levels.length
 let switcher=''
 if(row.base){
  const other=detailStyle==='base'?a.current:a.base
  switcher='<div id="profileSwitch" class="tabs" role="group" aria-label="装备数据版本">'+
   [['base','原版'],['zgw','ZGW 替换']].map(([id,name])=>'<button data-profile="'+id+'" aria-pressed="'+(id===detailStyle)+'">'+name+'</button>').join('')+'</div>'+
   '<div class="compareGear"><img alt="" src="'+other.image+'"><span>'+(detailStyle==='base'?'ZGW 外观':'原版外观')+' · '+esc(other.name)+'</span></div>'
 }
 return switcher+'<div class="abilityRow"><span class="'+(dye?'yes':'')+'">'+ico('dye')+(dye?'可染色':'不可染色')+'</span>'+
  '<button id="upgrades" '+(upgrade?'class="yes" aria-haspopup="dialog"':'disabled')+'>'+ico('enhance')+(upgrade?'强化材料与费用'+ico('right'):'不可强化')+'</button></div>'+forgeGearControl(a,detailStyle)
}
function upgradePanel(){
 const a=chosen,v=displayGear(a,detailStyle),data=gearBook[a.id][detailStyle]
 const sum=new Map()
 let price=0,defense=data.defense
 const materials=entries=>entries.map(([s,n])=>'<span>'+esc(s)+' <b>× '+n+'</b></span>').join('')
 const rows=data.levels.map((r,i)=>{
  const old=defense
  defense=r.defense;price+=r.price
  for(const [name,n] of r.items)sum.set(name,(sum.get(name)||0)+n)
  return '<section class="level"><div class="spread"><b>'+('★'.repeat(i+1))+'</b><span>防御 '+old+' → '+defense+'</span><strong>'+r.price+' 卢比</strong></div><div class="materials">'+materials(r.items)+'</div></section>'
 }).join('')
 showModal('强化材料与费用','<div id="upgradeSheet"><div class="upgradeTitle">'+thumb(a,v)+'<div><b>'+esc(v.name)+'</b><small>'+
  (detailStyle==='base'?'原版':'ZGW')+' · '+a.slot+' · '+(data.dye?'可染色':'不可染色')+'</small></div></div>'+rows+
  '<section class="level levelTotal"><div class="spread"><b>从基础到满级</b><strong>'+price+' 卢比</strong></div><div class="materials">'+materials([...sum])+'</div></section>'+forgeGearControl(a,detailStyle)+'</div>')
 $('dialogBody').scrollTop=0
}
$('record').addEventListener('click',e=>{
 const button=e.target.closest('button')
 if(!button)return
 if(button.dataset.profile){
  detailStyle=button.dataset.profile;detail(true);paint()
  $('profileSwitch').querySelector('[aria-pressed=true]').focus({preventScroll:true})
 }
 if(button.id==='upgrades')upgradePanel()
})

function activeGuide(){
 return chosen&&selected&&chosen.points[0]===selected?gearBook[chosen.id]?.guide:null
}
const distanceTo=(p,q)=>Math.round(Math.hypot(p.x-q.x,p.y-q.y))
function guideControls(a,p){
 const g=activeGuide()
 if(!g)return ''
 const entry=g.entries[entryIndex],cross=entry.l!==p.l
 const options=g.entries.map((o,i)=>'<option value="'+i+'"'+(i===entryIndex?' selected':'')+'>'+esc(o.name)+' · '+distanceTo(o,p)+' 米</option>').join('')
 return '<div class="access"><div class="spread"><b>'+MapSymbols.glyph(gateSymbol(g))+(g.reference?'参考':'')+g.kind+(g.entries.length>1?' · '+g.entries.length+' 处':'')+'</b><button class="link" data-copy="'+coords(entry)+'">'+ico('copy')+'复制入口</button></div>'+
  (g.entries.length>1?'<select id="gateChoice" aria-label="切换入口">'+options+'</select>':'<strong>'+esc(entry.name)+' · '+distanceTo(entry,p)+' 米</strong>')+
  '<div class="gateCoords">地表　'+coords(entry)+'</div><div class="gateActions"><button data-guide="entry">看'+g.kind+'</button><button data-guide="both">同屏对照</button><button data-guide="target">看'+(isChest(p)?'宝箱':'目标')+'</button></div>'+
  '<small>'+(cross?'深穴按地表位置投影到地底。连线仅示水平距离，未核实地下通路。':g.reference?'附近入口供地形对照，尚未确认宝箱位于其中。':'按水平距离排序，虚线仅作方位参考。')+'</small></div>'
}
function guideLegend(){
 const g=activeGuide(),entry=g.entries[entryIndex],cross=entry.l!==selected.l
 return '<span class="mint">'+MapSymbols.glyph(gateSymbol(g))+g.kind+(cross&&layer!==entry.l?'投影':'')+'</span><span>'+MapSymbols.glyph(MapSymbols.gear(selected.k))+(isChest(selected)?'宝箱':'目标')+(layer!==selected.l?'投影':'')+'</span>'+
  '<button data-guide="both">同屏 · '+distanceTo(entry,selected)+' 米</button>'
}
function focusGuide(mode){
 const guide=activeGuide()
 if(!guide)return
 const p=guide.entries[entryIndex],q=selected
 relief.selectPlane(mode==='entry'?p.l:q.l)
 updateMap()
 if(mode==='both'){
  const spanX=Math.max(1,Math.abs(p.x-q.x)),spanY=Math.max(1,Math.abs(p.y-q.y))
  const scale=Math.min(6,Math.max(130,w-206)/spanX,Math.max(80,h-238)/spanY)
  flyTo((p.x+q.x)/2,(p.y+q.y)/2,scale)
 }else{
  const t=mode==='entry'?p:q
  flyTo(t.x,t.y,Math.max(k,2),false,false,t.h)
 }
}
$('record').addEventListener('change',e=>{
 if(e.target.id!=='gateChoice'||!activeGuide())return
 entryIndex=Number(e.target.value)
 detail(true);focusGuide('both')
 $('gateChoice').focus({preventScroll:true})
})
document.addEventListener('click',e=>{
 const mode=clicked(e,'guide')
 if(mode&&activeGuide()){focusGuide(mode);if(mobile())panel('fold')}
})
function gateSymbol(g){return g.kind==='深穴'?'chasm':g.kind==='井口'?'well':'cave'}
function drawGuide(taken){
 const g=activeGuide(),overlay=$('guidePins')
 overlay.hidden=!g||exploring||trail.open&&!trail.pins||!['ground',selected.l].includes(layer)
 if(overlay.hidden)return
 const p=g.entries[entryIndex],q=selected,[x,y]=screen(p),[u,v]=screen(q)
 const real=layer===p.l,project=layer!==q.l
 const line=(x,y,u,v,dotted)=>{
  ctx.save();ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v)
  ctx.strokeStyle='#0e1f26cc';ctx.lineWidth=4;ctx.stroke()
  if(dotted)ctx.setLineDash([6,5])
  ctx.strokeStyle='#80f7ee';ctx.lineWidth=2;ctx.stroke();ctx.restore()
 }
 line(x,y,u,v,true)
 let ax=x,ay=y
 // Keep two distinct hit targets even when a shaft is directly above a chest.
 if(Math.hypot(x-u,y-v)<68){
  ax=x+(x>w/2?-68:68);ay=y+22
  line(x,y,ax,ay,false)
 }
 const pin=(id,px,py,label,projected)=>{
  const button=$(id)
  button.hidden=px<0||py<0||px>w||py>h
  if(button.hidden)return
  button.style.left=px+'px';button.style.top=py+'px'
  const key=id==='entrancePin'?gateSymbol(g):MapSymbols.gear(q.k)
  if(button.dataset.symbol!==key){
   button.dataset.symbol=key
   button.innerHTML=MapSymbols.glyph(key)
  }
  button.classList.toggle('projected',projected)
  button.title=label;button.setAttribute('aria-label',label)
  textAt(label,px,py+33,13,id==='entrancePin'?'#94fff0':'#ffe19d')
  taken.push([px-70,py-20,px+70,py+48])
 }
 const gateLabel=g.kind==='洞口'&&g.entries.length>1?p.name.split(' · ').at(-1):g.kind
 pin('entrancePin',ax,ay,gateLabel+(real?'':'投影'),!real)
 if(project)pin('projectionPin',u,v,'地底宝箱投影',true)
 else $('projectionPin').hidden=true
}
