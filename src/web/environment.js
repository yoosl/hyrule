// Time is sampled from the game. Never advance it on a browser timer.
const environment=(()=>{
 const dock=$('environmentDock'),art=weatherArt
 const messages={
  live:'与玩家当前位置同步',preview:'手动预览仅影响地图显示，不会修改游戏。',
  paused:'游戏界面已打开，暂时保留当前读数。',offline:'游戏未运行',waiting:'连接存档并进入大世界后自动同步。',
  off:'实时定位已关闭。请在「定位与足迹」中开启。',
  version:'当前游戏版本暂不支持环境同步。',
  profile:'当前存档与游戏中的玩家不匹配。',pinned:'请将存档范围切换为自动选择。',
  denied:'无法只读连接游戏。',loading:'正在等待场景稳定。',disconnected:'环境同步暂时中断。',
  shrine:'离开神庙后恢复同步。',interior:'返回大世界后恢复同步。'
 }
 const optionsList=[
  ['lighting','3D 昼夜光照','天空和地表的光照随时间变化，地表的阴影和窗灯也会变化。关闭后使用固定光照。'],
  ['visible','显示时间天气组件','在地图上查看时钟和天气，点击可展开详情。'],
  ['clock','同步游戏时间','跟随游戏时钟，包括休息和读档后的时间变化。'],
  ['weather','同步当前天气','显示玩家所在位置的天气，移动地图不会改变读数。'],
  ['share','同步到手机地图','仅在手机地图已开启时共享读数，包含手动预览。']
 ]
 const phases=['深夜','黎明','清晨','上午','正午','午后','黄昏','夜晚']
 const phase=m=>phases[[270,360,480,720,900,1050,1140,1440].findIndex(v=>m<v)]
 let options={visible:true,clock:true,weather:true,share:true,minute:720,kind:'clear',lighting:true,strength:100},preview=false
 let reading={status:'waiting',source:'example',minute:720,weather:'clear'},stamp=0,previousKey=''
 const example=status=>({status,source:'example',minute:options.clock?720:null,weather:options.weather?'clear':null})
 function reset(status='waiting'){
  stamp=0
  if(!preview)reading=example(status)
  paintState()
 }
 function receive(sample){
  if(preview)return
  const data=sample.environment
  if((sample.status==='live'&&sample.group!==sync.last?.group)||['waiting','profile','pinned','off','denied','version'].includes(sample.status)){
   reset(sample.status==='live'?'profile':sample.status);return
  }
  if(data&&data.source!=='preview'){
   reading={...data,minute:options.clock?data.minute:null,weather:options.weather?data.weather:null}
   stamp=performance.now()
  }else if(sample.status==='disconnected'){
   reading=reading.source==='example'?example('disconnected'):{...reading,source:'held',status:'disconnected'}
  }else return
  paintState()
 }
 function commit(next,on){
  try{
   const result=prefs({options:next,preview:on},'/environment')
   options=result.options;preview=result.preview;reading=result.reading;stamp=performance.now()
   paintState(true)
   return true
  }catch{notify('时间与天气设置未保存。');return false}
 }
 function paintState(force=false,instant=false){
  const locale=languageUI.locale,r=reading
  const key=[r.source,r.status,r.minute,r.weather,locale].join('|')
  if(!force&&key===previousKey)return
  previousKey=key
  relief.setWeather(r)
  relief.setLighting(mapLight(r,options),instant)
  const empty=r.minute==null&&!r.weather
  dock.hidden=!options.visible||empty
  dock.dataset.source=r.source
  if(!dock.hidden)dock.innerHTML=art.strip(r,locale)
  const view=$('envView')
  if(!view)return
  view.dataset.source=r.source
  view.classList.toggle('envNight',art.night(r.minute))
  const badge=art.badge(r,locale)
  $('envStamp').textContent=empty?'同步已关闭':badge
  $('envIcon').innerHTML=art.icon(r.weather,r.minute)
  $('envTime').textContent=art.clock(r.minute)||'—'
  $('envPhase').textContent=r.minute!=null?phase(r.minute):'时间已隐藏'
  $('envWeather').textContent=r.weather?art.label(r.weather,locale):'天气已隐藏'
  $('envHint').textContent=empty?'开启时间或天气同步，也可以使用手动预览。':
    messages[r.status]||messages.waiting
  $('envResume').hidden=!preview
  $('envPreview').hidden=preview
  $('envEditor').hidden=!preview
  for(const b of all('[data-env]'))flip(b,options[b.dataset.env])
  if($('envPower'))$('envPower').hidden=!options.lighting
 }
 function editor(el,full){
  const toggle=([k,name,hint])=>'<button data-env="'+k+'"><span>'+name+
    (full?'<small>'+hint+'</small>':'')+'</span><i></i></button>'
  const lightControls=full||(relief.active&&layer!=='depths')?'<div class="trackOptions envControls envIllumination">'+
    toggle(optionsList[0])+'</div><div id="envPower"><div class="envEditHead">'+
    '<label for="envStrength">昼夜效果强度</label><output for="envStrength" id="envAmount"></output></div>'+
    '<input id="envStrength" type="range" min="10" max="100" step="1"></div>':''
  el.innerHTML='<section id="envView"><div class="envTop"><span id="envStamp"></span>'+
    '<span id="envPhase"></span></div><div class="envFace"><span id="envIcon"></span>'+
    '<time id="envTime"></time><b id="envWeather"></b></div>'+
    '<div class="envRule" aria-hidden="true"></div><small id="envHint"></small></section>'+
    '<div id="envEditor" hidden><div class="envEditHead"><label for="envSlider">预览时间</label>'+
    '<output id="envDraft" for="envSlider"></output></div>'+
    '<input id="envSlider" type="range" min="0" max="1439" step="1">'+
    '<div class="envPresets">'+[[360,'清晨'],[720,'正午'],[1080,'黄昏'],[1320,'夜晚']].map(([m,n])=>
     '<button type="button" class="border" data-minute="'+m+'">'+n+'</button>').join('')+'</div>'+
    '<label class="envSelect"><span>预览天气</span><select id="envSelect" translate="no"></select></label></div>'+
    '<div class="envActions"><button id="envPreview" class="border">'+ico('daylight')+'手动预览</button>'+
    '<button id="envResume" class="ts-button" hidden>'+ico('reset')+'恢复同步</button>'+
    (full?'':'<button id="envSettings" class="border">'+ico('settings')+'环境设置</button>')+'</div>'+
    lightControls+
    (full?'<div class="trackOptions envControls">'+optionsList.slice(1).map(toggle).join('')+'</div>'+
      '<p class="envNote">自动同步需要开启存档联动和实时定位。仅支持已验证的游戏版本。</p>':'')
  const slider=$('envSlider'),select=$('envSelect'),strength=$('envStrength')
  if(strength){
   strength.oninput=()=>{
    $('envAmount').value=strength.value+'%'
    relief.setLighting(mapLight(reading,{...options,strength:+strength.value}),true)
   }
   strength.onchange=()=>{
    if(!commit({...options,strength:+strength.value},preview)){refresh();fill()}
   }
  }
  function fill(){
   if(strength){
    strength.value=options.strength
    $('envAmount').value=options.strength+'%'
   }
   slider.value=options.minute
   slider.setAttribute('aria-valuetext',art.clock(options.minute))
   $('envDraft').value=art.clock(options.minute)
   select.replaceChildren(...art.keys.map(k=>new Option(art.label(k,languageUI.locale),k)))
   select.value=options.kind
   paintState(true)
  }
  $('envPreview').onclick=()=>{if(commit(options,true)){fill();slider.focus({preventScroll:true})}}
  $('envResume').onclick=()=>{if(commit(options,false))$('envPreview').focus({preventScroll:true})}
  if(!full)$('envSettings').onclick=()=>showSettings('environment')
  slider.oninput=()=>{
   const minute=+slider.value
   $('envDraft').value=art.clock(minute)
   slider.setAttribute('aria-valuetext',art.clock(minute))
   reading={source:'preview',status:'preview',minute,weather:select.value}
   paintState(false,true)
  }
  slider.onchange=select.onchange=()=>{
   if(!commit({...options,minute:+slider.value,kind:select.value},true))refresh()
   fill()
  }
  for(const b of all('[data-minute]',el))b.onclick=()=>{slider.value=b.dataset.minute;slider.onchange()}
  for(const b of all('[data-env]',el))b.onclick=()=>{
   const k=b.dataset.env
   commit({...options,[k]:!options[k]},preview)
  }
  fill()
 }
 function refresh(){
  try{
   const result=prefs(null,'/environment')
   options=result.options;preview=result.preview;reading=result.reading;stamp=performance.now()
  }catch{reading=example('disconnected')}
  paintState(true)
 }
 function open(){
  closePop()
  showModal('时间与天气','<div id="envDetail"></div>')
  editor($('envDetail'),false)
  $('dialogBody').scrollTop=0
 }
 dock.onclick=open
 new MutationObserver(()=>{paintState(true)}).observe(document.documentElement,{attributes:true,attributeFilter:['lang']})
 setInterval(()=>{
  if(!preview&&reading.source==='live'&&performance.now()-stamp>3400)receive({status:'disconnected'})
 },1000)
 refresh()
 return {receive,reset,open,settings:el=>editor(el,true),get reading(){return {...reading}}}
})()
