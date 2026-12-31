// Shared by the native dialog and the map's floating tool panels.
const floatingPanels=(()=>{
 const modal=$('modal'),map=$('map'),pop=$('pop')
 const positions=new Map()
 let drag=null

 function finish(){
  if(!drag)return
  const {panel,owner,id,moving}=drag
  drag=null
  panel.classList.remove('panelDragging')
  if(moving&&panel===modal&&$('worldLevel'))window.levelUI?.remember(positions.get(panel))
  if(owner.hasPointerCapture(id))owner.releasePointerCapture(id)
 }
 function reset(panel){
  if(drag?.panel===panel)finish()
  if(positions.delete(panel))panel.style.removeProperty('translate')
 }
 function limit(value,start,space,size){
  const free=Math.max(0,space-size),gap=Math.min(8,free/2)
  return Math.max(start+gap,Math.min(start+free-gap,value))
 }
 function place(panel,x,y){
  const rect=panel.getBoundingClientRect()
  if(!rect.width||!rect.height)return
  const area=panel===modal?{left:0,top:0,width:innerWidth,height:innerHeight}:map.getBoundingClientRect()
  x=limit(x,area.left,area.width,rect.width)
  y=limit(y,area.top,area.height,rect.height)
  // Keep the layout's own centering transform and responsive anchors intact.
  const old=positions.get(panel)
  const dx=x-rect.left+(old?.dx||0),dy=y-rect.top+(old?.dy||0)
  panel.style.translate=dx+'px '+dy+'px'
  positions.set(panel,{x,y,dx,dy})
 }
 function reflow(){
  for(const [panel,pos] of positions)place(panel,pos.x,pos.y)
 }
 const sizes=new ResizeObserver(reflow)
 sizes.observe(map)
 sizes.observe($('navStack'))
 sizes.observe($('locationStrip'))
 window.addEventListener('resize',reflow)
 window.addEventListener('blur',finish)
 modal.addEventListener('close',()=>{if(!modal.open)reset(modal)})

 function bind(panel,selector){
  sizes.observe(panel)
  function handle(target){
   if(!target||target.closest('button,input,select,textarea,a,label,[contenteditable],[role="button"]'))return
   return target.closest(selector)
  }
  panel.addEventListener('pointerdown',e=>{
   if(drag||!e.isPrimary||e.button!==0)return
   const head=handle(e.target)
   if(!head)return
   const r=panel.getBoundingClientRect()
   // Navigation and point headers can be replaced during a live refresh.
   const owner=panel===modal?head:panel
   owner.setPointerCapture(e.pointerId)
   drag={panel,owner,id:e.pointerId,startX:e.clientX,startY:e.clientY,x:e.clientX-r.left,y:e.clientY-r.top}
   e.preventDefault()
  })
  panel.addEventListener('pointermove',e=>{
   if(drag?.panel!==panel||drag.id!==e.pointerId)return
   if(!drag.moving){
    if(Math.hypot(e.clientX-drag.startX,e.clientY-drag.startY)<3)return
    drag.moving=true
    panel.classList.add('panelDragging')
   }
   place(panel,e.clientX-drag.x,e.clientY-drag.y)
  })
  for(const event of ['pointerup','pointercancel','lostpointercapture']){
   panel.addEventListener(event,e=>{
    if(drag?.panel===panel&&drag.id===e.pointerId)finish()
   })
  }
  panel.addEventListener('dblclick',e=>{
   // Pointer capture can retarget a double-click to the panel itself.
   if(!handle(document.elementFromPoint(e.clientX,e.clientY)))return
   reset(panel)
   if(panel===modal&&$('worldLevel'))window.levelUI?.remember(null)
   if(panel===pop)paint()
  })
 }
 bind(modal,'#modal:not(:has(#settingsCenter)) #dialogHead')
 bind($('navPanel'),'.navHeading')
 bind($('trailPanel'),'#trailPanel > .trailRow:first-child,#trailPanel > .trailFacts')
 bind($('reliefPanel'),'#reliefPanel > .spread:first-child')
 bind(pop,'#pop > .spread:first-child')
 bind($('voiceCard'),'.vmHead')
 bind($('warpInfo'),'#warpInfo')
 return {reset,restore:place,moved:panel=>positions.has(panel)}
})()
