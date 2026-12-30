// A separate low-resolution backdrop keeps wind and clouds moving without
// redrawing the islands or recomputing marker positions on every frame.
function skyClimate(kind){
 // Cloud cover, storm shade, rain and snow, respectively.
 return ({
  cloudy:[.62,.18,0,0],rain:[.76,.37,.6,0],heavyRain:[.94,.64,1,0],
  snow:[.68,.19,0,.55],heavySnow:[.85,.31,0,.86],blizzard:[.96,.48,0,1],
  thunder:[.87,.65,0,0],thunderRain:[.94,.73,.91,0],sunShower:[.46,.07,.43,0],
  caveRain:[.67,.28,.4,0]
 })[kind]||[.29,0,0,0]
}

function skyBackdrop(quality){
 const canvas=$('skyAir')
 const gl=canvas.getContext('webgl2',{alpha:false,antialias:false,depth:false})
 if(!gl||gl.isContextLost())throw Error('Backdrop unavailable')
 const cleanup=[],cancel=new AbortController()
 let live=true,frame=null,phase=0,lastTick=0,timer=0,raf=0,terrain=false,loading=false
 let groundStamp='',stamp='',frames=0,missing=false
 const budget=({low:.32,medium:.5,auto:.8,high:1.2,ultra:1.5})[quality]||.8
 function dispose(){
  live=false;stop();cancel.abort()
  document.removeEventListener('visibilitychange',visibility)
  reducedMotion.removeEventListener('change',visibility)
  for(const f of cleanup)f()
  canvas.width=canvas.height=1;canvas.hidden=true
 }
 function program(vertex,fragment,names){
  const p=gl.createProgram()
  cleanup.push(()=>gl.deleteProgram(p))
  for(const [type,source] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
   const sh=gl.createShader(type)
   gl.shaderSource(sh,'#version 300 es\nprecision highp float;\n'+source)
   gl.compileShader(sh)
   if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS)){
    const msg=gl.getShaderInfoLog(sh);gl.deleteShader(sh);throw Error(msg)
   }
   gl.attachShader(p,sh);gl.deleteShader(sh)
  }
  gl.linkProgram(p)
  if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p))
  return {p,...Object.fromEntries(names.split(' ').map(s=>[s,gl.getUniformLocation(p,s)]))}
 }
 function texture(unit,filter=gl.LINEAR,wrap=gl.CLAMP_TO_EDGE){
  const t=gl.createTexture()
  cleanup.push(()=>gl.deleteTexture(t))
  gl.activeTexture(gl.TEXTURE0+unit);gl.bindTexture(gl.TEXTURE_2D,t)
  for(const p of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,p,filter)
  for(const p of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,p,wrap)
  return t
 }
 let ground,air,fbo,depth,scene
 try{
  ground=program(`
   uniform highp sampler2D dem;
   uniform vec3 center,scale;
   uniform vec4 rot;
   uniform int stepSize;
   out vec2 coord;
   out vec3 world;
   void main(){
    ivec2 q=min(ivec2(gl_VertexID/2,gl_InstanceID+gl_VertexID%2)*stepSize,ivec2(1199,999));
    vec2 p=vec2(q)*10.+5.;
    coord=p/vec2(12288.,10240.);
    vec2 loc=vec2(p.x-6000.,5000.-p.y);
    float z=texelFetch(dem,q,0).r;
    world=vec3(loc,z);
    vec2 d=loc-center.xy;
    float u=rot.x*d.x-rot.y*d.y,v=rot.y*d.x+rot.x*d.y;
    z=(z-center.z)*scale.z;
    gl_Position=vec4(u*scale.x,(v*rot.z+z*rot.w)*scale.y,(v*rot.w-z*rot.z)/22000.,1.);
   }`,`
   uniform sampler2D atlas;
   in vec2 coord;
   in vec3 world;
   out vec4 color;
   void main(){
    vec3 face=normalize(cross(dFdx(world),dFdy(world)));
    float shade=.89+.26*dot(face,normalize(vec3(-.5,.45,.6)));
    vec3 ink=texture(atlas,coord).rgb;
    vec3 land=mix(ink,vec3(.28,.42,.31),.28);
    vec3 water=vec3(.15,.37,.46)+ink.b*.21;
    land=mix(land,water,smoothstep(.012,.08,ink.b-ink.r));
    float edge=min(5900.-abs(world.x),4900.-abs(world.y));
    color=vec4(land*shade,smoothstep(0.,1200.,edge));
   }`,'center scale rot dem atlas stepSize')
  air=program(`
   out vec2 uv;
   void main(){
    vec2 q=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    uv=q;gl_Position=vec4(q*2.-1.,0.,1.);
   }`,`
   in vec2 uv;
   uniform vec3 center;
   uniform vec2 extent,solar;
   uniform vec4 rot,tone,weather;
   uniform float elapsed,gain;
   uniform bool showGround,clouds;
   uniform sampler2D noiseMap,terrain;
   out vec4 color;
   float noise(vec2 p){
    vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
    return textureLod(noiseMap,(i+f+.5)/256.,0.).r;
   }
   float bank(vec2 p){
    mat2 turn=mat2(1.67,1.21,-1.21,1.67);
    float h=.49*noise(p);p=turn*p+19.4;
    h+=.255*noise(p);p=turn*p+17.;
    h+=.142*noise(p);p=turn*p+13.1;
    return h+.075*noise(p)+.038*noise(p*2.17);
   }
   vec2 planeAt(float altitude){
    vec2 delta=(uv-.5)*extent;
    float v=(delta.y+(center.z-altitude)*rot.w*gain)/rot.z;
    return center.xy+vec2(rot.x*delta.x+rot.y*v,-rot.y*delta.x+rot.x*v);
   }
   float flecks(vec2 q,float t,float density){
    vec2 tile=floor(q),f=fract(q)-.5;
    float n=noise(tile);
    f+=vec2(.29*cos(31.*n+t),.37*sin(83.*n));
    return step(1.-density,n)*(1.-smoothstep(.01,.09,length(f)));
   }
   void main(){
    float night=tone.y,dusk=tone.z,storm=weather.y;
    vec2 sun=vec2(-solar.x*rot.x+solar.y*rot.y,-solar.x*rot.y-solar.y*rot.x);
    float zenith=clamp(.6*uv.y+.45*rot.z,0.,1.);
    float glow=exp(-3.2*length(vec2(uv.x-.5-.32*sun.x,uv.y-.24-rot.z*.27)));
    vec3 horizon=mix(vec3(.91,.91,.74),vec3(1.,.60,.34),dusk);
    vec3 high=mix(vec3(.25,.54,.67),vec3(.29,.33,.57),dusk);
    vec3 sky=mix(horizon,high,zenith)+vec3(.21,.15,.075)*glow;
    sky=mix(sky,mix(vec3(.16,.25,.35),vec3(.025,.069,.15),zenith),night);
    sky=mix(sky,vec3(.31,.4,.51)*(1.-night*.63),storm*.88);
    vec2 place=planeAt(min(300.,center.z-75.));
    vec2 wind=vec2(-1.,.37)*elapsed*(.012+storm*.015);
    vec2 q=place/450.+wind;
    vec4 surface=texture(terrain,uv);
    float opacity=showGround?surface.a*mix(.26,.55,rot.z):0.;
    vec3 groundColor=surface.rgb*mix(vec3(1.),vec3(1.09,.83,.7),dusk);
    groundColor*=mix(vec3(1.),vec3(.24,.33,.48),night);
    vec3 rgb=mix(sky,groundColor,opacity);
    if(clouds){
     float cover=weather.x;
     vec2 uv2=planeAt(min(115.,center.z-220.))/980.+wind*.37;
     float veil=smoothstep(.47,.79,bank(uv2+7.)+.17*cover);
     float f=bank(q),cut=.69-cover*.45;
     float mask=smoothstep(cut-.07,cut+.14,f);
     float shadow=bank(q+normalize(solar+vec2(.0001,.0001))*.095);
     float rim=clamp(.55+3.7*(f-shadow)-.46*mask,0.,1.);
     vec3 dark=mix(vec3(.68,.79,.82),vec3(.25,.32,.41),storm);
     vec3 lit=mix(vec3(1.,.99,.915),vec3(.79,.81,.84),storm);
     lit=mix(lit,vec3(1.,.72,.49),dusk*.88);
     vec3 cloud=mix(dark,lit,rim+.21*glow);
     cloud=mix(cloud,cloud*vec3(.18,.25,.34)+vec3(.011,.018,.06),night);
     rgb=mix(rgb,cloud,(.22*veil+.72*mask)*mix(.66,1.,1.-smoothstep(870.,4200.,min(extent.x,extent.y))));
     if(weather.z>.0){
      vec2 rain=(uv*vec2(148.,16.)+vec2(-elapsed*2.,elapsed*6.));
      rain.x-=rain.y*1.7;
      rgb+=flecks(rain,elapsed,weather.z*.21)*.16;
     }
     if(weather.w>.0){
      vec2 snow=uv*vec2(82.,54.)+vec2(elapsed*1.15,elapsed*1.8);
      rgb+=flecks(snow,elapsed,weather.w*.23)*.38;
     }
    }
    color=vec4(rgb,1.);
   }`,'center extent solar rot tone weather elapsed gain showGround clouds noiseMap terrain')
  texture(0,gl.LINEAR,gl.REPEAT)
  const noise=new Uint8Array(256*256)
  let seed=7329
  for(let i=0;i<noise.length;i++){seed=(Math.imul(1664525,seed)+1013904223)>>>0;noise[i]=seed>>>24}
  gl.texImage2D(gl.TEXTURE_2D,0,gl.R8,256,256,0,gl.RED,gl.UNSIGNED_BYTE,noise)
  scene=texture(1)
  fbo=gl.createFramebuffer();depth=gl.createRenderbuffer()
  cleanup.push(()=>{gl.deleteRenderbuffer(depth);gl.deleteFramebuffer(fbo)})
 }catch(error){dispose();throw error}

 // The distant surface is only a backdrop. Load the same low-zoom tiles as
 // the atlas once and cache its projection while only the weather changes.
 async function prepare(){
  loading=true
  try{
   const res=await fetch('/terrain/surface',{headers:auth,signal:cancel.signal})
   if(!res.ok)throw Error('No surface')
   const buffer=await res.arrayBuffer()
   if(!live)return
   const grid=reliefField(buffer).values
   const sheet=document.createElement('canvas')
   sheet.width=1536;sheet.height=1280
   const ctx=sheet.getContext('2d')
   await Promise.all(Array.from({length:30},async(_,i)=>{
    const x=i%6,y=Math.floor(i/6),img=new Image()
    img.src=tiles['ground/3/'+x+'_'+y]
    await img.decode()
    if(live)ctx.drawImage(img,256*x,256*y,256,256)
   }))
   if(!live)return
   texture(2,gl.NEAREST)
   gl.texImage2D(gl.TEXTURE_2D,0,gl.R32F,1200,1000,0,gl.RED,gl.FLOAT,grid)
   texture(3)
   gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,gl.RGBA,gl.UNSIGNED_BYTE,sheet)
   gl.generateMipmap(gl.TEXTURE_2D)
   gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR)
   terrain=true
  }catch{missing=true}
  finally{
   loading=false
   if(live&&frame){stamp='';paint()}
  }
 }
 function project(view){
  const {x,y,width,height,zoom,c,s,a,b,anchor,gain}=view
  gl.bindFramebuffer(gl.FRAMEBUFFER,fbo)
  gl.clearColor(0,0,0,0)
  gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
  gl.enable(gl.DEPTH_TEST)
  gl.useProgram(ground.p)
  gl.uniform1i(ground.dem,2);gl.uniform1i(ground.atlas,3)
  gl.uniform3f(ground.center,x,y,anchor)
  gl.uniform3f(ground.scale,2*zoom/width,2*zoom/height,gain)
  gl.uniform4f(ground.rot,c,s,a,b)
  const stride=zoom>.65?3:zoom>.23?5:8
  gl.uniform1i(ground.stepSize,stride)
  gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,2*(1+Math.ceil(1199/stride)),Math.ceil(999/stride))
  gl.bindFramebuffer(gl.FRAMEBUFFER,null)
  gl.disable(gl.DEPTH_TEST)
 }
 function resize(width,height){
  canvas.width=width;canvas.height=height
  gl.viewport(0,0,width,height)
  gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,scene)
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,width,height,0,gl.RGBA,gl.UNSIGNED_BYTE,null)
  gl.bindRenderbuffer(gl.RENDERBUFFER,depth)
  gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT16,width,height)
  gl.bindFramebuffer(gl.FRAMEBUFFER,fbo)
  gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,scene,0)
  gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,depth)
  if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error('Sky background')
  gl.bindFramebuffer(gl.FRAMEBUFFER,null)
  groundStamp=''
 }
 function stop(){
  clearTimeout(timer);cancelAnimationFrame(raf)
  timer=raf=lastTick=0
 }
 function suspend(){stop();canvas.hidden=true;frame=null;stamp=''}
 function moving(){return live&&frame?.clouds&&!frame.paused&&!document.hidden&&!reducedMotion.matches}
 function schedule(){
  if(timer||raf||!moving())return
  timer=setTimeout(()=>{
   timer=0
   raf=requestAnimationFrame(now=>{
    raf=0
    if(!moving())return
    phase+=Math.max(0,Math.min(160,now-lastTick))*.001
    lastTick=now
    composite();schedule()
   })
  },quality==='low'?100:60)
 }
 function visibility(){
  stop()
  if(!document.hidden&&frame){composite();schedule()}
 }
 document.addEventListener('visibilitychange',visibility)
 reducedMotion.addEventListener('change',visibility)
 function composite(){
  const {x,y,width,height,zoom,c,s,a,b,anchor,light,climate,gain,skySurface,clouds}=frame
  gl.useProgram(air.p)
  gl.uniform1i(air.noiseMap,0);gl.uniform1i(air.terrain,1)
  gl.uniform3f(air.center,x,y,anchor)
  gl.uniform2f(air.extent,width/zoom,height/zoom)
  gl.uniform4f(air.rot,c,s,a,b)
  gl.uniform2fv(air.solar,light.slope);gl.uniform4fv(air.tone,light.tone)
  gl.uniform4fv(air.weather,climate)
  gl.uniform1f(air.gain,gain);gl.uniform1f(air.elapsed,phase)
  gl.uniform1i(air.clouds,clouds?1:0)
  gl.uniform1i(air.showGround,terrain&&skySurface?1:0)
  gl.drawArrays(gl.TRIANGLES,0,3)
  frames++
 }
 function draw(cam){
  if(cam.skySurface&&!terrain&&!missing&&!loading)prepare()
  const ratio=Math.min(1.25,Math.sqrt(budget*1e6/(cam.width*cam.height)))
  const width=Math.max(1,Math.round(cam.width*ratio)),height=Math.max(1,Math.round(cam.height*ratio))
  if(width!==canvas.width||height!==canvas.height||!frames)resize(width,height)
  frame={...cam,x:cx,y:cy,zoom:k}
  const key=[cx,cy,cam.width,cam.height,k,cam.c,cam.s,cam.a,cam.gain,cam.anchor].join()
  if(terrain&&cam.skySurface&&groundStamp!==key){project(frame);groundStamp=key}
  const next=[key,cam.light.key,cam.clouds,cam.weather,cam.skySurface,terrain].join()
  if(next!==stamp||cam.snapshot){composite();stamp=next}
  canvas.hidden=false
  if(moving())schedule()
  else stop()
 }
 return {draw,suspend,dispose,get loading(){return loading},get missing(){return missing},
  get stats(){return {terrain,missing,frames,phase,weather:frame?.weather,clouds:frame?.clouds,
   surface:terrain&&frame?.skySurface,moving:moving(),night:frame?.light.tone[1]}}}
}
