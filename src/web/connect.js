// First-run setup and the read-only LAN companion. Opening either page
// does not change the current save selection or start a listener.
const startupGuide=(()=>{
 let config={first:false,mode:'auto',slot:'auto',edition:'all',layer:'ground'}
 try{config=prefs(null,'/intro')}catch{}
 let draft=null
 const tr=(cn,en)=>draft.lang==='en'?en:languageUI.text(cn,draft.lang)
 const list=(rows,val)=>rows.map(([id,text])=>'<option value="'+esc(id)+'" '+(id===val?'selected':'')+'>'+esc(text)+'</option>').join('')
 function begin(){
  if(config.first){show(true);return}
  if(config.mode!=='manual')connect(config.slot)
  else{workshopSync(null,'manual');drawStatus()}
  if(!navState.restored&&(config.edition!=='all'||config.layer!=='ground')){
   library=config.edition;layer=config.layer;updateList(false);fit()
  }
 }
 function show(first=false){
  if(draft)return
  draft={first,step:0,lang:languageUI.locale,mode:first||isLinked()?'current':'manual',slot:sync.choice,edition:library,
   layer,labels,tracking:{...tracking},build:tracking.realtime?'recomp':'save',busy:false,slots:[],issue:'',loaded:false}
  showModal('新手引导','<section id="firstRun" translate="no"></section>')
  $('dialogTitle').setAttribute('translate','no')
  $('firstRun').onclick=click
  $('firstRun').onchange=e=>{
   if(e.target.id==='introSlot')draft.slot=e.target.value
   if(e.target.id==='introLayer')draft.layer=e.target.value
   if(e.target.id==='introEdition')draft.edition=e.target.value
   if(e.target.id==='introBuild'){draft.build=e.target.value;draft.tracking.realtime=draft.build==='recomp';render()}
  }
  render()
 }
 function done(){
  const first=draft?.first
  if(draft&&!first&&draft.loaded)try{prefs({cancel:true},'/intro')}catch{}
  draft=null
  $('dialogTitle').removeAttribute('translate')
  $('cancel').disabled=false
  if(first){
   try{config=prefs({skip:true},'/intro')}catch{config.first=false}
   begin()
  }
 }
 $('modal').addEventListener('cancel',e=>{if(draft?.busy)e.preventDefault()})
 $('modal').addEventListener('close',()=>{if(draft&&!$('modal').open)done()})
 function choices(key,value,label,detail,selected){
  return '<button class="introCard" data-intro="'+key+'" data-value="'+value+'" aria-pressed="'+selected+'"><span><b>'+label+'</b><small>'+detail+'</small></span>'+ico('check')+'</button>'
 }
 function picker(id,text,rows,value){
  return '<label class="introSelect">'+text+'<select id="'+id+'">'+list(rows,value)+'</select></label>'
 }
 function slots(){
  const d=draft,rows=[['auto',tr('跟随所有玩家的最新存档','Latest save across players')]],seen=new Set()
  for(const s of [...d.slots].sort((a,b)=>a.id.localeCompare(b.id))){
   const label=languageUI.text(s.label,d.lang)
   if(!seen.has(s.group)){seen.add(s.group);rows.push([s.group,label+' · '+tr('最新存档','Latest save')])}
   rows.push([s.id,label+' · '+(s.slot||'progress.sav')+' · '+(s.pending?tr('读取中','Reading'):saveTime(s.ms,true))])
  }
  if(!rows.some(r=>r[0]===d.slot))d.slot='auto'
  return rows
 }
 async function preview(mode){
  const d=draft
  d.busy=true;d.error='';render()
  try{
   const info=await request('/intro',{preview:mode})
   if(d!==draft)return
   if(!info.cancelled){
    Object.assign(d,{mode:info.mode,slots:info.slots,issue:info.issue,loaded:true})
    if(mode!=='current')d.slot='auto'
   }
  }catch{d.error=tr('无法读取，请检查文件或目录后重试。','Could not read this source. Check the path and try again.')}
  finally{if(d===draft){d.busy=false;render()}}
 }
 function render(){
  const d=draft
  const steps=[tr('语言','Language'),tr('存档','Save'),tr('游戏版本','Game'),tr('地图偏好','Map')]
  const heads=[tr('欢迎来到海拉鲁','Welcome to Hyrule'),tr('从哪里读取进度？','Where is your progress?'),tr('选择游戏和服装版本','Choose your game and wardrobe'),tr('设置地图视野','Make the map yours')]
  const tips=[tr('选择界面语言，随时可以在设置中切换。','Choose a language. You can change it in Settings.'),
   tr('只读访问。完成引导后记住此来源和范围。','Read-only access. The source and scope are saved when you finish.'),
   tr('按实际运行的版本选择定位方式。此处只调整地图。','Match your game to the tracking mode. This only affects the map.'),
   tr('启用跟随后，地图将以玩家为中心。拖动可暂停。','Following centers the map on the player. Drag to pause.')]
  $('dialogTitle').textContent=tr('新手引导','Quick setup')
  let html='<div class="introSteps">'+steps.map((s,i)=>'<span class="'+(d.step===i?'now':i<d.step?'done':'')+'"><i>'+(i+1)+'</i>'+s+'</span>').join('')+'</div>'+
   '<div class="introMain"><h2>'+heads[d.step]+'</h2><p>'+tips[d.step]+'</p>'
  if(d.step===0)html+='<div class="introLanguage">'+choices('lang','zh-CN','简体中文','海拉鲁大陆',d.lang==='zh-CN')+choices('lang','en','English','hyrule',d.lang==='en')+choices('lang','ja','日本語','ハイラル大陸',d.lang==='ja')+'</div>'
  if(d.step===1){
   html+='<div class="introSources">'+[['auto',tr('自动查找','Detect')],['folder',tr('选择目录','Folder')],['file',tr('选择文件','File')],['manual',tr('手动记录','Manual')]].map(([k,v])=>
     '<button data-intro="source" data-value="'+k+'" aria-pressed="'+(k===d.mode)+'">'+v+'</button>').join('')+'</div>'
   if(d.busy)html+='<p>'+tr('正在读取存档信息…','Checking saves…')+'</p>'
   else if(d.mode==='manual')html+='<p>'+tr('不连接游戏，使用本地手动收集记录。','Use manual progress without connecting to a game.')+'</p>'
   else{
    html+=picker('introSlot',tr('玩家与槽位','Player and slot'),slots(),d.slot)
    html+='<p>'+(d.slots.length?tr('已发现 '+d.slots.length+' 个槽位。固定文件或槽位时使用存档位置。',d.slots.length+' slots found. Pinned files and slots use saved positions.'):
     tr('未发现可用存档。可指定 profile 目录或 progress.sav，也可以继续等待自动查找。','No save yet. Select a profile folder or progress.sav, or continue with auto-detection.'))+'</p>'
   }
  }
  if(d.step===2){
   html+=picker('introBuild',tr('游戏版本与定位','Game and positioning'),[
    ['recomp',tr('totk-recomp 0.5.4 · 游戏 1.4.3 · 实时优先','totk-recomp 0.5.4 · Game 1.4.3 · Live first')],
    ['save',tr('其他版本 / 仅使用存档位置','Other versions / Save positions only')]],d.build)
   html+=picker('introEdition',tr('服装图鉴范围','Wardrobe collection'),[['all',tr('全部服装','All outfits')],['base',tr('仅原版','Base game')],['zgw',tr('仅 ZGW 模组','ZGW mod')]],d.edition)
   if(d.mode==='manual')html+='<small>'+tr('手动记录模式下不启用定位。','Location tracking stays off in manual mode.')+'</small>'
  }
  if(d.step===3){
   html+=picker('introLayer',tr('初始图层','Starting layer'),[['sky',tr('天空','Sky')],['ground',tr('地表','Surface')],['depths',tr('地底','Depths')]],d.layer)
   for(const [key,text] of [['labels',tr('显示地名','Place names')],['follow',tr('跟随玩家','Follow player')],['autoLayer',tr('随玩家自动切层','Switch layers with player')]]){
    html+='<button class="introToggle" data-intro="toggle" data-value="'+key+'" aria-pressed="'+(key==='labels'?d.labels:d.tracking[key])+'">'+text+'<i></i></button>'
   }
  }
  html+='</div><div class="introError" role="status">'+esc(d.error||'')+'</div><div class="introFoot"><button data-intro="skip">'+(d.first?tr('跳过','Skip'):tr('取消','Cancel'))+'</button>'+
    (d.step?'<button class="border" data-intro="back">'+tr('上一步','Back')+'</button>':'')+
    '<button class="introNext" data-intro="next">'+(d.step===3?tr('进入地图','Open map'):tr('下一步','Next'))+ico('right')+'</button></div>'
  $('firstRun').innerHTML=html
  for(const b of all('#firstRun button,#firstRun select,#cancel'))b.disabled=d.busy
  if(!$('firstRun').querySelector('button:focus'))$('firstRun').querySelector('[data-intro=next]')?.focus({preventScroll:true})
 }
 function apply(){
  const d=draft
  try{
   config=prefs({mode:d.mode,slot:d.slot,edition:d.edition,layer:d.layer},'/intro')
   d.first=false;d.loaded=false
   prefs({language:d.lang},'/language')
   if(prefs(d.tracking,'/tracking').warn)throw Error()
   languageUI.use(d.lang)
   if(forge.open)closeForge()
   if(trail.open)toggleTrail(false)
   if(exploring)exploreMode(false)
   if(chosen)back(true)
   if(navState.tab)setNav('')
   tracking=d.tracking;labels=d.labels;save()
   custom=null;resetFilters();layer=d.layer;library=d.edition;navState.restored=false
   fit();updateList();saveView()
   if(d.mode==='manual')stopSync(false)
   else connect(d.slot)
   done();$('modal').close()
   notify(d.lang==='en'?'Setup saved':languageUI.text('入门设置已保存'))
  }catch{d.error=tr('未能保存全部设置，请检查本地目录权限后重试。','Could not save all settings. Check local file permissions and try again.');render()}
 }
 function click(e){
  const b=e.target.closest('[data-intro]'),d=draft
  if(!b||!d||d.busy)return
  const a=b.dataset.intro,v=b.dataset.value
  d.error=''
  if(a==='skip'){$('modal').close();return}
  if(a==='lang')d.lang=v
  if(a==='source')return preview(v)
  if(a==='toggle'){
   if(v==='labels')d.labels=!d.labels
   else d.tracking[v]=!d.tracking[v]
  }
  if(a==='back')d.step--
  if(a==='next'){
   if(d.step===3)return apply()
   d.step++
   if(d.step===1&&!d.loaded)return preview(d.mode)
  }
  render()
 }
 return {begin,show}
})()

