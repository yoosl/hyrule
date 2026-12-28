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
   if(roof!=null)return roof
  }
  const i=Math.floor(u/step)*step,j=Math.floor(v/step)*step
  const dx=Math.min(step,1199-i),dy=Math.min(step,999-j)
  const a=dx?(u-i)/dx:0,b=dy?(v-j)/dy:0,t=j*1200+i
  return triangleSample(values,1200,t,dx,dy,a,b)
 }
 return {values,range,height,platform}
}

const relief=(()=>{
 const canvas=$('reliefCanvas'),toggle=$('reliefToggle'),tune=$('reliefTune'),panel=$('reliefPanel'),north=$('north')
 const initial={enabled:false,yaw:0,pitch:42}
 let state={...initial},options={quality:'auto',gain:1},field=null,gpu=null,loading=false,orbit=null,orbitMode=false
 let cos=1,sin=0,up=1,tilt=0,blockMenu=false,reset=null
 try{Object.assign(options,prefs(null,'/relief'))}catch{}
 const surface=()=>state.enabled&&layer==='ground'&&!trail.open&&!desk.mini
 const active=()=>!!(surface()&&gpu)
 const wrap=v=>((v+540)%360+360)%360-180
 function angles(){
  const r=Math.PI/180
  cos=Math.cos(state.yaw*r);sin=Math.sin(state.yaw*r)
  up=Math.sin(state.pitch*r);tilt=Math.cos(state.pitch*r)
 }
 angles()
 function screenPoint(p){
  const x=p.x-cx,y=p.y-cy,z=field.height(p.x,p.y,gpu.step,p.h??Infinity)
  return [w/2+k*(cos*x-sin*y),h/2-k*((sin*x+cos*y)*up+(z-gpu.anchor)*options.gain*tilt)]
 }
 // Intersect a ray with the first visible terrain, starting above the highest
 // mountain. Refining the crossing avoids drift when zooming around the mouse.
 function pick(dx,dy,ox=cx,oy=cy,z0=gpu.anchor){
  const f=options.gain*tilt/up
  const x0=ox+cos*dx+sin*dy/up,y0=oy-sin*dx+cos*dy/up
  if(f<.0001||(!dx&&!dy))return {x:x0,y:y0}
  const at=z=>({x:x0+sin*(z0-z)*f,y:y0+cos*(z0-z)*f})
  const delta=Math.min(80,4/f)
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
 function centerAt(p,x,y){
  const q=pick((w/2-x)/k,(y-h/2)/k,p.x,p.y,field.height(p.x,p.y,gpu.step,p.h??Infinity))
  cx=q.x;cy=q.y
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
  const z=field.height(x,y)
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
   if(state.enabled)fail('未找到兼容的本机游戏地形数据。请检查游戏目录后重试。')
  }finally{
   loading=false
   if(active()&&forceFit)k=fitScale()
   syncUI();paint()
  }
 }
 function enable(on,announce=false){
  state.enabled=on;reset=null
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
 function render(){
  if(state.enabled&&!gpu&&!loading)load()
  syncUI()
  if(!active())return false
  try{
   gpu.draw({c:cos,s:sin,a:up,b:tilt,gain:options.gain,box,flight})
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
  panel.hidden=!on
  tune.setAttribute('aria-expanded',String(on))
  if(on)syncUI()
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
  const slider=el.querySelector('input'),select=el.querySelector('select')
  function reflect(){
   for(const node of all('.reliefOptions')){
    node.querySelector('input').value=options.gain
    node.querySelector('output').value=options.gain.toFixed(1)+'×'
    node.querySelector('select').value=options.quality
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
 config($('reliefPrefs'))
 function settings(el){
  el.insertAdjacentHTML('beforeend','<h4 class="reliefHeading">三维地形</h4><div id="reliefSettings"></div><small class="reliefHelp">地表地图右侧可切换 3D。高度倍率为 1× 时显示真实高差。</small>')
  config($('reliefSettings'))
 }
 return {get active(){return active()},get surface(){return surface()},get enabled(){return state.enabled},get busy(){return !!gpu?.loading||loading},
  get yaw(){return state.yaw},get orbiting(){return !!orbit},get camera(){return {...state}},
  screenPoint,worldPoint,centerAt,fitScale,frameScale,restore,settings,render,step,down,move,end,showPanel}
})()
