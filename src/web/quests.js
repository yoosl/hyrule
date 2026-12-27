// The journal never mutates game state. Stage numbers come from one selected save.
const journal=(()=>{
 const {quests,shrines}=read('adventureData')
 const byId=new Map(quests.map(q=>[q.id,q])),logs=new Map()
 const tr=(zh,en,ja)=>languageUI.locale==='ja'?ja:languageUI.locale==='en'?en:zh
 const label=ar=>ar?.length?tr(...ar)||ar[0]:''
 const ui=(...words)=>esc(tr(...words))
 const typeNames=[['主线任务','Main quests','メインチャレンジ'],['情节挑战','Side adventures','エピソードチャレンジ'],['神庙挑战','Shrine quests','ほこらチャレンジ'],['迷你挑战','Side quests','ミニチャレンジ']]
 const states=[['未接取','Not started','未受注'],['进行中','Active','進行中'],['已完成','Complete','クリア済み'],['进度未知','Unknown','不明']]
 let mode='quests',category=-1,filter=-1,query='',current=null,snapshot=null,signature='',trailStack=[],mobileDetail=false
 const status=q=>{
  if(typeof q.id==='number'){
   const p=shrinePoint(q.id),v=p&&snapshot?pointStatus(p):null
   return v==null?3:v?2:0
  }
  const at=snapshot?.quests?.[q.id]
  return at==null?3:at<=0?0:at===q.steps.length?2:1
 }
 const statusText=(q,s=status(q))=>typeof q.id==='number'&&s===0?tr('未通关','Uncleared','未クリア'):label(states[s])
 const list=()=>mode==='shrines'?shrines:quests
 const shrinePoint=id=>kinds.shrine.rows.find(p=>p.info.startsWith('Dungeon'+String(id).padStart(3,'0')))
 const badges=['quest','star','shrine','npc']
 const glyph=q=>MapSymbols.glyph(typeof q.id==='number'?'shrine':badges[q.type])
 const head=q=>typeof q.id==='number'?label(q.title):[label(q.place),label(q.npc)].filter(Boolean).join(' · ')
 const type=q=>typeof q.id==='number'?tr('神庙攻略','Shrine guide','祠の攻略'):label(typeNames[q.type])
 const fold=s=>String(s).normalize('NFKC').toLocaleLowerCase().replace(/\s+/g,'')
 const visible=()=>$('modal').open&&!!$('journal')
 const metadata=new Map()
 function matches(q){
  if(category>=0&&q.type!==category)return false
  if(!query.trim())return true
  if(!metadata.has(q)){
   const fields=[q.name,q.place,q.npc,q.title,q.prep,q.materials?.map(([m])=>searchNames(m)),q.id,
    q.steps?.flatMap(s=>s.points.map(p=>p[4])),q.guide]
   metadata.set(q,fold(fields.flat(3).join(' ')))
  }
  return query.trim().split(/\s+/).every(t=>metadata.get(q).includes(fold(t)))
 }
 function open(q=null){
  if(!visible()){
   showModal(tr('冒险手册','Adventure log','冒険手帳'),'<section id="journal" translate="no"></section>')
   $('journal').onclick=interact
   $('dialogBody').scrollTop=0
   trailStack=[]
  }
  if(q){current=q;mode=typeof q.id==='number'?'shrines':'quests';filter=category=-1;query=''}
  mobileDetail=!!q
  render()
  loadLog()
 }
 async function loadLog(){
  const lang=languageUI.locale
  if(logs.has(lang))return
  logs.set(lang,null)
  try{
   const r=await fetch('/quest-log/'+lang,{headers:auth,cache:'no-store'})
   if(!r.ok)throw Error()
   logs.set(lang,await r.json())
  }catch{logs.delete(lang)}
  if(visible()&&lang===languageUI.locale)detail(true)
 }
 function render(){
  const host=$('journal')
  host.innerHTML='<div class="qTabs">'+
   [['quests',ui('任务日志','Quests','チャレンジ'),quests.length],['shrines',ui('神庙攻略','Shrines','祠の攻略'),shrines.length]].map(([id,n,count])=>
    '<button data-qtab="'+id+'" aria-pressed="'+(mode===id)+'">'+n+' <small>'+count+'</small></button>').join('')+
   '<span id="qProgress"></span></div><div class="qSplit"><section class="qIndex"><div class="qTools">'+
   '<label class="qSearch">'+ico('search')+'<input type="search" id="qSearch" autocomplete="off" placeholder="'+
    (mode==='quests'?ui('任务、地点、人物或材料','Quest, place, character or item','依頼・場所・人物・素材'):ui('神庙名、试炼或解法','Name, trial or solution','祠の名前・試練・解き方'))+'" value="'+esc(query)+'"></label>'+
   (mode==='quests'?'<select id="qType" aria-label="'+ui('任务类型','Quest type','種類')+'"><option value="-1">'+ui('全部任务','All quests','すべての依頼')+'</option>'+
    typeNames.map((a,i)=>'<option value="'+i+'" '+(category===i?'selected':'')+'>'+esc(label(a))+'　'+quests.filter(q=>q.type===i).length+'</option>').join('')+'</select>':'')+
   '<div id="qFilters"></div></div><div id="qList"></div></section><article id="qDetail"></article></div>'
  $('qSearch').oninput=e=>{query=e.target.value;mobileDetail=false;refresh(false)}
  if($('qType'))$('qType').onchange=e=>{category=+e.target.value;mobileDetail=false;refresh(false)}
  refresh(false)
 }
 function refresh(keep){
  const allRows=list().filter(matches),rows=allRows.filter(q=>filter===-1||status(q)===filter)
  const done=allRows.filter(q=>status(q)===2).length,known=allRows.some(q=>status(q)!==3)
  $('qProgress').textContent=known?tr('完成 ','Done ','クリア ')+done+' / '+allRows.length:tr('未读取进度','No progress data','進捗未取得')
  $('qFilters').innerHTML=[-1,0,1,2,3].filter(i=>mode!=='shrines'||i!==1).map(i=>{
   const total=i===-1?allRows.length:allRows.filter(q=>status(q)===i).length
   const text=i<0?tr('全部','All','すべて'):statusText(list()[0],i)
   return '<button data-qfilter="'+i+'" aria-pressed="'+(filter===i)+'">'+esc(text)+' <small>'+total+'</small></button>'
  }).join('')
  const previous=current
  if(!rows.includes(current))current=rows[0]||null
  const box=$('qList'),top=box.scrollTop
  box.innerHTML=rows.map(q=>{
   const s=status(q)
   return '<button class="qRow" data-qselect="'+q.id+'" aria-pressed="'+(q===current)+'">'+glyph(q)+
    '<span><b>'+esc(label(q.name))+'</b><small>'+esc(head(q)||type(q))+'</small></span><em class="qState qs'+s+'">'+esc(statusText(q,s))+'</em></button>'
  }).join('')||'<p class="qQuiet">'+ui('没有匹配项，试试其他筛选条件。','No matches. Try a different filter.','条件に合う項目がありません。')+'</p>'
  if(keep)box.scrollTop=top
  else box.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'nearest'})
  detail(keep&&current===previous)
 }
 function link(q,caption=''){
  return '<button class="qLink" data-qlink="'+q.id+'">'+glyph(q)+'<span>'+esc(label(q.name))+(caption?'<small>'+esc(caption)+'</small>':'')+'</span>'+ico('right')+'</button>'
 }
 function heading(text){return '<h4>'+text+'</h4>'}
 function dependencies(q){
  let body=''
  for(const [id,need] of q.requires||[]){
   const parent=byId.get(id),have=snapshot?.quests?.[id]
   const required=need===parent.steps.length?tr('需要完成','Complete first','クリアが必要'):
    need===0?tr('先开启这项任务','Unlock this quest','先に解放'):tr('推进至步骤 ','Reach step ','ステップ ')+need
   const text=have==null?label(states[3]):have>=need?tr('已达到','Reached','達成'):tr('尚未达到','Pending','未達成')
   body+=link(parent,required+' · '+text)
  }
  if(q.condition)body+='<p class="qHint">'+esc(label(q.condition))+'</p>'
  if(snapshot?.quests?.[q.id]===-1)body+='<p class="qHint">'+ui('存档中尚未解锁。任务还可能受时间或剧情事件影响。','Locked in this save. Time and story events can also matter.','未解放です。時間や物語の進行も確認してください。')+'</p>'
  if(body)body=heading(ui('解锁条件','Unlock conditions','解放条件'))+body
  const refs=(q.related||[]).map(id=>link(byId.get(id),statusText(byId.get(id)))).join('')
  if(refs)body+=heading(ui('相关任务','Related quests','関連チャレンジ'))+'<div class="qLinks">'+refs+'</div>'
  return body
 }
 function materialList(q){
  if(!q.materials)return ''
  return heading(ui('材料准备','Materials to bring','準備する素材'))+(q.prep?'<p class="qHint">'+esc(label(q.prep))+'</p>':'')+'<div class="qLinks">'+q.materials.map(([m,n],i)=>{
   const own=snapshot?.inventory?.stock==null?null:snapshot.inventory.stock[m]||0
   return '<button class="qLink" data-qmat="'+i+'">'+MapSymbols.glyph('herb')+'<span>'+esc(languageUI.text(m))+' × '+n+
    '<small>'+ui('持有 ','In bag ','所持 ')+(own??'—')+' · '+ui('寻找来源','Find sources','入手先')+'</small></span>'+ico('right')+'</button>'
  }).join('')+'</div>'
 }
 function fallback(q,s,i){
  if(!i)return [label(q.place),label(q.npc)].filter(Boolean).join(' · ')||label(q.name)
  const actor=label(s.points.find(p=>p[4]?.length)?.[4])
  if(s.key==='Carry')return tr('循绿色光线，将水晶送回神庙台座。','Follow the beam and return the crystal to its pedestal.','光をたどり水晶を台座に運ぶ。')
  if(/^Report|^Return|^Reward|^Finish|^GetPrize/.test(s.key))return tr('返回并汇报进展','Return and report','依頼人に報告')+' · '+(actor||label(q.npc))
  if(actor)return tr('前往会合','Meet','会いに行く')+' · '+actor
  if(q.shrine!=null)return label(shrines[q.shrine].name)
  return s.points.length?tr('前往任务标记','Visit the marked location','目的地に向かう'):tr('没有固定坐标，请对照游戏内任务日志。','No fixed destination. Check the in-game log.','固定の目的地なし。ゲーム内の手帳を確認。')
 }
 function stepPoints(q){
  const points=[]
  q.steps.forEach((s,step)=>s.points.forEach(([f,x,y,h,names])=>{
   const name=label(names)||(step===0&&label(q.place))||label(q.name)
   points.push({l:planes[f],x,y,h,name,step,quest:q.id,rough:true})
  }))
  return points
 }
 function destination(p,i){
  return '<button class="qDest" data-qroute="'+i+'">'+ico('compass')+'<span>'+esc(p.name)+'<small>'+esc(languageUI.text(layers[p.l]))+'　'+coords(p)+'</small></span>'+ui('导航','Go','案内')+'</button>'
 }
 function questView(q){
  const idx=snapshot?.quests?.[q.id],points=stepPoints(q)
  const log=logs.get(languageUI.locale)?.[q.id],done=idx===q.steps.length
  let html=dependencies(q)+materialList(q)
  if(q.shrine!=null)html+=link(shrines[q.shrine],tr('查看神庙攻略','Open shrine guide','祠の攻略を見る'))
  html+=heading(ui('任务步骤','Quest steps','進行手順'))+
   '<p class="qHint">'+ui('坐标为参考位置，同一步可能有多个候选目标。','Positions are references. A step can have alternative targets.','座標は目安です。候補が複数あることもあります。')+'</p>'
  if(!log)html+='<p class="qHint">'+ui('正在使用内置路线。兼容的本机游戏可补充日志原文。','Using built-in routes. A compatible installation adds the game’s log.','内蔵ルートを表示中。対応データがあるとゲームの手帳も表示されます。')+'</p>'
  html+='<div class="qTimeline">'+q.steps.map((s,i)=>{
   const active=i===Math.max(0,idx??0),past=idx>i
   let description=log?.[s.key]
   if(!description&&i===1&&q.id==='SurveyOfFourVillages')description=tr('前往四个地区调查异变，顺序可自行安排。','Investigate the four regions in any order.','四地方の異変を好きな順に調査する。')
   const targets=points.map((p,j)=>p.step===i?destination(p,j):'').join('')
   return '<details class="qStep '+(active?'qNow':past?'qPast':'')+'" data-index="'+i+'" '+(active?'open':'')+'><summary><b>'+(past?'✓':i||'◇')+'</b><span>'+
    (i?ui('步骤 ','Step ','手順 ')+i:ui('接取线索','Starting point','受注の手がかり'))+
    (active&&idx>0?' · '+ui('当前','Current','現在'):'')+'</span><small>'+esc(label(s.points[0]?.[4])||'')+'</small>'+ico('right')+'</summary>'+
    '<p>'+esc(description||fallback(q,s,i))+'</p>'+targets+'</details>'
  }).join('')+'</div>'
  if(done&&log?.Complete)html+='<p class="qComplete">'+esc(log.Complete)+'</p>'
  const next=quests.filter(v=>v.requires?.some(([id])=>id===q.id))
  if(next.length)html+=heading(ui('后续任务','Leads to','後続チャレンジ'))+'<div class="qLinks">'+next.map(v=>link(v,statusText(v))).join('')+'</div>'
  return html
 }
 // Projection of local room coordinates, preserving aspect ratio. Rotate long rooms
 // onto the wide axis. Do not draw a path through walls or between different floors.
 function diagram(r){
  const nodes=[r.start,r.goal,...r.boxes,...r.objects]
  const extent=i=>[Math.min(...nodes.map(p=>p[i])),Math.max(...nodes.map(p=>p[i]))]
  const [x,X]=extent(0),[z,Z]=extent(1),turn=Z-z>X-x
  const w=turn?Z-z:X-x,h=turn?X-x:Z-z,scale=Math.min(464/Math.max(w,1),150/Math.max(h,1))
  const xy=([u,v])=>[260+(turn?(z+Z)/2-v:u-(x+X)/2)*scale,101+(turn?u-(x+X)/2:v-(z+Z)/2)*scale]
  const dot=(p,body)=>'<g transform="translate('+xy(p).join(' ')+')">'+body+'</g>'
  const key=(p,a,c)=>dot(p,'<circle r="11" fill="#0a252b" stroke="'+c+'" stroke-width="2"/><text y="4" text-anchor="middle" fill="'+c+'">'+a+'</text>')
  const svg='<svg role="img" aria-label="'+ui('神庙室内示意图','Shrine room schematic','祠内の模式図')+'" viewBox="0 0 520 204">'+
   r.objects.map(p=>dot(p,p[3]===2?'<path d="M0 -6L6 5H-6Z" fill="#ff9981"/>':p[3]===1?'<path d="M0 -6L6 0 0 6 -6 0Z" fill="#d0a5ff"/>':'<circle r="3" fill="#82b5c2"/>')).join('')+
   r.boxes.map((p,i)=>key(p,i+1,'#ffda83')).join('')+key(r.start,'S','#96f4ca')+key(r.goal,'G','#8fd8ff')+'</svg>'
  const height=p=>{const a=Math.round(p[2]-r.start[2]);return (a>0?'+':'')+a+' m'}
  return '<figure class="qDiagram">'+svg+'<figcaption><span>S '+ui('入口','Start','入口')+'</span><span>G '+ui('祭坛','Altar','祭壇')+' '+height(r.goal)+'</span>'+
    r.boxes.map((p,i)=>'<span>'+(i+1)+' '+ui('宝箱','Chest','宝箱')+' '+height(p)+'</span>').join('')+'</figcaption></figure>'+
    '<p class="qHint">'+ui('室内俯视示意，标高相对入口。蓝点为道具，紫菱为机关，红三角为敌人。','Room overview. Heights relative to the entrance. Blue dots are props, purple diamonds are switches, red triangles are enemies.','室内の俯瞰図。高さは入口基準。青は道具、紫は仕掛け、赤は敵。')+'</p>'
 }
 function shrineView(q){
  const p=shrinePoint(q.id),guide=label(q.guide).slice()
  if(q.title[0]==='劳鲁的祝福')guide.push(tr('进入神庙，沿石阶开宝箱，再到祭坛领取祝福。','Enter, open the chest on the stairs and claim the blessing at the altar.','祠に入り階段の宝箱を開けて祭壇で祝福を受ける。'))
  if(q.title[0].startsWith('孑然一身')||q.title[0].startsWith('战斗的教导'))guide.push(tr('完成全部战斗目标，开门取宝箱并调查祭坛。','Complete all combat objectives, collect the chest and examine the altar.','戦闘目標を達成して宝箱を取り、祭壇を調べる。'))
  let html=p?destination(p,0):''
  if(q.quest)html+=link(byId.get(q.quest),tr('神庙挑战','Shrine quest','ほこらチャレンジ'))
  return html+heading(ui('解谜步骤','Walkthrough','攻略手順'))+'<ol class="qGuide">'+guide.map(s=>'<li>'+esc(s)+'</li>').join('')+'</ol>'+
   heading(ui('室内布局','Room layout','室内配置'))+diagram(q.room)
 }
 function detail(keep=false){
  const box=$('qDetail'),q=current,top=box.scrollTop
  const opened=keep?[...box.querySelectorAll('.qStep[open]')].map(el=>el.dataset.index):[]
  $('journal').classList.toggle('qMobileDetail',mobileDetail&&!!q)
  if(!q){box.innerHTML='<div class="qQuiet">'+ui('请选择左侧条目。','Select an entry.','項目を選んでください。')+'</div>';return}
  const statusValue=status(q)
  box.innerHTML='<div class="qBack"><button data-qback>'+ico('left')+ui('列表','List','一覧')+'</button>'+
    (trailStack.length?'<button data-qprev>'+ui('返回上一项','Back to previous','前の項目')+'</button>':'')+'</div>'+
    '<header class="qHead">'+glyph(q)+'<div><small>'+esc(type(q))+'</small><h3>'+esc(label(q.name))+'</h3></div><em class="qState qs'+statusValue+'">'+esc(statusText(q))+'</em></header>'+
    '<p class="qLead">'+esc(head(q))+'</p>'+(q.steps?questView(q):shrineView(q))
  if(keep){
   for(const id of opened){const el=box.querySelector('[data-index="'+id+'"]');if(el)el.open=true}
   box.scrollTop=top
  }else box.scrollTop=0
 }
 function navigate(rows,at){
  const p=rows[at]
  if(!p)return
  $('modal').close()
  if(trail.open)$('trailClose').click()
  pauseFollow()
  goPoint(p)
  startWorldGuide(p,{journal:current.id,rows,at})
 }
 function interact(e){
  const b=e.target.closest('button')
  if(!b)return
  const d=b.dataset
  if(d.qtab){mode=d.qtab;current=null;filter=category=-1;query='';trailStack=[];mobileDetail=false;render();return}
  if('qfilter' in d){filter=+d.qfilter;trailStack=[];refresh(false);return}
  if('qback'in d){mobileDetail=false;$('journal').classList.remove('qMobileDetail');$('qSearch').focus();return}
  if('qprev'in d){const s=trailStack.pop();if(s){({current,category,filter,query,mode}=s);mobileDetail=true;render()}return}
  if(d.qselect||d.qlink){
   const key=d.qselect||d.qlink
   const q=byId.get(key)||shrines[Number(key)]
   if(d.qlink){trailStack.push({current,category,filter,query,mode});open(q)}
   else{current=q;mobileDetail=true;trailStack=[];refresh(true);detail(false)}
   return
  }
  if('qroute'in d){navigate(current.steps?stepPoints(current):[shrinePoint(current.id)],Number(d.qroute));return}
  if('qmat'in d){
   const name=current.materials[+d.qmat][0],ref=guidePlayer()||{l:layer,x:cx,y:cy}
   const sites=materialSites(name).sort((a,b)=>(b.l===ref.l)-(a.l===ref.l)||lengthOf(a,ref)-lengthOf(b,ref))
   if(!sites.length){b.querySelector('small').textContent=tr('暂无固定来源','No fixed source','固定の入手先なし');return}
   navigate(sites.slice(0,20),0)
  }
 }
 function receive(data){
  const next=data?JSON.stringify([data.active?.group,data.quests,data.world,data.unknown,data.inventory?.stock]):''
  if(next===signature)return
  if(guideRun.target?.context?.journal!=null&&snapshot?.active?.group!==data?.active?.group)stopGuide()
  snapshot=data;signature=next
  if(visible())refresh(true)
 }
 $('questOpen').onclick=()=>open()
 function returnTo(id){open(typeof id==='number'?shrines[id]:byId.get(id))}
 $('navMarks').addEventListener('click',e=>{
  if(e.target.closest('[data-journal-target]')&&guideRun.target?.context?.journal!=null)returnTo(guideRun.target.context.journal)
 })
 return {open,receive,returnTo}
})()
