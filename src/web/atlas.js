'use strict'
const $=id=>document.getElementById(id), all=(s,e=document)=>[...e.querySelectorAll(s)], esc=s=>String(s??'').replace(/[<>&"']/g,x=>({'<':'&lt;','>':'&gt;','&':'&amp;','"':'&quot;',"'":'&#39;'}[x]))
const read=id=>{let el=$(id),d=JSON.parse(el.textContent);el.remove();return d}
const items=read('dataset'),land=read('land'),tiles=read('tiles'),byId=new Map(items.map(a=>[a.id,a]))
const changelog=read('changelog')
const paths={
 voice:'M2 10v4m4-8v12m4-15v18m4-14v10m4-12v14m4-9v4',
 captions:'M3 5h18v14H3zM10 10H7v4h3m7-4h-3v4h3',
 daylight:'M12 2v2M4 12H2M22 12h-2M5 5l1.6 1.6M19 5l-1.6 1.6M7 13a5 5 0 1 1 10 0M2 16h20M6 20h12',
 mountains:'M2 19L10 5L14 12L17 8L23 19ZM7 11L10 13L13 10M14 12L18 19',
 panRelief:'M3 12H21M12 3V21M6 9L3 12L6 15M18 9L21 12L18 15M9 6L12 3L15 6M9 18L12 21L15 18',
 tuneRelief:'M3 6H11M15 6H21M3 12H6M10 12H21M3 18H14M18 18H21M11 4H15V8H11ZM6 10H10V14H6ZM14 16H18V20H14Z',
 stop:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0ZM9 9h6v6H9Z',
 phone:'M7 2h10a2 2 0 0 1 2 2v16a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2ZM10 5h4m-3 14h2',
 compass:'M22 12a10 10 0 1 1-20 0 10 10 0 0 1 20 0ZM16.8 7.2l-3 6.6-6.6 3 3-6.6 6.6-3Z',
 radar:'M19 5a10 10 0 1 0 3 7M15 7a6 6 0 1 0 3 5M12 12l9-9M13 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0',
 topmost:'M8 3h8M9 3v6l-4 5h14l-4-5V3M12 14v7',
 mini:'M3 4h18v16H3zM11 11h8v7h-8z',
 expand:'M3 9V3h6m6 0h6v6m0 6v6h-6M9 21H3v-6M3 3l6 6m6 6 6 6',
 move:'M12 2v20M2 12h20M9 5l3-3 3 3M5 9l-3 3 3 3M9 19l3 3 3-3M19 9l3 3-3 3',
 grip:'M19 10l-9 9m9-3-3 3',
 window:'M2 4h20v14H2zM8 21h8m-4-3v3M2 8h20',
 motion:'M3 7h7M2 12h5m-4 5h7m1-5a5 5 0 1 0 10 0 5 5 0 0 0-10 0',
 keyboard:'M2 5h20v14H2zM5 9h.1M8 9h.1M11 9h.1M14 9h.1M17 9h1M5 12h1M9 12h1M13 12h1M17 12h1M8 15h8',
 ruler:'M3 16 16 3l5 5L8 21Zm5-5 3 3m0-6 2 2m1-5 3 3M5 14l2 2',
 itinerary:'M6 19h11a4 4 0 0 0 0-8H7a3 3 0 0 1 0-6h9M4 17a2 2 0 1 0 0 4 2 2 0 1 0 0-4ZM16 2l4 3-4 3',
 grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
 outfit:'M8 3a4 4 0 0 0 8 0l6 4-3 5-2-1v10H7V11l-2 1-3-5Z',
 cave:'M2 20 6 7l6-4 6 4 4 13H2ZM8 20l1-6 3-3 3 3 1 6',
 dye:'M12 2C10 6 5 10 5 14a7 7 0 0 0 14 0c0-4-5-8-7-12ZM8 14c0 2 1 3 3 4',
 enhance:'M5 18l7-6 7 6M5 11l7-6 7 6',
 settings:'M9.6 2h4.8l.6 2.7 1.7 1 2.6-.8 2.4 4.2-2 1.9v2l2 1.9-2.4 4.2-2.6-.8-1.7 1-.6 2.7H9.6L9 19.3l-1.7-1-2.6.8-2.4-4.2 2-1.9v-2l-2-1.9 2.4-4.2 2.6.8 1.7-1ZM15.6 12a3.6 3.6 0 1 1-7.2 0 3.6 3.6 0 1 1 7.2 0Z',
 save:'M4 3h12l5 5v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 1-2M8 3v6h8V3M7 21v-7h10v7',
 folder:'M2 7V5q0-1 2-1h6l2 3h8q2 0 2 2v9q0 2-2 2H4q-2 0-2-2ZM2 10h20',
 file:'M6 2h8l5 5v13q0 2-2 2H6q-2 0-2-2V4q0-2 2-2ZM13 2v6h6M8 13h7M8 17h5',
 lock:'M5 10h14v11H5zM8 10V7a4 4 0 0 1 8 0v3M12 14v3',
 download:'M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5',
 upload:'M12 15V3m-5 5 5-5 5 5M4 15v5h16v-5',
 palette:'M12 2a10 10 0 1 0 0 20c1.6 0 2.2-1.5 1.6-2.6-.9-1.8.1-3.5 2.2-3.5H18c2.6 0 4-2.1 4-4.8C22 6.1 17.6 2 12 2ZM6.8 12a.7.7 0 1 1-1.4 0 .7.7 0 1 1 1.4 0Zm2.8-4.6a.7.7 0 1 1-1.4 0 .7.7 0 1 1 1.4 0Zm5.3-.7a.7.7 0 1 1-1.4 0 .7.7 0 1 1 1.4 0Zm3.7 3.7a.7.7 0 1 1-1.4 0 .7.7 0 1 1 1.4 0Z',
 trash:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
 stack:'M2 7l10-5 10 5-10 5ZM2 12l10 5 10-5M2 17l10 5 10-5',
 book:'M12 6Q7 2 2 4v15q5-2 10 2 5-4 10-2V4q-5-2-10 2v15',
 route:'M8 18a3 3 0 1 1-6 0 3 3 0 0 1 6 0Zm0 0h9a3 3 0 0 0 0-6H7a3 3 0 1 1 0-6h9m6 0a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z',
 play:'M6 4l13 8-13 8Z',pause:'M7 5v14m10-14v14',end:'M5 5l10 7-10 7ZM19 5v14',
 player:'M12 2v4m0 12v4M2 12h4m12 0h4M19 12a7 7 0 1 1-14 0 7 7 0 1 1 14 0ZM14 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
 bell:'M5 16h14l-1.5-3V9a5.5 5.5 0 0 0-11 0v4L5 16Zm5 3a2.3 2.3 0 0 0 4 0M12 2v1',
 help:'M22 12A10 10 0 1 1 2 12A10 10 0 1 1 22 12 M9 9a3 3 0 1 1 4.3 2.7Q12 12.3 12 14M12 17v.3',
 x:'M6 6l12 12M18 6L6 18',search:'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0M16 16l5.5 5.5',
 star:'M12 2l3.1 6.5 7 1-5.1 5 1.2 7-6.2-3.3-6.2 3.3 1.2-7-5.1-5 7-1Z',
 filter:'M3 5h18l-7 8v5l-4 2v-7Z',down:'m6 9 6 6 6-6',right:'m9 5 7 7-7 7',left:'m15 5-7 7 7 7',reset:'M3.5 10A8.5 8.5 0 1 1 5 17M3 4v6h6',
 collect:'M5 3h14v18l-7-4-7 4ZM9 10l2 2 4-5',
 sky:'M6.5 18a4.5 4.5 0 0 1-.4-9A6 6 0 0 1 18 10a4 4 0 1 1 0 8Z',
 ground:'M1 19 9 5l8 14Zm12-8 3-4 7 12h-6M6 11l3 2 3-2',
 depths:'M2 6l10 7L22 6M3 12l9 7 9-7M12 3l2.8 3L12 9 9.2 6Z',
 pin:'M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0ZM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
 labels:'M4 19 10 5h2l6 14M6 15h10M16 5h5m-3 4h3',
 fit:'M3 9V3h6M15 3h6v6M21 15v6h-6M9 21H3v-6M10 12h4m-2-2v4',
 plus:'M5 12h14M12 5v14',minus:'M5 12h14',check:'m4 12 5 5L20 6',
 chest:'M2 11V8a3 3 0 0 1 3-3h14a3 3 0 0 1 3 3v3H2ZM3 11v8h18v-8M7 5v6M17 5v6M10 11v3h4v-3M7 15v4M17 15v4',
 shop:'M3 10 5 4h14l2 6c0 3-4 4-6 1-1.5 2.8-4.5 2.8-6 0-2 3-6 2-6-1ZM5 13v7h14v-7M10 20v-5h4v5',
 quest:'m12 2 9 10-9 10-9-10zM12 8v4m0 3v.2',
 copy:'M8 8h12v13H8ZM4 16H3V3h12v1',
 list:'M8 5h13M8 12h13M8 19h13M3 5h.5M3 12h.5M3 19h.5',
 map:'M2 5l7-3 6 3 7-3v17l-7 3-6-3-7 3ZM9 2v17M15 5v17'
}
const ico=s=>'<svg aria-hidden="true" class="ico '+(s==='star'?'star':'')+'" viewBox="0 0 24 24"><path d="'+paths[s]+'"/></svg>'
all('[data-icon]').forEach(n=>n.insertAdjacentHTML('afterbegin',ico(n.dataset.icon)))
const layers={sky:'天空',ground:'地表',depths:'地底'},slots=['全部','头饰','上衣','下装','特殊']
const fmt=n=>(Math.round(n)<0?'-':'')+Math.abs(Math.round(n)).toString().padStart(4,'0')
const coords=p=>[fmt(p.x),fmt(p.y),...(p.h==null?[]:[fmt(p.h)])].join(', ')
const searchFold=v=>String(v||'').normalize('NFKC').toLowerCase().replace(/[ぁ-ゖ]/g,c=>String.fromCharCode(c.charCodeAt(0)+96))
const norm=v=>searchFold(v).replace(/[\s·・_.，,―—\-()（）]/g,'')
const token=location.hash.slice(1)||sessionStorage.getItem('atlas-session')||''
if(location.hash){
 sessionStorage.setItem('atlas-session',token)
 history.replaceState(null,'','/')
}
const auth={'X-Atlas-Session':token}
async function request(path,data,signal){
 const res=await fetch(path,{method:'POST',signal,headers:{...auth,'Content-Type':'application/json'},body:JSON.stringify(data)})
 const value=await res.json()
 if(!res.ok||value.error)throw Error(value.error||'操作失败，请稍后重试。')
 return value
}
// The local, tiny app-data file must be committed even if the window closes next.
function prefs(value,path='/prefs'){
 const req=new XMLHttpRequest()
 req.open(value?'POST':'GET',path,false)
 req.setRequestHeader('X-Atlas-Session',token)
 if(value)req.setRequestHeader('Content-Type','application/json')
 req.send(value?JSON.stringify(value):null)
 if(req.status!==200)throw Error('prefs')
 return JSON.parse(req.responseText)
}
try{languageUI.use(prefs(null,'/language').language)}catch{languageUI.use('zh-CN')}
function searchNames(value){
 const input=String(value??'')
 return input+'|'+languageUI.english(input)+'|'+input.split('|').map(languageUI.japanese).join('|')
}
let found=new Set(),stars=new Set(),labels=true,canSave=true
function validIds(ar){return new Set(ar.filter(id=>byId.has(id)&&byId.get(id).status!=='addon'))}
try{const s=prefs();found=validIds(s.found||[]);stars=validIds(s.stars||[]);labels=s.labels!==false}catch{canSave=false}
function snapshot(){return {atlas:'ZGW-1.1.0',found:[...found],stars:[...stars],labels}}
function save(){try{prefs({...snapshot(),found:[...manualMarks()]});canSave=true}catch{canSave=false;notify('本地记录未保存，请导出进度。')}}
let noteTimer
function notify(msg){
 clearTimeout(noteTimer);$('toast').hidden=true
 const note=$('modal').open&&$('settingsNotice')||$('toast')
 note.textContent=msg;note.hidden=false
 noteTimer=setTimeout(()=>{note.hidden=true},2700)
}
const mobile=()=>matchMedia('(max-width:780px)').matches
function panel(mode){
 const narrow=mobile()
 for(const state of ['fold','full'])$('side').classList.toggle(state,narrow&&mode===state)
 if(narrow)requestAnimationFrame(resize)
 else if(mode==='full')sidebar.reveal()
}
function flip(el,on){el.setAttribute('aria-pressed',String(on));el.classList.toggle('active',on)}
const clicked=(e,attr)=>e.target.closest('[data-'+attr+']')?.dataset[attr]
const isChest=p=>p&&p.k.includes('宝箱')
const ZGW=a=>a.status==='zgw'
const scopes=[
 ['all','获取细分',()=>true],
 ['shop','商店购买',a=>a.via==='商店'],
 ['trade','魔人像兑换',a=>a.via==='魔人像兑换'],
 ['koltin','柯尔天兑换',a=>a.via==='柯尔天兑换'],
 ['quest','任务与挑战',a=>['任务','挑战'].includes(a.via)],
 ['npc','对话领取',a=>a.via==='对话'],
 ['draw','抽卡专属',a=>a.via==='外部抽卡'],
 ['modbox','特制宝箱',a=>ZGW(a)&&boxed(a)],
 ['swap','原版替换',a=>!!a.base],
 ['addon','额外服装',a=>a.status==='addon'],
 ['extras','变体与剧情',a=>a.status==='other']]
const libs={all:'全部',base:'原版',zgw:'ZGW'}
const routeNames={box:'宝箱',other:'非宝箱',all:'全部方式'}
const inLib=(a,lib)=>lib==='all'?a.status==='base'||ZGW(a):a.status===lib
const boxed=a=>!!isChest(a.points[0])
const inRoute=(a,r)=>r==='all'||(r==='box')===boxed(a)
const routeTitle=a=>'<strong class="rowTitle"><span>'+esc(displayGear(a).name)+'</span><em class="'+(boxed(a)?'chestTag':'viaTag')+'">'+esc(a.via)+'</em></strong>'
const named=a=>a.base?'原版':ZGW(a)?'ZGW 新增':'附录'
const detailText=a=>a.status==='other'?named(a):named(a)+' · '+(boxed(a)?'宝箱获取':'非宝箱获取')
const variantOf=id=>id.replace(/_B$/,'').replace(/^Armor_1152_Head$/,'Armor_001_Head')
const hasMark=(a,set=found)=>set.has(a.id)||!!a.base&&a.copies.some(k=>set.has(k))
const count=(ar,set=found)=>ar.filter(a=>hasMark(a,set)).length
const baseItems=items.filter(i=>i.base),zgwItems=items.filter(ZGW),wearable=items.filter(i=>inLib(i,'all'))
for(const a of baseItems){
 a.current={name:a.name,image:a.image,en:a.en,set:a.set,group:a.group,defense:a.defense,power:a.power,bonus:a.bonus}
 Object.assign(a,a.base)
 a.copies=items.filter(v=>v.status==='other'&&variantOf(v.id)===a.id).map(v=>v.id)
}
for(const a of items){
 a.text=norm(searchNames([a.name,a.alias,a.en,a.id,a.code,a.set,a.power,a.bonus,a.scene,a.pool,a.slot,a.note,a.via,a.current?.name,a.current?.set,a.current?.en,a.current?.power,
  ...a.points.map(p=>[p.k,p.t,layers[p.l],p.near[2],coords(p)].join(' '))].join('|')))
}
let layer='ground',slot='全部',onlyHere=false,favs=false,chosen=null,selected=null,custom=null,historyStack=[],visible=[],source='all',scrollAt=0,lastId=null
let exploring=false
let library='all',route='all',hoverId=null,query='',lastCamera=null
const scopeLabel=s=>scopes.find(t=>t[0]===s)[1]
const matches=(a,s=source)=>s==='extras'?a.status==='other':inShelf(a,s)&&inRoute(a,route)&&scopes.find(t=>t[0]===s)[2](a)
const getPoints=a=>{
 if(a.status==='addon')return []
 if(a.via==='魔人像兑换')return a.points.filter(p=>p.k==='魔人像兑换')
 if(a.via==='商店')return a.points.filter(p=>p.k==='商店'&&!p.t.includes('萨格诺'))
 return a.points.slice(0,1)
}
function rebuildScopes(){
 const area=items.filter(i=>inShelf(i,source))
 updateSpecial()
 const options=scopes.map(([id,title,pred])=>{
  const n=(id==='extras'||specials.includes(id)?items:items.filter(i=>inLib(i,library))).filter(pred).length
  return id==='all'?'<option value="all">获取细分</option>':n?'<option value="'+id+'">'+title+' · '+n+'</option>':''
 }).join('')
 if($('source').innerHTML!==options)$('source').innerHTML=options
 $('source').value=source
 const parts=slots.filter(s=>s!=='特殊'||source==='extras').map(s=>'<option value="'+s+'">'+(s==='全部'?'全部部位':s)+'</option>').join('')
 if($('slots').innerHTML!==parts)$('slots').innerHTML=parts
 $('slots').value=slot
 all('#shelf button').forEach(n=>flip(n,source!=='extras'&&n.dataset.lib===library))
 all('#routes button').forEach(n=>flip(n,source!=='extras'&&n.dataset.route===route))
 const n=area.filter(boxed).length
 $('boxCount').textContent=n;$('otherCount').textContent=area.length-n
}
function sub(a,p){
 if(a.status==='addon')return '<b class="addon">未安装</b>ZGW Wardrobe'
 if(p)return '<b class="'+p.l+'">'+layers[p.l]+'</b>'+esc(p.t)
 if(a.method==='gacha')return '<b>外部抽卡</b>'+esc(a.pool)
 return esc(({initial:'初始装备',story:'剧情专用',hidden:'暂无获取记录',variant:'头饰外观变体',composite:'随主体装备获得'})[a.method]||'无独立点位')
}
function thumb(a,view=displayGear(a)){return '<span class="thumb"><img alt="" src="'+view.image+'" draggable="false" decoding="async" loading="lazy">'+(hasMark(a)?'<i>'+ico('check')+'</i>':'')+'</span>'}
function smallItem(a,point=null){
 return '<button class="smallItem '+(chosen===a?'current':'')+'" data-go="'+a.id+'" data-pt="'+a.points.indexOf(point)+'">'+thumb(a)+'<span class="copy">'+(a.status==='addon'?'<strong>'+esc(a.name)+'</strong>':routeTitle(a))+'<small>'+sub(a,point||a.points[0])+'</small></span>'+ico('right')+'</button>'
}
const starBtn=a=>'<button class="ic fav '+(stars.has(a.id)?'active':'')+'" data-star="'+a.id+'" aria-pressed="'+stars.has(a.id)+'" title="'+(stars.has(a.id)?'取消收藏':'收藏')+'" aria-label="收藏'+esc(a.name)+'">'+ico('star')+'</button>'
function nearDistance(p){return Math.hypot(p.x-custom.x,p.y-custom.y)}
function localPoints(a){return getPoints(a).filter(p=>p.l===layer).sort((a,b)=>nearDistance(a)-nearDistance(b))}
function itemRow(a){
 const pts=getPoints(a),p=custom?localPoints(a)[0]:pts.find(q=>q.l===layer)||pts[0]
 const desc=custom&&p?'<b>'+Math.round(nearDistance(p))+' 米</b>'+esc(p.t):sub(a,p)
 return '<div class="item" data-row="'+a.id+'"><button class="open" data-go="'+a.id+'" data-pt="'+a.points.indexOf(p)+'" title="'+esc(displayGear(a).name+' · '+a.id)+'">'+thumb(a)+'<span class="copy">'+routeTitle(a)+'<small>'+desc+'</small></span></button>'+(a.status==='addon'?'':starBtn(a))+'</div>'
}
function updateTotal(){
 if(source==='addon'){
  $('total').textContent='6 件';$('scopeLabel').textContent='扩展对照 · 不计入进度'
  $('progress').firstElementChild.style.width='0%';return
 }
 const ar=items.filter(a=>matches(a))
 const num=count(ar)
 $('total').textContent=num+' / '+ar.length
 $('progress').firstElementChild.style.width=(100*num/Math.max(1,ar.length))+'%'
 $('scopeLabel').textContent=source==='extras'?'附录记录':libs[library]+' · '+(source!=='all'?scopeLabel(source):route==='all'?'收集进度':routeNames[route])
}
function resetFilters(s='all',clear=true){
 library='all';source=s;route='all';slot='全部';$('state').value='all';favs=onlyHere=false
 if(clear)$('search').value=''
}
function updateList(scroll=true,auto=false){
 const typed=$('search').value.trim(),q=norm(typed),terms=typed.split(/\s+/).map(norm).filter(Boolean)
 const typo=q.includes('wdge01'),fix=t=>t.replaceAll('wdge01','wdg001')
 const match=a=>{
  if(!q)return true
  const materials=a.materialText?.[shelfStyle()]||''
  const contains=t=>a.text.includes(fix(t))||materials.includes(fix(t))
  return contains(q)||terms.every(contains)
 }
 const st=$('state').value
 query=typed
 rebuildScopes()
 const baseFilter=a=>matches(a)&&(slot==='全部'||slot===a.slot)&&(!favs||stars.has(a.id))&&(st==='all'||hasMark(a)===(st==='done'))
 const exact=q&&items.find(a=>norm(a.id)===fix(q))
 const searchResult=exact?[exact]:items.filter(match)
 const rows=searchResult.filter(baseFilter)
 visible=rows.filter(a=>(!onlyHere&&!custom)||getPoints(a).some(p=>p.l===layer))
 if(custom)visible.sort((a,b)=>nearDistance(localPoints(a)[0])-nearDistance(localPoints(b)[0]))
 const addon=q&&source!=='addon'?items.filter(a=>a.status==='addon'&&match(a)):[]
 $('slash').hidden=!!typed;$('erase').hidden=!typed
 $('here').hidden=!!custom
 flip($('stars'),favs);flip($('here'),onlyHere)
 $('summary').innerHTML='<b>'+visible.length+'</b>'+(source==='extras'?'条记录':'件服装')+(custom?' · 按本层距离排序':'')
 let notice=scopeNotice()
 const otherHits=searchResult.filter(a=>inLib(a,'all'))
 if(!rows.length&&otherHits.length&&q)notice+='<div class="callout">其他筛选范围有 '+otherHits.length+' 件匹配。 <button data-action="expand">查看全部</button></div>'
 else if(!rows.length&&q&&source!=='extras'&&searchResult.some(a=>a.status==='other'))notice+='<div class="callout">在变体与剧情记录中找到结果。 <button data-action="appendix">查看附录</button></div>'
 if(source==='extras')notice+='<div class="callout">外观变体、初始和剧情部件只供核对，不计入 312 件收集目标。</div>'
 if(!visible.length&&rows.length&&custom)notice+='<div class="empty">本层附近没有符合条件的服装。<button data-action="unpin">退出坐标定位</button></div>'
 if(addon.length)notice+='<div class="callout"><b class="gold">需要另装 ZGW Wardrobe</b><br>'+(typo?'相近编号为 Wdg001。':'')+'本机未安装，以下仅供对照。'+addon.map(a=>smallItem(a)).join('')+'</div>'
 if(!visible.length&&!addon.length&&!notice.includes('data-action='))notice+='<div class="empty">'+(onlyHere&&rows.length?'本层没有符合条件的点位。':favs?'还没有符合条件的收藏。':q?'没有找到这件服装，请检查名称或 ID。':'当前筛选没有结果。')+'<button data-action="'+(onlyHere?'layers':'reset')+'">'+(onlyHere?'查看所有图层':'重置筛选')+'</button></div>'
 const list=$('list'),old=list.scrollTop
 list.innerHTML=notice+renderCatalogue()
 navState.filterState=st
 if(navState.tab==='route')renderNav()
 list.scrollTop=scroll?0:old
 updateTotal()
 if(auto&&!chosen&&!custom&&q&&visible.length&&!onlyHere&&source!=='addon'){
  const hits=visible.flatMap(a=>getPoints(a))
  if(hits.length){
   if(!hits.some(p=>p.l===layer))relief.selectPlane(hits[0].l)
   frame(hits.filter(p=>p.l===layer))
  }
 }
 updateMap()
}
function collect(a){
 if(isLinked())return
 const had=hasMark(a)
 if(had){found.delete(a.id);for(const key of a.copies||[])found.delete(key)}else found.add(a.id)
 notify(had?'已撤销收集记录':'已收集 · '+a.name)
 save();updateList(false);detail(true)
}
function favorite(a){
 if(stars.has(a.id))stars.delete(a.id);else stars.add(a.id)
 save();updateList(false)
 all('[data-star="'+a.id+'"]').forEach(n=>{flip(n,stars.has(a.id));n.title=stars.has(a.id)?'取消收藏':'收藏'})
}
function back(allSteps=false){
 navState.link=null
 closePop()
 if(historyStack.length&&!allSteps){
  const old=historyStack.pop()
  chosen=old.a;selected=old.p;detailStyle=old.style;entryIndex=old.entry||0;detail();$('details').scrollTop=old.scroll
  moveToPoint(selected);return
 }
 chosen=null;selected=null;historyStack=[];$('record').hidden=true;$('browser').hidden=false
 if(lastCamera){
  const old=lastCamera
  relief.selectPlane(old.layer);custom=old.custom;lastCamera=null
  flyTo(old.cx,old.cy,old.k,old.forceFit)
 }
 updateList(false);$('list').scrollTop=scrollAt
 const n=$('list').querySelector('[data-go="'+lastId+'"]')
 if(n)n.focus({preventScroll:true})
 panel('');updateMap()
}
function openItem(a,p,fromRecord=false){
 if(forge.open)closeForge()
 if(!a)return
 sidebar.reveal()
 navState.link=null
 if(trail.open)toggleTrail(false)
 if(exploring)exploreMode(false)
 if(!chosen){scrollAt=$('list').scrollTop;lastId=a.id;lastCamera={layer,cx,cy,k,forceFit,custom}}
 else if(fromRecord&&a!==chosen){historyStack.push({a:chosen,p:selected,style:detailStyle,entry:entryIndex,scroll:$('details').scrollTop})}
 else if(!fromRecord)historyStack=[]
 detailStyle=a.base&&((fromRecord&&detailStyle==='base')||(!fromRecord&&library==='base'))?'base':'zgw'
 entryIndex=0
 closePop();custom=null;hoverId=null;chosen=a
 selected=a.status==='addon'?null:p||a.points[0]||null
 $('browser').hidden=true;$('record').hidden=false;panel('');detail();moveToPoint(selected);$('back').focus({preventScroll:true})
}
function direction(p){
 const [x,y,n]=p.near,dx=p.x-x,dy=p.y-y,d=Math.round(Math.hypot(dx,dy)),dir=['北','东北','东','东南','南','西南','西','西北'][(Math.round(Math.atan2(dx,dy)*4/Math.PI)+8)%8]
 return esc(n)+(d<10?'附近':' · '+dir+'约 '+d+' 米')
}
function locationButton(p,index){
 const first=selected===p
 return '<button class="where '+(first?'current':'')+'" data-point="'+index+'"><div class="spread"><strong>'+esc(p.t)+'</strong><small>'+esc(p.k)+'</small></div><div class="xy"><small>'+layers[p.l]+(p.rough?'附近':'')+'</small>'+coords(p)+'</div><div class="hint">'+(p.price?esc(p.price)+' · ':'')+direction(p)+'</div></button>'
}
function detail(keep=false){
 const a=chosen,p=selected,addon=a.status==='addon',done=hasMark(a),sc=$('details')?.scrollTop||0
 const view=displayGear(a,detailStyle),siblings=membersOf(a,detailStyle)
 let html='<div class="backbar"><button id="back">'+ico('left')+(historyStack.length?'上一件':'服装列表')+'</button>'+(historyStack.length?'<button data-action="list">返回列表</button>':'')+(addon?'':starBtn(a))+'</div><div class="details" id="details"><div class="identity">'+thumb(a,view)+'<div><small>'+esc(a.slot)+' · '+(addon?'ZGW Wardrobe':a.base&&detailStyle==='zgw'?'ZGW 替换 · '+(boxed(a)?'宝箱获取':'非宝箱获取'):detailText(a))+'</small><h2>'+esc(view.name)+'</h2><button data-copy="'+a.id+'" title="复制物品 ID">'+a.id+ico('copy')+'</button></div></div>'
 if(addon){
  html+='<div class="callout"><b class="gold">当前未安装</b><p>这件服装属于额外模组 ZGW Wardrobe，在本机的极乐之泪中找不到。扩展包的记录指向监视堡垒，参考坐标为 '+coords(a.points[0])+'。不会在本机地图上标点。</p></div>'
 }else{
  html+='<div class="ctrls">'+(isLinked()?linkedBadge(a):'<button class="ts-button '+(done?'active':'')+'" data-action="found">'+ico('check')+(done?'已收集 · 撤销':'标为已收集')+'</button>')+(p?'<button class="border" data-action="recenter">'+ico('pin')+'重新定位</button>':'')+'</div>'
  html+=gearControls(a)
  if(p){
   html+='<section class="section"><div class="spread"><h3>获取位置</h3><button class="link" data-copy="'+coords(p)+'">'+ico('copy')+'复制坐标</button></div>'+locationButton(p,a.points.indexOf(p))
   html+=guideStartButton('gear')+planControl(a,p)+guideControls(a,p)+travelCard(p,a)
   if(p.rough)html+='<p class="muted">标记为任务相关区域，具体位置随进度变化。</p>'
   if(p.k==='商店')html+='<p>库存与售价以游戏进度为准，部分服装需先取得才能回购。</p>'
   if(a.note)html+='<p>'+esc(a.note)+'</p>'
   if(a.danger&&isChest(p))html+='<p class="warn">'+esc(a.danger)+'</p>'
   html+='</section>'
  }else{
   html+='<section class="section"><h3>无独立地图点</h3>'+(a.note?'<p>'+esc(a.note)+'</p>':'')+(a.related?smallItem(byId.get(a.related)):'')+'</section>'
  }
 }
 if(siblings.length>1){
  html+='<section class="section setDetail">'+setRow(siblings,view.set||'同套服装',detailStyle,true)+'</section>'
 }
 if(!addon&&(a.points.length>1||a.pool)){
  html+='<section class="section"><h3>'+(p?'其他获取方式':'外部抽卡记录')+'</h3>'+a.points.map((pt,i)=>p===pt?'':locationButton(pt,i)).join('')
  if(a.points.some(t=>t.k==='商店')&&p?.k!=='商店')html+='<p>商店记录含回购，部分商品需要先解锁。</p>'
  if(a.pool)html+='<p>「海拉鲁衣柜」卡池 · '+esc(a.pool)+'<br><small>外部工具目录记录，无法在游戏地图上直接抽取。本页不检查抽卡工具是否安装。</small></p>'
  html+='</section>'
 }
 html+='<section class="section"><h3>'+(a.base&&detailStyle==='base'?'原版装备资料':'装备资料')+'</h3>'
 for(const [key,val] of [['基础防御',gearBook[a.id]?.[detailStyle]?.defense??view.defense],['单件效果',view.power],['套装效果',view.bonus],['原版名称',a.base&&view.name!==a.base.name?a.base.name:''],['英文名称',view.en],['宝箱编号',a.code]])if(val||val===0)html+='<div class="statline"><span>'+key+'</span><b>'+esc(val)+'</b></div>'
 $('record').innerHTML=html+'</section></div>'
 $('back').insertAdjacentHTML('afterend','<button id="bigMap" class="link">'+ico('map')+'地图</button>')
 $('bigMap').onclick=()=>panel('fold')
 if(keep)$('details').scrollTop=sc
 $('back').onclick=()=>back()
}
const mapTypeface=getComputedStyle(document.documentElement).getPropertyValue('--font').trim()
const cv=$('terrain'),ctx=cv.getContext('2d',{alpha:true})
let w=0,h=0,dpr=1,cx=0,cy=0,k=0,dirty=0,tileCache=new Map(),groups=[],pins=[],lastSignature='',forceFit=true,failedTiles=0
const clamp=(v,a,b)=>Math.min(Math.max(v,a),b)
const screen=p=>relief.active?relief.screenPoint(p):[w/2+(p.x-cx)*k,h/2+(cy-p.y)*k]
const world=(x,y)=>relief.active?relief.worldPoint(x,y):({x:cx+(x-w/2)/k,y:cy-(y-h/2)/k})
const panAnchor=(x,y)=>relief.active?relief.panPoint(x,y):world(x,y)
function panView(dx,dy){
 placeAt(panAnchor(w/2,h/2),w/2+dx,h/2+dy)
}
function placeAt(p,x,y){
 if(relief.active){relief.centerAt(p,x,y);return}
 cx=p.x-(x-w/2)/k;cy=p.y+(y-h/2)/k
}
const minK=()=>relief.spatial?relief.fitScale():$('trailPanel').hidden?
 (mobile()?Math.max(.019,Math.min((w-40)/9950,(h-136)/7850)):Math.min((w-154)/9840,(h-142)/7890)):
 Math.max(.016,Math.min((w-110)/10000,(h-310)/8000))
const reducedMotion=matchMedia('(prefers-reduced-motion: reduce)')
let flight=null,popAnchor=null
function flyTo(x,y,scale,overview=false,player=false,alt){
 relief.aim(x,y,alt)
 stopGlide()
 if(!player&&!trail.review)pauseFollow()
 const goal=clamp(scale,minK(),9),dx=x-cx,dy=y-cy
 const distance=Math.hypot(dx,dy)*Math.min(k,goal)/Math.max(1,Math.min(w,h))
 const logZoom=Math.log(goal/k)
 if(!motionEnabled('flight')||!k||(distance<.0001&&Math.abs(logZoom)<.001)){
  flight=null;cx=x;cy=y;k=goal;forceFit=overview;bounds();paint();return
 }
 // Ease to the new point from the current frame, even if another flight was interrupted.
 forceFit=false
 flight={x,y,goal,overview,player,x0:cx,y0:cy,k0:k,dx,dy,logZoom,progress:0,start:null,
  pull:Math.max(0,Math.log(distance/1.6)),duration:motionTime(Math.min(840,360+distance*240+Math.abs(logZoom)*95))}
 warmDestination(x,y,goal)
 paint()
}
function advanceFlight(now){
 const f=flight
 if(!f)return
 f.start??=now
 const t=Math.min(1,(now-f.start)/f.duration)
 if(t>=1||!motionEnabled('flight')){
  cx=f.x;cy=f.y;k=f.goal;forceFit=f.overview;flight=null;return
 }
 const u=t*t*(3-2*t)
 // Weight the pan by the changing world extent so the target stays in view while zooming.
 const q=Math.abs(f.logZoom)<.001?u:Math.expm1(-u*f.logZoom)/Math.expm1(-f.logZoom)
 k=f.k0*Math.exp(f.logZoom*u-f.pull*Math.sin(Math.PI*u)**2)
 f.progress=q
 cx=f.x0+f.dx*q;cy=f.y0+f.dy*q
}
function bounds(){
 k=clamp(k,minK(),9)
 if(relief.spatial){
  cx=clamp(cx,-5995,5995);cy=clamp(cy,-4995,4995)
  if(forceFit){cx=cy=0;k=minK()}
  return
 }
 const hx=Math.max(0,6000-w/2/k),hy=Math.max(0,5000-h/2/k)
 const offset=$('trailPanel').hidden?0:115/k
 cx=clamp(cx,-hx,hx);cy=clamp(cy,-hy-offset,hy+offset)
}
function fit(){relief.clearScope();stopGlide();flight=null;cx=cy=0;k=minK();forceFit=true;closePop();paint()}
function resize(){
 const nw=cv.clientWidth,nh=cv.clientHeight,ratio=Math.min(2,devicePixelRatio)
 if(!nw||!nh||nw===w&&nh===h&&ratio===dpr)return
 w=nw;h=nh;dpr=ratio;cv.width=Math.round(w*dpr);cv.height=Math.round(h*dpr)
 if(forceFit)k=minK()
 if(flight?.overview)flyTo(0,0,minK(),true)
 if(desk.mini)fitCompactTarget()
 if(!exploring||!popAnchor)closePop()
 paint()
}
function frame(pts,minZoom=0){
 if(!pts.length)return
 const xs=pts.map(p=>p.x),ys=pts.map(p=>p.y),x1=Math.min(...xs),x2=Math.max(...xs),y1=Math.min(...ys),y2=Math.max(...ys)
 const scale=relief.active?relief.frameScale(pts,(x1+x2)/2,(y1+y2)/2):Math.min(Math.max(w-150,160)/Math.max(1,x2-x1),Math.max(h-150,130)/Math.max(1,y2-y1),1.45)
 closePop();flyTo((x1+x2)/2,(y1+y2)/2,Math.max(scale,minZoom),false,false,pts.length===1?pts[0].h:undefined)
}
function moveToPoint(p){
 if(p){
  relief.selectPlane(p.l)
  if(activeGuide()){focusGuide('both');return}
  const distance=Math.hypot(p.near[0]-p.x,p.near[1]-p.y)
  flyTo(p.x,p.y,clamp(Math.min(w,h)*.38/Math.max(80,distance),.62,2.2),false,false,p.h)
 }else flight=null
 closePop();updateMap()
}
function zoom(c,x=w/2,y=h/2){
 const prev=glide?.type==='wheel'?glide.goal:k
 stopGlide()
 if((motion.point||motion.held)&&tracking.follow&&!motion.paused){x=w/2;y=h/2}
 flight=null
 const a=panAnchor(x,y)
 if(relief.active&&motionEnabled('wheel')){
  glide={type:'wheel',x,y,anchor:a,initial:k,goal:clamp(prev*c,minK(),9),time:performance.now()}
  closePop();paint();return
 }
 k=clamp(k*c,minK(),9)
 placeAt(a,x,y);forceFit=k===minK();closePop();paint()
}
const hdCache=new Map()
function cached(cache,key,url,limit,load=true){
 let img=cache.get(key)
 if(img){
  cache.delete(key)
 }else{
  if(!load||!url)return null
  img=new Image();img.decoding='async';img.onload=paint;img.onerror=()=>failedTiles++
  img.src=url
 }
 cache.set(key,img)
 if(cache.size>limit)cache.delete(cache.keys().next().value)
 return img.complete&&img.naturalWidth?img:null
}
function tile(z,tx,ty){
 const key=layer+'/'+z+'/'+tx+'_'+ty
 // Avoid queuing tiles from every intermediate zoom level while moving.
 return cached(tileCache,key,tiles[key],320,!flight||z===3||Math.abs(Math.log(k/flight.goal))<.24)
}
function wantHD(scale){
 // Each 600 px tile spans 200 m. Keep the visible set within the cache, including partial edges.
 return scale*dpr>=(layer==='sky' ? .6 : 1) &&
  (Math.ceil(w/(200*scale))+1)*(Math.ceil(h/(200*scale))+1)<=144
}
function hdTile(x,y,load){
 const url='/hd/'+layer+'/'+x+'_'+y+'.webp'
 return cached(hdCache,url,url,144,load)
}
function warmDestination(x,y,goal){
 if(relief.spatial||!wantHD(goal))return
 const col=Math.floor((x+6000)/200),row=Math.floor((5000-y)/200)
 for(let i=Math.max(0,col-1);i<=Math.min(59,col+1);i++)
  for(let j=Math.max(0,row-1);j<=Math.min(49,row+1);j++)hdTile(i,j,true)
}
function drawHD(a,px){
 if(!wantHD(k))return false
 const step=200*k,load=!flight||Math.hypot(cx-flight.x,cy-flight.y)*k<.28*Math.min(w,h)
 let center=false
 ctx.imageSmoothingQuality='high'
 for(let x=Math.max(0,Math.floor(-a[0]/step));x<60&&x*step+a[0]<w;x++){
  for(let y=Math.max(0,Math.floor(-a[1]/step));y<50&&y*step+a[1]<h;y++){
   const img=hdTile(x,y,load)
   if(!img)continue
   const l=px(a[0]+x*step),t=px(a[1]+y*step),r=px(a[0]+(x+1)*step),b=px(a[1]+(y+1)*step)
   ctx.drawImage(landscape.tile(img),l,t,r-l,b-t)
   if(l<=w/2&&t<=h/2&&r>w/2&&b>h/2)center=true
  }
 }
 return center
}
function ground(){
 ctx.fillStyle=layer==='sky'?'#445050':layer==='depths'?'#100f16':'#2c3c3e'
 ctx.fillRect(0,0,w,h)
 const a=screen({x:-6000,y:5000}),z=clamp(Math.ceil(Math.log2(k*dpr)+6),3,layer==='sky'?5:6),tw=256*2**(6-z),step=tw*k
 const px=v=>Math.round(v*dpr)/dpr
 ctx.save()
 ctx.beginPath();ctx.rect(...a,12000*k,10000*k);ctx.clip()
 for(let x=Math.max(0,Math.floor(-a[0]/step));x<Math.ceil(12000/tw)&&x*step+a[0]<w;x++){
  for(let y=Math.max(0,Math.floor(-a[1]/step));y<Math.ceil(10000/tw)&&y*step+a[1]<h;y++){
   const l=px(a[0]+x*step),t=px(a[1]+y*step),wd=px(a[0]+(x+1)*step)-l,ht=px(a[1]+(y+1)*step)-t
   for(let j=z;j>=3;j--){
    const f=2**(z-j),im=tile(j,Math.floor(x/f),Math.floor(y/f))
    if(!im)continue
    const size=256/f
    ctx.drawImage(im,x%f*size,y%f*size,size,size,l,t,wd,ht)
    break
   }
  }
 }
 $('hdBadge').hidden=!drawHD(a,px)
 landscape.lines(ctx)
 // Keep the overview tint for legibility, but show the original terrain contrast up close.
 ctx.globalAlpha=clamp(2-k*dpr,0,1)
 ctx.fillStyle=layer==='depths'?'#120e1e42':layer==='sky'?'#061e2c28':'#112e2422';ctx.fillRect(0,0,w,h)
 ctx.restore()
}
function updateMap(){
 pins=[]
 for(const a of visible){
  for(const p of getPoints(a)){
   if(p.l===layer&&a!==chosen)pins.push({a,p})
  }
 }
 if(selected&&selected.l===layer)pins.unshift({a:chosen,p:selected,focus:true})
 if(custom&&custom.l===layer)pins.unshift({a:null,p:custom,focus:true})
 all('#layers button').forEach(n=>flip(n,layer===n.dataset.layer))
 flip($('names'),labels)
 if(forgeMapActive()){refreshSitesLayer();return}
 if(exploring){worldRefresh();return}
 let desc=''
 if(custom)desc='<span>'+ico('pin')+coords(custom)+'</span><button data-aim="custom">导航</button><button data-action="unpin">清除</button>'
 else if(activeGuide())desc=guideLegend()
 else if(chosen&&!selected)desc='<span>此项无本机点位</span>'
 else if(selected&&selected.l!==layer)desc='<button data-action="recenter">返回'+layers[selected.l]+'目标</button>'
 else{
  let n=pins.filter(o=>isChest(o.p)).length,m=new Set(pins.filter(o=>!isChest(o.p)).map(o=>o.a?.id)).size
  if(n||m)desc='<span class="floorCount">'+layers[layer]+'</span>'
  if(n)desc+='<span>'+MapSymbols.glyph('chest')+'宝箱 '+n+'</span>'
  if(m)desc+='<span class="mint">'+MapSymbols.glyph('armor')+'非宝箱 '+m+'</span>'
  if(!n&&!m)desc='<span>本层暂无点位</span>'
  if(n>1&&!m)desc+='<span>数字表示附近件数</span>'
  if(!pins.length&&!chosen&&!custom&&visible.length&&visible.every(a=>!a.points.length))desc='<span>这些服装没有独立点位</span>'
 }
 $('legend').innerHTML=desc
 closePop();lastSignature='';paint()
}
function cluster(){
 let results=[]
 for(const o of pins){
  if(!o.focus&&!relief.inScope(o.p))continue
  if(desk.mini&&currentGoal()&&o.p!==guideRun.target.p)continue
  if(desk.mini&&!currentGoal()&&(selected||custom)&&!o.focus)continue
  const [x,y]=screen(o.p)
  if(x<-25||y<-25||x>w+25||y>h+25)continue
  let g=results.find(q=>q.entries[0].a&&o.a&&(q.x-x)**2+(q.y-y)**2<(q.focus?49:43)**2)
  if(!g){results.push({x,y,entries:[o],focus:o.focus,wx:o.p.x,wy:o.p.y});continue}
  g.entries.push(o)
 }
 return results
}
function drawButtons(){
 if(trail.open&&!trail.pins){groups=[];return}
 if(forgeMapActive()){drawWorld(forge.map);return}
 if(exploring){drawWorld();return}
 groups=cluster()
 const key=groups.map(g=>[!!g.focus,...g.entries.map(o=>o.a?[o.a.id,o.p.k,hasMark(o.a)].join(':'):'pin')].join(',')).join(';')
 const el=$('markers')
 if(lastSignature!==key||el.children.length!==groups.length){
  lastSignature=key
  el.innerHTML=groups.map((g,i)=>{
   const allDone=g.entries.every(o=>o.a&&hasMark(o.a))
   const names=g.entries.map(o=>o.a?displayGear(o.a).name:'自定坐标')
   const mixed=g.entries.some(o=>isChest(o.p))&&g.entries.some(o=>!isChest(o.p))
   const p=g.entries[0].p,icon=g.entries[0].a?MapSymbols.gear(p.k):'pin'
   const count=new Set(g.entries.map(o=>o.a?.id).filter(Boolean)).size
   return '<button class="mk '+(mixed?'mixed ':'')+(isChest(p)?'':'other ')+(allDone?' done':'')+(g.focus?' target':'')+'" data-m="'+i+'" aria-label="'+esc(names.slice(0,5).join('、')+(count>5?'等 '+count+' 件':''))+'">'+MapSymbols.glyph(icon)+(count>1?'<i>'+count+'</i>':'')+'</button>'
  }).join('')
 }
 groups.forEach((g,i)=>{
  const n=el.children[i];n.style.left=g.x+'px';n.style.top=g.y+'px'
  n.classList.toggle('hot',!!hoverId&&g.entries.some(o=>o.a?.id===hoverId))
 })
}
function textAt(s,x,y,size,color,bold=600){
 s=languageUI.text(s)
 ctx.font=bold+' '+size+'px '+mapTypeface;ctx.textAlign='center';ctx.textBaseline='middle'
 ctx.lineJoin='round';ctx.strokeStyle='#0b171ce6';ctx.lineWidth=size>16?4:3
 ctx.strokeText(s,x,y);ctx.fillStyle=color;ctx.fillText(s,x,y)
}
function drawLand(){
 const taken=groups.map(g=>[g.x-24,g.y-26,g.x+25,g.y+20])
 taken.push([w/2-162,0,w/2+162,70],[w-84,0,w,94],[0,h-65,w,h])
 if(!mobile())taken.push([w-70,h*.54-127,w,h*.54+128])
 drawGuide(taken)
 const p=trail.open&&!trail.pins?null:selected?.l===layer?selected:custom?.l===layer?custom:null
 if(p){
  const [x,y]=screen(p)
  if(p.near&&!activeGuide()){
   const [u,v]=screen({x:p.near[0],y:p.near[1]})
   if(Math.hypot(x-u,y-v)>65&&u>0&&u<w&&v>0&&v<h){
    ctx.save();ctx.setLineDash([5,6]);ctx.beginPath();ctx.moveTo(x,y);ctx.lineTo(u,v);ctx.strokeStyle='#9ff3dc';ctx.lineWidth=2;ctx.stroke();ctx.restore()
    ctx.beginPath();ctx.moveTo(u,v-9);ctx.lineTo(u+6,v);ctx.lineTo(u,v+9);ctx.lineTo(u-6,v);ctx.closePath();ctx.fillStyle='#94f6dc';ctx.fill();ctx.strokeStyle='#143630';ctx.lineWidth=2;ctx.stroke()
    textAt(p.near[2],u,v+22,13,'#b1ffe8')
    taken.push([u-76,v-14,u+76,v+36])
   }
  }
  if(x>=0&&x<w&&y>20&&y<h){
   textAt(p===custom?'自定坐标':displayGear(chosen,detailStyle).name,x,y-43,16,'#fff0b8',700)
   taken.push([x-105,y-58,x+105,y-24])
  }
 }
 if(!labels)return
 const rank=k<.145?1:k<.275?2:k<.6?3:4
 const seen=new Set()
 for(const [x,y,l,n,r,t] of land){
  // Shrine names belong to interactive markers, not the always-on place labels.
  if(t==='Shrine')continue
  if(l!==layer||seen.has(n)||r>rank||r===0&&k>.38||selected&&p?.near?.[2]===n)continue
  const [u,v]=screen({x,y})
  if(u<0||u>w||v<0||v>h)continue
  if(relief.obscured(x,y))continue
  const size=r===0?17:r===1?15:r===2?14:13,half=languageUI.locale==='en'?languageUI.text(n).length*size*.29+6:languageUI.text(n).length*size*.5+6
  for(const delta of r<2?[0,38,-42]:[0]){
   const yy=v+delta,left=u-half,right=u+half
   if(left<5||right>w-5||yy<18||yy>h-18||taken.some(a=>a[0]<right&&a[2]>left&&a[1]<yy+16&&a[3]>yy-16))continue
   textAt(n,u,yy,size,r===0?'#fff2c0':r===3?'#afe9da':'#f4eed9',r<=1?650:500)
   seen.add(n);taken.push([left-5,yy-13,right+5,yy+13]);break
  }
 }
}
// Share one vsync between telemetry, camera motion and map rendering. An
// arrow-only update (turning in place or follow paused) needs no map draw.
let mapFrame=0
function paint(){dirty=1;requestMapFrame()}
function requestMapFrame(){
 if(mapFrame)return
 mapFrame=requestAnimationFrame(now=>{
  mapFrame=0
  const redraw=dirty
  dirty=0
  const moving=motion.pending&&advancePlayer(performance.now())
  if(!w||!h)return
  if(!redraw&&!moving){positionPlayer();return}
  advanceFlight(now);stepGlide(now);relief.step(now)
  bounds();ctx.setTransform(dpr,0,0,dpr,0,0)
  landscape.locate()
  if(relief.render(now,false,!redraw))ctx.clearRect(0,0,w,h)
  else if(relief.covered)return
  else ground()
  drawTrail();drawButtons();drawLand();drawNavigation();drawGathering();drawOverview();projectGuidance();window.voiceUI?.draw()
  positionPlayer()
  if(popAnchor){
   const [x,y]=screen(popAnchor)
   position($('pop'),{x,y})
  }
  if(redraw){
   const m=[2000,1000,500,250,100,50,25,10,5].find(v=>v*k<=105)||5
   $('scale').style.width=Math.max(32,m*k)+'px';$('scale').textContent=m>=1000?m/1000+' km':m+' m'
   $('plus').disabled=k>=9;$('minus').disabled=k<=minK()+1e-6
  }
  const coordsText=fmt(cx)+' , '+fmt(cy)
  if($('coords').textContent!==coordsText)$('coords').textContent=coordsText
  if(flight||glide)paint()
  else if(!pointers.size&&!relief.orbiting&&!trail.open)queueView()
 })
}
function closePop(){floatingPanels.reset($('pop'));popAnchor=null;$('pop').hidden=true;$('tooltip').hidden=true}
function position(el,g){
 el.hidden=false
 if(floatingPanels.moved(el))return
 el.style.left=clamp(g.x-el.offsetWidth/2,8,Math.max(8,w-el.offsetWidth-8))+'px'
 el.style.top=clamp(g.y-el.offsetHeight-31>6?g.y-el.offsetHeight-31:g.y+28,6,Math.max(6,h-el.offsetHeight-6))+'px'
}
function entries(g){
 const m=new Map()
 for(const o of g.entries)if(o.a&&!m.has(o.a.id))m.set(o.a.id,o)
 return [...m.values()]
}
function peek(g){
 if(!$('pop').hidden)return
 if(gearPreview(g))return
 if(g.world){peekWorld(g);return}
 const el=$('tooltip'),ls=entries(g)
 el.innerHTML=ls.length?esc(ls.slice(0,3).map(o=>displayGear(o.a).name+'（'+o.a.via+'）').join('、'))+(ls.length>3?' 等 '+ls.length+' 件':'')+'<small>'+esc(ls[0].p.t)+' · '+coords(ls[0].p)+'</small>':'自定坐标'
 position(el,g)
}
function selectGroup(g){
 if(g.world){chooseWorld(g);return}
 const ls=entries(g)
 if(!ls.length){openCoord();return}
 if(ls.length===1){openItem(ls[0].a,ls[0].p);return}
 const pop=$('pop')
 closePop()
 pop.innerHTML='<div class="spread"><h3>附近有 '+ls.length+' 件服装</h3><button data-action="close" class="ic" aria-label="关闭">'+ico('x')+'</button></div><div class="poplist">'+ls.map(o=>smallItem(o.a,o.p)).join('')+'</div><button id="closer" class="link">'+ico('search')+'放大这一区域</button>'
 position(pop,g)
 popAnchor={x:g.wx,y:g.wy}
 flyTo(g.wx,g.wy,Math.max(k,Math.min(k*2,2.2)))
 $('closer').onclick=()=>frame(g.entries.map(o=>o.p),k*2)
 pop.querySelector('button').focus({preventScroll:true})
}
$('markers').onmouseover=e=>{const i=clicked(e,'m');if(i!=null&&groups[i])peek(groups[i])}
$('markers').onmouseout=()=>$('tooltip').hidden=true
$('markers').onclick=e=>{const i=clicked(e,'m');if(i!=null&&groups[i])selectGroup(groups[i])}
$('list').onmouseover=e=>{const id=clicked(e,'row');if(id!==hoverId){hoverId=id;drawButtons()}}
$('list').onmouseleave=()=>{hoverId=null;drawButtons()}
let pointers=new Map(),start=null
const local=e=>{const r=cv.getBoundingClientRect();return [e.clientX-r.left,e.clientY-r.top]}
function track(){
 const pts=[...pointers.values()];if(!pts.length){start=null;return}
 const [[x,y],[u,v]=[x,y]]=pts
 start={x:(x+u)/2,y:(y+v)/2,cx,cy,k,dist:Math.hypot(x-u,y-v)}
 if(relief.active)start.point=relief.panPoint(start.x,start.y)
}
cv.onpointerdown=e=>{if(relief.down(e)||relief.orbiting||e.button!==0)return;beginDrag(e);pauseFollow();flight=null;closePop();cv.setPointerCapture(e.pointerId);pointers.set(e.pointerId,local(e));track()}
cv.onpointermove=e=>{
 if(relief.move(e))return
 const [x,y]=local(e)
 if(!pointers.has(e.pointerId)){const a=world(x,y);$('coords').textContent=a.void?'—':fmt(a.x)+' , '+fmt(a.y);return}
 pointers.set(e.pointerId,[x,y])
 sampleDrag(e)
 const [[a,b],[u,v]=[a,b]]=[...pointers.values()]
 forceFit=false
 if(start.dist)k=clamp(start.k*Math.hypot(a-u,b-v)/start.dist,minK(),9)
 if(start.point)placeAt(start.point,(a+u)/2,(b+v)/2)
 else{
  cx=start.cx+(start.x-w/2)/start.k-((a+u)/2-w/2)/k
  cy=start.cy-(start.y-h/2)/start.k+((b+v)/2-h/2)/k
 }
 paint()
}
cv.onlostpointercapture=cv.onpointercancel=cv.onpointerup=e=>{if(relief.end(e)||!pointers.delete(e.pointerId))return;track();finishDrag(e)}
cv.onpointerleave=()=>{$('coords').textContent=fmt(cx)+' , '+fmt(cy)}
cv.ondblclick=e=>{if(navState.tab!=='measure')zoom(2,...local(e))}
$('map').addEventListener('wheel',e=>{
 if(e.target.closest('#pop,#navStack,#miniWrap,#reliefPanel'))return
 e.preventDefault();wheelZoom(e)
},{passive:false})
$('fit').onclick=()=>{pauseFollow();fit()};$('plus').onclick=()=>zoom(1.65);$('minus').onclick=()=>zoom(1/1.65)
$('names').onclick=()=>{labels=!labels;save();flip($('names'),labels);paint()}
$('layers').onclick=e=>{
 const l=clicked(e,'layer');if(!l||l===layer)return
 pauseFollow();relief.selectPlane(l)
 if(activeGuide()&&(l===selected.l||l==='ground')){focusGuide(l===selected.l?'both':'entry');return}
 if(chosen){lastCamera=null;back(true)}
 if(custom)custom.l=l;if(!relief.recall())fit();updateList(false)
}
function showModal(title,body){
 floatingPanels.reset($('modal'))
 $('languageChoice')?.remove()
 $('dialogTitle').textContent=title;$('dialogBody').innerHTML=body
 if($('settingsCenter'))$('dialogTitle').removeAttribute('title')
 else $('dialogTitle').title=languageUI.text('按住标题栏拖动，双击恢复默认位置')
 if(!$('modal').open)$('modal').showModal()
}
$('release').onclick=()=>{
 closePop()
 showModal('更新日志',changelog.map((entry,i)=>
  '<section class="releaseNote"><h3>'+esc(entry.version)+(i===0?'<span>当前版本</span>':'')+'</h3>'+
  '<p>'+esc(entry.intro)+'</p><ul>'+entry.items.map(item=>'<li>'+esc(item)+'</li>').join('')+'</ul></section>'
 ).join(''))
 $('dialogBody').scrollTop=0
}
function openCoord(){
 if(forge.open)closeForge()
 closePop()
 showModal('按游戏坐标定位','<form id="jump"><p>输入东西和南北坐标，高度可省略。服装列表将按本层的水平直线距离排序。</p><label>游戏坐标<input id="xy" autofocus required placeholder="-0226, 0148, 0032" autocomplete="off"></label><label>地图图层<select id="plane">'+Object.entries(layers).map(([l,t])=>'<option value="'+l+'" '+(l===layer?'selected':'')+'>'+t+'</option>').join('')+'</select></label><div id="bad" role="alert" class="warn"></div><button class="ts-button" type="submit">定位并查找附近服装</button></form>')
 $('xy').value=custom?coords(custom):''
 $('xy').focus();$('xy').select()
 $('jump').onsubmit=e=>{
  e.preventDefault()
  const tok=$('xy').value.normalize('NFKC').trim().replaceAll('−','-').split(/[,\s，、;；]+/)
  const [x,y,alt]=tok.map(Number)
  if(tok.length<2||tok.length>3||tok.some(v=>!/^[-+]?\d{1,5}(\.\d+)?$/.test(v))||Math.abs(x)>5999||Math.abs(y)>4999)return $('bad').textContent='请检查坐标格式和范围。东西在 ±5999 内，南北在 ±4999 内。'
  visit()
  if(chosen)back(true)
  relief.selectPlane($('plane').value);custom={l:layer,x,y,h:alt??null,k:'坐标',t:'自定坐标'}
  flyTo(x,y,.65);onlyHere=false;updateList();$('modal').close();panel('')
 }
}
$('coords').onclick=$('locate').onclick=openCoord
function showHelp(){
 if(languageUI.locale!=='zh-CN'){
  const ja=languageUI.locale==='ja'
  showModal(languageUI.brand+(ja?' · 使い方':' · Help'),$(ja?'japaneseHelp':'englishHelp').innerHTML)
  $('dialogBody').scrollTop=0
  $('helpSettings').onclick=()=>showSettings()
  return
 }
 showModal(languageUI.brand+' · 使用说明','<h3>新手引导与手机地图</h3><p>在「设置 → 存档联动」中可以重新打开引导，记住存档来源和范围。在「设置 → 手机地图」开启共享，同一可信局域网内的手机或平板扫码后即可查看位置。轻触地图设定目标，点击左上角搜索地点，右下角恢复跟随。链接通过未加密的本地连接工作，用完请停止共享。</p><h3>世界等级</h3><p>点击存档旁的「世界等级」，查看击杀积分、技巧加分和下一次升阶条件。在「积分明细」中展开怪物可查看计分次数。积分以所选存档为准，游戏保存后刷新。可在「设置 → 存档联动」隐藏侧栏入口。</p><h3>时间与天气</h3><p>开启存档联动和实时定位后，地图右下角会显示游戏时间和玩家所在地的天气。点击组件查看详情，或手动预览任意时刻和天气。在「设置 → 时间与天气」中可分别开关同步和手机共享。</p><h3>移动窗口</h3><p>按住带六点手柄的标题栏即可拖动窗口。双击标题栏可恢复默认位置。设置中心始终居中。</p><h3>侧边栏</h3><p>在宽窗口中，拖动侧边栏右侧的分隔线可调整宽度，双击恢复自动宽度。点击分隔线旁的箭头或按 Ctrl+B 切换显隐。也可在「设置 → 外观与显示」中调整。按 / 可展开侧边栏并搜索。</p><h3>海拉鲁百科</h3><p>点击左侧「百科」，查看武器、怪物和材料。点「在地图上查看」定位来源。怪物掉落物可直接打开材料百科。料理锅可放一至五份食材，推荐页可从存档背包或手动输入的数量挑选方案。余料建造支持装备与素材组合试算。所有模拟都不会消耗游戏材料。</p><h3>设置中心</h3><p>点击地图右上角的「设置」或按 Ctrl + 逗号。在设置中心顶部的「语言 / Language」切换简体中文、English 和日本語，选择后自动保存。点击存档状态栏可直接选择玩家、槽位和存档来源。「定位与足迹」可以调整跟随、切层、轨迹记录和收集提醒。「进度与备份」可导出服装清单，手动模式下可合并记录。</p><div class="ctrls"><button id="helpSettings" class="border">打开设置中心</button></div><h3>桌面悬浮</h3><p>右侧工具栏顶部可置顶或进入迷你模式。将指针移到迷你窗口顶部即可拖动，按 Esc 返回完整地图。在「窗口与悬浮」里调整不透明度、选择显示器或打开关闭到托盘功能。鼠标穿透开启后，用已设置的快捷键或双击系统托盘图标恢复操作。</p><p>在「快捷键」里查看和更改显示、迷你及穿透的组合键。「动画效果」可分项调整缩放、定位、惯性和实时移动。设置中心支持按词搜索。</p><h3>地图导航</h3><p>右键地图添加图钉，点「图钉」可定位和编辑。打开「测距」连续点击地图或图标，计算同层水平距离。点「路线」开启多选，也可从服装详情加入目标。金色线表示同层直线，蓝色虚线表示从传送点出发，实际通路需在游戏内确认。</p><p>按 Alt 加左右方向键后退或前进。放大后点击或拖动左下角的小地图切换区域。在「外观与显示」中可关闭小地图或视野记忆。</p><h3>配色主题</h3><p>在「外观与显示」中切换配色和地名显示。按 T 直达配色页，按 Esc 返回。主题自动保存，地形和点位保留原色。</p><h3>地图分类</h3><p>在左侧切到「地图分类」。勾选方框可叠加多个图层，点分类名称单独查看清单。主搜索框覆盖所有分类，试试“制造机 火箭”或“宝箱 钻石”。同一类的多个位置按本层优先和距离排序。点击数字标记展开列表，点单项可定位、查看附近地标和复制坐标。</p><p>已通关的神庙、点亮的根、已启用的鸟望台、克洛格、洞窟、魔犹伊、水井和宝箱进度随存档更新。多入口洞窟只计一次，护送每组计两颗果实。横线表示进度未知。「隐藏已完成」保留没有完成状态的资源和角色。怪物、人物和材料显示固定配置，实际出现会受剧情与刷新影响。</p><h3>实时定位</h3><p>金色箭头指示角色朝向，蓝色圆点表示存档位置。3D 地图上，立体箭头下方的光圈标出准确位置。进入神庙后，位置固定在入口，离开后自动恢复追踪。点击「跟随」让地图随角色移动，拖动地图后点「继续」即可恢复。点击实时坐标栏可查看连接情况并切换实时定位。</p><h3>探索足迹</h3><p>点击右上角「足迹」，可查看所选槽位的历史路线、按采样顺序回放，或点宝箱图标叠加服装标记。青线表示本层的路程，金点标出已显示的最后一个点。</p><p>「实时轨迹」默认开启。地图运行且定位有效时会在本机记录移动，最小化后仍会继续。可暂停或清空当前玩家的本地轨迹，游戏存档不受影响。关闭面板或按 Esc 返回。</p><h3>套装与强化</h3><p>点击列表上方的网格或套装按钮切换视图。选择「未收集」后，套装仍显示完整的搭配，缺件标为金色。「全部」使用 ZGW 外观和组合，「原版」使用原始资料。点击服装后可在两个版本间对照。水滴表示可染色，双箭头表示可强化。点「强化材料与费用」可查看每级配方和总计。也可以直接搜索材料名。</p><h3>入口指引</h3><p>洞窟和水井会同时标出入口与目标，多入口地点可切换洞口。点击「看深穴」跳转到地表，点「看宝箱」返回地底。虚线代表水平距离，跨层标记会注明投影。附近入口和深穴仅供参考，未验证可通行路线。</p><h3>从衣服找到宝箱</h3><p>共 135 件原版服装和 177 件 ZGW 新增服装。原版图标和名称来自未加载模组的基础游戏，ZGW 改名在详情中给出。按常规首次领取方式区分宝箱与非宝箱，后者可细分为购买、兑换、任务、挑战、对话或外部抽卡。其他 15 条本机记录可从「获取细分」进入「变体与剧情」。搜索支持中文名、英文名、日文名、套装、效果、传送点与物品 ID。在 ZGW 下可单独查看特制宝箱、抽卡专属、原版替换和 6 件额外扩展对照。</p><p>金色图标代表宝箱，青色图标代表非宝箱点位。双色边框表示两类点位都在附近。数字表示附近的服装数，点击可逐件选择。列表默认跨图层，点「仅本层」可限制范围。没有入口指引时，虚线表示到附近传送点的直线。</p><h3>坐标与操作</h3><p>点击标记可平滑定位，拖动或滚动滚轮可中断。滚轮或双指缩放，双击放大。右下角出现 HD 表示地图中心的高清图已加载。点标题旁的「更新日志」查看历次改动。按 / 搜索、Esc 返回、0 看全图。点图钉输入坐标。小屏可点顶端短条展开列表，点地图按钮收起。</p><p>坐标顺序为东西、南北、高度，按场景位置取整，高度约为世界高度减 106 米。宝箱坐标以物件为准，洞窟入口可能在别处。商店含解锁后回购，任务地标仅供参考，抽卡记录来自外部工具目录。</p><h3>数据来源</h3><p>王国之泪 1.4.3 · ZGW 极乐之泪 1.1.0 · 本机简中补丁。依据本机服装表和场景数据生成，游戏更新后不会自动刷新。服装图标、底图、商店与外部目录来自工作空间「海拉鲁服装地图」1.4.0。远景底图源自 yalincc/totkmap，高清底图来自本机游戏地图资源。游戏与模组素材归原作者所有，仅供个人离线使用。</p>')
 $('dialogBody').scrollTop=0
 $('helpSettings').onclick=()=>showSettings()
}
$('loadFile').onchange=async e=>{
 const f=e.target.files[0];if(!f||isLinked())return;e.target.value=''
 try{
  if(f.size>200000)throw Error()
  const s=JSON.parse(await f.text())
  if(isLinked()||s.atlas!=='ZGW-1.1.0'||![s.found,s.stars].every(a=>Array.isArray(a)&&a.every(v=>typeof v==='string'&&byId.has(v)&&byId.get(v).status!=='addon')))throw Error()
  found=new Set([...found,...s.found]);stars=new Set([...stars,...s.stars])
  $('modal').close();notify('收集记录与收藏已合并');save();updateList(false);if(chosen)detail(true)
 }catch{notify('导入失败，请选择地图导出的 JSON')}
}
$('help').onclick=showHelp;$('backup').onclick=()=>showSettings('backup')
$('cancel').onclick=()=>$('modal').close()
$('modal').onclick=e=>{if(e.target===$('modal')&&(e.offsetX<0||e.offsetY<0||e.offsetX>e.target.clientWidth||e.offsetY>e.target.clientHeight))$('modal').close()}
async function copyText(value){
 try{await navigator.clipboard.writeText(value);notify('已复制 · '+value)}catch{
  const el=document.createElement('textarea');el.value=value;document.body.appendChild(el);el.select()
  try{if(!document.execCommand('copy'))throw Error();notify('已复制 · '+value)}catch{showModal('请手动复制','<p>'+esc(value)+'</p>')}
  el.remove()
 }
}
function doFilter(focus=false){
 hoverId=null;updateList(true,focus)
 if(!query&&!onlyHere&&!custom){
  const pts=visible.flatMap(a=>getPoints(a))
  if(pts.length&&!pts.some(p=>p.l===layer)){relief.selectPlane(pts[0].l);updateMap()}
  fit()
 }
}
// WebView2 can send its final input with isComposing still true. Listen for
// the commit itself, even when no further input event follows it.
function bindSearchInput(id,current,refresh,open){
 const input=$(id)
 let composing=false
 const commit=()=>{if(input.value.trim()!==current())refresh()}
 input.addEventListener('compositionstart',()=>{composing=true})
 input.addEventListener('compositionend',()=>{composing=false;commit()})
 input.addEventListener('input',e=>{if(!composing&&!e.isComposing)commit()})
 input.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!composing&&!e.isComposing&&e.keyCode!==229)open()
 })
}
bindSearchInput('search',()=>query,()=>doFilter(true),()=>{
 const n=$('list').querySelector('.open')||$('list').querySelector('[data-go]')
 if(n)n.click()
})
$('erase').onclick=()=>{$('search').value='';doFilter();$('search').focus()}
$('source').onchange=()=>{
 source=$('source').value
 if(specials.includes(source)){useSpecial(source);return}
 route=source==='all'||source==='extras'?'all':'other'
 if(slot==='特殊'&&source!=='extras')slot='全部'
 doFilter(true)
}
$('state').onchange=()=>doFilter(true)
$('slots').onchange=()=>{slot=$('slots').value;doFilter(true)}
$('shelf').onclick=e=>{
 const id=clicked(e,'lib')
 if(id){if(specials.includes(source))route='all';library=id;source='all';if(slot==='特殊')slot='全部';doFilter(true)}
}
$('routes').onclick=e=>{
 const id=clicked(e,'route')
 if(id){route=id;if(source!=='swap')source='all';if(slot==='特殊')slot='全部';doFilter(true)}
}
$('here').onclick=()=>{onlyHere=!onlyHere;doFilter(false)}
$('stars').onclick=()=>{favs=!favs;doFilter(true)}
$('reset').onclick=()=>{pauseFollow();custom=null;relief.selectPlane('ground');resetFilters();doFilter()}
$('grip').onclick=()=>panel($('side').classList.contains('full')?'':'full')
$('showList').onclick=()=>panel('')
function addMapButton(){
 const n=document.createElement('button');n.id='hideList';n.title='展开地图';n.setAttribute('aria-label','展开地图');n.className='ic';n.innerHTML=ico('map');n.onclick=()=>panel('fold')
 $('help').before(n)
}
addMapButton()
document.addEventListener('click',e=>{
 const t=e.target.closest('button')
 if(!t)return
 const d=t.dataset
 if(d.go){const a=byId.get(d.go);openItem(a,a.points[+d.pt],!!t.closest('#record'));return}
 if(d.star){favorite(byId.get(d.star));return}
 if(d.copy){copyText(d.copy);return}
 if(d.point!==undefined)navState.link=null
 if(d.point!==undefined){if(selected!==chosen.points[+d.point])entryIndex=0;selected=chosen.points[+d.point];moveToPoint(selected);detail();panel('');return}
 switch(d.action){
  case 'reset':$('reset').click();break
  case 'expand':custom=null;resetFilters('all',false);doFilter(true);break
  case 'appendix':custom=null;resetFilters('extras',false);doFilter(true);break
  case 'layers':onlyHere=false;doFilter(true);break
  case 'list':back(true);break
  case 'recenter':moveToPoint(selected);panel('');break
  case 'unpin':custom=null;updateList();fit();break
  case 'close':closePop();cv.focus({preventScroll:true});break
  case 'found':if(chosen&&chosen.status!=='addon'&&!isLinked()){collect(chosen);$('record').querySelector('[data-action="found"]').focus({preventScroll:true})}break
 }
})
document.addEventListener('keydown',e=>{
 if($('modal').open||e.ctrlKey||e.altKey||e.metaKey||e.isComposing)return
 if(e.key==='Escape'){
  if(window.voiceUI?.dismiss(true))return
  if(!$('reliefPanel').hidden){relief.showPanel(false);$('reliefTune').focus();return}
  if(!$('pop').hidden){closePop();return}
   if(navState.tab){setNav('');return}
  if(trail.open){toggleTrail(false);return}
  if($('side').classList.contains('fold')){panel('');return}
  if(forge.open){closeForge();return}
  if(exploring&&worldBack())return
  if(chosen){back();return}
  if(custom){custom=null;updateList();fit();return}
  if($('search').value){e.preventDefault();$('erase').click();return}
  $('search').blur();return
 }
 if(/INPUT|SELECT|TEXTAREA/.test(e.target.tagName))return
 if(e.key==='/'){e.preventDefault();if(forge.open)closeForge();if(chosen)back(true);panel('full');const el=$(exploring?'worldSearch':'search');el.focus();el.select()}
 if(e.key==='0')$('fit').click()
 if(e.key==='+'||e.key==='=')zoom(1.6)
 if(e.key==='-')zoom(1/1.6)
 if(e.key.startsWith('Arrow')&&$('map').contains(e.target)){
  e.preventDefault();visit('keys');stopGlide();pauseFollow();flight=null;closePop();forceFit=false
  panView({ArrowLeft:90,ArrowRight:-90}[e.key]||0,{ArrowUp:90,ArrowDown:-90}[e.key]||0)
  paint()
 }
})
