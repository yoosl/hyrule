// The Sky uses the same atlas coordinates, camera and instance stream as the
// other layers. No plane spans the gaps. A marker can have its own altitude.
function skySurvey(overview){
 function nearest(x,north){
  const i=Math.floor((6000+x)/10),j=Math.floor((5000-north)/10)
  if(i<0||i>=1200||j<0||j>=1000)return null
  let value=overview[i+1200*j]
  if(value)return value/4
  for(let r=1;r<=10;r++){
   let best=Infinity
   for(let z=Math.max(0,j-r);z<=Math.min(999,j+r);z++)
   for(let u=Math.max(0,i-r);u<=Math.min(1199,i+r);u++){
    const sample=overview[u+1200*z]
    if(!sample)continue
    const d=(u-i)**2+(z-j)**2
    if(d<best){value=sample;best=d}
   }
   if(value)return value/4
  }
  return null
 }
 let goal=null
 return {
  sky:true,min:250,max:3250,
  height(x,y,step,alt){return Number.isFinite(alt)?alt:nearest(x,y)??1450},
  cameraHeight(x,y){return nearest(x,y)??1450},
  aim(x,y,alt){goal=Number.isFinite(alt)?alt:nearest(x,y)},
  target(x,y,last){return goal??last??nearest(x,y)??1450},
  reset(){goal=null}
 }
}

// An island group follows the scene that owns each instance, including
// prefabs on the other side of a 400 m streaming boundary. Its bounds are
// only used to classify labels: mesh picking always uses the exact hit.
function skyScope(grouping,zones){
 const valid=v=>Number.isInteger(v)&&v>0&&v<=4096
 if(grouping&&(!Array.isArray(grouping.terrain)||grouping.terrain.length!==2||
    !grouping.terrain.every(valid)||!Array.isArray(grouping.bounds)||grouping.bounds.length>6000||
    !grouping.bounds.every(q=>q.length===7&&valid(q[0])&&q.every(Number.isFinite))||
    !zones.every(([cell,n])=>grouping.cells?.[cell]?.length===n&&grouping.cells[cell].every(valid))))throw Error('Sky groups')
 let group=0,range=false,lo=0,hi=3200,revision=0
 function set(id=0,band=false,a=0,b=3200){
  if(group===id&&range===band&&lo===a&&hi===b)return
  group=id;range=band;lo=a;hi=b;revision++
 }
 const owner=(cell,index)=>grouping?.cells[cell][index]||0
 function point(x,north,z){
  if(range&&(z<lo||z>hi))return false
  if(!group)return true
  return grouping.bounds.some(([g,u,v,w,U,V,W])=>g===group&&x>=u-25&&x<=U+25&&
    z>=v-35&&z<=V+35&&-north>=w-25&&-north<=W+25)
 }
 return {owner,set,point,available:!!grouping,
  allows:(id,y,half)=>(!group||group===id)&&(!range||y+half>=lo&&y-half<=hi),
  get group(){return group},get range(){return range},get lo(){return lo},get hi(){return hi},
  get floor(){return range?lo:-5000},get ceiling(){return range?hi:5000},
  get active(){return !!group||range},get revision(){return revision}}
}

