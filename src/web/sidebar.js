// The desktop split is independent of the camera, narrow drawer and mini window.
const sidebar=(()=>{
 const grid=document.querySelector('.ts-directory'),side=$('side')
 const edge=$('sidebarEdge'),handle=$('sidebarResize'),toggle=$('sidebarToggle')
 const min=330,max=()=>Math.max(min,Math.min(660,innerWidth-450))
 const clamp=px=>Math.max(min,Math.min(max(),Math.round(px)))
 let layout={width:null,hidden:false},drag=null
 try{layout=prefs(null,'/sidebar')}catch{notify('无法读取侧边栏设置')}
 const desktop=()=>!mobile()&&!desk.mini
 function saveLayout(){
  try{prefs(layout,'/sidebar')}catch{notify('侧边栏设置未保存')}
 }
 function sync(){
  const hidden=layout.hidden,width=side.offsetWidth
  handle.setAttribute('aria-valuemin',min)
  handle.setAttribute('aria-valuemax',max())
  if(!hidden&&desktop()){
   handle.setAttribute('aria-valuenow',width)
   if(drag)handle.firstElementChild.value=width+' px'
  }
  const slider=$('sidebarWidth')
  if(!slider)return
  flip($('sidebarVisible'),!hidden)
  slider.max=max()
  slider.disabled=hidden
  slider.value=width||clamp(layout.width||min)
  $('sidebarValue').value=hidden?'':width+' px'
  $('sidebarAuto').disabled=layout.width===null
 }
 function size(){
  // Clamp only the displayed width so expanding a window restores the user's choice.
  if(layout.width===null)grid.style.removeProperty('--sidebar-width')
  else grid.style.setProperty('--sidebar-width',clamp(layout.width)+'px')
 }
 function display(){
  grid.classList.toggle('sideHidden',layout.hidden)
  handle.hidden=layout.hidden
  const label=layout.hidden?'显示侧边栏 (Ctrl+B)':'隐藏侧边栏 (Ctrl+B)'
  toggle.setAttribute('aria-expanded',String(!layout.hidden))
  toggle.setAttribute('aria-label',label)
  toggle.title=label
  sync()
 }
 function hide(hidden){
  if(!desktop()||hidden===layout.hidden)return
  if(hidden&&(side.contains(document.activeElement)||document.activeElement===handle))toggle.focus({preventScroll:true})
  layout.hidden=hidden
  display()
  resize()
  saveLayout()
 }
 function commitWidth(){
  // Match the canvas to the final split even if the settings dialog closes
  // before WebView delivers its next ResizeObserver notification.
  sync()
  resize()
  saveLayout()
 }
 function setWidth(px,commit=true){
  layout.width=px===null?null:clamp(px)
  size()
  if(commit)commitWidth()
 }
 function stop(cancel){
  if(!drag)return
  const {id,previous}=drag
  drag=null
  edge.classList.remove('dragging')
  if(handle.hasPointerCapture(id))handle.releasePointerCapture(id)
  if(cancel){layout.width=previous;size();sync();resize()}
  else if(previous!==layout.width)commitWidth()
 }
 handle.onpointerdown=e=>{
  if(e.button!==0||drag||layout.hidden||!desktop())return
  handle.setPointerCapture(e.pointerId)
  drag={id:e.pointerId,start:e.clientX,base:side.offsetWidth,previous:layout.width}
  edge.classList.add('dragging')
  sync()
 }
 handle.onpointermove=e=>{
  if(drag?.id!==e.pointerId)return
  const delta=e.clientX-drag.start
  if(Math.abs(delta)<2&&layout.width===drag.previous)return
  setWidth(drag.base+delta,false)
 }
 handle.onpointerup=e=>{if(drag?.id===e.pointerId)stop(false)}
 handle.onpointercancel=handle.onlostpointercapture=e=>{if(drag?.id===e.pointerId)stop(true)}
 handle.ondblclick=()=>setWidth(null)
 handle.onkeydown=e=>{
  const step=e.shiftKey?1:10
  const width={ArrowLeft:side.offsetWidth-step,ArrowRight:side.offsetWidth+step,Home:min,End:max(),Enter:null}[e.key]
  if(width===undefined)return
  e.preventDefault()
  setWidth(width)
 }
 toggle.onclick=()=>hide(!layout.hidden)
 document.addEventListener('keydown',e=>{
  if(!desktop()||$('modal').open||e.isComposing||e.defaultPrevented)return
  if(drag&&e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();stop(true);return}
  if(e.ctrlKey&&!e.altKey&&!e.shiftKey&&!e.metaKey&&e.key.toLowerCase()==='b'&&
     !e.target.closest?.('input,textarea,select,[contenteditable]')){
   e.preventDefault()
   if(!e.repeat&&!drag)toggle.click()
  }
 },true)
 function settings(el){
  el.insertAdjacentHTML('beforeend','<div id="sidebarOptions"><div class="trackOptions"><button id="sidebarVisible">'+
   '<span>显示侧边栏<small>按 Ctrl+B 切换显隐，双击分隔线恢复自动宽度。</small></span><i></i></button></div>'+
   '<div class="deskRange"><div class="spread"><label for="sidebarWidth">侧边栏宽度</label><output id="sidebarValue" for="sidebarWidth"></output>'+
   '<button class="link" id="sidebarAuto">自动宽度</button></div><input type="range" id="sidebarWidth" min="'+min+'"></div></div>')
  $('sidebarVisible').onclick=toggle.onclick
  $('sidebarWidth').oninput=e=>{setWidth(e.target.valueAsNumber,false);sync()}
  $('sidebarWidth').onchange=commitWidth
  $('sidebarAuto').onclick=()=>setWidth(null)
  sync()
 }
 window.addEventListener('resize',()=>{if(drag)stop(true);size();sync()})
 new ResizeObserver(sync).observe(side)
 size()
 display()
 return {settings,reveal:()=>hide(false)}
})()
