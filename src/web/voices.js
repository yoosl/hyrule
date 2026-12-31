// Voice locations use map coordinates (east, north, HUD altitude). Test the
// actual observation, never the smoothed map arrow, save or shrine entrance.
function voiceDistance(p,m,radius){
 if(!p||!Number.isFinite(p.h)||!Number.isFinite(p.x)||!Number.isFinite(p.y))return Infinity
 const vertical=Math.abs(p.h-m.h)
 // A few low islands get an estimated Surface label when the sky cache is absent.
 if(p.l!==m.l&&!(p.estimated&&p.l==='ground'&&m.l==='sky'&&m.h<880&&vertical<16))return Infinity
 if(Array.isArray(m.area)){
  const [[lo,hi],...xy]=m.area
  if(p.h<lo-.55||p.h>hi+.55)return Infinity
  let inside=false
  for(let i=0,j=xy.length-1;i<xy.length;j=i++){
   const [x,y]=xy[i],[a,b]=xy[j]
   if((y>p.y)!==(b>p.y)&&p.x<(a-x)*(p.y-y)/(b-y)+x)inside=!inside
  }
  return inside?0:Infinity
 }
 const d=Math.hypot(p.x-m.x,p.y-m.y,vertical)
 const limit=radius||m.area
 if(vertical<=Math.min(22,limit+1)&&d<=limit+.55)return d
 if(m.stand&&Math.hypot(p.x-m.stand[0],p.y-m.stand[1],p.h-m.stand[2])<=3)return d
 return Infinity
}

function memorySensor(){
 let previous=null,last=0,candidate=null,since=0,rest=0
 const visited=new Set()
 function clear(){candidate=previous=null;since=last=0}
 function reset(){clear();visited.clear();rest=0}
 function next(rows,p,now,opts,heard,available,busy){
  const jump=!previous||now-last>650||previous.l!==p.l||
   Math.hypot(p.x-previous.x,p.y-previous.y,p.h-previous.h)>100
  previous=p;last=now
  if(jump)candidate=null
  let best=null,near=Infinity
  for(const m of rows){
   if(visited.has(m.id)){
    const far=Math.hypot(p.x-m.x,p.y-m.y,p.h-m.h)>Math.max(opts.radius||0,Array.isArray(m.area)?18:m.area)*1.4+4
    if(far&&!Number.isFinite(voiceDistance(p,m,opts.radius)))visited.delete(m.id)
    else continue
   }
   if(busy||now<rest||opts.once&&heard.has(m.id)||!available.has(m.id))continue
   const d=voiceDistance(p,m,opts.radius)
   if(d<near){near=d;best=m}
  }
  if(!best||best!==candidate){candidate=best;since=now;return null}
  if(now-since<900)return null
  visited.add(best.id);candidate=null
  return best
 }
 return {clear,reset,next,finish(now){rest=now+8000}}
}

// The published transcripts are untimed. Break on punctuation and align the
// boundaries to nearby quiet passages, keeping every word in reading order.
function voiceCues(text,buffer,lang){
 if(!text)return []
 const en=lang==='text-en',limit=en?78:36
 let left=text.trim(),parts=[]
 while(left.length>limit){
  const front=left.slice(0,limit),min=Math.floor(limit*.45)
  let n=Math.max(...['。','！','？','…','. ','! ','? ','\n'].map(x=>front.lastIndexOf(x)+1))
  if(n<min)n=Math.max(...['，','、','；',',',' '].map(x=>front.lastIndexOf(x)+1))
  if(n<min)n=limit
  parts.push(left.slice(0,n).trim());left=left.slice(n).trim()
 }
 if(left)parts.push(left)
 const track=buffer.getChannelData(0),rate=buffer.sampleRate,duration=buffer.duration
 const weights=parts.map(s=>Math.max(4,s.replace(/\s/g,'').length))
 const total=weights.reduce((a,b)=>a+b,0),result=[]
 let sum=0,prior=0
 for(let i=0;i<parts.length;i++){
  const goal=sum/total*duration
  let start=goal,score=Infinity
  if(i){
   for(let j=-30;j<=30;j++){
    const when=goal+j*.025
    if(when<=prior+.58||when>duration-.52*(parts.length-i))continue
    let power=0
    for(let t=-12;t<=12;t++)power+=Math.abs(track[Math.round((when+t*.004)*rate)]||0)
    const cost=power+Math.abs(j)*.006
    if(cost<score){score=cost;start=when}
   }
  }
  prior=Math.max(prior,start)
  result.push({start:prior,text:parts[i]});sum+=weights[i]
 }
 return result
}