function phoneSettings(el){
 const t=(zh,en)=>languageUI.locale==='en'?en:languageUI.text(zh)
 const root=document.createElement('section')
 root.id='phonePanel';root.translate=false
 el.append(root)
 let last='',busy=false,timer
 const current=()=>root.isConnected&&$('modal').open
 function draw(s){
  const signature=JSON.stringify([s.active,s.choices,s.url])
  if(last!==signature){
   const prev=$('phoneIP')?.value
   last=signature
   $('settingsButton').classList.toggle('sharing',s.active)
   const intro=t('让手机或平板连接电脑所在的局域网。地图支持跟随、搜索地标和选点导航。','Connect a phone or tablet to the same LAN for tracking, landmark search and guidance.')
   root.innerHTML='<div class="phoneState"><i></i><strong id="phoneStatus"></strong></div><p>'+intro+'</p>'+
    (s.active?'<div class="phoneLink"><img id="phoneQR" alt="'+t('连接二维码','Pairing QR code')+'"><div><b>'+t('用手机相机扫码','Scan with your camera')+'</b><p>'+t('或复制下方链接，在手机浏览器打开。刷新后旧链接失效。','Or open the link in your mobile browser. Refreshing revokes the old link.')+'</p>'+
      '<input id="phoneURL" readonly aria-label="'+t('手机地图链接','Map link')+'"><button id="phoneCopy" class="border">'+t('复制链接','Copy link')+'</button></div></div>':
     '<div class="phoneArt">'+ico('phone')+ico('compass')+'</div>')+
    (s.choices.length?'<div class="phoneActions"><select aria-label="'+t('电脑局域网地址','PC address')+'" id="phoneIP">'+s.choices.map(ip=>'<option>'+esc(ip)+'</option>').join('')+'</select>'+
     (s.active?'<button class="border" id="phoneRotate">'+t('刷新链接','New link')+'</button><button class="border" id="phoneOff">'+t('停止共享','Stop sharing')+'</button>':
     '<button id="phoneOn" class="introNext">'+t('开启手机地图','Start sharing')+'</button>')+'</div>':
     '<p class="warn">'+t('未检测到局域网地址。请连接家庭网络后重试。','No LAN address found. Connect to your home network and try again.')+'</p>')+
    '<div id="phoneFeedback" role="status"></div><small>'+t('在「时间与天气」中可以关闭手机端的时间、天气和预览共享。','Turn off sharing in Time & weather to hide the clock, weather and previews on your phone.')+' '+t('仅在可信的局域网使用。HTTP 连接未经加密，持有链接的同网设备可查看位置。退出客户端后共享结束。','Use a trusted LAN. HTTP is unencrypted. Anyone on this network with the link can see your position until sharing stops or the app exits.')+'</small>'+
    '<details><summary>'+t('连接不上？','Connection help')+'</summary><p>'+t('确认手机和电脑在同一网络，避开访客网络。多网卡时选择手机所在网络的地址。若 Windows 询问防火墙权限，只允许可信的专用网络。','Use the same non-guest network and select its address. If Windows prompts for firewall access, allow only your trusted private network.')+'</p></details>'
   if($('phoneIP'))$('phoneIP').value=s.ip||(s.choices.includes(prev)?prev:s.choices[0])
   if(s.active){
    $('phoneQR').src=s.qr;$('phoneURL').value=s.url
    $('phoneCopy').onclick=async()=>{
     try{await navigator.clipboard.writeText(s.url);$('phoneFeedback').textContent=t('链接已复制','Link copied')}
     catch{$('phoneURL').select();$('phoneFeedback').textContent=t('请按 Ctrl + C 复制','Press Ctrl + C to copy')}
    }
    $('phoneRotate').onclick=()=>send($('phoneIP').value===s.ip?'refresh':'start')
    $('phoneOff').onclick=()=>send('stop')
   }else if($('phoneOn'))$('phoneOn').onclick=()=>send('start')
  }
  root.classList.toggle('on',s.active)
  $('phoneStatus').textContent=!s.active?t('共享已关闭','Sharing off'):s.connected?t('手机地图已连接','Mobile map connected'):t('共享已开启 · 等待连接','Sharing on · Waiting for a device')
 }
 async function send(action){
  if(!current()||busy)return
  busy=true;clearTimeout(timer)
  try{
   const data={action}
   if(action==='start')data.ip=$('phoneIP').value
   const s=await request('/phone',data)
   $('settingsButton').classList.toggle('sharing',s.active)
   if(current())draw(s)
  }catch{
   if(current()){
    const err=t('连接失败，请检查本机网络地址后重试。','Unable to connect. Check the selected address.')
    if($('phoneFeedback'))$('phoneFeedback').textContent=err
    else root.textContent=err
   }
  }finally{
   busy=false
   if(current())timer=setTimeout(()=>send('status'),2200)
  }
 }
 send('status')
}
