// Coordinates stay in the atlas frame (east, north, metres above the map datum).
// Both picking and the upright UI overlay use the same triangles as the GPU.
function reliefField(buffer,deep=false,version='',rocks=true,catalog=null,structures=true){
 if(buffer.byteLength!==2400000)throw Error('Surface dimensions')
 const raw=new Int16Array(buffer),values=new Float32Array(raw.length)
 const range=new Float32Array(120*100*2)
 const survey=deep?prepareDepths(raw,values):null
 if(!deep)for(let i=0;i<raw.length;i++){
  if(raw[i]===-32768){
   // Fill the occasional missing sample from its nearest valid neighbours.
   let n=0,total=0
   for(let r=1;r<=8&&!n;r++){
    for(const j of [i-1200*r,i+1200*r,i%1200>=r?i-r:-1,i%1200+r<1200?i+r:-1]){
     if(j>=0&&j<raw.length&&raw[j]!==-32768){n++;total+=raw[j]}
    }
   }
   values[i]=n?total/(4*n):0
  }else values[i]=raw[i]/4
 }
 if(!deep){
  repairSpikes(values)
  seatSpring(values)
 }
 const platform=deep?null:castleSurface(values,raw)
 if(!deep)shoreUpMouths(values)
 const focus=deep?null:shaftFocus(values,platform)
 const cameraHeight=deep?survey.cameraHeight:(x,y)=>focus(x,y,height(x,y))
 const field={deep,version,catalog,source:deep?buffer:null,values,range,height,cameraHeight,platform,detail:null,
  valid:survey?.valid,coverage:survey?.coverage,min:deep?-1500:-500,max:deep?-120:1000}
 if(deep&&version&&rocks)rockRims(field)
 if(deep&&catalog&&structures)seatDepths(values,1200,1000,-5995,-4995,10,catalog[2])
 for(let j=0;j<100;j++)for(let i=0;i<120;i++){
  let lo=Infinity,hi=-Infinity
  for(let y=Math.max(0,10*j-2);y<=Math.min(999,10*j+11);y++)
   for(let x=Math.max(0,10*i-2);x<=Math.min(1199,10*i+11);x++){
    const z=values[y*1200+x]
    lo=Math.min(lo,z);hi=Math.max(hi,z)
   }
  const index=(j*120+i)*2
  range[index]=lo;range[index+1]=hi
 }
 if(platform){
  // Include both elevations in the streaming bounds.
  for(let i=0;i<platform.top.length;i++)if(platform.mask[i]){
   const x=platform.x0+i%platform.width,y=platform.y0+Math.floor(i/platform.width)
   const k=(Math.floor(y/10)*120+Math.floor(x/10))*2+1
   range[k]=Math.max(range[k],platform.top[i])
  }
 }
 function height(x,y,step=1,altitude=Infinity){
  if(deep&&!survey.valid(x,y))return survey.cameraHeight(x,y)
  const u=clamp((x+5995)/10,0,1199),v=clamp((4995-y)/10,0,999)
  if(platform&&altitude>=155){
   const roof=platform.roof(u,v)
   if(roof!=null)return field.detail?.upper.length?platform.detailed(u,v,roof,field.detail.upper):roof
  }
  if(field.detail&&step===1){
   const h=field.detail.sample(u,v)
   if(h!=null)return h
  }
  const i=Math.floor(u/step)*step,j=Math.floor(v/step)*step
  const dx=Math.min(step,1199-i),dy=Math.min(step,999-j)
  const a=dx?(u-i)/dx:0,b=dy?(v-j)/dy:0,t=j*1200+i
  return triangleSample(values,1200,t,dx,dy,a,b)
 }
 return field
}

