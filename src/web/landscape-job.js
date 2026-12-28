// One job shared by the map and Settings. No game paths leave the native picker.
const landJob=(()=>{
 const phases={check:'正在检查本机游戏',download:'正在下载生成工具',unpack:'正在校验生成工具',
  surface:'正在读取基础地形',survey:'正在查找地表建筑',buildings:'正在生成建筑',
  regions:'正在细化地标',ground:'正在细化地形',cliffs:'正在构建岩壁',
  shafts:'正在绘制深穴入口',validate:'正在校验地图'}
 const problems={missing:'未找到游戏数据。请选择游戏目录或其中的 romfs 文件夹。',
  folder:'此目录缺少可用的 romfs.bin 和 index.json，请重新选择。',
  network:'生成工具下载失败。请重试，或从发布页下载工具包后导入。',
  integrity:'工具包校验失败。请重新下载原始工具包。',
  incompatible:'游戏数据不完整或版本不兼容，请重新选择游戏目录。',
  invalid:'地图校验未通过，请重新生成。',
  disk:'无法写入地图。请检查目录权限并预留 1.2 GiB 空间。',
  cancelled:'已取消生成。'}
 let status={busy:false,ready:groundCells.length===750&&cityCells.length>0&&previewAreas.length===17},
     timer,waiting=false,watched=false,finished=false
 function openMap(){
  // The renderer builds its spatial indices at document load. Restore the
  // current view in the same WebView without restarting the desktop process.
  saveView()
  sessionStorage.setItem('openLandscape','1')
  location.reload()
 }
 function draw(){
  const {ready,issue,busy,stage,percent,cached}=status
  for(const el of document.querySelectorAll('.landJob')){
   const map=el.id==='reliefBuild'
   el.hidden=map&&ready&&!finished&&!busy&&!issue&&!$('reliefPanel').classList.contains('setupOnly')
   if(el.hidden)continue
   const set=(sel,text)=>{const n=el.querySelector(sel);if(n.dataset.msg!==text){n.textContent=text;n.dataset.msg=text}}
   set('strong',busy?(phases[stage]||phases.check):finished?'完整地图已生成':ready?'完整 3D 地图已就绪':'完整 3D 地图')
   const hint=problems[issue]||(busy?'可以继续浏览地图。退出客户端会取消本次生成。':
     finished?'地形、建筑、岩壁和深穴已保存到本机。':
     ready?'可离线查看。重新生成成功后将替换本机地图。':
     cached?'使用本机游戏数据生成地形、建筑、岩壁和深穴。请预留 1.2 GiB。':
     '使用自己的游戏数据生成地形、建筑、岩壁和深穴。首次下载约 56 MiB 的工具，请预留 1.2 GiB。')
   set('small',hint)
   el.classList.toggle('jobWarning',!!issue&&issue!=='cancelled')
   el.querySelector('.jobTrack').hidden=!busy
   el.querySelector('progress').value=percent||0
   el.querySelector('output').value=(percent||0)+'%'
   const needsFolder=['folder','missing','incompatible'].includes(issue)
   set('[data-job=start]',finished?'打开完整 3D 地图':needsFolder?'选择游戏目录':ready?'重新生成':issue?'重试生成':'一键生成')
   for(const b of el.querySelectorAll('button')){
    b.disabled=waiting
    const key=b.dataset.job
    b.hidden=busy?key!=='cancel':key==='cancel'||(key==='folder'&&(finished||needsFolder))||
     (key==='offline'&&!['integrity','network'].includes(issue))
   }
  }
 }
 async function send(action){
  if(waiting){
   if(action==='cancel'&&status.busy)setTimeout(()=>send(action),100)
   return
  }
  if(action==='start'){
   if(finished){openMap();return}
   if(['folder','missing','incompatible'].includes(status.issue))action='folder'
  }
  clearTimeout(timer)
  waiting=true
  if(action!=='status')draw()
  try{
   status=await request('/landscape-job',{action})
   if(status.busy)watched=true
   if(watched&&!status.busy){
    watched=false
    finished=status.stage==='done'
    if(finished){
     if(!$('reliefPanel').hidden&&!document.hidden&&!document.querySelector('dialog[open]')&&
         layer==='ground'&&!trail.open&&!desk.mini){openMap();return}
     notify('完整地图已生成，可在三维地形中打开。')
    }else if(status.issue)notify(problems[status.issue])
   }
  }catch{
   if(action!=='status')notify('操作失败，请稍后重试。')
  }finally{
   waiting=false
   draw()
   if(status.busy)timer=setTimeout(()=>send('status'),650)
  }
 }
 function mount(el){
  el.classList.add('landJob')
  el.innerHTML='<strong></strong><small aria-live="polite"></small>'+
   '<div class="jobTrack" hidden><progress max="100" aria-label="生成进度"></progress><output></output></div>'+
   '<div class="jobActions"><button data-job="start"></button><button data-job="folder">选择游戏目录</button>'+
   '<button data-job="offline">导入生成工具</button><button data-job="cancel">取消生成</button></div>'
  el.onclick=e=>{const b=e.target.closest('[data-job]');if(b)send(b.dataset.job)}
  draw()
  if(el.id==='reliefBuild')send('status')
 }
 return {mount,draw,get needed(){return !status.ready||finished||status.busy}}
})()