async function loadSkyField(version,signal){
 const base='/terrain/sky/'+version+'/'
 const r=await fetch(base+'catalog',{headers:auth,signal})
 if(!r.ok)throw Error('Sky index')
 const catalog=await r.json(),[models,zones,frames,ids,grouping]=catalog
 if(!Array.isArray(models)||!models.length||models.length>2000||
    !Array.isArray(zones)||!zones.length||zones.length>500||
    !zones.every((q,i)=>q.length===8&&Number.isInteger(q[0])&&q[0]>=0&&q[0]<500&&
     (!i||zones[i-1][0]<q[0])&&Number.isInteger(q[1])&&q[1]>0&&q[1]<100000&&
     q.slice(2).every(v=>Number.isFinite(v)&&Math.abs(v)<6500))||
    !Array.isArray(frames)||frames.length!==2||!frames.every((q,i)=>q.length===4&&
     q.every(Number.isFinite)&&q[3]===(i?800:1100))||
    signal.aborted)throw Error('Sky catalog')
 const scope=skyScope(grouping,zones)
 const worker=new Worker('/sky-builder.js')
 try{
  const {patches,overview}=await new Promise((resolve,reject)=>{
   const timeout=setTimeout(()=>reject(Error('Sky timeout')),30000)
   worker.onmessage=e=>{clearTimeout(timeout);e.data?resolve(e.data):reject(Error('Sky terrain'))}
   worker.onerror=worker.onmessageerror=()=>{clearTimeout(timeout);reject(Error('Sky worker'))}
   signal.addEventListener('abort',()=>{clearTimeout(timeout);reject(Error('Cancelled'))},{once:true})
   worker.postMessage({base,headers:auth,frames,ids,zones,grouping})
  })
  if(!patches.length)throw Error('Empty Sky')
  return {...skySurvey(overview),patches,base,version,catalog,scope}
 }finally{worker.terminate()}
}

function skyPigment(name,key){
 // The Water Temple's stone materials also contain the word Water.
 if(/WaterFall/.test(key))return [120,196,202,11]
 if(/Rito_Snow/.test(name))return [218,230,232,10]
 if(/TerraWater|RiverSurface|_WaterSurface|_WaterPlane/.test(key)||/BaseWater|WaterPlane/.test(name))return [66,165,180,9]
 if(/HugeMaze/.test(name)){
  if(/Torch|Lamp/.test(key))return [222,162,83,3]
  if(/Net_A/.test(key))return null
  if(/Pillar|Roof/.test(key))return [136,140,111,7]
  if(/Ground|Stairs|Sand/.test(key))return [185,165,122,4]
  return /Rock_[AC]/.test(key)?[112,104,90,4]:[109,122,112,7]
 }
 if(/LargeDungeonWater|_Zora_/.test(name+key)){
  if(/Moss|Plant|Stain/.test(key))return [99,135,101,4]
  if(/Pattern|Emblem|Relief/.test(key))return [70,149,144,3]
  if(/Gold|Metal|Bronze|Border|Pipe/.test(key))return [192,143,76,3]
  if(/Tile|White|Marble/.test(key))return [222,223,195,4]
  if(/Rock|Block|Wall/.test(key))return /Block_[BD]/.test(key)?[132,165,157,4]:[169,191,175,4]
 }
 if(/LargeDungeonWind/.test(name)){
  if(/Wood|Bark/.test(key))return [144,107,75,5]
  if(/Pattern|Symbol|Gold|Ornament|Copper/.test(key))return [195,147,79,3]
  if(/Wall_A_0[78]|Iron|Pipe/.test(key))return [75,109,128,3]
  if(/Plain_C|Roof/.test(key))return [104,136,149,4]
 }
 if(/CaveObj_Decoration/.test(name))return [116,133,86,4]
 if(/BottomPillar|SkyBaseRockBottom/.test(name+key))return [106,90,71,4]
 if(/leaf|leaves|billboard|branch|grass|foliage/i.test(key)){
  if(/_01|_03/.test(key))return [240,183,66,0]
  return [217,136,39,0]
 }
 if(/Snow|Ice/.test(key)||/Rito_(Snow|Ice)/.test(name))return [221,234,235,4]
 if(/Gold|Copper|Bronze|Brass|Trim/.test(key))return [193,143,63,3]
 if(/Wood|Timber|Bark|Tree/.test(key))return [113,80,54,5]
 if(/Metal|Iron|Rail|Chain|Pipe/.test(key))return [86,99,99,3]
 if(/Green|Blue|Turquoise/.test(key))return [70,137,128,4]
 if(/JumpBoard/.test(name))return /Cloth|Sail|Sheet/.test(key)?[232,209,148,0]:[131,79,46,5]
 if(/LargeDungeonWind|Rito_Area/.test(key+name))return /Floor/.test(key)?[184,192,190,4]:[128,143,148,4]
 if(/BaseRockBottom|BottomPillar|SkyBaseWall/.test(key))return [100,86,70,4]
 if(/SkyBaseRock|Cliff|Limestone|IslandBroken|SkyRockBrown|SkyRock_[AB]/.test(key))return [139,121,91,8]
 if(/MossTop|Ground|Soil/.test(key))return [181,156,83,4]
 if(/Dark|Black|Mildew/.test(key))return [97,103,91,4]
 if(/White|TempleOfTime|Marble|Stucco/.test(key))return [213,198,157,4]
 if(/ZonauShrine/.test(name))return [99,135,117,4]
 return [171,155,121,4]
}