const relief=(()=>{
 const canvas=$('reliefCanvas'),toggle=$('reliefToggle'),tune=$('reliefTune'),panel=$('reliefPanel'),north=$('north')
 const initial={enabled:false,yaw:0,pitch:42}
 const lights=makeLightCycle()
 const views={sky:{...initial},ground:{...initial},depths:{...initial}},centers={}
 let plane='ground',epoch=0,skyAim=null,skyLoader=null
 let state=views.ground,options={skyClouds:true,skySurface:true,depthDetail:true,depthBuildings:true,depthRocks:true,brightness:100,quality:'auto',gain:1,detail:true,models:true,sharp:true,lines:true},field=null,gpu=null,loading=false,orbit=null,orbitMode=false
 let cos=1,sin=0,up=1,tilt=0,blockMenu=false,reset=null,manual=null
 try{Object.assign(options,prefs(null,'/relief'))}catch{}
 landscape.options=options
 const depthJob=depthControls(options,saveOptions)
 function refreshDepth(){
  if(plane!=='depths'||!field?.source)return
  field=reliefField(field.source,true,field.version,options.depthRocks,field.catalog,options.depthBuildings)
  if(gpu)makeGPU()
  paint()
 }
 const spatial=()=>!!views[layer]?.enabled&&!trail.open&&!desk.mini
 const surface=()=>layer==='ground'&&spatial()
 const active=()=>!!(plane===layer&&spatial()&&gpu)
 let choosing=false,weather='clear',held=false,surfaceWarned=false
 function setWeather(reading){
  const next=reading.weather||'clear',pause=reading.source==='held'
  if(next===weather&&pause===held)return
  weather=next;held=pause
  if(plane==='sky')requestLight()
 }
 function inScope(p){
  const scope=field?.scope
  return !scope?.active||!active()||scope.point(p.x,p.y,field.height(p.x,p.y,1,p.h))
 }
 function syncScope(on){
  const scope=on&&field?.scope,bar=$('skyScopeBar')
  if(!scope)choosing=false
  $('map').classList.toggle('skyChoosing',choosing)
  const hidden=!choosing&&!scope?.active
  if(bar.hidden!==hidden)bar.hidden=hidden
  function write(el,key){
   const value=languageUI.text(key)
   if(el.textContent!==value)el.textContent=value
  }
  if(!hidden){
   const band=scope.range?scope.lo+'–'+scope.hi+' m':''
   const title=choosing?'点击空岛选择岛群':scope.group?'仅此岛群':'高度筛选'
   const desc=languageUI.text(title)+(band&&!choosing?' · '+band:'')
   if(bar.firstChild.textContent!==desc)bar.firstChild.textContent=desc
   write(bar.lastChild,choosing?'取消':'显示全部')
  }
  if(panel.hidden)return
  write($('reliefLink').querySelector('span'),plane==='sky'?'查看正下方地表':'查看正上方天空')
  if(!scope)return
  for(const [key,value] of [['skySolo',choosing||!!scope.group],['skySlice',scope.range],
     ['skyClouds',options.skyClouds],['skySurface',options.skySurface]]){
   if($(key).getAttribute('aria-pressed')!==String(value))flip($(key),value)
  }
  if($('skyBand').hidden===scope.range)$('skyBand').hidden=!scope.range
  if(scope.range){
   if(+$('skyLow').value!==scope.lo)$('skyLow').value=scope.lo
   if(+$('skyHigh').value!==scope.hi)$('skyHigh').value=scope.hi
   $('lowValue').value=scope.lo+' m';$('highValue').value=scope.hi+' m'
  }
 }
 function filter(id,range,lo,hi){
  choosing=false
  field.scope.set(id,range,lo,hi)
  lastSignature='';closePop();syncScope(true);paint()
 }
 function clearScope(){
  choosing=false
  if(field?.scope?.active){field.scope.set();lastSignature=''}
 }
 $('skyScopeBar').onclick=()=>{
  if(choosing){choosing=false;syncScope(active())}
  else if(field?.scope)filter()
 }
 document.addEventListener('keydown',e=>{
  if(choosing&&e.key==='Escape'&&!$('modal').open){
   e.preventDefault();e.stopPropagation();choosing=false;syncScope(active())
  }
 },true)
 for(const key of ['skyClouds','skySurface'])$(key).onclick=()=>{
  options[key]=!options[key];syncScope(active());saveOptions();paint()
 }
 $('skySolo').onclick=()=>{
  const scope=field?.scope
  if(!scope?.available){notify('重新生成天空模型后可单独查看岛群。');return}
  if(choosing){choosing=false;syncScope(true);return}
  if(scope.group){filter(0,scope.range,scope.lo,scope.hi);return}
  pauseFollow();stopGlide();flight=null;reset=null;closePop()
  choosing=true;showPanel(false);syncScope(true)
 }
 $('skySlice').onclick=()=>{
  const scope=field.scope
  filter(scope.group,!scope.range,scope.lo,scope.hi)
 }
 for(const id of ['skyLow','skyHigh'])$(id).oninput=()=>{
  const scope=field.scope,low=id==='skyLow'
  const lo=low?Math.min(+$(id).value,scope.hi-25):scope.lo
  const hi=low?scope.hi:Math.max(+$(id).value,scope.lo+25)
  filter(scope.group,true,lo,hi)
 }
 function chooseAt(e){
  const [x,y]=local(e)
  const id=pick((x-w/2)/k,(h/2-y)/k,true)
  if(!id){notify('请点击空岛的地面或建筑。');return}
  const scope=field.scope
  filter(id,scope.range,scope.lo,scope.hi)
 }
 // Capture before the old renderer is released. Keep the last complete
 // scene above the map until the new 3D layer has drawn its first tiles.
 const blend=$('reliefBlend'),link=$('reliefLink'),levels={depths:0,ground:1,sky:2}
 let crossing=null,fade=null,lift=null,destination='',expiry=0,waitForTiles=0
 function finishBlend(){
  clearTimeout(expiry);clearTimeout(waitForTiles);waitForTiles=0
  if(fade){fade.onfinish=null;fade.cancel();fade=null}
  lift?.cancel();lift=null
  destination='';blend.hidden=true;blend.classList.remove('revealing')
  $('map').style.removeProperty('--layer-fade')
  blend.width=blend.height=1
 }
 function beginBlend(dest){
  if(!motionEnabled('flight')||document.hidden||!w||!h){finishBlend();return}
  // A quick second selection while loading must not capture the 2D fallback.
  if(destination&&!fade){
   clearTimeout(waitForTiles);waitForTiles=0;destination=dest
   return
  }
  if(destination)finishBlend()
  if(!active()||dest===plane)return
  try{
   if(!render(performance.now(),true))return
   const ratio=Math.min(dpr,1.5,Math.sqrt(3e6/(w*h)))
   blend.width=Math.round(w*ratio);blend.height=Math.round(h*ratio)
   const ctx=blend.getContext('2d',{alpha:false}),air=$('skyAir')
   const image=source=>ctx.drawImage(source,0,0,blend.width,blend.height)
   if(!air.hidden)image(air)
   else{
    const dark=plane==='depths'
    ctx.save();ctx.scale(blend.width,blend.height)
    const bg=ctx.createRadialGradient(.5,.5,0,.5,.5,Math.SQRT1_2)
    bg.addColorStop(0,dark?'#252131':'#344943')
    bg.addColorStop(.74,dark?'#120f1c':'#152a2a')
    bg.addColorStop(1,dark?'#0d0c14':'#102123')
    ctx.fillStyle=bg;ctx.fillRect(0,0,1,1);ctx.restore()
   }
   image(canvas);image(cv)
   destination=dest;blend.hidden=false
   const up=levels[dest]>levels[plane]
   lift=blend.animate([{transform:'none'},{transform:up?'translateY(1.6%) scale(1.04)':'translateY(-2.5%) scale(1.09)'}],
    {duration:motionTime(720),easing:'cubic-bezier(.25,.6,.3,1)',fill:'forwards'})
   expiry=setTimeout(()=>{finishBlend();paint()},4000)
  }catch{finishBlend()}
 }
 function reveal(timeout=false){
  if(!destination||fade||plane!==destination||layer!==plane||!active())return
  if(!motionEnabled('flight')||document.hidden){finishBlend();return}
  // Do not wait for every high-resolution tile or distant building.
  if(!timeout&&!gpu.ready){
   if(!waitForTiles)waitForTiles=setTimeout(()=>reveal(true),320)
   return
  }
  clearTimeout(waitForTiles);waitForTiles=0
  const duration=motionTime(390)
  $('map').style.setProperty('--layer-fade',duration+'ms')
  blend.classList.add('revealing')
  fade=blend.animate([{opacity:1},{opacity:0}],{duration,easing:'ease-in-out',fill:'forwards'})
  fade.onfinish=finishBlend
 }
 function selectPlane(dest,enabled=views[dest]?.enabled){
  if(dest===layer)return
  remember()
  if(enabled)beginBlend(dest)
  else if(destination)finishBlend()
  layer=dest
 }
 function interruptBlend(){if(destination){finishBlend();paint()}}
 document.addEventListener('visibilitychange',()=>{if(document.hidden)interruptBlend()})
 reducedMotion.addEventListener('change',interruptBlend)
 cv.addEventListener('pointerdown',interruptBlend)
 cv.addEventListener('wheel',interruptBlend)
 // Sky geometry is built by a worker from many small pages. Reuse just
 // the most recent decoded field on quick returns, never its GL resources.
 let recentSky=null,skyExpiry=0
 function forgetSky(){clearTimeout(skyExpiry);recentSky=null}
 function skyField(version,signal){
  const saved=recentSky
  forgetSky()
  if(saved?.version===version&&!signal.aborted)return saved
  return loadSkyField(version,signal)
 }
 function cancelCrossing(){
  crossing?.abort();crossing=null;link.disabled=false;link.removeAttribute('aria-busy')
 }
 link.onclick=async()=>{
  if(!active()||plane==='depths'||crossing)return
  const dest=plane==='sky'?'ground':'sky',controller=new AbortController()
  crossing=controller;link.disabled=true;link.setAttribute('aria-busy','true')
  const signal=controller.signal
  try{
   // Prepare the destination before releasing the current 3D renderer.
   let next
   if(dest==='sky'){
    const status=await request('/map-models',{action:'status'})
    if(signal.aborted)return
    if(!status.sky.ready||!status.sky.version)throw Error('Missing Sky')
    next=await skyField(status.sky.version,signal)
   }else{
    const res=await fetch('/terrain/surface',{headers:auth,signal})
    if(!res.ok)throw Error('Missing Surface')
    const buffer=await res.arrayBuffer()
    if(signal.aborted)return
    next=reliefField(buffer)
   }
   if(signal.aborted||!active())return
   cancelCrossing()
   visit();pauseFollow();stopGlide();flight=null;reset=null;closePop();remember()
   const view={...state},x=cx,y=cy,zoom=k
   beginBlend(dest)
   if(chosen){lastCamera=null;back(true)}
   custom=null;layer=dest;cx=x;cy=y;k=zoom;forceFit=false
   syncLayer();Object.assign(state,view);angles()
   field=next
   if(next.sky){
    const old=centers.sky
    next.aim(x,y,old&&Math.hypot(x-old.x,y-old.y)<.1?old.h:undefined)
   }
   makeGPU();syncOptions();syncUI();updateList(false);paint()
  }catch(e){
   if(!signal.aborted)notify(dest==='sky'?'请在「地图模型」中生成天空模型。':'未找到兼容的本机游戏地形数据。请检查游戏目录后重试。')
  }finally{if(crossing===controller)cancelCrossing()}
 }
 function unload(){
  cancelCrossing();clearScope();clearBuffer()
  if(destination&&destination!==layer)finishBlend()
  skyLoader?.abort();skyLoader=null
  epoch++;loading=false;reset=null;manual=null;orbit=null;lights.settle()
  if(flight)delete flight.reliefStart
  gpu?.release();gpu=null
  if(field?.sky&&plane!==layer&&state.enabled){
   forgetSky()
   const bytes=field.patches.reduce((sum,p)=>sum+p.v.byteLength+p.i.byteLength,0)
   if(bytes<=48*1024*1024){
    field.reset();recentSky=field
    skyExpiry=setTimeout(forgetSky,30000)
   }
  }
  field=null
  showPanel(false);setMode(false)
  panel.classList.remove('setupOnly')
 }
 function syncLayer(){
  if(plane===layer)return
  if(plane==='sky')skyAim=null
  unload()
  plane=layer;state=views[layer]||{...initial}
  angles()
  panel.classList.toggle('skyMode',plane==='sky')
  panel.classList.toggle('depthMode',plane==='depths')
  syncUI()
 }
 function remember(){
  // Do not discard a saved altitude while the next terrain worker is loading.
  if(plane==='sky'&&!Number.isFinite(gpu?.anchor))return
  if(plane===layer&&state.enabled&&!trail.open&&!desk.mini&&k>=.001&&k<=9)centers[layer]={x:cx,y:cy,k,fit:forceFit,
   ...(plane==='sky'&&Number.isFinite(gpu?.anchor)?{h:gpu.anchor}:{})}
 }
 function recall(){
  syncLayer()
  const saved=centers[layer]
  if(!saved||!state.enabled)return false
  stopGlide();flight=null;closePop()
  cx=saved.x;cy=saved.y;forceFit=saved.fit;k=forceFit?minK():saved.k
  if(plane==='sky')skyAim=[cx,cy,saved.h]
  paint();return true
 }
 function snapshots(){
  remember()
  return Object.fromEntries(Object.entries(views).map(([key,v])=>
   [key,{...v,...(centers[key]?{center:{...centers[key]}}:{})}]))
 }
 const wrap=v=>((v+540)%360+360)%360-180
 function angles(){
  const r=Math.PI/180
  cos=Math.cos(state.yaw*r);sin=Math.sin(state.yaw*r)
  up=Math.sin(state.pitch*r);tilt=Math.cos(state.pitch*r)
 }
 angles()
 // Test passive labels only. Selected destinations and interactive markers
 // remain accessible even behind a ridge. March from the label to the viewer.
 function obscured(x,y){
  if(!active())return false
  if(field.sky)return !inScope({x,y})
  if(field.deep&&!field.valid(x,y))return true
  if(tilt<.06)return false
  const slope=up/(tilt*options.gain),step=gpu.step
  const start=field.height(x,y,step)+Math.max(5,4/k)
  const end=Math.min(3600,(field.max-start)/slope)
  for(let d=8;d<end;d+=Math.min(48,7+d*.055)){
   const z=start+d*slope
   const px=x-sin*d,py=y-cos*d
   if(field.height(px,py,step,z)>z&&(!field.deep||field.valid(px,py)))return true
  }
  return false
 }
 function screenPoint(p){
  const x=p.x-cx,y=p.y-cy,z=field.height(p.x,p.y,gpu.step,p.h??Infinity)
  return [w/2+k*(cos*x-sin*y),h/2-k*((sin*x+cos*y)*up+(z-gpu.anchor)*options.gain*tilt)]
 }
 // Intersect a ray with the first visible terrain, starting above the highest
 // mountain. Refining the crossing avoids drift when zooming around the mouse.
 function pick(dx,dy,inspect=false){
  const ox=cx,oy=cy,z0=gpu.anchor
  const f=options.gain*tilt/up
  const x0=ox+cos*dx+sin*dy/up,y0=oy-sin*dx+cos*dy/up
  if(field.sky){
   const hit=gpu.pick(x0,y0,sin*f,cos*f,inspect)
   return inspect?hit:hit??{x:x0,y:y0,void:true}
  }
  if(f<.0001)return {x:x0,y:y0}
  const at=z=>({x:x0+sin*(z0-z)*f,y:y0+cos*(z0-z)*f})
  const delta=Math.min(80,(field.detail?.level*.625||4)/f)
  let top=field.max+1
  for(let z=top;z>=field.min-1-delta;z-=delta){
   const p=at(z)
   if(z<=field.height(p.x,p.y,gpu.step,z)&&(!field.deep||field.valid(p.x,p.y))){
    let bottom=z
    for(let i=0;i<13;i++){
     const mid=(bottom+top)/2,q=at(mid)
     if(mid>field.height(q.x,q.y,gpu.step,mid)||field.deep&&!field.valid(q.x,q.y))top=mid
     else bottom=mid
    }
    const hit=at((bottom+top)/2)
    // Retain the lower layer under an overhang when this point anchors a zoom.
    if(field.platform&&bottom<155&&field.height(hit.x,hit.y,gpu.step)>=155)hit.h=bottom
    return hit
   }
   top=z
  }
  return {x:x0,y:y0}
 }
 function worldPoint(x,y){return pick((x-w/2)/k,(h/2-y)/k)}
 // Translate the orthographic projection on its own plane. Picking the
 // reverse ray can hit a different cliff, even when the pointer did not move.
 function panPoint(x,y){
  const dx=(x-w/2)/k,dy=(h/2-y)/(k*up)
  return {x:cx+cos*dx+sin*dy,y:cy-sin*dx+cos*dy,z:manual?.z??gpu.anchor}
 }
 function centerAt(p,x,y){
  const dx=(x-w/2)/k,dy=(h/2-y)/(k*up),f=options.gain*tilt/up
  const ox=p.x-cos*dx-sin*dy,oy=p.y+sin*dx-cos*dy
  const z0=manual?.z??gpu.anchor,shift=(z0-p.z)*f
  const tx=ox-sin*shift,ty=oy-cos*shift
  // Rebase along the viewing ray only, with a bounded horizontal shift.
  // The same feature stays exactly under the pointer, including after
  // release and while the terrain window is being replaced.
  const limit=.35*Math.hypot(tx-cx,ty-cy)/Math.max(1,f)
  const dz=field.sky?0:clamp(field.cameraHeight(tx,ty)-z0,-limit,limit)
  cx=tx-sin*dz*f;cy=ty-cos*dz*f
  manual={x:cx,y:cy,z:z0+dz}
 }
 function box(anchor,width,height){
  const dx=width/(2*k),dy=height/(2*k)
  const near=(-dy-(field.max-anchor)*options.gain*tilt)/up,far=(dy+(anchor-field.min)*options.gain*tilt)/up
  const left=cx-Math.abs(cos)*dx+Math.min(sin*near,sin*far),right=cx+Math.abs(cos)*dx+Math.max(sin*near,sin*far)
  const bottom=cy-Math.abs(sin)*dx+Math.min(cos*near,cos*far),top=cy+Math.abs(sin)*dx+Math.max(cos*near,cos*far)
  return {x0:clamp(Math.floor((left+6000)/10)-2,0,1198),x1:clamp(Math.ceil((right+6000)/10)+2,1,1199),
          y0:clamp(Math.floor((5000-top)/10)-2,0,998),y1:clamp(Math.ceil((5000-bottom)/10)+2,1,999)}
 }
 function frameScale(points,x,y){
  let halfW=0,halfH=0
  const z=field.cameraHeight(x,y)
  for(const p of points){
   const dx=p.x-x,dy=p.y-y
   halfW=Math.max(halfW,Math.abs(cos*dx-sin*dy))
   halfH=Math.max(halfH,Math.abs((sin*dx+cos*dy)*up+(field.height(p.x,p.y,1,p.h??Infinity)-z)*options.gain*tilt))
  }
  return Math.min(Math.max(w-150,160)/Math.max(1,2*halfW),Math.max(h-150,130)/Math.max(1,2*halfH),1.45)
 }
 function fitScale(){
  const c=Math.abs(cos),s=Math.abs(sin)
  if(layer==='sky')return Math.max(.008,Math.min((w-58)/(10400*c+8400*s),(h-106)/((8400*c+10400*s)*up+3200*tilt*options.gain)))
  if(layer==='depths')return Math.max(.008,Math.min((w-58)/(10000*c+8000*s),(h-106)/((8000*c+10000*s)*up+1500*tilt*options.gain)))
  return Math.max(.008,Math.min((w-58)/(12000*c+10000*s),(h-106)/((10000*c+12000*s)*up+1900*tilt*options.gain)))
 }
 function syncUI(){
  const on=active(),busy=loading&&state.enabled
  $('reliefTools').hidden=!views[layer]||trail.open||desk.mini
  $('map').classList.toggle('skyRelief',on&&plane==='sky')
  syncScope(on)
  $('map').classList.toggle('deepRelief',on&&plane==='depths')
  if(canvas.hidden===on){
   canvas.hidden=!on
   $('map').classList.toggle('hasRelief',on)
   if(!on){showPanel(false);setMode(false);orbit=null}
   tune.hidden=!on
   north.setAttribute('aria-hidden',String(!on))
   if(on){north.setAttribute('role','button');north.tabIndex=0}
   else{north.removeAttribute('role');north.removeAttribute('tabindex')}
  }
  const caption=busy?'…':'3D'
  if(toggle.textContent!==caption)toggle.textContent=caption
  if(toggle.getAttribute('aria-pressed')!==String(on))flip(toggle,on)
  if(!on)return
  const yaw=Math.round(state.yaw),pitch=Math.round(state.pitch)
  const svg=north.querySelector('svg')
  svg.style.transform='rotate('+(-state.yaw)+'deg)'
  if(!panel.hidden){
   if(+$('reliefYaw').value!==yaw)$('reliefYaw').value=yaw
   if(+$('reliefPitch').value!==pitch)$('reliefPitch').value=pitch
   const val=(id,s)=>{if($(id).value!==s)$(id).value=s}
   val('yawValue',(yaw>0?'+':'')+yaw+'°');val('pitchValue',pitch+'°')
  }
 }
 function fail(msg){
  finishBlend()
  state.enabled=false
  unload()
  syncUI();notify(msg);paint()
 }
 function makeGPU(){
  clearBuffer();gpu?.release();gpu=null
  try{gpu=field.sky?makeSkyRenderer(canvas,field,options.quality):makeReliefRenderer(canvas,field,options.quality)}
  catch{fail('当前设备无法显示三维地形，已返回二维地图。')}
 }
 async function load(){
  if(loading||gpu||!spatial()||plane!==layer)return
  const ticket=++epoch,deep=plane==='depths',sky=plane==='sky'
  loading=true;syncUI()
  try{
   if(!field&&sky){
    const status=await request('/map-models',{action:'status'})
    if(ticket!==epoch)return
    if(!status.sky.ready||!status.sky.version)throw Error('No local Sky survey')
    skyLoader=new AbortController()
    const next=await skyField(status.sky.version,skyLoader.signal)
    if(ticket!==epoch||plane!==layer)return
    field=next
    const saved=centers.sky
    if(skyAim)field.aim(...skyAim)
    else if(saved&&Math.abs(saved.x-cx)+Math.abs(saved.y-cy)<.1)field.aim(cx,cy,saved.h)
    skyAim=null
   }else if(!field){
    let version='',catalog=null
    if(deep){
     const status=await depthJob.open()
     if(ticket!==epoch)return
     if(!status.ready)throw Error('No local Depths survey')
     if(status.issue)notify(depthJob.message())
     const detail=await loadDepthDetails()
     if(detail){version=detail.version;catalog=detail.catalog}
     if(ticket!==epoch)return
    }
    const response=await fetch(deep?'/terrain/depths':'/terrain/surface',{headers:auth})
    if(!response.ok)throw Error('Missing height grid')
    const data=await response.arrayBuffer()
    if(ticket!==epoch||plane!==layer)return
    field=reliefField(data,deep,version,options.depthRocks,catalog,options.depthBuildings)
   }
   if(spatial())makeGPU()
  }catch{
   if(ticket===epoch&&plane===layer&&state.enabled){
    fail(sky?'请在「地图模型」中生成天空模型。':deep?depthJob.message():'未找到兼容的本机游戏地形数据。请检查游戏目录后重试。')
    panel.classList.add('setupOnly')
    showPanel(true)
   }
  }finally{
   if(ticket!==epoch)return
   skyLoader=null;loading=false
   if(active()){
    panel.classList.remove('setupOnly')
    syncOptions()
    if(forceFit)k=fitScale()
    if((sky&&forceFit)||(!deep&&!sky&&!groundCells.length&&!cityCells.length))showPanel(true)
   }
   syncUI();paint()
  }
 }
 function enable(on,announce=false){
  state.enabled=on;reset=null;manual=null
  if(plane==='sky'&&on&&field?.sky&&announce)field.reset()
  if(!on){cancelCrossing();finishBlend();clearScope()}
  if(on){
   panel.classList.remove('setupOnly')
   if(announce)notify('右键拖动旋转和俯仰，单击右键添加图钉。')
   load()
  }else{
   epoch++;loading=false
   skyLoader?.abort();skyLoader=null
   gpu?.release();gpu=null
   if(forceFit)k=minK()
  }
  syncUI();paint()
 }
 function restore(v,saved){
  syncLayer()
  if(saved){
   for(const key of Object.keys(views)){
    const {center,...view}=saved[key]||initial
    Object.assign(views[key],view)
    centers[key]=center&&{...center}
   }
  }else if(v){
   // Older scenes always stored the surface camera, even on a 2D layer.
   Object.assign(views.ground,v)
   Object.assign(views.sky,initial)
   if(layer!=='ground')Object.assign(views.depths,initial)
  }
  if(plane==='sky'&&state.enabled){
   skyAim=null
   if(field?.sky)field.aim(cx,cy,centers.sky?.h)
  }
  angles();enable(state.enabled)
 }
 canvas.addEventListener('webglcontextlost',e=>{
  e.preventDefault()
  if(state.enabled)fail('当前设备无法显示三维地形，已返回二维地图。')
  else gpu=null
 })
 // A clock tick does not change the camera, label layout or navigation.
 // If a map frame is already queued it will pick up the new light itself.
 let lightFrame=0
 function requestLight(){
  if(lightFrame||!active())return
  lightFrame=requestAnimationFrame(now=>{
   lightFrame=0
   if(!dirty&&active())render(now)
  })
 }
 function setLighting(next,instant){
  const moving=active()&&plane!=='depths'&&!instant&&!document.hidden&&motionEnabled('smooth')
  if(lights.change(next,performance.now(),moving?360:0)&&plane!=='depths')requestLight()
 }
 // In an orthographic view moving the camera translates every vertex
 // equally, including buildings. Keep a small rendered border for those
 // translations. Markers and picking still use the current center/anchor.
 const surfaces=[canvas,$('skyAir')]
 let buffer=null,settleTimer=0
 function clearBuffer(){
  clearTimeout(settleTimer)
  if(!buffer)return
  buffer=null
  for(const el of surfaces){
   el.style.width=el.style.height=el.style.margin=el.style.transform=''
  }
 }
 function reuseFrame(cam){
  const {width,height,anchor,c,s,a,b,gain,pad}=cam
  if(!pad){clearBuffer();return false}
  const old=buffer
  if(cam.playerOnly&&old&&old.width===width&&old.height===height&&old.zoom===k&&
     old.c===c&&old.s===s&&old.a===a&&old.gain===gain&&old.light===cam.light.key){
   const dx=old.x-cx,dy=old.y-cy
   const x=k*(c*dx-s*dy),y=-k*((s*dx+c*dy)*a+(old.z-anchor)*gain*b)
   if(Math.max(Math.abs(x),Math.abs(y))<pad-1&&Math.hypot(dx,dy,old.z-anchor)<60){
    const shift='translate3d('+x+'px,'+y+'px,0)'
    for(const el of surfaces)el.style.transform=shift
    clearTimeout(settleTimer)
    settleTimer=setTimeout(paint,145)
    return true
   }
  }
  clearTimeout(settleTimer)
  for(const el of surfaces){
   el.style.width=width+'px';el.style.height=height+'px';el.style.margin=-pad+'px'
   el.style.transform=''
  }
  buffer={x:cx,y:cy,z:anchor,zoom:k,width,height,c,s,a,gain,light:cam.light.key}
  return false
 }
 function render(now=performance.now(),snapshot=false,playerOnly=false){
  syncLayer()
  if(state.enabled&&!gpu&&!loading)load()
  syncUI()
  if(!active()){
   if(!spatial())interruptBlend()
   clearBuffer();gpu?.suspend?.();manual=null;lights.settle()
   return false
  }
  if(flight||forceFit||manual&&(manual.x!==cx||manual.y!==cy))manual=null
  try{
   const light=field.deep?{key:'depths@'+options.brightness,slope:[.72,.48],tone:[0,0,0,.37]}:lights.value(now)
   const pad=!snapshot&&!flight&&!forceFit&&!manual&&!orbit&&!glide&&!pointers.size&&
    tracking.follow&&!motion.paused&&motion.point?.l===plane?16:0
   gpu.draw({c:cos,s:sin,a:up,b:tilt,gain:options.gain,box,flight,manual,light,snapshot,
    playerOnly,reuseFrame,pad,width:w+pad*2,height:h+pad*2,
    clouds:options.skyClouds,skySurface:options.skySurface,weather,paused:held})
   if(!snapshot)reveal()
   if(field.sky&&options.skySurface&&gpu.missingSurface&&!surfaceWarned){
    surfaceWarned=true;notify('未找到地表数据，已保留天空视图。')
   }
   if(!field.deep&&lights.moving)requestLight()
   if(!flight)remember()
   return true
  }catch{fail('当前设备无法显示三维地形，已返回二维地图。');return false}
 }
 function orient(yaw,pitch){
  state.yaw=clamp(yaw,-180,180);state.pitch=clamp(pitch,12,90)
  angles();if(forceFit)k=fitScale()
  paint()
 }
 function ease(home){
  if(!active())return
  visit();stopGlide();flight=null
  reset={from:state.yaw,pitch:state.pitch,to:home?initial.pitch:state.pitch,t:performance.now()}
  paint()
 }
 function step(now){
  syncLayer()
  if(!reset)return false
  if(!active()){reset=null;return false}
  const t=motionEnabled('flight')?clamp((now-reset.t)/motionTime(350),0,1):1
  const q=t*t*(3-2*t)
  orient(reset.from*(1-q),reset.pitch+(reset.to-reset.pitch)*q)
  if(t===1)reset=null
  return !!reset
 }
 function showPanel(on){
  if(!on)floatingPanels.reset(panel)
  panel.hidden=!on
  tune.setAttribute('aria-expanded',String(on))
  if(on){syncOptions();syncUI()}
 }
 function setMode(on){
  orbitMode=on;flip($('reliefOrbit'),on);flip($('reliefPan'),!on)
  $('map').classList.toggle('orbitMode',on)
 }
 function down(e){
  blockMenu=false;reset=null
  if(choosing&&active()&&e.button===0){e.preventDefault();chooseAt(e);return true}
  if(!active()||pointers.size||orbit||!(e.button===2||e.button===0&&(e.shiftKey||orbitMode)))return false
  stopGlide();flight=null
  cv.setPointerCapture(e.pointerId)
  orbit={id:e.pointerId,x:e.clientX,y:e.clientY,yaw:state.yaw,pitch:state.pitch,moved:false}
  return true
 }
 function move(e){
  if(!orbit||orbit.id!==e.pointerId)return false
  const dx=e.clientX-orbit.x,dy=e.clientY-orbit.y
  if(!orbit.moved&&Math.hypot(dx,dy)>3){
   orbit.moved=true;blockMenu=true;visit('orbit');closePop()
  }
  if(orbit.moved)orient(wrap(orbit.yaw+dx*.42),orbit.pitch+dy*.32)
  return true
 }
 function end(e){
  if(orbit?.id!==e.pointerId)return false
  orbit=null;paint();return true
 }
 cv.addEventListener('contextmenu',e=>{
  if(blockMenu||orbit?.moved){e.preventDefault();e.stopPropagation();blockMenu=false}
 })
 toggle.onclick=()=>{
  syncLayer()
  visit();stopGlide();flight=null
  enable(!state.enabled,true)
 }
 tune.onclick=()=>showPanel(panel.hidden)
 $('reliefClose').onclick=()=>{showPanel(false);tune.focus({preventScroll:true})}
 $('reliefReset').onclick=()=>ease(true)
 $('reliefTime').onclick=()=>{showPanel(false);environment.open()}
 $('reliefPan').onclick=()=>setMode(false)
 $('reliefOrbit').onclick=()=>setMode(true)
 north.title='恢复正北';north.setAttribute('aria-label','恢复正北')
 north.onclick=()=>ease(false)
 north.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();ease(false)}}
 for(const id of ['reliefYaw','reliefPitch']){
  $(id).oninput=()=>{
   reset=null;stopGlide();flight=null;visit('orbit')
   orient(+$('reliefYaw').value,+$('reliefPitch').value)
  }
 }
 document.addEventListener('pointerdown',e=>{
  if(!panel.hidden&&!panel.contains(e.target)&&!tune.contains(e.target))showPanel(false)
 },true)
 function saveOptions(){
  try{prefs(options,'/relief')}catch{notify('本次视野未保存')}
 }
 function config(el){
  el.classList.add('reliefOptions')
  el.innerHTML='<label><span>地形高度倍率</span><output></output><input class="reliefGain" type="range" min="1" max="3" step=".1"></label>'+
   '<label><span>地形画质</span><select class="reliefQuality"><option value="auto">自动</option><option value="low">低</option><option value="medium">中</option><option value="high">高</option><option value="ultra">极高</option></select></label>'
  el.insertAdjacentHTML('beforeend','<div class="detailFlags"></div>')
  const slider=el.querySelector('input'),select=el.querySelector('select')
  syncOptions()
  slider.oninput=()=>{options.gain=+slider.value;syncOptions();if(active()&&forceFit)k=fitScale();paint()}
  slider.onchange=saveOptions
  select.onchange=()=>{
   options.quality=select.value;syncOptions();saveOptions()
   if(gpu)makeGPU()
   paint()
  }
 }
 function syncOptions(){
  const ground=[['sharp','清晰增强'],['lines','地表线条'],['detail','精细地形'],['models','立体建筑']]
  const deep=[['sharp','清晰增强'],['depthRocks','岩壁与石柱'],['depthDetail','精细地形'],['depthBuildings','地底建筑']]
  for(const el of all('.reliefOptions')){
   el.querySelector('input').value=options.gain
   el.querySelector('output').value=options.gain.toFixed(1)+'×'
   el.querySelector('select').value=options.quality
   const isDeep=el.id==='reliefPrefs'&&plane==='depths'
   const keys=el.id==='reliefPrefs'&&plane==='sky'?[]:isDeep?(field?.version?deep:deep.slice(0,1)):
    ground.filter(([key])=>key==='sharp'||previewAreas.length||(key==='models'&&cityCells.length)||(key==='detail'&&groundCells.length))
   const group=el.querySelector('.detailFlags'),stamp=keys.map(([k])=>k).join()
   group.hidden=!keys.length
   if(group.dataset.layout!==stamp){
    group.dataset.layout=stamp
    group.innerHTML=keys.map(([key,label])=>'<button type="button" data-land="'+key+'"><i></i><span>'+label+'</span></button>').join('')
    group.onclick=e=>{
     const key=e.target.closest('[data-land]')?.dataset.land
     if(!key)return
     options[key]=!options[key];landscape.options=options
     syncOptions();saveOptions()
     if(key.startsWith('depth'))refreshDepth()
     else paint()
    }
   }
   for(const b of group.children)flip(b,options[b.dataset.land])
  }
 }
 function landmarks(){
  $('reliefSamples').hidden=!(previewAreas.length||cityCells.length)
  $('townJump').hidden=!cityCells.length
  for(const b of all('#reliefSamples [data-place]'))b.hidden=!(previewAreas.includes(b.dataset.place)||cityCells.length)
 }
 function modelsChanged(target,ready,index){
  if(target==='sky')forgetSky()
  if(index){landscape.reindex(index);landmarks()}
  const view=target==='base'?'depths':target
  if(target==='base'&&!ready)views.depths.enabled=false
  if(target==='sky'&&!ready)views.sky.enabled=false
  if(view===plane){
   const resume=state.enabled
   unload()
   enable(resume)
  }
  syncOptions();paint()
 }
 $('modelManage').onclick=()=>{showPanel(false);showSettings('models')}
 depthJob.mount($('depthBuild'))
 config($('reliefPrefs'))
 landmarks()
 const sampleViews={
  windSky:[-2860,2994,2.5,36,34,1518],
  waterSky:[3370,758,1.94,-24,47,1757],
  mazeNorth:[-820,3535,1.96,30,47,1086],
  mazeSouth:[-1795,-3458,1.96,-25,47,1086],
  mazeEast:[4655,3650,1.96,30,47,1086],
  thunder:[986,-3050,0.85,-32,38,758],
  dragonhead:[1450,-3380,2.34,23,32,456],
  springSky:[3537,519,1.21,22,44,1253],
  fishSky:[4077,536,3.23,24,41,574],
  forgeSky:[2355,-1760,1.22,-23,30,1650],
  starSky:[-3488,-306,2.23,-26,38,2016],
  lightSky:[-3607,1032,2.14,39,38,1787],
  mineSky:[4552,2148,1.1,-37,37,1325],
  courage:[-2297,810,0.54,-19,28,1140],
  bravery:[205,2018,0.47,16,29,1380],
  valor:[4567,-913,0.48,32,29,2060],
  greatSky:[390,-1270,.55,22,47,1580],rising:[-3170,3315,.91,-32,34,1150],
  skyTemple:[454,-800,2.05,19,33,1502],awakening:[361,-1650,1.73,-28,32,2290],
  root:[343,-1008,4.25,32,34],yiga:[-4500,-1009,3.45,40,33],
  bargainer:[880,-2383,2.8,-12,40],colosseum:[-1152,-1263,3.1,16,48],
  spirit:[1398,-3228,2.45,-153,48],factory:[869,-2174,2.3,32,41],
  mine:[-809,-1962,1.65,24,37],fire:[1320,2850,.83,-67,37],
  castle:[-120,1120,.743,43,27],village:[3435,-2145,2.64,-162,42],peaks:[1270,-1850,.83,98,30],
  zora:[3310,559,1.94,10,50],
  rito:[-3620,1815,3.88,130,33],
  kakariko:[1828,-1007,4.27,-102,47],
  goron:[1655,2445,2.28,36,37],
  gerudo:[-3851,-2945,2.86,-155,28],
  tarrey:[3952,1620,5.3,41,33],
  lurelin:[2940,-3420,2.95,15,32],
  camp:[-251,130,2.78,29,27],
  forest:[419,2272,1.47,4,29],
  gatehouse:[-353,850,4.86,17,31],
  fieldChasm:[-251,-301,7,-19,41],
  crater:[2536,2604,1.6,18,78],
  temple:[-809,-1962,3.6,24,31],
  bridge:[-48,-2400,1.32,70,22],
  stable:[1755,-1934,6,15,29],
  oasis:[-3265,-2570,4.75,-54,32],
  akkala:[3305,1510,1.9,37,31],
  lab:[4515,3179,6.6,102,27]
 }
 function jump(key){
  const [x,y,zoom,yaw,pitch,alt]=sampleViews[key]
  visit();pauseFollow();stopGlide();closePop();showPanel(false);reset=null
  orient(yaw,pitch);flyTo(x,y,Math.min(zoom,zoom*w/790,zoom*h/520),false,false,alt)
 }
 for(const button of all('#depthSamples [data-place],#skySamples [data-place]'))button.onclick=()=>jump(button.dataset.place)
 $('goSky').onclick=()=>jump($('skyChoice').value)
 $('goDeep').onclick=()=>jump($('deepChoice').value)
 $('goTown').onclick=()=>jump($('townChoice').value)
 for(const button of all('#reliefSamples [data-place]')){
  const key=button.dataset.place
  button.onclick=()=>jump(key)
 }
 function settings(el){
  el.insertAdjacentHTML('beforeend','<h4 class="reliefHeading">三维地形</h4><div id="reliefSettings"></div><small class="reliefHelp">天空、地表和地底可分别开启 3D。高度倍率为 1× 时显示真实高差。</small>')
  config($('reliefSettings'))
  const depth=document.createElement('div')
  depth.id='depthSettings';el.append(depth);depthJob.mount(depth)
  el.insertAdjacentHTML('beforeend','<button class="link" id="manageMaps">'+ico('stack')+'地图模型'+ico('right')+'</button>')
  $('manageMaps').onclick=()=>showSettings('models')
 }
 return {modelsChanged,get active(){return active()},get surface(){return surface()},get spatial(){return spatial()},get views(){return snapshots()},get enabled(){return state.enabled},get busy(){return !!crossing||!!gpu?.loading||loading||(plane==='ground'&&landscape.busy)},
  get mouths(){return gpu?.mouths||[]},get buildings(){return gpu?.buildings},get anchor(){return gpu?.anchor},get yaw(){return state.yaw},get pitch(){return state.pitch},get orbiting(){return !!orbit},get camera(){return {...(views[layer]||initial)}},
  get lighting(){return active()&&field.deep?'depths@'+options.brightness:lights.key},get fading(){return !!lightFrame||lights.moving},
  aim(x,y,alt){
   clearScope()
   skyAim=null
   if(layer!=='sky'||!views.sky.enabled)return
   if(field?.sky)field.aim(x,y,alt)
   else skyAim=[x,y,alt]
  },
  remember,recall,clearScope,selectPlane,get covered(){return !!destination},inScope,setWeather,obscured,screenPoint,worldPoint,panPoint,centerAt,fitScale,frameScale,restore,settings,setLighting,render,step,down,move,end,showPanel}
})()
