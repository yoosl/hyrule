// Commands go to the local authenticated client. Desktop gestures also arrive from the tray and hotkeys.
const desk={ready:false,rev:-1,mini:false,pass:false,top:false,opacity:100,tray:false,remember:true,
 flight:true,wheel:true,inertia:true,smooth:true,speed:100,bound:Array(5).fill(false),keys:Array(5).fill(''),beacon:false,marker:false,screens:[]}
function motionEnabled(kind){return !reducedMotion.matches&&desk[kind]}
function motionTime(ms){return ms*100/desk.speed}
const globalNames=['显示或隐藏地图','切换迷你模式','切换鼠标穿透','上一个导航目标','下一个导航目标']
const modifiers={3:'Ctrl + Alt',5:'Alt + Shift',6:'Ctrl + Shift',7:'Ctrl + Alt + Shift'}
const virtualKeys=[...Array.from({length:24},(_,i)=>i+112).filter(x=>x!==123),
 ...Array.from({length:26},(_,i)=>i+65),...Array.from({length:10},(_,i)=>i+48)]
const keyName=num=>num>=112?'F'+(num-111):String.fromCharCode(num)
function keyCaption(i){
 const spec=desk.keys[i]
 if(!spec)return '未启用'
 const [m,k]=spec.split(':').map(Number)
 return modifiers[m]+' + '+keyName(k)
}
function deskToggle(key,name,hint){
 return '<button type="button" data-desk="'+key+'" aria-pressed="false"><span>'+name+'<small>'+hint+'</small></span><i></i></button>'
}
function deskRange(key,label,min,max,step,left,right){
 return '<div class="deskRange"><div class="spread"><label for="range-'+key+'">'+label+'</label><output id="value-'+key+'"></output></div>'+
  '<input type="range" id="range-'+key+'" min="'+min+'" max="'+max+'" step="'+step+'" data-range="'+key+'">'+
  '<div class="spread"><small>'+left+'</small><small>'+right+'</small></div></div>'
}
const rangeJobs={}
async function adjustRange(key){
 const job=rangeJobs[key]
 if(job.busy)return
 job.busy=true
 while(job.next!=null){
  const val=job.next;job.next=null
  await desktopChange(key,val)
 }
 job.busy=false
 syncDesktopControls()
}
function bindDesktop(el){
 for(const b of all('[data-desk]',el))b.onclick=()=>{
  const key=b.dataset.desk
  if(key==='pass'&&!desk.pass){
   if(!desk.bound[2]){showSettings('keys');return}
   $('confirmPass').hidden=false
   $('confirmPass').scrollIntoView({block:'nearest'})
   $('noPass').focus({preventScroll:true})
  }else desktopChange(key,!desk[key])
 }
 for(const slider of all('[data-range]',el)){
  const key=slider.dataset.range
  slider.oninput=()=>{
   $('value-'+key).textContent=slider.value+'%'
   rangeJobs[key]??={}
   rangeJobs[key].next=Number(slider.value)
   adjustRange(key)
  }
 }
 syncDesktopControls()
}
function syncDesktopControls(){
 for(const b of all('[data-desk]')){
  const key=b.dataset.desk
  flip(b,key==='top'?desk.pinned:desk[key])
  b.disabled=!desk.ready||key==='top'&&(desk.mini||desk.pass)
 }
 for(const slider of all('[data-range]')){
  const key=slider.dataset.range
  slider.disabled=!desk.ready
  if(rangeJobs[key]?.busy)continue
  slider.value=desk[key]
  $('value-'+key).textContent=desk[key]+'%'
 }
 if($('screenPick')){
  const options=$('screenPick'),sig=JSON.stringify(desk.screens)
  if(options.dataset.signature!==sig){
   options.replaceChildren(...desk.screens.map(s=>new Option(s.label,s.id)))
   options.dataset.signature=sig
  }
  options.value=desk.screen
  options.disabled=desk.screens.length<2
  $('windowSize').textContent=desk.ready?desk.width+' × '+desk.height+' 像素':'等待桌面窗口'
  $('changeMini').textContent=desk.mini?'返回完整地图':'进入迷你模式'
  $('throughKey').textContent=desk.bound[2]?'按 '+keyCaption(2)+' 恢复鼠标操作':'请先设置可用的穿透快捷键'
  $('passRecover').textContent=keyCaption(2)
  $('topHint').textContent=desk.mini||desk.pass?'迷你模式或鼠标穿透期间自动置顶':'在其他普通窗口上方显示地图'
 }
 if($('keyRows')){
  for(let i=0;i<globalNames.length;i++){
   const current=$('keyState'+i)
   current.textContent=desk.keys[i]?(desk.bound[i]?'已启用':'注册失败'):'未启用'
   current.classList.toggle('keyWarn',!!desk.keys[i]&&!desk.bound[i])
  }
 }
}
function fitCompactTarget(){
 if(!desk.mini||w<1||h<1)return
 if(tracking.follow&&!motion.paused&&activePoint())return
 const goal=currentGoal()
 const target=goal||(forgeMapActive()?forge.map.focus:exploring?atlasWorld.focus||custom:selected||custom)
 const other=goal?(activePoint()?.l===goal.l?activePoint():null):navState.link?.q||activeGuide()?.entries[entryIndex]
 if(target&&target.l===layer){
  flight=null;stopGlide();forceFit=false
  if(other){
   const spanX=Math.max(1,Math.abs(target.x-other.x)),spanY=Math.max(1,Math.abs(target.y-other.y))
   cx=(target.x+other.x)/2;cy=(target.y+other.y)/2
   k=Math.min(goal?Math.max(k,1):k,Math.max(80,w-118)/spanX,Math.max(80,h-190)/spanY)
  }else{cx=target.x;cy=target.y}
  bounds()
 }else if(!target&&forceFit&&activePoint()?.l===layer&&!navState.legs.length){
  const p=activePoint()
  cx=p.x;cy=p.y;k=1.2;forceFit=false;bounds()
 }
}
function applyDesktop(update){
 if(!update||update.unavailable||!Number.isInteger(update.rev)){
  if(!desk.ready){$('overlayTools').hidden=true;desk.unavailable=true}
  return
 }
 if(update.rev<desk.rev)return
 const changed=desk.mini!==update.mini,wasPassing=desk.pass
 Object.assign(desk,update,{ready:true,unavailable:false})
 $('overlayTools').hidden=false
 document.body.classList.toggle('miniMode',desk.mini)
 if(changed&&desk.mini){
  document.body.classList.add('miniIntro')
  setTimeout(()=>document.body.classList.remove('miniIntro'),2200)
 }
 document.body.classList.toggle('passing',desk.pass)
 flip($('pinWindow'),desk.pinned)
 $('pinWindow').disabled=desk.mini||desk.pass
 $('pinWindow').title=desk.top?'取消置顶':'窗口置顶'
 $('throughHint').hidden=!desk.pass
 if(desk.pass)$('throughHint').textContent=keyCaption(2)+' 恢复鼠标'
 if(changed||!wasPassing&&desk.pass){
  if($('modal').open)$('modal').close()
  closePop()
  if(navState.tab)setNav('')
  if(trail.open)toggleTrail(false)
  if(desk.mini)panel('')
  requestAnimationFrame(()=>{resize();fitCompactTarget();lastSignature='';paint()})
 }
 syncDesktopControls()
 guidanceDesktop()
 if(update.warning)notify(update.warning)
}
async function desktopChange(key,value=true){
 try{
  const result=await request('/desktop',{key,value})
  applyDesktop(result)
  return result
 }catch{
  notify('窗口操作失败，请重试')
  return null
 }
}
async function readDesktop(){
 try{
  const response=await fetch('/desktop',{headers:auth,cache:'no-store'})
  if(!response.ok)throw Error()
  applyDesktop(await response.json())
 }catch{if(!desk.ready)applyDesktop(null)}
}
window.chrome?.webview?.addEventListener('message',e=>{
 if(e.data==='atlas-pulse'){backgroundGuide();window.voiceUI?.pulse();return}
 if(e.data==='atlas-prev'||e.data==='atlas-next'){stepGuide(e.data==='atlas-prev'?-1:1);return}
 if(typeof e.data==='string'&&e.data.startsWith('atlas-window:'))applyDesktop(JSON.parse(e.data.slice(13)))
})
window.addEventListener('focus',readDesktop)
$('pinWindow').onclick=()=>desktopChange('top',!desk.top)
$('enterMini').onclick=()=>desktopChange('mini',true)
$('exitMini').onclick=()=>desktopChange('mini',false)
$('miniSettings').onclick=()=>showSettings('window')
$('miniPlayer').onclick=()=>locatePlayer(true)
for(const [id,mode] of [['miniHandle','drag'],['miniGrip','resize']]){
 $(id).onpointerdown=e=>{
  if(e.button!==0)return
  e.preventDefault()
  desktopChange(mode)
 }
}
document.addEventListener('keydown',e=>{
 if(!desk.mini||$('modal').open)return
 if(e.key==='Escape'){
  e.stopImmediatePropagation();e.preventDefault();desktopChange('mini',false)
 }else if(e.key==='/'){
  e.preventDefault();e.stopImmediatePropagation()
  desktopChange('mini',false).then(()=>{if(chosen)back(true);panel('full');$(exploring?'worldSearch':'search').focus()})
 }
},true)
function needDesktop(el){
 if(desk.ready)return false
 el.innerHTML='<p class="warn">窗口组件尚未就绪，请检查客户端或重新启动地图。</p><button class="border" id="retryDesktop">重新连接</button>'
 $('retryDesktop').onclick=async()=>{
  await readDesktop()
  if(settingsOpen()&&desk.ready)showSettings($('settingsPage').dataset.page)
 }
 return true
}
function windowSettings(el){
 if(needDesktop(el))return
 $('pageTitle').insertAdjacentHTML('afterend','<small id="windowSize"></small>')
 el.innerHTML='<div class="miniPromo">'+ico('mini')+'<div><strong>迷你地图</strong><small>保留玩家与目标，鼠标移到顶部可拖动</small></div>'+
  '<button class="navPrimary" id="changeMini"></button></div>'+
  deskRange('opacity','窗口不透明度',20,100,1,'20% · 半透明','100% · 不透明')+
  '<div class="trackOptions">'+deskToggle('top','窗口置顶','<span id="topHint"></span>')+
  deskToggle('pass','鼠标穿透','<span id="throughKey"></span>')+
  '<div id="confirmPass" hidden><strong>下方窗口将接收鼠标操作</strong><p>按 <b id="passRecover"></b> 或双击托盘图标恢复。重启后自动关闭穿透。</p>'+
  '<div class="deskActions"><button id="noPass" class="border">取消</button><button id="yesPass" class="navPrimary">确认开启</button></div></div>'+
  deskToggle('tray','关闭时收起到托盘','双击托盘图标恢复，右键菜单可完全退出')+
  deskToggle('remember','记住窗口位置与大小','完整地图和迷你模式分别保存显示器与窗口尺寸')+'</div>'+
  '<div class="displayRow"><label for="screenPick">所在显示器</label><select id="screenPick"></select>'+
  '<button class="border" id="centerWindow">居中</button></div>'+
  '<div class="settingsFoot"><button class="link" id="editKeys">'+ico('keyboard')+'设置全局快捷键</button>'+
  '<button class="link" id="recoverWindow">'+ico('reset')+'恢复普通窗口</button></div>'
 bindDesktop(el)
 $('changeMini').onclick=()=>desktopChange('mini',!desk.mini)
 $('screenPick').onchange=e=>desktopChange('screen',e.target.value)
 $('noPass').onclick=()=>$('confirmPass').hidden=true
 $('yesPass').onclick=()=>desktopChange('pass',true)
 $('centerWindow').onclick=()=>desktopChange('center')
 $('recoverWindow').onclick=()=>desktopChange('recover')
 $('editKeys').onclick=()=>showSettings('keys')
}
function motionSettings(el){
 if(needDesktop(el))return
 $('pageTitle').insertAdjacentHTML('afterend','<button class="link" id="resetMotionPrefs">'+ico('reset')+'恢复默认</button>')
 el.innerHTML=deskRange('speed','定位与缩放速度',50,200,10,'50% · 舒缓','200% · 快速')+
  '<div class="trackOptions">'+deskToggle('flight','定位过渡','选择目标或切换 3D 图层时平滑过渡')+
  deskToggle('wheel','滚轮缓动','围绕指针平滑放大或缩小')+
  deskToggle('inertia','拖动惯性','松开鼠标后逐渐减速')+
  deskToggle('smooth','平滑玩家移动','在两次实时位置更新之间平滑过渡')+'</div>'+
  '<p id="motionHint">'+(reducedMotion.matches?'系统已启用减少动态效果，以上动效暂时停用。':'开启系统的减少动态效果选项时，会优先遵循系统设置。')+'</p>'
 bindDesktop(el)
 $('resetMotionPrefs').onclick=()=>desktopChange('resetMotion')
}
function keySettings(el){
 if(needDesktop(el))return
 const rows=globalNames.map((name,i)=>{
  const [mod,key]=(desk.keys[i]||'0:119').split(':').map(Number)
  const combination=Object.entries(modifiers).map(([m,label])=>'<option value="'+m+'" '+(+m===mod?'selected':'')+'>'+label+'</option>').join('')
  const keyboard=virtualKeys.map(k=>'<option value="'+k+'" '+(k===key?'selected':'')+'>'+keyName(k)+'</option>').join('')
  return '<div class="keyRow"><div class="spread"><b>'+name+'</b><span id="keyState'+i+'"></span></div><div class="deskActions">'+
   '<select aria-label="'+name+'组合键" id="keyMod'+i+'"><option value="0">停用</option>'+combination+'</select><span>+</span>'+
   '<select aria-label="'+name+'按键" id="keyCode'+i+'">'+keyboard+'</select><button class="border" data-bind="'+i+'">应用</button></div></div>'
 }).join('')
 el.innerHTML='<h4>全局快捷键</h4><p>地图运行时，在游戏或其他窗口中也能使用。选择组合后点「应用」。</p>'+
  '<div id="keyRows">'+rows+'</div><div id="keyNote" role="status"></div>'+
  '<h4>地图窗口内</h4><div class="localKeys">'+
  [['打开设置','Ctrl + ,'],['配色主题','T'],['搜索','/'],['显示或隐藏侧边栏','Ctrl + B'],['后退 / 前进','Alt + ← / →'],['缩放 / 全图','+ / − / 0'],['退出迷你模式','Esc']].map(([name,keys])=>'<div class="spread">'+name+'<kbd>'+keys+'</kbd></div>').join('')+'</div>'
 for(let i=0;i<globalNames.length;i++){
  const m=$('keyMod'+i),k=$('keyCode'+i),b=el.querySelector('[data-bind="'+i+'"]')
  m.onchange=()=>{k.disabled=m.value==='0'}
  m.onchange()
  b.onclick=async()=>{
   b.disabled=true
   const result=await desktopChange('key'+i,m.value==='0'?'':m.value+':'+k.value)
   b.disabled=false
   if(!el.isConnected)return
   $('keyNote').textContent=result?.warning||(!result?'保存失败':globalNames[i]+' · '+keyCaption(i))
   if(result?.warning){
    const [old,code]=(desk.keys[i]||'0:119').split(':')
    m.value=old;k.value=code;m.onchange()
   }
  }
 }
 syncDesktopControls()
}
const settingHints={
 voices:'声之记忆 感应器 提示音 波纹 センサー 通知音 sensor chime 语音 旁白 音量 日语 中文配音 字幕 自动播放 记忆图鉴 资源包 下载 试听 声の記憶 音声 ボイス 自動再生 字幕 voice memories narration subtitles audio volume captions playback packs',
 environment:'时间 天气 时钟 环境 预览 同步 雨雪 晴天 手机 共有 時刻 天気 昼夜 光照 日落 夜景 3D 光 ライティング time weather clock preview environment rain snow sync day night light sunset',
 save:'存档 文件 选择 目录 手动 自动 玩家 槽位 刷新 新手引导 世界等级 积分 怪物 技巧 ワールドレベル ポイント world level xp save tx setup welcome',
 phone:'局域网 手机 地图 扫码 二维码 平板 共享 共有 スマホ 携帯 mobile phone tablet QR LAN',
 guidance:'导航 寻宝 雷达 扫描 半径 到达距离 到达提醒 到达后自动结束导航 游戏内目标标记 偏离 路线 切换 入口 悬浮条 marker arrival distance auto end マーカー 到着 距離 自動終了',
 tracking:'地图 跟随 定位 实时 轨迹 足迹 通知 提醒 自动切层 连接 诊断 接口 端口 只读 0.6.0 0.5.4 Recomp connection tracking live companion port 接続 診断 ポート',
 models:'地图模型 模型管理 地表 地底 三维 地形 建筑 缓存 空间 生成工具 下载 导入 离线 删除 清理 游戏目录 3D map models surface depths terrain buildings download cache storage offline import delete tools マップ モデル 地形 地上 地底 建物 生成 ダウンロード 削除 容量 キャッシュ',
 appearance:'地底 亮度 地形 3D 地上 明るさ 地形表示 depths terrain brightness language 语言 English 中文 日本語 日文 日语 言語 主题 地图 显示 地名 外观 颜色 配色 重启 视野 记忆 小地图 侧边栏 侧栏 宽度 折叠 sidebar width サイドバー 幅',
 window:'置顶 透明度 悬浮 穿透 托盘 窗口 双屏 显示器 迷你 大小 关闭',
 motion:'动画 速度 惯性 缓动 平滑 缩放 滚轮 拖动 过渡',
 keys:'按键 全局 快捷键 显示 隐藏 热键 改键',
 backup:'导出 合并 备份 进度 统计 清单 收藏',
 updates:'版本 关于 在线 检查 更新 下载 自动 安装 升级 日志 服务器 签名 续传 暂停 校验 修复 资源 缓存 清理 增量 离线 导入 ZIP 更新源 GitHub HTTPS'
}
function setupSearch(){
 const nav=$('settingsNav'),links=all('[data-settings]',nav)
 nav.insertAdjacentHTML('afterbegin','<div class="settingsSearch">'+ico('search')+'<input id="settingsQuery" placeholder="搜索设置" aria-label="搜索设置" type="search"><button id="clearSettingsSearch" aria-label="清空" hidden>'+ico('x')+'</button></div><small id="emptySettings" hidden>无匹配设置</small>')
 const input=$('settingsQuery')
 input.oninput=()=>{
  const terms=norm(input.value)
  for(const link of links)link.hidden=!norm(link.textContent+searchNames(settingHints[link.dataset.settings])).includes(terms)
  $('clearSettingsSearch').hidden=!terms
  $('emptySettings').hidden=links.some(b=>!b.hidden)
 }
 input.onkeydown=e=>{
  if(e.isComposing)return
  if(e.key==='Enter')links.find(b=>!b.hidden)?.click()
  if(e.key==='Escape'&&input.value){e.preventDefault();input.value='';input.oninput()}
 }
 $('clearSettingsSearch').onclick=()=>{input.value='';input.oninput();input.focus()}
}
readDesktop()
