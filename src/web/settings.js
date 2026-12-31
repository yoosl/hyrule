// Every shortcut opens the same dialog. Keep the live map, slot and filters intact.
const settingsSections={
 save:['存档联动','save',saveSettings],
 tracking:['定位与足迹','player',trackingSettings],
 phone:['手机地图','phone',phoneSettings],
 guidance:['寻宝导航','compass',guidanceSettings],
 voices:['声之记忆','voice',el=>voiceUI.settings(el)],
 appearance:['外观与显示','palette',appearanceSettings],
 models:['地图模型','stack',el=>modelManager.mount(el)],
 environment:['时间与天气','daylight',el=>environment.settings(el)],
 window:['窗口与悬浮','window',windowSettings],
 motion:['动画效果','motion',motionSettings],
 keys:['快捷键','keyboard',keySettings],
 backup:['进度与备份','collect',backupSettings],
 updates:['关于与更新','download',updateSettings]
}
function settingsOpen(){return $('modal').open&&!!$('settingsCenter')}
function showSettings(key='save'){
 if(!Object.hasOwn(settingsSections,key)||sync.selecting)return
 if(!settingsOpen()){
  const links=Object.entries(settingsSections).map(([id,[title,icon]])=>
   '<button data-settings="'+id+'" aria-controls="settingsPage">'+ico(icon)+title+'</button>').join('')
  showModal('设置中心','<div id="settingsCenter"><nav id="settingsNav" aria-label="设置分类">'+links+
   '<span class="settingsVersion"><span data-app-name translate="no">'+languageUI.brand+'</span> · '+esc(changelog[0].version)+'</span></nav>'+
   '<section id="settingsPage" aria-labelledby="pageTitle"></section><div id="settingsNotice" role="status" hidden></div></div>')
  $('dialogTitle').insertAdjacentHTML('afterbegin',ico('settings'))
  $('dialogTitle').insertAdjacentHTML('afterend','<label id="languageChoice" translate="no"><span>语言 / Language</span><select id="language" aria-label="语言 / Language"><option value="zh-CN">简体中文</option><option value="en">English</option><option value="ja">日本語</option></select></label>')
  const picker=$('language')
  const labelLanguage=()=>{
   const label={'ja':'言語','zh-CN':'语言 / Language',en:'Language'}[languageUI.locale]
   picker.previousElementSibling.textContent=label;picker.setAttribute('aria-label',label)
  }
  picker.value=languageUI.locale;labelLanguage()
  picker.onchange=()=>{
   try{
    const {language}=prefs({language:picker.value},'/language')
    languageUI.use(language);labelLanguage()
    if($('settingsPage')?.dataset.page==='phone')showSettings('phone')
    if($('settingsPage')?.dataset.page==='voices')showSettings('voices')
    if($('settingsPage')?.dataset.page==='environment')showSettings('environment')
    if(forgeMapActive()&&forge.entry){forge.type='all';prepareSites(false)}
    paint()
    $('settingsQuery').value=''
    $('settingsQuery').oninput()
   }catch{picker.value=languageUI.locale;notify('无法保存语言偏好')}
  }
  setupSearch()
  $('settingsNav').onclick=e=>{
   const page=clicked(e,'settings')
   if(page)showSettings(page)
  }
  $('settingsNav').onkeydown=e=>{
   const tabs=all('[data-settings]:not([hidden])'),n=tabs.indexOf(e.target)
   if(n<0||!['ArrowUp','ArrowDown','ArrowLeft','ArrowRight','Home','End'].includes(e.key))return
   e.preventDefault()
   const delta=['ArrowUp','ArrowLeft'].includes(e.key)?-1:1
   const index=e.key==='Home'?0:e.key==='End'?tabs.length-1:(n+tabs.length+delta)%tabs.length
   tabs[index].click()
  }
  $('settingsButton').setAttribute('aria-expanded','true')
 }
 const [title,,render]=settingsSections[key],page=$('settingsPage')
 if(document.querySelector('[data-settings="'+key+'"]').hidden){
  $('settingsQuery').value='';$('settingsQuery').oninput()
 }
 $('settingsNotice').hidden=true
 page.dataset.page=key
 page.innerHTML='<div class="spread settingsHeading"><h3 id="pageTitle">'+title+'</h3></div><div id="settingsFields"></div>'
 for(const item of all('[data-settings]')){
  if(item.dataset.settings===key){
   item.setAttribute('aria-current','page')
   item.focus({preventScroll:true})
  }else item.removeAttribute('aria-current')
 }
 render($('settingsFields'))
 page.scrollTop=0
}
function saveSettings(el){
 const active=isLinked()
 $('pageTitle').after(Object.assign(document.createElement('small'),{textContent:active?'每 2 秒检查存档':'手动记录'}))
 el.innerHTML=(active?
  '<div id="syncSummary" aria-live="polite"></div><label for="saveChoice">存档范围</label>'+
  '<div class="slotActions"><select id="saveChoice"></select><button id="autoConnect" class="border">'+ico('reset')+'刷新</button></div>':
  '<div class="saveFacts"><b>当前使用手动记录</b><p>连接存档后，地图会显示游戏中的收集进度。切回手动模式即可继续编辑原来的记录。</p><button class="ts-button" id="autoConnect">连接存档</button></div>')+
  '<h4>存档来源</h4><div id="sources"><button class="border" data-source="auto">'+ico('search')+'自动查找</button>'+
  '<button class="border" data-source="file">'+ico('file')+'选择文件</button>'+
  '<button class="border" data-source="folder">'+ico('folder')+'选择目录</button></div>'+
  '<p id="sourceResult" class="warn" role="status"></p>'+
  '<p>本页选择仅对本次运行生效。要记住存档来源和范围，请使用新手引导。</p>'+
  '<button class="link" id="introAgain">'+ico('compass')+'重新打开新手引导</button>'+
  '<div id="levelOptions" translate="no"></div>'+
  '<div class="settingsFoot"><span>'+ico('lock')+'只读访问游戏存档</span>'+
  (active?'<button class="link" id="disconnect">切回手动模式'+ico('right')+'</button>':'')+'</div>'
 window.levelUI?.settings()
 $('introAgain').onclick=()=>startupGuide.show()
 if(active){
  fillSync()
  $('saveChoice').onchange=e=>{
   sync.choice=e.target.value;sync.version++;sync.error='checking'
   resetTrail();refreshSignal();drawStatus();poll()
  }
  $('disconnect').onclick=()=>stopSync()
 }
 $('autoConnect').onclick=()=>{
  if(!active){connect();showSync()}
  else{sync.version++;sync.error='checking';drawStatus();poll()}
 }
 all('[data-source]',el).forEach(b=>b.onclick=()=>selectSource(b.dataset.source))
}
function trackingSettings(el){
 el.innerHTML='<div class="liveInfo"><span id="signalStatus"></span><b id="liveLocation"></b></div>'+
  '<div class="trackOptions">'+
  trackSwitch('realtime','实时定位','读取游戏中的坐标和朝向，断开时显示存档位置')+
  trackSwitch('follow','跟随玩家','让玩家保持在地图中心，拖动地图可暂停跟随')+
  trackSwitch('autoLayer','自动切层','随玩家位置切换天空、地表和地底')+
  trackSwitch('record','记录实时轨迹','定位有效时在本机记录路线，暂停后保留已有足迹')+
  trackSwitch('popup','新服装提醒','收集新服装时弹出通知，关闭后仍保留收集动态')+'</div>'+
  '<p>实时定位适用于 totk-recomp 0.5.4 和游戏 1.4.3。固定文件或槽位时使用存档位置。</p>'
 all('[data-track]',el).forEach(b=>b.onclick=()=>setTracking(b.dataset.track))
 updatePlayerDock()
}
function appearanceSettings(el){
 el.append(themePicker)
 languageUI.refresh(themePicker)
 themePicker.hidden=false
 el.insertAdjacentHTML('beforeend','<div class="trackOptions"><button id="settingsLabels"><span>显示地图地名<small>在地图上显示区域与地点名称</small></span><i></i></button></div>')
 const toggle=$('settingsLabels')
 flip(toggle,labels)
 toggle.onclick=()=>{$('names').click();flip(toggle,labels)}
 viewOptions(el.querySelector('#settingsLabels').parentElement)
 sidebar.settings(el)
 relief.settings(el)
}
const sharedInfo=read('sharedInfo')
function fillBackup(){
 const panel=$('backupFacts')
 const origin=isLinked()?(sync.last?slotName(sync.last):'等待读档'):'手动记录'
 $('backupOrigin').textContent=sync.error&&sync.last?origin+' · 上次进度':origin
 const cards=[[baseItems,'原版'],[zgwItems,'ZGW 新增']].map(([ar,name])=>{
  const lines=[[ar.filter(boxed),'宝箱获取'],[ar.filter(i=>!boxed(i)),'非宝箱获取']].map(([set,title])=>
   '<div class="statline"><span>'+title+'</span><b>'+count(set)+' / '+set.length+'</b></div>').join('')
  return '<div class="saveFacts"><b>'+name+'</b><strong>'+count(ar)+' / '+ar.length+'</strong>'+lines+'</div>'
 }).join('')
 const extra=isLinked()&&sync.last?'ZGW 背包持有 '+zgwItems.filter(a=>sync.owned.has(a.id)).length+' 件 · 已开特制宝箱 '+zgwItems.filter(a=>sync.opened.has(a.id)).length+' / 159':''
 const html='<div class="spread"><b>全部服装　'+count(wearable)+' / 312</b><span>收藏 '+stars.size+' 件</span></div>'+
  '<div class="backupGrid">'+cards+'</div>'+(extra?'<p>'+extra+'</p>':'')
 if(html!==panel.dataset.last){panel.innerHTML=html;panel.dataset.last=html}
 $('export').disabled=!!$('export').dataset.busy||isLinked()&&!sync.last
}
function backupSettings(el){
 const linked=isLinked()
 $('pageTitle').insertAdjacentHTML('afterend','<small id="backupOrigin"></small>')
 el.innerHTML='<div id="backupFacts"></div><h4>'+(linked?'存档收集清单':'手动记录')+'</h4>'+
  '<p>'+(linked?'导出当前服装进度与收藏。合并旧记录前，请在「存档联动」中切回手动模式。':
  '导出手动标记和收藏，或选择以前导出的 JSON 合并记录。重复的项目只保留一份。')+'</p>'+
  '<div class="ctrls"><button class="ts-button" id="export">'+ico('download')+(linked?'导出当前收集清单':'导出进度')+'</button>'+
  (linked?'':'<button class="border" id="import">'+ico('upload')+'合并进度</button>')+'</div>'+
  '<p id="backupHint" role="status">备份文件不含游戏存档、地图点位和探索轨迹。</p>'+
  '<h4>共享地图资源</h4><div class="statline" id="sharedFiles"><span>data · '+(sharedInfo.bytes/1048576).toFixed(1)+' MiB</span><b>'+sharedInfo.files+' 个文件已校验</b></div>'+
  '<p>'+(sharedInfo.updated?'已加载 '+sharedInfo.updated+' 个增量文件。':'')+'升级时保留 data 文件夹。换电脑时请保留固定入口、版本程序、atlas-release.json 和整个 data 文件夹。</p>'
 fillBackup()
 const button=$('export'),hint=$('backupHint')
 button.onclick=async()=>{
  button.dataset.busy='true';button.disabled=true
  try{
   const result=await request('/export',snapshot())
   if(result.ok){button.textContent='已导出进度';hint.textContent='清单已保存为 JSON 文件。'}
  }catch{hint.textContent='导出失败，请检查文件位置和写入权限。'}
  finally{delete button.dataset.busy;if(button.isConnected)fillBackup()}
 }
 if(!linked){
  if(!canSave)hint.textContent='无法保存本地记录，请在关闭前导出进度。'
  $('import').onclick=()=>$('loadFile').click()
 }
}
$('settingsButton').onclick=()=>showSettings()
$('modal').addEventListener('close',()=>{
 if($('modal').open)return
 $('settingsButton').setAttribute('aria-expanded','false')
 if($('settingsCenter'))$('dialogBody').replaceChildren()
})
document.addEventListener('keydown',e=>{
 if(e.isComposing||e.altKey||e.metaKey||e.repeat||e.target.matches?.('input,select,textarea,[contenteditable]'))return
 if($('modal').open&&!settingsOpen())return
 const theme=e.key.toLowerCase()==='t'&&!e.ctrlKey
 if(!theme&&!(e.ctrlKey&&e.code==='Comma'))return
 e.preventDefault()
 if(settingsOpen()&&(!theme||$('settingsPage').dataset.page==='appearance'))$('modal').close()
 else{
  showSettings(theme?'appearance':'save')
  if(theme)themePicker.querySelector('.active')?.focus({preventScroll:true})
 }
})