window.voiceUI=(()=>{
 const rows=read('voiceData'),byCode=new Map(rows.map(m=>[m.id,m]))
 const sensor=memorySensor(),t=(zh,en,ja)=>languageUI.locale==='en'?en:languageUI.locale==='ja'?ja:zh
 const title=m=>m.titles[languageUI.locale==='en'?1:languageUI.locale==='ja'?2:0]
 const narrator=m=>m.l==='ground'?t('塞尔达公主','Zelda','ゼルダ姫'):m.l==='sky'?t('劳鲁','Rauru','ラウル'):t('可盖大人','Master Kohga','コーガ様')
 const number=m=>m.id.slice(-3)
 const identity=m=>narrator(m)+'  ·  '+number(m)
 const place=m=>languageUI.locale==='ja'?languageUI.japanese(m.places[0]):m.places[languageUI.locale==='en'?1:0]
 const sourceName=k=>({
  ja:t('日语原声','Japanese voices','日本語音声'),zh:t('中文合成配音','Chinese · synthetic','中国語・合成音声'),
  en:t('英语配音','English voices','英語音声'),'text-zh':t('简体中文字幕','Chinese subtitles','簡体字字幕'),
  'text-en':t('英文字幕','English subtitles','英語字幕'),'text-ja':t('日文字幕','Japanese subtitles','日本語字幕'),
  off:t('关闭字幕','No subtitles','字幕なし')
 }[k])
 const vault=$('voiceMarks'),dock=$('voiceNow')
 let status={packs:{},heard:[],options:{enabled:false,volume:70}},heard=new Set(),available=new Set()
 let owner=null,tab='listen',filter='',plane='all',progress='all',page=0,focused='',pinNodes=new Map()
 let current=null,context=null,gain=null,uiTimer=0,jobTimer=0,lastDraw=0,lastSample=0,lastGood=0,ready=false
 let subtitleSeq=0,lastSubtitle='',lastSend=0,confirming='',error='',saving=false,jobRevision=0
 const opts=()=>status.options,has=key=>!!status.packs[key]?.ids.length
 const capable=()=>!!(opts().enabled&&available.size)
 const watching=()=>capable()&&tracking.realtime&&isLinked()
 const timeoutMsg=()=>t('播放失败，请检查资源包并重新试听。','Playback failed. Check the pack and try again.','再生に失敗しました。パックをご確認ください。')
 const send=(action,data={})=>request('/voices',{action,...data})
 const samePlayer=()=>owner&&owner===status.scope
 function accept(result){
  status=result
  heard=new Set(owner?(samePlayer()?result.heard:[]):result.manualHeard)
  available=new Set(result.packs[opts().voice]?.ids||[])
  if(gain)gain.gain.value=opts().volume/100
  if(!capable()&&current?.auto)stop()
  if(!opts().overlay)subtitle('')
  watchJob()
 }
 function profile(scope){
  if((scope||null)===owner)return
  confirming=''
  owner=scope||null
  if(current?.auto)stop()
  sensor.reset()
  heard=new Set(owner?[]:status.manualHeard)
  if(owner){
   try{accept(prefs(null,'/voices'))}catch{error=timeoutMsg()}
  }
  render();paint()
 }
 function subtitle(line){
  const playing=current
  const now=performance.now()
  if(!playing?.auto||!opts().overlay||!playing.on||!ready)line=''
  if(line===lastSubtitle&&(!line||now-lastSend<360))return
  lastSend=now;lastSubtitle=line
  const seq=++subtitleSeq
  send('caption',{title:line?narrator(playing.row)+'   ·   '+title(playing.row):'',line,scope:owner,seq}).catch(()=>{})
 }
 function reset(){
  ready=false;sensor.clear()
  if(current?.auto)stop()
 }
 function sample(signal,matched,now){
  const p=signal.point
  ready=!!(matched&&signal.voiceLive&&signal.status==='live'&&p&&samePlayer()&&watching()&&!sync.error&&!sync.selecting)
  lastSample=now
  if(!ready){
   sensor.clear()
   if(current?.auto){
    if(!matched||!['live','loading','disconnected'].includes(signal.status))stop()
    else pauseForGame(now)
   }
   return
  }
  lastGood=now
  if(current?.auto){
   const m=current.row
   if(Math.hypot(m.x-p.x,m.y-p.y,m.h-p.h)>Math.max(145,2*(opts().radius||0)))stop()
   else if(current.buffer&&!current.on&&!current.manualPause)start(current)
   pulse()
  }
  const choice=sensor.next(rows,p,now,opts(),heard,available,!!current)
  if(choice)play(choice,true)
 }
 function pauseForGame(now){
  if(!current?.auto)return
  if(now-lastGood>30000){stop();return}
  pause(false)
 }
 function audio(){
  if(!context){
   context=new AudioContext()
   gain=context.createGain();gain.gain.value=opts().volume/100
   gain.connect(context.destination)
  }
  return context
 }
 async function load(key,id){
  const res=await fetch('/voices/'+key+'/'+id,{headers:auth,cache:'no-store'})
  if(!res.ok)throw Error('voice')
  return key.startsWith('text-')?(await res.json()).text:res.arrayBuffer()
 }
 async function loadCaptions(c){
  const lang=opts().text,revision=++c.captionRevision
  c.words='';c.cues=[];c.missingText=false
  if(c.buffer)nowPlaying()
  const text=lang!=='off'&&has(lang)?await load(lang,c.row.id).catch(()=>''):''
  if(current!==c||revision!==c.captionRevision)return
  c.words=text;c.missingText=lang!=='off'&&!text
  if(c.buffer){
   c.cues=voiceCues(text,c.buffer,lang)
   render();nowPlaying()
  }
 }
 async function play(row,auto=false){
  stop()
  if(!available.has(row.id)){
   error=t('请选择已安装的语音，或前往资源管理。','Select an installed voice pack or open Packs.','音声パックを選択するか、管理画面で追加してください。')
   tab='packs';render();return
  }
  error=''
  const c=current={row,auto,owner,offset:0,on:false,manualPause:false,cues:[],line:'',captionRevision:0}
  uiTimer=setInterval(pulse,110)
  render();nowPlaying()
  try{
   const ctx=audio(),resumed=ctx.resume()
   const [buffer]=await Promise.all([load(opts().voice,row.id).then(data=>ctx.decodeAudioData(data)),loadCaptions(c)])
   if(c!==current)return
   c.cues=voiceCues(c.words,buffer,opts().text);c.buffer=buffer
   await Promise.race([resumed,new Promise((_,bad)=>setTimeout(()=>bad(Error('audio')),2600))])
   if(c!==current)return
   if(!auto||ready&&performance.now()-lastSample<800)start(c)
   render();nowPlaying()
  }catch{
   if(current!==c)return
   stop();error=timeoutMsg();render();notify(error)
  }
 }
 function start(c){
  if(c!==current||c.on||!c.buffer||c.manualPause)return
  const node=context.createBufferSource();node.buffer=c.buffer;node.connect(gain)
  node.onended=()=>{
   node.disconnect()
   if(current!==c||c.node!==node||!c.on)return
   const complete=c.auto&&!c.manuallyMarked&&c.owner===owner&&samePlayer()&&ready&&performance.now()-lastSample<950
   stop()
   if(complete){
    try{
     accept(prefs({action:'complete',key:c.row.id,scope:owner},'/voices'))
     render();paint()
    }catch{notify(t('收听记录未保存','Listening history was not saved','再生履歴を保存できませんでした'))}
   }
  }
  c.node=node;c.from=context.currentTime-c.offset;c.on=true
  node.start(0,Math.min(c.offset,c.buffer.duration-.01))
  nowPlaying()
 }
 function pause(manual=true){
  const c=current
  if(!c||!c.on)return
  c.manualPause=manual;c.on=false;c.offset=Math.max(0,context.currentTime-c.from)
  c.node.onended=null;c.node.stop();c.node.disconnect();c.node=null
  subtitle('');nowPlaying()
 }
 function toggle(){
  if(!current?.buffer)return
  if(current.on){pause();return}
  // Manual resume outside the game is a preview, never a completed visit.
  if(current.auto&&!ready){current.auto=false;sensor.finish(performance.now())}
  current.manualPause=false;start(current)
 }
 function stop(){
  if(!current)return
  if(current.auto)sensor.finish(performance.now())
  const old=current
  current=null
  if(old.node){old.node.onended=null;old.node.stop();old.node.disconnect()}
  clearInterval(uiTimer)
  if(context?.state==='running')context.suspend().catch(()=>{})
  subtitle('');dock.hidden=true;dock.replaceChildren()
  render()
 }
 function pulse(){
  if(!current)return
  const now=performance.now()
  if(current.auto&&now-lastSample>1000){ready=false;sensor.clear();pauseForGame(now)}
  if(!current)return
  if(current.auto&&!ready&&now-lastGood>30000){stop();return}
  if(!current.on||now-lastDraw<65)return
  lastDraw=now
  nowPlaying()
 }
 function nowPlaying(){
  const c=current
  if(!c)return
  const seconds=c.on?context.currentTime-c.from:c.offset
  const cue=c.cues.filter(a=>a.start<=seconds).at(-1)
  c.line=cue?.text||''
  subtitle(c.line)
  updateTransport()
  const m=c.row,state=!c.buffer?t('正在载入','Loading','読み込み中'):c.auto&&!ready?t('等待返回游戏','Waiting for the game','ゲーム待ち'):
   !c.on?t('已暂停','Paused','一時停止'):c.auto?t('声之记忆','Voice Memories','声の記憶'):t('试听','Preview','試聴')
  dock.hidden=shown===m
  for(const el of [dock,$('vmListening')])if(el){
   // Keep the playback controls mounted across subtitle cues and pauses.
   if(!el.firstChild){
    delete el.dataset.stamp
    el.innerHTML='<div><strong></strong><span></span><button data-vcmd="toggle"></button>'+
     '<button data-vcmd="stop" aria-label="'+t('停止','Stop','停止')+'">'+ico('x')+'</button></div>'+
     '<p hidden></p><progress max="1"></progress>'
   }
   const stamp=[state,m.id,c.on,languageUI.locale].join('|')
   if(el.dataset.stamp!==stamp){
    el.dataset.stamp=stamp
    el.querySelector('strong').textContent=state+'  ·  '+narrator(m)
    el.querySelector('span').textContent=title(m)
    const button=el.querySelector('button')
    button.disabled=!c.buffer
    button.title=c.on?t('暂停','Pause','一時停止'):t('播放','Play','再生')
    button.setAttribute('aria-label',button.title)
    button.innerHTML=ico(c.on?'pause':'play')
   }
   const line=el.querySelector('p')
   if(line.textContent!==c.line){line.textContent=c.line;line.hidden=!c.line}
   if(c.buffer)el.querySelector('progress').value=Math.min(1,seconds/c.buffer.duration)
  }
 }
 dock.onclick=e=>{
  const id=clicked(e,'vcmd')
  if(id==='stop')stop()
  else if(id==='toggle')toggle()
  else if(current)showRow(current.row,dock)
 }

 const voices=['ja','zh','en'],texts=['text-zh','text-en','text-ja']
 const downloads=['ja','zh','text-zh','text-en']
 const label=key=>status.packs[key]?.local&&key==='ja'?t('日语配音','Japanese voices','日本語音声'):
  status.packs[key]?.local&&key==='zh'?t('中文配音','Chinese voices','中国語音声'):sourceName(key)
 const action=(key,icon,label,short=false,disabled=false)=>
  '<button class="border" data-vcmd="'+key+'" title="'+esc(label)+'" aria-label="'+esc(label)+'"'+(disabled?' disabled':'')+'>'+
  (icon?ico(icon):'')+(short?'':esc(label))+'</button>'
 const check=(key,name,desc='')=>'<button data-vcmd="opt:'+key+'" aria-pressed="'+opts()[key]+'"><span>'+name+
  (desc?'<small>'+desc+'</small>':'')+'</span><i></i></button>'
 const select=(key,name,choices,active)=>'<select aria-label="'+name+'" data-vfield="'+key+'">'+
  choices.map(([v,s,disabled])=>'<option value="'+v+'"'+(active===v?' selected':'')+(disabled?' disabled':'')+'>'+esc(s)+'</option>').join('')+'</select>'
 const installed=key=>[key,label(key)+(key==='off'||has(key)?'':t(' · 未安装',' · Missing','・未導入')),key!=='off'&&!has(key)]
 const preview=(m,short=false)=>action('preview:'+m.id,'play',t('试听','Preview','試聴'),short,!available.has(m.id))
 const categories=()=>[['listen',t('播放设置','Playback','再生設定')],['book',t('记忆图鉴','Memories','記憶一覧')],['packs',t('资源管理','Packs','パック管理')]]
 const regions=()=>[['all',t('全部区域','All regions','全エリア')],['ground',t('地表 · 塞尔达','Surface · Zelda','地上・ゼルダ')],['sky',t('天空 · 劳鲁','Sky · Rauru','空・ラウル')],['depths',t('地底 · 可盖','Depths · Kohga','地底・コーガ')]]
 const missing=()=>!has(opts().voice)||opts().text!=='off'&&!has(opts().text)
 function playback(){
  const o=opts(),sample=rows.find(m=>available.has(m.id)&&m.l==='ground')||rows.find(m=>available.has(m.id))
  const level=t('音量','Volume','音量'),distance=t('触发距离','Trigger range','再生範囲')
  const state=!o.enabled?t('仍可在图鉴里试听。','Previews are still available.','一覧からの試聴は可能です。'):
   !sample?t('请先安装语音包。','Install a voice pack to begin.','音声パックを追加してください。'):
   !tracking.realtime?t('请在「定位与足迹」开启实时定位。','Enable live tracking in Location & trail.','「位置と足跡」でリアルタイム追跡をオンにしてください。'):
   !samePlayer()?t('等待联动存档，可先试听。','Waiting for a linked save. Preview anytime.','セーブデータの連携待ちです。試聴できます。'):
   t('在游戏中靠近记忆地点，停留约 1 秒后播放。','Stay near a memory for a second in the game.','ゲーム内で記憶の場所に約1秒とどまると再生します。')
  return '<div class="trackOptions vmHero">'+check('enabled',ico('voice')+t('到达地点时自动播放','Play on arrival','到着時に自動再生'),state)+'</div>'+
   (missing()?'<div class="vmNotice">'+t('所选资源尚未安装。','Some selected packs are missing.','選択したパックがありません。')+action('tab:packs','download',t('管理资源','Manage packs','パック管理'))+'</div>':'')+
   '<div class="vmPair"><label>'+t('语音','Audio','音声')+select('voice',t('语音','Audio','音声'),voices.map(installed),o.voice)+'</label>'+
   '<label>'+t('字幕','Subtitles','字幕')+select('text',t('字幕','Subtitles','字幕'),[...texts,'off'].map(installed),o.text)+'</label></div>'+
   '<div class="vmRange"><label for="vmVolume">'+level+'</label><input id="vmVolume" data-vfield="volume" type="range" min="0" max="100" value="'+o.volume+'"><output id="vmLevel">'+o.volume+'%</output>'+
   (sample?preview(sample):'')+'</div>'+
   '<div class="spread vmDistance"><label>'+distance+'</label>'+select('radius',distance,[[0,t('按地点自动调整','Per location','場所に合わせる')],...[10,20,35,50,80].map(v=>[v,v+' m'])],o.radius)+'</div>'+
   '<div class="trackOptions">'+check('once',t('仅自动播放未听过的记忆','Only play unheard memories','未再生の記憶のみ自動再生'),
    t('完整听完后计入当前玩家的进度，试听不计入。','Only finished visits count for this player. Previews do not count.','最後まで聞くと記録されます。試聴は対象外です。'))+
    check('pins',t('地图显示记忆地点','Show memories on the map','マップに記憶の場所を表示'))+
    check('overlay',t('在游戏画面上显示字幕','Show subtitles over the game','ゲーム画面に字幕を表示'))+'</div>'+
   '<p>'+t('切出游戏或打开菜单时自动暂停。室内按房间范围触发，字幕分句时间为估算值。','Playback pauses in menus or outside the game. Rooms use their own boundaries. Subtitle timings are approximate.','メニューや他の画面では一時停止します。室内は部屋ごとに判定します。字幕のタイミングは目安です。')+'</p>'
 }
 let expanded='',textRequest=0
 function gallery(){
  const placeholder=t('搜索标题、地区、人物或编号','Title, place, speaker or ID','題名・場所・人物・番号で検索')
  return '<div class="vmFilters"><input type="search" id="vmQuery" placeholder="'+placeholder+'" aria-label="'+placeholder+'" value="'+esc(filter)+'">'+
   select('plane',t('区域','Region','エリア'),regions(),plane)+
   select('progress',t('收听进度','Progress','再生状況'),[['all',t('全部','All','すべて')],['new',t('未听','Unheard','未再生')],['heard',t('已听','Heard','再生済み')]],progress)+'</div>'+
   '<div id="vmList"></div><div class="vmFoot"><small>'+t('试听不计入到访进度','Previews do not count as visits.','試聴は記録されません。')+'</small>'+
   (heard.size?action('reset','reset',t('清空收听记录','Clear history','履歴を消去')):'')+'</div>'
 }
 const transcriptPack=()=>opts().text!=='off'&&has(opts().text)?opts().text:texts.find(has)
 function listing(){
  const el=$('vmList')
  if(!el)return
  const q=norm(filter),limit=6
  const found=rows.filter(m=>(plane==='all'||plane===m.l)&&(progress==='all'||heard.has(m.id)===(progress==='heard'))&&
   (!q||norm([m.id,identity(m),...m.titles,...m.places,place(m),coords(m)].join('|')).includes(q)))
  const pages=Math.max(1,Math.ceil(found.length/limit))
  page=clamp(page,0,pages-1)
  const show=found.slice(page*limit,(page+1)*limit)
  const textKey=transcriptPack()
  el.innerHTML=show.map(m=>{
   const open=m.id===expanded,yes=heard.has(m.id)
   return '<div class="vmRow'+(open?' open':'')+'"><button class="vmName" aria-expanded="'+open+'" data-vcmd="details:'+m.id+'">'+
    '<span class="vmIcon '+(yes?'heard':'')+'">'+ico(yes?'check':'voice')+'</span><span><b>'+esc(title(m))+'</b><small>'+esc(identity(m)+' · '+place(m))+'</small></span>'+ico(open?'down':'right')+'</button>'+
    preview(m,true)+action('locate:'+m.id,'player',t('在地图上查看','Locate on map','マップで見る'),true)+
    action('guide:'+m.id,'compass',t('导航到这里','Navigate','ここまで案内'),true)+'</div>'+
    (open?'<div class="vmText"><small>'+coords(m)+'　·　'+(textKey?label(textKey):t('未安装字幕','No subtitles installed','字幕なし'))+'</small><p id="vmTranscript"></p></div>':'')
  }).join('')||'<p class="vmEmpty">'+t('没有符合条件的记忆','No memories match.','一致する記憶はありません。')+'</p>'
  el.insertAdjacentHTML('beforeend','<div class="vmPages"><small>'+found.length+' / '+rows.length+'</small>'+
   action('back','',t('上一页','Previous','前へ'),false,!page)+'<span>'+(page+1)+' / '+pages+'</span>'+
   action('next','',t('下一页','Next','次へ'),false,page+1>=pages)+'</div>')
  const target=$('vmTranscript'),ver=++textRequest
  if(target&&textKey)load(textKey,expanded).catch(()=>t('该条字幕不可用','Subtitle unavailable','字幕がありません')).then(s=>{
   if(ver===textRequest)target.textContent=s
  })
 }

 // The map has its own non-modal details. Keep the settings gallery's search,
 // page and filters untouched, and share the single existing audio player.
 const card=$('voiceCard')
 let shown=null,openedOn='',returnTo=null
 function dismiss(restoreFocus=false){
  if(!shown)return false
  const prior=returnTo
  if(focused===shown.id)focused=''
  shown=returnTo=null
  floatingPanels.reset(card)
  card.hidden=true;card.replaceChildren()
  delete card.dataset.stamp
  dock.hidden=!current
  if(restoreFocus)(prior?.isConnected&&!prior.hidden?prior:cv).focus({preventScroll:true})
  paint()
  return true
 }
 // Automatic camera moves and window resizes dismiss coordinate tooltips.
 // This card belongs to the viewport and should survive both.
 $('map').addEventListener('pointerdown',e=>{
  if(shown&&e.target.closest('#terrain,#markers,#navMarks,#guidePins,#navBar'))dismiss()
 },true)
 function showRow(m,source){
  dismiss();closePop()
  if(mobile())panel('fold')
  shown=m;focused=m.id;openedOn=layer;returnTo=source
  refreshCard()
  paint()
  if(source?.matches(':focus-visible'))$('vmPlay').focus({preventScroll:true})
 }
 function destination(m,guide){
  const p={x:m.x,y:m.y,h:m.h,l:m.l,title:title(m)}
  dismiss()
  goPoint(p)
  focused=guide?'':m.id
  if(guide)startWorldGuide(p)
  paint()
 }
 function setHeard(m){
  const value=!heard.has(m.id)
  try{
   accept(prefs({action:'mark',scope:owner||'manual',key:m.id,heard:value},'/voices'))
   if(current?.row===m&&current.auto)current.manuallyMarked=true
   render();paint()
  }catch{
   notify(t('收听记录未保存，请确认当前玩家后重试。','Check the active player and try again.','現在のプレイヤーを確認してから再試行してください。'))
  }
 }
 function refreshCard(){
  if(!shown)return
  const m=shown,canPlay=available.has(m.id)
  const lang=transcriptPack()
  const stamp=[m.id,languageUI.locale,lang,opts().voice,canPlay,owner].join('|')
  if(card.dataset.stamp!==stamp){
   const close=t('关闭','Close','閉じる')
   const words=t('字幕全文','Transcript','字幕全文')
   const region={sky:t('天空','Sky','空'),ground:t('地表','Surface','地上'),depths:t('地底','Depths','地底')}[m.l]
   const mode=owner?'':' · '+t('本机记录','Local history','ローカル記録')
   const end=t('停止播放','Stop playback','再生を停止')
   card.innerHTML='<header class="vmHead" title="'+esc(languageUI.text('按住标题栏拖动，双击恢复默认位置'))+'">'+
    '<span class="vmSeal">'+ico('voice')+'</span><div><small>'+esc(identity(m)+mode)+'</small><h3 id="vmHeading">'+esc(title(m))+'</h3></div>'+
    (lang?'<button id="vmWords" data-vcmd="words" aria-label="'+words+'" aria-expanded="false" aria-controls="vmFull">'+ico('captions')+'<span>'+words+'</span></button>':'')+
    '<button class="ic" data-vcmd="close" title="'+close+'" aria-label="'+close+'">'+ico('x')+'</button></header>'+
    '<div class="vmSpot"><span>'+ico('pin')+esc(region+' · '+place(m))+'</span><span>'+coords(m)+'</span></div>'+
    '<p id="vmFull" hidden></p><p id="vmLine" hidden></p>'+
    '<div id="vmTransport" hidden><time></time><progress max="1"></progress><time></time>'+
     '<button class="ic" data-vcmd="stop" title="'+end+'" aria-label="'+end+'">'+ico('stop')+'</button></div>'+
    '<div class="vmActions"><button id="vmPlay" class="navPrimary" data-vcmd="'+(canPlay?'play':'resources')+'"></button>'+
     '<button id="vmMark" data-vcmd="mark"></button>'+
     '<button data-vcmd="guide">'+ico('compass')+t('导航过去','Navigate','案内する')+'</button></div>'
   card.dataset.locale=languageUI.locale
   card.dataset.stamp=stamp;card.hidden=false
   card.scrollTop=0
  }
  const yes=heard.has(m.id),mark=$('vmMark')
  mark.setAttribute('aria-pressed',yes)
  mark.title=yes?t('取消已听标记','Mark as unheard','未再生に戻す'):t('标记已听','Mark as heard','再生済みにする')
  mark.innerHTML=ico(yes?'check':'collect')+(yes?t('已听','Heard','再生済み'):t('标记已听','Mark heard','再生済みにする'))
  updateTransport()
 }
 function timeLabel(s){
  return Math.floor(s/60)+':'+String(Math.floor(s%60)).padStart(2,'0')
 }
 function updateTransport(){
  if(!shown)return
  const c=current?.row===shown?current:null,playButton=$('vmPlay')
  dock.hidden=!current||!!c
  const kind=!available.has(shown.id)?'missing':!c?'play':!c.buffer?'loading':c.on?'pause':'resume'
  if(playButton.dataset.mode!==kind){
   playButton.dataset.mode=kind
   playButton.disabled=kind==='loading'
   playButton.innerHTML=ico({missing:'download',pause:'pause',loading:'voice'}[kind]||'play')+
    ({missing:t('管理资源','Get audio','音声管理'),loading:t('载入中','Loading','読込中'),play:t('播放','Play','再生'),
      pause:t('暂停','Pause','一時停止'),resume:t('继续播放','Resume','再開')}[kind])
  }
  const line=$('vmLine')
  if(line.textContent!==(c?.line||''))line.textContent=c?.line||''
  line.hidden=!c?.line||!$('vmFull').hidden
  const track=$('vmTransport')
  track.hidden=!c?.buffer
  if(!track.hidden){
   const duration=c.buffer.duration,elapsed=Math.min(duration,c.on?context.currentTime-c.from:c.offset)
   const times=track.querySelectorAll('time')
   times[0].textContent=timeLabel(elapsed);times[1].textContent=timeLabel(duration)
   track.querySelector('progress').value=elapsed/duration
  }
 }
 card.onclick=async e=>{
  const m=shown,cmd=clicked(e,'vcmd')
  if(!m||!cmd)return
  if(cmd==='close')dismiss(true)
  if(cmd==='mark')setHeard(m)
  if(cmd==='guide')destination(m,true)
  if(cmd==='resources'){tab='packs';showSettings('voices')}
  if(cmd==='stop')stop()
  if(cmd==='play'){
   if(current?.row!==m)play(m)
   else toggle()
  }
  if(cmd==='words'){
   const target=$('vmFull')
   target.hidden=!target.hidden
   $('vmWords').setAttribute('aria-expanded',!target.hidden)
   updateTransport()
   if(target.hidden||target.textContent)return
   const lang=transcriptPack()
   target.textContent=t('正在载入…','Loading…','読み込み中…')
   try{target.textContent=await load(lang,m.id)}
   catch{target.textContent=t('该条字幕不可用','Transcript unavailable','字幕がありません')}
  }
 }
 const size=n=>n>=1048576?(n/1048576).toFixed(1)+' MiB':Math.ceil(n/1024)+' KiB'
 const running=()=>status.job?.state==='running'
 const missingDownloads=()=>downloads.filter(k=>!status.packs[k])
 const jobHint=j=>j.cancelling?t('正在取消…','Cancelling…','中止中…'):
  j.importing?t('正在导入…','Importing…','追加中…'):j.done+' / '+j.total
 function paintJob(){
  const j=status.job,bar=$('vmJob')
  if(!bar||bar.dataset.key!==j.key)return
  if(!j.importing)bar.value=j.done
  $('vmDone').textContent=jobHint(j)
 }
 function packs(){
  const job=status.job,busy=running()||saving
  const cached=Object.values(status.partial||{}).reduce((s,k)=>s+k,0)
  const total=Object.values(status.packs).reduce((s,k)=>s+k.size,cached)
  const row=key=>{
   const p=status.packs[key],exists=!!p,remote=downloads.includes(key),j=job?.key===key?job:null
   const resume=status.partial?.[key]||0
   const hint=p?.broken?t('文件损坏','Damaged','破損しています'):exists?
    p.ids.length+' / '+rows.length+'  ·  '+size(p.size)+(p.local?t(' · 本地导入',' · Local','・ローカル'):''):
    resume?t('已缓存 ','Cached ','一時保存 ')+size(resume):remote?t('未安装','Not installed','未導入'):t('仅支持本地导入','Local import only','ローカル追加のみ')
   const tag=has(key)&&(key===opts().voice||key===opts().text)?'<em>'+t('使用中','In use','使用中')+'</em>':''
   const install=resume?t('继续下载','Resume','再開'):exists?t('重新下载','Reinstall','再取得'):t('下载','Download','取得')
   const active=j&&running()
   return '<div class="vmRow"><div class="vmName"><span class="vmIcon">'+ico(key.startsWith('text-')?'captions':'voice')+'</span><span><b>'+label(key)+tag+'</b><small>'+
    (active?'<span id="vmDone">'+jobHint(j)+'</span>':hint)+'</small></span></div>'+
    (active?'<progress id="vmJob" data-key="'+key+'" aria-label="'+esc(label(key))+'" max="'+j.total+'"'+
     (j.importing?'':' value="'+j.done+'"')+'></progress>'+action('cancel','x',t('取消','Cancel','中止'),false,saving||j.cancelling):
     (remote?action('download:'+key,'download',install,exists,busy):'')+
     action('import:'+key,'folder',t('导入 ZIP','Import ZIP','ZIP を追加'),remote&&!exists,busy)+
     (exists?action('remove:'+key,'trash',t('删除','Delete','削除'),true,busy):''))+'</div>'
  }
  const feedback={failed:t('下载未完成，检查网络后可重试。','Download failed. Check your network and retry.','取得できませんでした。接続をご確認ください。'),
   badfile:t('导入失败，请检查 ZIP 内容。','Import failed. Check the ZIP.','ZIP の内容を確認してください。'),
   ready:t('已安装','Installed','追加しました'),cancelled:t('已取消','Cancelled','中止しました')}
  return '<div class="vmFoot"><small>'+t('本机占用','On disk','使用容量')+'　'+size(total)+'</small>'+
   (missingDownloads().length?action('all','download',t('下载缺少的资源','Get missing packs','未導入分を取得'),false,busy):'')+'</div>'+
   (cached&&!busy?'<div class="vmFoot"><small>'+t('未完成的下载','Partial downloads','取得中のデータ')+'　'+size(cached)+'</small>'+action('clear','trash',t('清理缓存','Clear cache','キャッシュ削除'))+'</div>':'')+
   (feedback[job?.state]?'<p role="status">'+label(job.key)+' · '+feedback[job.state]+'</p>':'')+
   [...voices,...texts].map(row).join('')
 }
 function sources(){
  return '<details id="vmSources" hidden><summary>'+t('资源来源与导入格式','Sources and import format','提供元と追加方法')+'</summary><p>'+
   t('语音和双语台词来自 yalincc/totkmap，坐标参考 stonelantern/totk-notes。中文配音为合成语音。下载仅访问公开资源，不上传存档。',
   'Audio and transcripts from yalincc/totkmap. Locations from stonelantern/totk-notes. Downloaded Chinese voices are synthetic. No saves are uploaded.',
   '音声と台詞は yalincc/totkmap、位置は stonelantern/totk-notes を参照。中国語は合成音声です。セーブデータは送信しません。')+
   '</p><p>'+t('每种语言一个 ZIP。音频示例 vm_zelda_001.webm，支持 WebM、MP3、WAV、Ogg、M4A。字幕使用 captions.json，按记忆 ID 对应整段文本。导入将替换该语言包。',
   'One ZIP per language. Use names like vm_zelda_001.webm (WebM, MP3, WAV, Ogg or M4A). For subtitles, use captions.json mapping each ID to its text. Imports replace that pack.',
   '言語別の ZIP を用意します。音声は vm_zelda_001.webm など（WebM、MP3、WAV、Ogg、M4A）。字幕は ID ごとに本文を記載した captions.json を使用します。追加するとパックが置き換わります。')+'</p></details>'
 }

 function render(){
  refreshCard()
  const el=$('vmView')
  if(!el)return
  $('vmTotal').textContent=t('已听 ','Heard ','再生済み ')+heard.size+' / '+rows.length
  let confirm=''
  if(confirming){
   const [cmd,key]=confirming.split(':')
   const msg=cmd==='reset'?t('清空当前玩家的收听记录？','Clear listening history for this player?','このプレイヤーの再生履歴を消去しますか？'):
    (cmd==='remove'?t('删除','Delete ','削除 '):t('替换','Replace ','置き換え '))+label(key)+'?'
   confirm='<div class="vmNotice"><span>'+esc(msg)+'</span>'+action('no','',t('取消','Cancel','キャンセル'))+action('yes','check',t('确认','Confirm','確定'))+'</div>'
  }
  for(const button of el.querySelectorAll('.vmTabs button'))button.setAttribute('aria-pressed',button.dataset.vcmd==='tab:'+tab)
  const issue=error||(current?.missingText?t('该条字幕不可用，可在资源管理中补充。','Subtitle missing. Check Packs.','この字幕はありません。パック管理で追加できます。'):'')
  $('vmFeedback').innerHTML=(issue?'<p class="warn" role="alert">'+esc(issue)+'</p>':'')+confirm
  if(current&&!$('vmListening'))$('vmPlayerSlot').innerHTML='<div class="vmPlayer" id="vmListening"></div>'
  if(!current)$('vmListening')?.remove()
  // The disclosure lives outside the replaceable rows, even between packs.
  $('vmSources').hidden=tab!=='packs'
  const panel=$('vmPanel'),html=tab==='listen'?playback():tab==='book'?gallery():packs()
  const focus=document.activeElement,keep=panel.contains(focus)
  const range=keep&&focus.id==='vmQuery'?[focus.selectionStart,focus.selectionEnd]:null
  if(panel.vmHtml!==html){
   panel.innerHTML=html;panel.vmHtml=html
  }
  if(tab==='book')listing()
  if(keep&&!focus.isConnected){
   const target=range?$('vmQuery'):Array.from(panel.querySelectorAll('[data-vcmd],[data-vfield]')).find(b=>
    focus.dataset.vcmd?b.dataset.vcmd===focus.dataset.vcmd:focus.dataset.vfield&&b.dataset.vfield===focus.dataset.vfield)
   target?.focus({preventScroll:true})
   if(range&&target)target.setSelectionRange(...range)
  }
  nowPlaying()
 }
 function saveChoice(key,value){
  try{
   accept(prefs({action:'config',options:{...opts(),[key]:value}},'/voices'))
   if(key==='voice')stop()
   if(key==='text'&&current)loadCaptions(current)
   if(key==='voice'||key==='enabled'||key==='radius')sensor.reset()
   if(key==='pins')focused=''
   if(key==='overlay')subtitle(current?.line||'')
   error='';paint()
  }catch{
   if($('vmPanel'))delete $('vmPanel').vmHtml
   if(gain)gain.gain.value=opts().volume/100
   error=t('未能保存播放设置。','Could not save these settings.','設定を保存できませんでした。')
  }
  render()
 }
 let queue=[],pendingPack=''
 function finishPack(){
  if(!pendingPack||running()||saving)return
  const key=pendingPack
  pendingPack=''
  if(status.job?.state!=='ready'||status.job.key!==key){queue=[];return}
  if(current&&key===opts().text)loadCaptions(current)
  if(!has(opts().voice)&&voices.includes(key))saveChoice('voice',key)
  if(opts().text!=='off'&&!has(opts().text)&&texts.includes(key))saveChoice('text',key)
  if(queue.length)task('download',queue.shift())
 }
 function watchJob(){
  const revision=++jobRevision
  clearTimeout(jobTimer)
  if(saving)return
  if(!running()){if(pendingPack)queueMicrotask(finishPack);return}
  jobTimer=setTimeout(async()=>{
   try{
    const result=await send('status')
    if(revision!==jobRevision)return
    if(result.job?.state==='running'&&result.job.key===status.job.key){
     // Polling must not reset a slider, search selection or keyboard focus.
     status.job=result.job
     paintJob();watchJob()
     return
    }
    accept({...status,job:result.job,packs:result.packs,partial:result.partial})
    paint();render()
   }catch{if(revision===jobRevision)watchJob()}
  },420)
 }
 async function task(action,key){
  if(saving)return
  if(action==='cancel'){queue=[];pendingPack=''}
  saving=true;error='';watchJob();render()
  try{
   const scope=owner
   const result=await send(action,{key,scope:scope||'manual'})
   if(result.dismissed)return
   if(action==='download'||action==='import')pendingPack=key
   if(action==='reset'){
    accept(prefs(null,'/voices'))
    if(scope===owner){sensor.reset();progress='all';page=0}
   }else{
    // A late resource response must not undo a change of player or language.
    accept({...status,job:result.job,packs:result.packs,partial:result.partial})
   }
   if(action==='remove'){
    if(key===opts().voice){
     stop()
     if(voices.some(has))saveChoice('voice',voices.find(has))
    }
    if(key===opts().text){
     if(texts.some(has))saveChoice('text',texts.find(has))
     else if(current)loadCaptions(current)
    }
   }
   paint()
  }catch{
   pendingPack='';queue=[];error=t('操作未完成，请重试。','Could not finish. Try again.','操作を完了できませんでした。')
  }finally{saving=false;watchJob();render()}
 }
 function settings(el){
  $('pageTitle').insertAdjacentHTML('afterend','<small id="vmTotal" translate="no"></small>')
  el.innerHTML='<div id="vmView" translate="no"><div class="vmTabs">'+
   categories().map(([id,name])=>'<button data-vcmd="tab:'+id+'">'+name+'</button>').join('')+
   '</div><div id="vmFeedback"></div><div id="vmPlayerSlot"></div><div id="vmPanel"></div>'+sources()+'</div>'
  $('vmSources').ontoggle=e=>{
   if(e.target.open&&!e.target.hidden)e.target.scrollIntoView({block:'nearest'})
  }
  confirming=''
  el.oninput=e=>{
   const a=e.target
   if(a.id==='vmQuery'){filter=a.value;page=0;expanded='';listing()}
   if(a.id==='vmVolume'){
    $('vmLevel').textContent=a.value+'%'
    if(gain)gain.gain.value=Number(a.value)/100
   }
  }
  el.onchange=e=>{
   const key=e.target.dataset.vfield,v=e.target.value
   if(!key)return
   if(key==='plane'||key==='progress'){
    if(key==='plane')plane=v
    else progress=v
    page=0;expanded='';listing()
   }else saveChoice(key,['volume','radius'].includes(key)?Number(v):v)
  }
  el.onclick=e=>{
   let cmd=clicked(e,'vcmd')
   if(!cmd)return
   const confirmed=cmd==='yes'&&confirming
   if(confirmed)cmd=confirming
   if(confirming||error)$('vmFeedback').replaceChildren()
   confirming='';error=''
   const [act,key]=cmd.split(':'),m=byCode.get(key)
   if(act==='toggle'){toggle();return}
   if(act==='stop'){stop();return}
   if(act==='preview'&&m){play(m);$('settingsPage').scrollTop=0;return}
   if(act==='details'&&m){expanded=expanded===m.id?'':m.id;render();return}
   if((act==='locate'||act==='guide')&&m){
    $('modal').close()
    destination(m,act==='guide');return
   }
   if(act==='opt'){saveChoice(key,!opts()[key]);return}
   if(act==='back'||act==='next'){page+=act==='next'?1:-1;expanded=''}
   if(act==='tab')tab=key
   if(act==='all'){
    queue=missingDownloads()
    if(queue.length)task('download',queue.shift())
    return
   }
   if(['reset','download','import','remove','cancel','clear'].includes(act)){
    if(!confirmed&&(act==='reset'||key&&status.packs[key]))confirming=cmd
    else{task(act,key);return}
   }
   render()
   if(confirming||['tab','back','next'].includes(act))$('settingsPage').scrollTop=0
  }
  render()
 }
 function draw(){
  if(!vault)return
  if(shown&&openedOn!==layer)dismiss()
  if(shown&&card.dataset.locale!==languageUI.locale)refreshCard()
  if(!opts().pins&&!focused){
   if(pinNodes.size){vault.replaceChildren();pinNodes.clear()}
   return
  }
  const keep=new Set(),occupied=[]
  function pin(m){
   if(!m||m.l!==layer)return
   const [x,y]=screen(m),selected=focused===m.id
   if(!Number.isFinite(x+y)||x<0||x>w||y<0||y>h||occupied.some(p=>Math.hypot(p[0]-x,p[1]-y)<26))return
   occupied.push([x,y]);keep.add(m.id)
   let b=pinNodes.get(m.id)
   if(!b){
    b=document.createElement('button')
    b.innerHTML=ico('voice')
    b.dataset.memory=m.id
    b.setAttribute('aria-controls','voiceCard')
    b.onclick=()=>showRow(m,b)
    vault.appendChild(b);pinNodes.set(m.id,b)
   }
   const stamp=[selected,shown===m,heard.has(m.id),languageUI.locale].join('|')
   if(stamp!==b.dataset.state){
    b.dataset.state=stamp;b.classList.toggle('active',selected);b.classList.toggle('heard',heard.has(m.id))
    b.setAttribute('aria-expanded',shown===m)
    b.title=identity(m)+' · '+title(m)+(heard.has(m.id)?' · '+t('已听','Heard','再生済み'):'')
    b.setAttribute('aria-label',b.title)
   }
   b.style.transform='translate('+Math.round(x-12)+'px,'+Math.round(y-12)+'px)'
  }
  if(focused)pin(byCode.get(focused))
  if(opts().pins)for(const m of rows)if(m.id!==focused)pin(m)
  for(const [id,el] of pinNodes)if(!keep.has(id)){pinNodes.delete(id);el.remove()}
 }
 try{accept(prefs(null,'/voices'))}catch{error=timeoutMsg()}
 return {settings,profile,sample,reset,pulse,draw,dismiss,get watching(){return watching()}}
})()
