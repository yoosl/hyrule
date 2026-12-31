// The host does all I/O and signature checks. Render only signed notes as text.
const updateView={state:null,timer:0,seq:0,notified:''}
const updateBytes=n=>n>=1048576?(n/1048576).toFixed(2)+' MiB':n>=1024?(n/1024).toFixed(1)+' KiB':n+' B'
// The receipt belongs to the last install, never to the next update.
function dismissUpdateNotice(){
 const notice=$('updateResult')
 if(!notice)return
 notice.hidden=true
 notice.textContent=''
 notice.dataset.dismissed='true'
}
function showUpdateNotice(superseded=false){
 const notice=$('updateResult')
 if(!notice?.hidden||notice.dataset.dismissed||!settingsOpen())return
 try{
  const {result}=prefs({action:'notice'},'/updates')
  if(result&&!superseded){notice.textContent=result;notice.hidden=false}
 }catch{} // A missing notice must not block the update controls.
}
function updateSettings(el){
 el.innerHTML='<section id="releaseStatus" class="saveFacts"><div class="updateTop"><div class="uCompass">'+ico('compass')+'</div><div><small data-app-name translate="no">'+languageUI.brand+'</small><strong id="updateVersion">'+esc(changelog[0].version)+'</strong></div><span>正式版</span></div>'+
 '<p id="updateMessage" role="status">正在读取更新状态…</p><div id="updateStats"></div>'+
 '<div id="updateActions" class="deskActions"><button id="updateCheck" class="navPrimary">'+ico('reset')+'检查更新</button><button id="updateGo" class="navPrimary" hidden></button><button class="link" id="updateNotesButton">历史日志'+ico('right')+'</button></div></section>'+
 '<p id="updateResult" role="status" hidden></p><section id="updateNotes" hidden></section>'+
 '<section id="maintain"><h4>离线更新与维护</h4><div class="maintainActions">'+
 '<button id="importZip" class="border">'+ico('download')+'导入更新包</button><button id="scanAssets" class="border">'+ico('check')+'校验资源</button>'+
 '<button id="cleanCache" class="border">清理缓存 <small id="updateCache"></small></button></div>'+
 '<div id="confirmClean" hidden><p>将清除下载缓存和过期版本，保留当前版本和上一版本。</p><div class="maintainActions"><button class="border" id="doClean">确认清理</button><button class="link" id="noClean">取消</button></div></div></section>'+
 '<div class="trackOptions"><button type="button" id="updateAuto" aria-pressed="false"><span>启动时自动检查<small>启动地图时检查新版本。</small></span><i></i></button>'+
 '<button type="button" id="updateBackground" aria-pressed="false"><span>后台下载更新<small>启动检查发现新版后自动下载，仅在你确认后重启安装。</small></span><i></i></button></div>'+
 '<section id="singleSettings" hidden><div class="spread"><h4 id="singleMode"></h4><button class="link" id="rollback" hidden>回退上一版本</button></div>'+
 '<div id="diskStats" hidden><div>程序<strong id="diskProgram"></strong></div><div>地图资源<strong id="diskMaps"></strong></div><div>备份程序<strong id="diskBackup"></strong></div><div>磁盘可用<strong id="diskFree"></strong></div></div>'+
 '<div id="confirmRollback" hidden><p>将关闭地图并回退到 <b id="rollbackVersion"></b>。个人记录会保留。</p><div class="maintainActions"><button class="border" id="doRollback">确认回退并重启</button><button class="link" id="noRollback">取消</button></div></div>'+
 '<p id="singleTip"></p><p id="entryNotice" hidden></p><div class="exports"><button class="border" id="portableExport">'+ico('download')+'导出便携版</button><button class="border" id="singleExport">'+ico('download')+'导出单文件版</button></div></section>'+
 '<div class="spread updateSourceLine"><h4>更新源</h4><div><button id="forgetFeed" class="link" hidden>移除当前源</button><button id="editFeed" class="link">添加地址'+ico('right')+'</button></div></div>'+
 '<div class="sourceRow"><select aria-label="切换更新源" id="savedFeed"></select><button id="pickFolder" class="border">选择目录</button></div>'+
 '<form id="feedForm" hidden><div class="sourceRow"><select id="feedKind" aria-label="更新源类型"><option value="">发布目录</option><option value="github:">GitHub</option></select><input aria-label="更新源地址" placeholder="https://example.com/atlas" id="feedInput" maxlength="1024" autocomplete="off" required spellcheck="false"></div><p id="feedHelp"></p>'+
 '<div class="deskActions"><button class="navPrimary">保存并检查</button><button type="button" class="border" id="feedCancel">取消</button></div></form>'+
 '<div class="settingsFoot"><small id="updateTime"></small></div>'
 const start=action=>{
  $('confirmClean').hidden=true
  $('confirmRollback').hidden=true
  $('feedForm').hidden=true
  $('settingsPage').scrollTop=0
  updateTask(action)
 }
 $('updateCheck').onclick=()=>start('check')
 $('importZip').onclick=()=>start('zip')
 $('scanAssets').onclick=()=>start('scan')
 $('pickFolder').onclick=()=>start('folder')
 $('forgetFeed').onclick=()=>start('forget')
 $('cleanCache').onclick=()=>$('confirmClean').hidden=false
 $('noClean').onclick=()=>$('confirmClean').hidden=true
 $('doClean').onclick=()=>start('clean')
 $('updateNotesButton').onclick=()=>$('release').click()
 $('singleExport').onclick=()=>start('single')
 $('portableExport').onclick=()=>start('portable')
 $('rollback').onclick=()=>{
  $('rollbackVersion').textContent=updateView.state.previous
  $('confirmRollback').hidden=false
 }
 $('noRollback').onclick=()=>$('confirmRollback').hidden=true
 $('doRollback').onclick=()=>{
  $('confirmRollback').hidden=true
  $('settingsPage').scrollTop=0
  updateTask('rollback',{version:$('rollbackVersion').textContent})
 }
 $('updateBackground').onclick=()=>updateTask('configure',{source:updateView.state.source,automatic:true,background:!updateView.state.background})
 $('updateAuto').onclick=()=>updateTask('configure',{source:updateView.state.source,automatic:!updateView.state.automatic})
 const selectSource=async source=>{
  if(await updateTask('configure',{source,automatic:updateView.state.automatic})&&$('releaseStatus'))start('check')
 }
 $('savedFeed').onchange=e=>selectSource(e.target.value)
 $('feedKind').onchange=()=>{
  const gh=$('feedKind').value==='github:'
  $('feedInput').placeholder=gh?'所有者/仓库名':'https://example.com/atlas'
  $('feedHelp').textContent=gh?'填写公开仓库的所有者和仓库名，读取最新正式版的发布附件。':'填写 HTTPS 目录地址。本机测试可使用 http://127.0.0.1 加端口。'
 }
 $('editFeed').onclick=()=>{
  $('feedForm').hidden=false
  $('feedInput').value=''
  $('feedKind').onchange()
  $('feedInput').focus()
  $('feedForm').scrollIntoView({block:'nearest'})
 }
 $('feedCancel').onclick=()=>$('feedForm').hidden=true
 $('feedForm').onsubmit=e=>{
  e.preventDefault()
  selectSource($('feedKind').value+$('feedInput').value.trim())
 }
 if(updateView.state)paintUpdate(updateView.state)
 updateTask('status')
}
function paintUpdate(s){
 const phase=s.phase,checking=phase==='checking',down=phase==='downloading',installing=phase==='installing'
 const ready=phase==='ready',offer=phase==='available',paused=phase==='paused',busy=checking||down||installing||phase==='cleaning'||phase==='exporting'
 const news=down||offer||ready||installing||paused
 const repair=news&&s.repair
 $('settingsButton')?.classList.toggle('hasRelease',news&&!repair)
 if(!$('releaseStatus'))return
 $('releaseStatus').dataset.phase=phase
 if(news||s.latest&&s.latest!==s.current){
  // Visiting this page also retires an unread receipt in the host.
  showUpdateNotice(true)
  dismissUpdateNotice()
 }else if(!checking)showUpdateNotice()
 const prepared=!repair&&s.done===s.total
 $('updateMessage').textContent=prepared&&down?'正在准备安装…':
   prepared&&offer?'更新文件已就绪，无需再次下载。':s.message
 $('updateVersion').textContent=changelog[0].version+(news&&!repair?' → '+s.latest:'')
 $('updateAuto').setAttribute('aria-pressed',String(s.automatic))
 $('updateBackground').setAttribute('aria-pressed',String(s.automatic&&s.background))
 $('updateBackground').disabled=busy||!s.automatic
 $('singleSettings').hidden=!s.canExport
 $('singleExport').disabled=busy||ready||paused||offer
 $('portableExport').disabled=busy||ready||paused||offer
 $('rollback').hidden=!s.canRollback
 $('rollback').disabled=busy||ready||paused
 if(!s.canRollback||busy||ready||paused)$('confirmRollback').hidden=true
 $('diskStats').hidden=!s.storage
 if(s.storage)for(const key of ['Program','Maps','Backup','Free'])$('disk'+key).textContent=updateBytes(s.storage[key.toLowerCase()]||0)
 $('entryNotice').hidden=!s.entryNotice
 $('entryNotice').textContent=s.entryNotice||''
 $('singleMode').textContent=s.portable?'版本与存储':s.single?'单文件版':'文件夹版'
 $('singleTip').textContent=s.portable?'移动时请将 hyrule.exe 和 data 一起复制。导出时请选择空文件夹。':'建议导出便携版到空文件夹，再打开其中的 hyrule.exe。原安装和个人记录会保留。'
 const feed=$('savedFeed')
 if(feed.dataset.list!==JSON.stringify(s.sources)){
  feed.dataset.list=JSON.stringify(s.sources)
  feed.replaceChildren(new Option('仅检查本地更新',''))
  for(const source of s.sources){
   feed.add(new Option(source.replace(/^folder:/,'目录 · ').replace(/^github:/,'GitHub · '),source))
  }
 }
 feed.value=s.source
 feed.title=feed.selectedOptions[0]?.textContent||''
 $('forgetFeed').hidden=!s.source
 $('updateTime').textContent=s.last?'上次检查 '+new Date(s.last*1000).toLocaleTimeString(languageUI.locale):'尚未检查'
 $('updateCache').textContent=updateBytes(s.cache)
 for(const b of all('#maintain button,.updateSourceLine button,.sourceRow button,.sourceRow select,#updateAuto,#feedForm input,#feedForm button,#updateCheck'))b.disabled=busy
 $('cleanCache').disabled=busy||(!s.cache&&!s.history)
 $('updateCheck').hidden=down||installing||ready
 $('updateCheck').className=offer||paused?'border':'navPrimary'
 $('updateCheck').innerHTML=ico('reset')+(checking?'正在检查…':'检查更新')
 const go=$('updateGo')
 go.hidden=!news
 go.disabled=installing
 const verb=repair?'修复':s.offline?'导入':'下载'
 const remaining=Math.max(0,(s.total||0)-(s.done||0))
 go.textContent=down?'暂停'+verb:ready?'安装并重启地图':installing?'正在安装…':
   (paused||s.done?'继续'+verb:repair?'开始修复':s.offline?'导入更新':'下载更新')+' · '+updateBytes(remaining)
 if((offer||paused)&&!remaining)go.textContent=repair?'开始修复':'准备安装'
 if(offer&&s.needsSource)go.textContent='选择完整 ZIP'
 go.onclick=()=>updateTask(down?'pause':ready?'install':s.needsSource?'repairZip':'download')
 $('updateNotes').hidden=!news
 if(news&&repair){
  $('updateNotes').dataset.ver=''
  $('updateNotes').innerHTML='<div class="spread"><h4>需要修复的文件</h4><button class="link" id="repairZip">选择完整 ZIP'+ico('right')+'</button></div><ul>'+s.damaged.map(key=>'<li>'+esc(key)+'</li>').join('')+'</ul>'
  $('repairZip').hidden=s.needsSource
  $('repairZip').disabled=busy
  $('repairZip').onclick=()=>updateTask('repairZip')
 }else if(news&&$('updateNotes').dataset.ver!==s.latest){
  $('updateNotes').dataset.ver=s.latest
  $('updateNotes').innerHTML='<h4>'+esc(s.latest)+' 更新内容</h4><ul>'+s.notes.map(line=>'<li>'+esc(line)+'</li>').join('')+'</ul>'
 }
 let html=''
 if(down||ready||paused||(offer&&s.done)){
  const pc=remaining?Math.floor(100*s.done/s.total):100
  html='<div class="spread"><span>'+updateBytes(s.done)+' / '+updateBytes(s.total)+'</span><b>'+pc+'%</b></div>'+
    '<progress aria-labelledby="updateMessage" max="100" value="'+pc+'"></progress>'
  if(down&&remaining&&s.rate)html+='<div class="spread"><span>'+updateBytes(s.rate)+'/s</span><span>约 '+Math.ceil(remaining/s.rate)+' 秒</span></div>'
 }
 $('updateStats').innerHTML=html
}
async function updateTask(action,options={}){
 if(['check','folder','zip','repairZip','download','install','rollback'].includes(action))dismissUpdateNotice()
 const seq=++updateView.seq
 clearTimeout(updateView.timer)
 try{
  const state=await request('/updates',{action,...options})
  if(seq!==updateView.seq)return false
  updateView.state=state
  paintUpdate(state)
  if(['checking','downloading','installing','cleaning','exporting'].includes(state.phase)){
   updateView.timer=setTimeout(()=>updateTask('status'),state.phase==='downloading'?240:480)
  }else if(!state.repair&&['available','ready'].includes(state.phase)&&updateView.notified!==state.phase+state.latest){
   updateView.notified=state.phase+state.latest
   if(!$('releaseStatus'))notify(state.phase==='ready'?'更新已下载，可在「关于与更新」安装':'发现 '+state.latest+'，请在「设置 → 关于与更新」查看')
  }
  return true
 }catch{
  if(action==='configure')notify('保存失败，请检查更新源地址和目录权限。')
  else if($('updateMessage'))$('updateMessage').textContent='暂时无法读取更新状态，请重试。'
  return false
 }
}
updateTask('startup')
