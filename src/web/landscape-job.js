// The three 3D layers share a verified generator. Keep management and its
// progress in Settings even if the user navigates away during a job.
const modelManager=(()=>{
 const catalog={
  sky:['sky','天空精细模型','删除天空模型？地表和地底数据会保留。'],
  ground:['mountains','地表精细模型','删除地表精细地形、建筑和深穴模型？地底数据会保留。'],
  depths:['depths','地底精细模型','删除地底精细地形和建筑？地底基础地形会保留。'],
  base:['map','地底基础地形','删除地底基础地形？再次开启地底 3D 时会从游戏读取。'],
  tools:['download','共用生成工具','删除生成工具？已生成的地图仍可离线使用。']
 }
 const stages={check:'正在检查本机游戏',download:'正在下载生成工具',unpack:'正在校验生成工具',
  surface:'正在读取基础地形',survey:'正在查找地表建筑',buildings:'正在生成建筑',
  regions:'正在细化地标',ground:'正在细化地形',cliffs:'正在构建岩壁',
  shafts:'正在绘制深穴入口',deepFloor:'正在细化地底地形',deepSurvey:'正在定位地底建筑',
  skyFloor:'正在读取空岛地形',skySurvey:'正在定位空岛',skyModels:'正在生成空岛模型',
  deepModels:'正在生成地底模型',validate:'正在校验地图'}
 const issues={missing:'未找到游戏数据。请选择游戏目录或其中的 romfs 文件夹。',
  folder:'此目录缺少可用的 romfs.bin 和 index.json，请重新选择。',
  network:'生成工具下载失败。请重试，或从发布页下载工具包后导入。',
  integrity:'工具包校验失败。请重新下载原始工具包。',
  incompatible:'游戏数据不完整或版本不兼容，请重新选择游戏目录。',
  invalid:'地图校验未通过，请重新生成。',disk:'请检查目录权限和可用空间。',cancelled:'已取消操作。'}
 const notes={
  sky:'包含各地空岛、三座空中迷宫、风之神殿和水之神殿。请预留 640 MiB。',
  ground:'包含地形、建筑、岩壁和深穴。请预留 1.2 GiB。',
  depths:'包含地形、建筑、岩壁和石柱。请预留 640 MiB。',
  base:'首次开启地底 3D 时自动生成。',
  tools:'可提前下载，也可导入离线工具包。'
 }
 const complete={sky:'天空三维地图已生成。',ground:'地表三维地图已生成',depths:'地底精细地图已生成。',base:'地底三维地形已生成。',tools:'生成工具已就绪。'}
 const busy=()=>info&&Object.values(info).some(item=>item.busy)
 const size=n=>(n>=1073741824?(n/1073741824).toFixed(2)+' GiB':(n/1048576).toFixed(1)+' MiB')
 let info=null,timer,requesting='',confirming='',error=false
 function button(key,icon,label){
  return '<button type="button" data-model-action="'+key+'">'+ico(icon)+'<span>'+label+'</span></button>'
 }
 function row([id,[icon,title,warning]]){
  return '<section class="modelRow" data-model="'+id+'" aria-labelledby="modelName-'+id+'">'+
   '<div class="modelSymbol">'+ico(icon)+'</div><div class="modelBody">'+
   '<div class="modelTop"><h4 id="modelName-'+id+'">'+title+'</h4><small class="modelState"></small><b></b></div>'+
   '<small class="modelNote" hidden><span></span><span></span></small><div class="jobTrack" hidden><progress max="100" aria-label="生成进度"></progress><output></output></div>'+
   '<div class="modelActions" hidden>'+button('start',id==='tools'?'download':'reset','生成')+
   (id==='tools'?button('offline','upload','离线导入'):button('folder','folder','选择游戏目录'))+
   button('cancel','x','取消')+button('remove','trash','删除')+'</div>'+
   '<div class="modelConfirm" hidden><small>'+warning+'</small><div class="modelActions">'+button('keep','x','取消')+
   button('clear','trash','确认删除')+'</div></div></div></section>'
 }
 function draw(){
  const page=$('mapLibrary')
  if(!page)return
  $('modelsRetry').hidden=!error
  $('modelsLoading').hidden=!!info||error
  $('modelSummary').hidden=!info
  if(!info)return
  $('modelBytes').textContent=size(Object.values(info).reduce((sum,s)=>sum+(s.size||0),0))
  for(const el of all('[data-model]',page)){
   const key=el.dataset.model,s=info[key],tool=key==='tools'
   const action=id=>el.querySelector('[data-model-action="'+id+'"]')
   const label=(sel,t)=>{
    const n=el.querySelector(sel)
    if(n.dataset.label!==t){n.textContent=t;n.dataset.label=t}
   }
   const ask=key===confirming&&!busy(),working=s.busy||requesting===key
   const state=s.busy?((tool&&s.stage==='check'?'正在处理…':stages[s.stage])||'正在处理…'):working?'正在处理…':
    s.ready?(tool?'已下载':'已就绪'):s.size?'待修复':tool?'未下载':'未生成'
   el.classList.toggle('installed',!!s.ready)
   el.classList.toggle('working',!!working)
   label('.modelState',state)
   label('.modelTop b',s.size?size(s.size):'—')
   const warning=s.busy?'':issues[s.issue]
   const note=warning||(!s.ready&&!working?notes[key]:'')
   label('.modelNote span:first-child',tool&&note&&!warning?size(s.total)+' · ':'')
   label('.modelNote span:last-child',note)
   el.querySelector('.modelNote').hidden=ask||!note
   el.classList.toggle('jobWarning',!!warning)
   el.querySelector('.jobTrack').hidden=!s.busy
   el.querySelector('progress').value=s.percent||0
   el.querySelector('output').value=(s.percent||0)+'%'
   el.querySelector('.modelConfirm').hidden=!ask
   el.querySelector('.modelActions').hidden=ask
   action('start').hidden=!!s.busy
   label('[data-model-action=start] span',tool?(s.ready?'重新下载':'下载工具'):
    s.ready?'重新生成':key==='base'?'生成地形':info.tools.ready?'一键生成':'下载并生成')
   action(tool?'offline':'folder').hidden=!!s.busy
   action('remove').hidden=!!s.busy||!s.size
   action('cancel').hidden=!s.busy
   for(const b of all('button',el))b.disabled=!!requesting||(busy()&&b.dataset.modelAction!=='cancel')
  }
 }
 async function send(target='',action='status'){
  if(requesting)return
  clearTimeout(timer)
  requesting=target||'poll';error=false
  const previous=info
  // A re-opened panel may still display the previous status. Keep its
  // actions disabled until the refresh (or the current change) completes.
  if(target)confirming=''
  draw()
  try{
   info=await request('/map-models',target?{target,action}:{action})
   for(const key of Object.keys(catalog)){
    const s=info[key]
    if(s.busy)continue
    const direct=target===key
    const cleared=direct&&action==='clear'&&!s.issue
    const finished=(previous?.[key]?.busy||direct&&['start','offline','folder'].includes(action)&&
     previous?.[key]?.stage!=='done')&&s.stage==='done'&&!s.issue
    if(!cleared&&!finished&&!(key==='base'&&s.changed))continue
    if(key!=='tools'){
     const index=key==='ground'?await request('/map-models',{action:'index'}):null
     relief.modelsChanged(key,s.ready,index)
    }
    notify(cleared?'已删除所选资源。':complete[key])
   }
  }catch{
   error=true
   if(!$('mapLibrary'))notify('操作失败，请稍后重试。')
  }finally{
   requesting='';draw()
   if(busy())timer=setTimeout(()=>send(),error?2500:650)
  }
 }
 function mount(el){
  confirming=''
  $('pageTitle').insertAdjacentHTML('afterend','<small id="modelSummary" hidden><span>本机占用</span> <b id="modelBytes"></b></small>')
  el.innerHTML='<div id="mapLibrary"><p>模型由本机游戏数据生成。首次生成时自动下载共用工具。</p>'+
   '<small id="modelsLoading" role="status">正在读取地图资源…</small>'+
   '<button class="link" id="modelsRetry" hidden>读取失败，点击重试</button>'+
   Object.entries(catalog).map(row).join('')+'</div>'
  $('modelsRetry').onclick=()=>send()
  $('mapLibrary').onclick=e=>{
   const b=e.target.closest('[data-model-action]')
   if(!b||b.disabled)return
   const key=b.closest('[data-model]').dataset.model,action=b.dataset.modelAction
   if(action==='remove'||action==='keep'){
    confirming=action==='remove'?key:''
    draw()
    const next=b.closest('[data-model]').querySelector('[data-model-action='+(confirming?'keep':'remove')+']')
    next.focus()
    return
   }
   if(action==='clear'&&confirming!==key)return
   send(key,key==='base'&&action==='start'?'rebuild':action)
  }
  draw();send()
 }
 return {mount}
})()
