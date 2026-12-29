// Coordinates stay in the atlas frame (east, north, metres above the map datum).
// Both picking and the upright UI overlay use the same triangles as the GPU.
function reliefField(buffer){
 if(buffer.byteLength!==2400000)throw Error('Surface dimensions')
 const raw=new Int16Array(buffer),values=new Float32Array(raw.length)
 const range=new Float32Array(120*100*2)
 for(let i=0;i<raw.length;i++){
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
 repairSpikes(values)
 const platform=castleSurface(values,raw)
 shoreUpMouths(values)
 const focus=shaftFocus(values,platform)
 const cameraHeight=(x,y)=>focus(x,y,height(x,y))
 const field={values,range,height,cameraHeight,platform,detail:null}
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
 let state={...initial},options={quality:'auto',gain:1,detail:true,models:true,sharp:true,lines:true},field=null,gpu=null,loading=false,orbit=null,orbitMode=false
 let cos=1,sin=0,up=1,tilt=0,blockMenu=false,reset=null,manual=null
 try{Object.assign(options,prefs(null,'/relief'))}catch{}
 landscape.options=options
 const surface=()=>state.enabled&&layer==='ground'&&!trail.open&&!desk.mini
 const active=()=>!!(surface()&&gpu)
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
  if(!active()||tilt<.06)return false
  const slope=up/(tilt*options.gain),step=gpu.step
  const start=field.height(x,y,step)+Math.max(5,4/k)
  const end=Math.min(3600,(800-start)/slope)
  for(let d=8;d<end;d+=Math.min(48,7+d*.055)){
   const z=start+d*slope
   if(field.height(x-sin*d,y-cos*d,step,z)>z)return true
  }
  return false
 }
 function screenPoint(p){
  const x=p.x-cx,y=p.y-cy,z=field.height(p.x,p.y,gpu.step,p.h??Infinity)
  return [w/2+k*(cos*x-sin*y),h/2-k*((sin*x+cos*y)*up+(z-gpu.anchor)*options.gain*tilt)]
 }
 // Intersect a ray with the first visible terrain, starting above the highest
 // mountain. Refining the crossing avoids drift when zooming around the mouse.
 function pick(dx,dy){
  const ox=cx,oy=cy,z0=gpu.anchor
  const f=options.gain*tilt/up
  const x0=ox+cos*dx+sin*dy/up,y0=oy-sin*dx+cos*dy/up
  if(f<.0001)return {x:x0,y:y0}
  const at=z=>({x:x0+sin*(z0-z)*f,y:y0+cos*(z0-z)*f})
  const delta=Math.min(80,(field.detail?.level*.625||4)/f)
  let top=1001
  for(let z=top;z>=-501-delta;z-=delta){
   const p=at(z)
   if(z<=field.height(p.x,p.y,gpu.step,z)){
    let bottom=z
    for(let i=0;i<13;i++){
     const mid=(bottom+top)/2,q=at(mid)
     if(mid>field.height(q.x,q.y,gpu.step,mid))top=mid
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
  const dz=clamp(field.cameraHeight(tx,ty)-z0,-limit,limit)
  cx=tx-sin*dz*f;cy=ty-cos*dz*f
  manual={x:cx,y:cy,z:z0+dz}
 }
 function box(anchor){
  const dx=w/(2*k),dy=h/(2*k)
  const near=(-dy-(1000-anchor)*options.gain*tilt)/up,far=(dy+(500+anchor)*options.gain*tilt)/up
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
  return Math.max(.008,Math.min((w-58)/(12000*c+10000*s),(h-106)/((10000*c+12000*s)*up+1900*tilt*options.gain)))
 }
 function syncUI(){
  const on=active(),busy=loading&&state.enabled
  $('reliefTools').hidden=layer!=='ground'||trail.open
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
  state.enabled=false
  gpu?.release();gpu=null
  syncUI();notify(msg);paint()
 }
 function makeGPU(){
  gpu?.release();gpu=null
  try{gpu=makeReliefRenderer(canvas,field,options.quality)}
  catch{fail('当前设备无法显示三维地形，已返回二维地图。')}
 }
 async function load(){
  if(loading||gpu||!state.enabled||layer!=='ground'||trail.open||desk.mini)return
  loading=true;syncUI()
  try{
   if(!field){
    const response=await fetch('/terrain/surface',{headers:auth})
    if(!response.ok)throw Error('Missing height grid')
    field=reliefField(await response.arrayBuffer())
   }
   if(state.enabled)makeGPU()
  }catch{
   if(state.enabled){
    fail('未找到兼容的本机游戏地形数据。请检查游戏目录后重试。')
    panel.classList.add('setupOnly')
    showPanel(true)
   }
  }finally{
   loading=false
   if(active()){
    panel.classList.remove('setupOnly')
    if(forceFit)k=fitScale()
    if(landJob.needed||sessionStorage.getItem('openLandscape')){
     sessionStorage.removeItem('openLandscape')
     showPanel(true)
    }
   }
   syncUI();paint()
  }
 }
 function enable(on,announce=false){
  state.enabled=on;reset=null;manual=null
  if(on){
   if(announce)notify('右键拖动旋转和俯仰，单击右键添加图钉。')
   load()
  }else{
   gpu?.release();gpu=null
   if(forceFit)k=minK()
  }
  syncUI();paint()
 }
 function restore(v){
  state={...initial,...v}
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
  const moving=active()&&!instant&&!document.hidden&&motionEnabled('smooth')
  if(lights.change(next,performance.now(),moving?360:0))requestLight()
 }
 function render(now=performance.now()){
  if(state.enabled&&!gpu&&!loading)load()
  syncUI()
  if(!active()){manual=null;lights.settle();return false}
  if(flight||forceFit||manual&&(manual.x!==cx||manual.y!==cy))manual=null
  try{
   const light=lights.value(now)
   gpu.draw({c:cos,s:sin,a:up,b:tilt,gain:options.gain,box,flight,manual,light})
   if(lights.moving)requestLight()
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
  if(on){landJob.draw();syncUI()}
 }
 function setMode(on){
  orbitMode=on;flip($('reliefOrbit'),on);flip($('reliefPan'),!on)
  $('map').classList.toggle('orbitMode',on)
 }
 function down(e){
  blockMenu=false;reset=null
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
  const toggles=[['sharp','清晰增强'],['lines','地表线条'],['detail','精细地形'],['models','立体建筑']]
  const keys=previewAreas.length?toggles:toggles.filter(([key])=>key==='sharp'||(cityCells.length&&key==='models')||(groundCells.length&&key==='detail'))
  el.insertAdjacentHTML('beforeend','<div class="detailFlags">'+keys.map(([key,label])=>
     '<button type="button" data-land="'+key+'"><i></i><span>'+label+'</span></button>').join('')+'</div>')
  const slider=el.querySelector('input'),select=el.querySelector('select')
  for(const b of el.querySelectorAll('[data-land]'))b.onclick=()=>{
   const key=b.dataset.land
   options[key]=!options[key]
   landscape.options=options;reflect();saveOptions();paint()
  }
  function reflect(){
   for(const node of all('.reliefOptions')){
    node.querySelector('input').value=options.gain
    node.querySelector('output').value=options.gain.toFixed(1)+'×'
    node.querySelector('select').value=options.quality
    for(const b of node.querySelectorAll('[data-land]'))flip(b,options[b.dataset.land])
   }
  }
  reflect()
  slider.oninput=()=>{options.gain=+slider.value;reflect();if(active()&&forceFit)k=fitScale();paint()}
  slider.onchange=saveOptions
  select.onchange=()=>{
   options.quality=select.value;reflect();saveOptions()
   if(gpu)makeGPU()
   paint()
  }
 }
 landJob.mount($('reliefBuild'))
 config($('reliefPrefs'))
 $('reliefSamples').hidden=!(previewAreas.length||cityCells.length)
 $('townJump').hidden=!cityCells.length
 const sampleViews={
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
  const [x,y,zoom,yaw,pitch]=sampleViews[key]
  visit();pauseFollow();stopGlide();closePop();showPanel(false);reset=null
  orient(yaw,pitch);flyTo(x,y,Math.min(zoom,zoom*w/790,zoom*h/520))
 }
 $('goTown').onclick=()=>jump($('townChoice').value)
 for(const button of all('#reliefSamples [data-place]')){
  const key=button.dataset.place
  button.hidden=!(previewAreas.includes(key)||cityCells.length)
  button.onclick=()=>jump(key)
 }
 function settings(el){
  el.insertAdjacentHTML('beforeend','<h4 class="reliefHeading">三维地形</h4><div id="reliefSettings"></div><small class="reliefHelp">地表地图右侧可切换 3D。高度倍率为 1× 时显示真实高差。</small>')
  config($('reliefSettings'))
  const task=document.createElement('div')
  el.append(task);landJob.mount(task)
 }
 return {get active(){return active()},get surface(){return surface()},get enabled(){return state.enabled},get busy(){return !!gpu?.loading||loading||landscape.busy},
  get mouths(){return gpu?.mouths||[]},get buildings(){return gpu?.buildings},get yaw(){return state.yaw},get orbiting(){return !!orbit},get camera(){return {...state}},
  get lighting(){return lights.key},get fading(){return !!lightFrame||lights.moving},
  obscured,screenPoint,worldPoint,panPoint,centerAt,fitScale,frameScale,restore,settings,setLighting,render,step,down,move,end,showPanel}
})()