function skyPlacements(buffer,models,cell,scope){
 if(buffer.byteLength%52||buffer.byteLength>4000000)throw Error('Sky instances')
 const out=[],f=new Float32Array(buffer),u=new Uint32Array(buffer)
 for(let i=0;i<f.length;i+=13){
  const id=u[i],m=models[id],t=Array.from(f.subarray(i+1,i+13))
  if(!m||m.length!==9||!t.every(Number.isFinite))throw Error('Sky placement')
  const p=t.slice(0,3),size=[0,0,0]
  for(let j=0;j<3;j++)for(let a=0;a<3;a++){
   p[j]+=t[3+a*3+j]*(m[3+a]+m[6+a])/2
   size[j]+=Math.abs(t[3+a*3+j]*(m[6+a]-m[3+a]))/2
  }
  const [x,y,z]=p,r=Math.hypot(...size)
  if(!Number.isFinite(r)||r>1800)throw Error('Sky bounds')
  t.bounds=[x,y,z,r]
  t.owner=scope?.owner(cell,out.length)||0
  const tree=/^Obj_Tree/.test(m[0])
  out.push({id,t,x,y,z,r,tree,half:size[1],uid:cell*100000+out.length,main:!tree&&(r>28||/Island|TempleOfTime|Rito_Area|JumpBoard|ShrineEntrance|BottomPillar|HugeMazeWall|HugeMazeParts|WaterPlane|WaterFallStone|LargeDungeon(?:Wind|Water)_A_/.test(m[0]))})
 }
 return out
}

// In the orthographic view both projected coordinates are affine in height.
// Intersect only visible triangles, including instanced structures. Of all
// intersections with this screen ray, the highest is nearest the viewer.
function skyRay(x0,north,anchor,sx,sz,scope){
 const z0=-north,len2=1+sx*sx+sz*sz
 let best=-Infinity,owner=0
 function near([x,y,z,r]){
  if(y+r<best)return false
  const dx=x-x0,dy=y-anchor,dz=z-z0
  return dx*dx+dy*dy+dz*dz-(-sx*dx+dy+sz*dz)**2/len2<=r*r+.01
 }
 function test(ax,ay,az,bx,by,bz,cx,cy,cz){
  if(ay<=best&&by<=best&&cy<=best)return
  ax+=sx*(ay-anchor)-x0;az-=sz*(ay-anchor)+z0
  bx+=sx*(by-anchor)-x0;bz-=sz*(by-anchor)+z0
  cx+=sx*(cy-anchor)-x0;cz-=sz*(cy-anchor)+z0
  const a=bx*cz-bz*cx,b=cx*az-cz*ax,c=ax*bz-az*bx
  if(Math.min(a,b,c)<-1e-6&&Math.max(a,b,c)>1e-6)return
  const sum=a+b+c
  if(Math.abs(sum)<1e-8)return
  const h=(a*ay+b*by+c*cy)/sum
  if(h<=best||scope?.range&&(h<scope.lo||h>scope.hi))return
  best=h
  return true
 }
 function mesh(v,t){
  if(scope?.group&&scope.group!==t.owner)return
  const before=best
  for(let i=0;i<v.length;i+=15){
   const x=v[i],y=v[i+1],z=v[i+2],a=v[i+5],b=v[i+6],c=v[i+7],d=v[i+10],e=v[i+11],f=v[i+12]
   test(t[0]+t[3]*x+t[6]*y+t[9]*z,t[1]+t[4]*x+t[7]*y+t[10]*z,t[2]+t[5]*x+t[8]*y+t[11]*z,
        t[0]+t[3]*a+t[6]*b+t[9]*c,t[1]+t[4]*a+t[7]*b+t[10]*c,t[2]+t[5]*a+t[8]*b+t[11]*c,
        t[0]+t[3]*d+t[6]*e+t[9]*f,t[1]+t[4]*d+t[7]*e+t[10]*f,t[2]+t[5]*d+t[8]*e+t[11]*f)
  }
  if(best>before)owner=t.owner||0
 }
 function terrain({v,i,entries,group},start,count){
  if(scope?.group&&!entries&&scope.group!==group)return
  for(let j=start;j<start+count;j+=3){
   const a=i[j]*7,b=i[j+1]*7,c=i[j+2]*7
   if(test(v[a],v[a+1],v[a+2],v[b],v[b+1],v[b+2],v[c],v[c+1],v[c+2])){
    owner=entries?entries.find(part=>j<part.start+part.indices)?.group||0:group||0
   }
  }
 }
 return {near,mesh,terrain,get owner(){return owner},result:()=>Number.isFinite(best)?
  {x:x0-sx*(best-anchor),y:north-sz*(best-anchor),h:best}:null}
}

function makeSkyRenderer(canvas,field,quality){
 const gl=canvas.getContext('webgl2',{alpha:true,antialias:true,depth:true,stencil:false,premultipliedAlpha:false})
 if(!gl||gl.isContextLost())throw Error('WebGL2')
 const program=gl.createProgram(),noise=gl.createTexture(),resources=[],ctrl=new AbortController()
 let objects=null,air=null,failed=0,anchor,stamp='',visible=[],terrainCount=0,outlineCount=0
 function shader(type,body){
  const s=gl.createShader(type)
  gl.shaderSource(s,'#version 300 es\nprecision highp float;\n'+body)
  gl.compileShader(s)
  if(!gl.getShaderParameter(s,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(s))
  gl.attachShader(program,s);gl.deleteShader(s)
 }
 const uniforms={}
 const [models,zones]=field.catalog
 function problem(){
  if(!ctrl.signal.aborted&&!failed++)notify('部分天空模型无法读取，请重新生成。')
 }
 async function fetchData(key){
  const r=await fetch(field.base+key,{headers:auth,signal:ctrl.signal})
  if(!r.ok)throw Error('Sky model')
  return r.arrayBuffer()
 }
 function release(){
  ctrl.abort();objects?.release();air?.dispose()
  for(const {vao,vertices,indices} of resources){
   gl.deleteVertexArray(vao);gl.deleteBuffer(vertices);gl.deleteBuffer(indices)
  }
  gl.deleteProgram(program);gl.deleteTexture(noise)
 }
 try{
  shader(gl.VERTEX_SHADER,`
   layout(location=0) in vec3 pos;
   layout(location=1) in vec3 n;
   layout(location=2) in float farIsland;
   uniform vec3 center,scale;
   uniform vec4 angles;
   out vec3 p,N;
   out float coarse;
   void main(){
    p=pos;N=n;coarse=farIsland;
    vec2 d=vec2(pos.x,-pos.z)-center.xy;
    float u=angles.x*d.x-angles.y*d.y,v=angles.y*d.x+angles.x*d.y;
    float z=(pos.y-center.z)*scale.z;
    gl_Position=vec4(u*scale.x,(v*angles.z+z*angles.w)*scale.y,(v*angles.w-z*angles.z)/22000.,1.);
   }`)
  shader(gl.FRAGMENT_SHADER,`
   uniform highp sampler3D stone;
   uniform vec4 light;
   uniform vec2 cut,skyTone;
   in vec3 p,N;
   in float coarse;
   out vec4 color;
   float noise3(vec3 q){return textureLod(stone,q/64.,0.).r-.5;}
   void main(){
    if(p.y<cut.x||p.y>cut.y)discard;
    vec3 n=normalize(N);
    vec3 face=cross(dFdx(p),dFdy(p));
    if(coarse>.5&&dot(face,face)>1e-10)n=normalize(face);
    float detail=noise3(p*.82),broad=noise3(p*.085);
    float snow=coarse>.5?float(coarse>1.5&&coarse<2.5):
      smoothstep(560.,770.,p.x+25.*broad)*smoothstep(1460.,1550.,p.y);
    vec3 grass=mix(vec3(.69,.56,.26),vec3(.88,.77,.41),.5+broad);
    vec3 rock=mix(vec3(.51,.44,.34),vec3(.38,.36,.31),.5+detail);
    vec3 base=mix(rock,grass,smoothstep(.52,.92,n.y+.05*broad));
    if(coarse<-.5)base=mix(base,vec3(.48,.58,.32),smoothstep(.65,.98,n.y)*.55);
    if(coarse>2.5)base=coarse<3.5?vec3(.46,.47,.405):coarse<4.5?vec3(.29,.66,.71):vec3(.65,.74,.69);
    base=mix(base,vec3(.86,.89,.88),snow*smoothstep(.5,.96,n.y));
    float lum=.70+.28*dot(n,normalize(vec3(-light.x,1.,-light.y)))+.08*n.y;
    base*=lum*(1.+detail*.075+broad*.12);
    base*=mix(vec3(1.),vec3(1.13,.89,.71),skyTone.x);
    base=mix(base,base*vec3(.7,.79,.89)+vec3(.025,.035,.05),skyTone.y);
    base=mix(base,base*vec3(.48,.6,.81)+vec3(.045,.064,.098),light.z);
    color=vec4(base,1.);
   }`)
  gl.linkProgram(program)
  if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
  for(const key of ['angles','scale','center','light','stone','cut','skyTone'])uniforms[key]=gl.getUniformLocation(program,key)
  for(const patch of field.patches){
   const vao=gl.createVertexArray(),vertices=gl.createBuffer(),indices=gl.createBuffer()
   resources.push({patch,vao,vertices,indices})
   gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,vertices)
   gl.bufferData(gl.ARRAY_BUFFER,patch.v,gl.STATIC_DRAW)
   for(let a=0;a<3;a++){
    gl.enableVertexAttribArray(a);gl.vertexAttribPointer(a,a===2?1:3,gl.FLOAT,false,28,a*12)
   }
   gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,indices)
   gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,patch.i,gl.STATIC_DRAW)
  }
  gl.bindVertexArray(null)
  const grain=new Uint8Array(64**3)
  let seed=571
  for(let i=0;i<grain.length;i++){seed=(Math.imul(seed,1664525)+1013904223)>>>0;grain[i]=seed>>>24}
  gl.activeTexture(gl.TEXTURE4);gl.bindTexture(gl.TEXTURE_3D,noise)
  gl.texParameteri(gl.TEXTURE_3D,gl.TEXTURE_MIN_FILTER,gl.LINEAR)
  gl.texImage3D(gl.TEXTURE_3D,0,gl.R8,64,64,64,0,gl.RED,gl.UNSIGNED_BYTE,grain)
  objects=depthModels(gl,quality,models,zones,fetchData,problem,field)
  if(gl.getError()!==gl.NO_ERROR)throw Error('Sky resources')
 }catch(e){release();throw e}
 try{air=skyBackdrop(quality)}catch(e){console.warn(e)}
 function draw(cam){
  $('hdBadge').hidden=true
  const {a,b,c,s,gain,flight:f,light}=cam
  const scope=field.scope
  const player=motion.view||activePoint()
  const following=!!(motion.point||motion.held)&&tracking.follow&&!motion.paused&&player?.l==='sky'&&Number.isFinite(player.h)
  const target=following?player.h:field.target(cx,cy,anchor)
  if(following)field.reset()
  if(f){
   f.reliefStart??=anchor??field.cameraHeight(f.x0,f.y0)
   anchor=f.reliefStart+(target-f.reliefStart)*f.progress
  }else if(forceFit){anchor=1550;field.reset()}
  else if(cam.manual&&!following){anchor=cam.manual.z;field.reset()}
  else anchor=target
  cam.anchor=anchor
  if(cam.reuseFrame(cam))return
  cam.climate=skyClimate(cam.clouds?cam.weather:'clear')
  try{air?.draw(cam)}catch(e){air?.dispose();air=null;console.warn(e)}
  const ratio=Math.min(dpr,quality==='low'?1:2,Math.sqrt(({low:1.3,medium:2,auto:3,high:4,ultra:6})[quality]*1e6/(cam.width*cam.height)))
  const width=Math.max(1,Math.round(cam.width*ratio)),height=Math.max(1,Math.round(cam.height*ratio))
  const next=[cx,cy,k,width,height,c,s,a,anchor,gain,light.key,cam.climate[1],scope.revision,objects.revision,!!f].join()
  if(stamp===next&&!cam.snapshot)return
  stamp=next
  objects.plan(cam)
  if(width!==canvas.width||height!==canvas.height){canvas.width=width;canvas.height=height}
  gl.viewport(0,0,width,height);gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL)
  gl.disable(gl.CULL_FACE);gl.disable(gl.BLEND)
  gl.clearColor(0,0,0,0);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
  gl.useProgram(program);gl.uniform1i(uniforms.stone,4)
  gl.uniform4f(uniforms.angles,c,s,a,b);gl.uniform3f(uniforms.center,cx,cy,anchor)
  gl.uniform3f(uniforms.scale,2*k/cam.width,2*k/cam.height,gain)
  gl.uniform4f(uniforms.light,...light.slope,light.tone[1],1)
  gl.uniform2f(uniforms.cut,scope.floor,scope.ceiling)
  gl.uniform2f(uniforms.skyTone,light.tone[2],cam.climate[1])
  const lod=k*ratio>1.16?0:k*ratio>.34?1:2
  visible=[];terrainCount=0;outlineCount=0
  for(const {patch,vao} of resources){
   const [x,y,z,r]=patch.box,u=x-cx,v=-z-cy
   if(Math.abs(u*c-v*s)>cam.width/(2*k)+r||Math.abs((s*u+c*v)*a+(y-anchor)*b*gain)>cam.height/(2*k)+r*gain)continue
   if(!patch.entries&&!scope.allows(patch.group,y,r))continue
   gl.bindVertexArray(vao)
   function render(start,count){
    if(!count)return
    gl.drawElements(gl.TRIANGLES,count,gl.UNSIGNED_INT,start*4)
    visible.push([patch,start,count]);terrainCount+=count/3
   }
   if(patch.entries){
    // Contiguous ranges keep the whole distant sector down to one call.
    let from=0
    for(const {id,start,indices,group} of patch.entries){
     if(!objects.placed.has(id)&&(!scope.group||scope.group===group))continue
     render(from,start-from)
     from=start+indices
    }
    render(from,patch.i.length-from)
    outlineCount++
   }else render(...patch.levels[lod])
  }
  gl.bindVertexArray(null)
  objects.draw(cam,program,100)
 }
 function pick(x,north,sx,sz,inspect=false){
  const ray=skyRay(x,north,anchor,sx,sz,field.scope)
  objects.pick(ray)
  for(const [patch,start,count] of visible)if(ray.near(patch.box))ray.terrain(patch,start,count)
  return inspect?ray.owner:ray.result()
 }
 return {draw,pick,release,get ready(){return !air?.loading&&!objects.loading},suspend:()=>air?.suspend(),step:1,get anchor(){return anchor},get missingSurface(){return air?.missing},get loading(){return objects.loading||air?.loading},
  get buildings(){return {sky:true,...objects.stats,terrainCount,outlineCount,failed,anchor,atmosphere:air?.stats,group:field.scope.group,range:field.scope.range}}}
}
