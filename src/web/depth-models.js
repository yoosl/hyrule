// Local meshes are shared by all placements of the same type. Keep the
// transforms separate so that an entire row of columns is one draw call.
// Some standalone boulders touch a ceiling omitted by the open-top map.
// Test their transformed footprint against the *rendered* floor and cliff,
// including the current detail window. Never move anchored structures.
function depthRockSupported(item,field){
 const {t,x,y,z}=item
 const [dx,dy,dz]=item.rock
 const bottom=y-Math.abs(t[4])*dx-Math.abs(t[7])*dy-Math.abs(t[10])*dz
 const test=(u,v)=>field.valid(u,-v)&&field.height(u,-v)>=bottom-1.5
 if(test(x,z))return true
 const rx=Math.abs(t[3])*dx+Math.abs(t[6])*dy+Math.abs(t[9])*dz
 const rz=Math.abs(t[5])*dx+Math.abs(t[8])*dy+Math.abs(t[11])*dz
 for(let j=-1;j<=1;j++)for(let i=-1;i<=1;i++){
  if((i||j)&&test(x+i*rx,z+j*rz))return true
 }
 return false
}

function depthModels(gl,quality,models,zones,fetchData,problem,field){
 const sky=!!field.sky
 const [mb,maxTriangles,nearZoom,zoneLimit]=sky?{
  low:[36,650000,3,10],medium:[60,1020000,2,16],auto:[86,1660000,1.4,22],
  high:[115,2400000,1.18,28],ultra:[146,3500000,.9,36]
 }[quality]:{
  low:[26,400000,2.3,15],medium:[40,780000,1.65,26],auto:[64,1440000,1.15,36],
  high:[80,2000000,1,48],ultra:[110,2900000,.78,60]
 }[quality]
 const budget=mb*1048576
 const program=gl.createProgram(),transforms=gl.createBuffer()
 function shader(type,code){
  const obj=gl.createShader(type)
  gl.shaderSource(obj,'#version 300 es\nprecision highp float;\n'+code);gl.compileShader(obj)
  if(!gl.getShaderParameter(obj,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(obj))
  gl.attachShader(program,obj);gl.deleteShader(obj)
 }
 shader(gl.VERTEX_SHADER,`
 layout(location=0) in vec3 vertex;
 layout(location=1) in vec3 normal;
 layout(location=2) in float ao;
 layout(location=3) in vec4 pigment;
 layout(location=4) in vec3 origin;
 layout(location=5) in vec3 axisX;
 layout(location=6) in vec3 axisY;
 layout(location=7) in vec3 axisZ;
 uniform vec4 rotation;
 uniform vec3 center,scale;
 out vec3 p,N,paint;
 out float ambient;
 flat out int material;
 void main(){
   mat3 r=mat3(axisX,axisY,axisZ);
   p=origin+r*vertex;
   N=r*(normal/vec3(dot(axisX,axisX),dot(axisY,axisY),dot(axisZ,axisZ)));
   paint=pigment.rgb;material=int(round(pigment.a*255.));ambient=ao;
   vec2 d=vec2(p.x,-p.z)-center.xy;
   float u=rotation.x*d.x-rotation.y*d.y;
   float v=rotation.y*d.x+rotation.x*d.y;
   float z=(p.y-center.z)*scale.z;
   gl_Position=vec4(u*scale.x,(v*rotation.z+z*rotation.w)*scale.y,
                    (v*rotation.w-z*rotation.z)/22000.-.0000018,1.);
   // Keep the thin snow cover above the Wind Temple deck at shallow angles.
   if(material==10)gl_Position.z-=.000002;
 }`)
 shader(gl.FRAGMENT_SHADER,`
 uniform highp sampler3D strata;
 uniform float brightness;
 uniform vec3 eye;
 uniform vec4 sunshine;
 uniform vec2 altitudeCut,skyTone;
 in vec3 p,N,paint;
 in float ambient;
 flat in int material;
 out vec4 color;
 float grain(vec3 pos){return textureLod(strata,pos/64.,0.).r-.5;}
 void main(){
  if(sunshine.w>0.&&(p.y<altitudeCut.x||p.y>altitudeCut.y))discard;
  vec3 normal=dot(N,N)>.02?normalize(N):normalize(cross(dFdx(p),dFdy(p)));
  if(dot(normal,eye)<0.)normal=-normal;
  vec3 light=normalize(vec3(-.62,.84,-.46));
  if(sunshine.w>0.)light=normalize(vec3(-sunshine.x,.9,-sunshine.y));
  float shade=.75+.36*dot(normal,light)+.08*normal.y;
  float edge=pow(1.-clamp(dot(normal,eye),0.,1.),3.);
  float grainA=grain(p*.67),grainB=grain(p*.13);
  vec3 albedo=paint*(1.+.09*grainA+.13*grainB);
  if(material==7){
   float line=fract(p.y/3.9);
   float rows=1.-smoothstep(0.,.055,line);
   float patina=grain(vec3(p.xz*.3,p.y*.15));
   albedo*=.98+.28*patina-.38*rows;
  }else if(material==6){
   float row=floor(p.y/2.8);
   float joint=min(fract(p.y/2.8),fract((p.x+p.z*.83)*.15+.5*row));
   float stone=smoothstep(.0,.058,joint);
   float face=1.-smoothstep(.2,.72,abs(normal.y));
   albedo*=mix(vec3(.78,.82,.86),vec3(1.21,1.11,.91)*(.7+.30*stone),face);
  }else if(material==4){
   float layers=grain(vec3(p.xz*.055,p.y*.18+grain(p*.086)));
   albedo*=1.+layers*.22;
  }else if(material==5){
   albedo*=1.+grain(p*vec3(.32,2.4,.32))*.19;
  }else if(material==3){
   albedo+=vec3(.18,.16,.12)*pow(max(0.,dot(normal,normalize(eye+light))),16.);
  }
  vec3 result=albedo*shade*(.59+.41*ambient)+vec3(.024,.028,.049)+vec3(.068,.086,.13)*edge;
  if(material==1)result=mix(albedo,result,.25);
  if(material==2)result=mix(vec3(.53,.095,.048),vec3(.98,.44,.09),.43+grainB*1.2+.16*grainA);
  if(sunshine.w>0.){
   float rim=clamp(.5+.5*normal.y,0.,1.);
   float lum=.56+.32*rim+.28*dot(light,normal);
   if(material==8)albedo=mix(albedo,vec3(.76,.68,.35),smoothstep(.52,.94,normal.y)*.72);
   if(material==9){
    float wave=sin(p.x*.65+p.z*1.7+grainA*4.)*.5+.5;
    albedo+=vec3(.07,.15,.16)*smoothstep(.88,1.,wave)*max(grainB+.35,0.);
    albedo+=vec3(.14,.22,.19)*pow(max(0.,dot(normal,normalize(eye+light))),7.);
   }
   if(material==11){
    float streak=grain(vec3(p.xz*1.8,p.y*.045))+grain(vec3(p.xz*.7,p.y*.08))*.5;
    albedo=mix(albedo,vec3(.88,.96,.96),smoothstep(.06,.55,streak));
    lum=mix(lum,1.,.6);
   }
   result=albedo*lum*mix(.7,1.,ambient)+vec3(.055,.069,.082)*(1.-rim)+vec3(.065,.075,.072)*edge;
   result*=mix(vec3(1.),vec3(1.13,.89,.71),skyTone.x);
   result=mix(result,result*vec3(.7,.79,.89)+vec3(.025,.035,.05),skyTone.y);
   result=mix(result,result*vec3(.48,.6,.81)+vec3(.045,.064,.098),sunshine.z);
  }
  color=vec4(result*brightness,1.);
 }`)
 gl.linkProgram(program)
 if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
 const loc=name=>gl.getUniformLocation(program,name)
 const uniforms=Object.fromEntries(['rotation','center','scale','brightness','eye','strata','sunshine','altitudeCut','skyTone'].map(n=>[n,loc(n)]))
 const cells=new Map(),cache=new Map(),pending=new Map(),bad=new Set(),placed=new Set()
 let selection=null,scopeRevision
 let revision=0,alive=true,bytes=0,ordered=[],wanted=new Set(),draws=[],visible=0,triangles=0,near=0,stamp
 function finish(name,key){
  if(/_Decal|_Effect|_Efe_|_EyeGlow|_Shadow|Invisible|_Alpha|_Add_|_GlowMask|_Vanish/i.test(key))return null
  if(sky)return skyPigment(name,key)
  if(/CheckpointCore/.test(key))return /Core_A/.test(key)?[255,185,83,1]:[252,221,156,1]
  if(/CheckpointRoot|CheckPointRoots/.test(key))return [150,100,69,5]
  if(/AmosStatue/.test(name))return /Eye/.test(name)?[137,211,197,1]:[139,126,113,4]
  if(/HardLava/.test(key)||/HardLava/.test(name))return [90,63,68,4]
  if(/Lava|Magma/.test(key)||/DungeonLava|LavaFlow/.test(name))return [211,70,40,2]
  if(key==='Mt_Ground_Blend')return [114,124,127,6]
  if(/DgnFireDark/.test(key))return [60,47,53,4]
  if(/DeathMt_A/.test(key))return [92,64,65,4]
  if(/DgnFire_A/.test(key))return [144,91,67,7]
  if(/DgnFire_B/.test(key))return [172,118,72,7]
  if(/Glow|Light_|Lamp|Illum|FireLight|Luminous/.test(key))return [153,233,202,1]
  if(/Gold|Brass|Copper|Bronze|Relief|Symbol/.test(key))return [195,146,72,3]
  if(/Metal|Steel|Iron|Rail|Chain|Pipe/.test(key))return [105,103,106,3]
  if(/AssassinBase|SecretBase/.test(name)){
   if(/Paper|Amulet|White|Sign/.test(key))return [223,208,163,0]
   if(/Cloth|Flag|Fabric|Curtain|Red|Roof/.test(key))return [171,53,44,0]
   return /Wood|Board|Log/.test(key)?[147,97,60,5]:[103,77,67,5]
  }
  if(/Wood|Timber|Bark/.test(key))return [144,106,78,5]
  if(/Moss|Ivy|Leaf|Grass/.test(key))return [95,131,99,0]
  if(/Rock_|Deposit|Cliff/.test(name))return [75,77,94,4]
  if(/Fire_|Eldin/.test(name))return /Brick|Wall|Rock/.test(key)?[125,82,68,4]:[161,106,70,4]
  if(/Quarry|EnemySpot/.test(name))return /Soil|Sand|Rock/.test(key)?[110,97,89,4]:[152,117,75,3]
  if(/White|Marble|Tile|Stucco|Ceramic/.test(key))return [179,175,147,4]
  if(/Black|Dark|Dirty|Brick|Broken/.test(key))return [99,110,110,4]
  if(/Bone|Skull/.test(name))return [187,180,154,4]
  if(/Green|Zonau|SkyRock/.test(key))return [104,149,137,4]
  return [140,135,123,4]
 }
 function upload(key,data){
  const model=models[Math.floor(+key.slice(1)/2)],dv=new DataView(data)
  const limit=model[1]
  if(!Number.isInteger(limit)||limit<=0||limit>700000)throw Error('model size')
  const out=new Uint8Array(Math.min(limit*3,Math.floor(data.byteLength/16))*20),src=new Uint8Array(data)
  let at=0,n=0
  while(at<data.byteLength){
   const len=dv.getUint32(at,true);at+=4
   if(len>2048)throw Error('material')
   const mat=new TextDecoder().decode(src.subarray(at,at+len));at+=len
   const size=dv.getUint32(at,true);at+=4
   if(size%3||n+size>limit*3||at+16*size>src.length)throw Error('vertices')
   const tint=finish(model[0],mat)
   if(tint){
    const start=at,end=at+16*size
    for(let a=start;a<end;a+=16){
     const j=n++*20
     for(let k=0;k<16;k++)out[j+k]=src[a+k]
     out[j+16]=tint[0];out[j+17]=tint[1];out[j+18]=tint[2];out[j+19]=tint[3]
    }
   }
   at+=16*size
  }
  const vao=gl.createVertexArray(),vbo=gl.createBuffer()
  gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,vbo)
  gl.bufferData(gl.ARRAY_BUFFER,out.subarray(0,n*20),gl.STATIC_DRAW)
  function attr(i,count,type,norm,stride,offset){
   gl.enableVertexAttribArray(i);gl.vertexAttribPointer(i,count,type,norm,stride,offset)
  }
  attr(0,3,gl.FLOAT,false,20,0);attr(1,3,gl.BYTE,true,20,12)
  attr(2,1,gl.UNSIGNED_BYTE,true,20,15);attr(3,4,gl.UNSIGNED_BYTE,true,20,16)
  gl.bindBuffer(gl.ARRAY_BUFFER,transforms)
  for(let i=0;i<4;i++){attr(i+4,3,gl.FLOAT,false,48,i*12);gl.vertexAttribDivisor(i+4,1)}
  gl.bindVertexArray(null)
  cache.set(key,{vbo,vao,n,vertices:sky?new Float32Array(out.buffer,0,n*5):null});bytes+=n*20
 }
 function dispose(key,mesh){
  gl.deleteBuffer(mesh.vbo);gl.deleteVertexArray(mesh.vao);bytes-=mesh.n*20;cache.delete(key)
 }
 function group(buf,key){
  if(sky)return skyPlacements(buf,models,Number(key.slice(1)),field.scope)
  if(buf.byteLength%40||buf.byteLength>4000000)throw Error('sector')
  const out=[],f=new Float32Array(buf),u=new Uint32Array(buf)
  for(let k=0;k<f.length;k+=10){
   const id=u[k],model=models[id]
   if(!model)throw Error('model')
   const [x,y,z,rx,ry,rz,sx,sy,sz]=f.subarray(k+1,k+10)
   const a=Math.cos(rx),b=Math.sin(rx),c=Math.cos(ry),d=Math.sin(ry),e=Math.cos(rz),g=Math.sin(rz)
   const t=[x,y,z,e*c*sx,g*c*sx,-d*sx,(e*d*b-g*a)*sy,(g*d*b+e*a)*sy,c*b*sy,
      (e*d*a+g*b)*sz,(g*d*a-e*b)*sz,c*a*sz]
   const mx=(model[3]+model[6])/2,my=(model[4]+model[7])/2,mz=(model[5]+model[8])/2
   const radius=Math.hypot((model[6]-model[3])*sx,(model[7]-model[4])*sy,(model[8]-model[5])*sz)/2
   if(!t.every(Number.isFinite)||radius>1500)throw Error('position')
   const rock=model[0].startsWith('MinusObj_Rock_')?
    [(model[6]-model[3])*.5,(model[7]-model[4])*.5,(model[8]-model[5])*.5]:null
   out.push({id,t,rock,x:x+t[3]*mx+t[6]*my+t[9]*mz,y:y+t[4]*mx+t[7]*my+t[10]*mz,
    z:z+t[5]*mx+t[8]*my+t[11]*mz,r:radius})
  }
  return out
 }
 function pump(){
  while(alive&&pending.size<5&&ordered.length){
   const key=ordered.shift()
   if(pending.has(key)||bad.has(key)||cache.has(key)||cells.has(key))continue
   pending.set(key,1)
   fetchData(key).then(buf=>{
    if(!alive||!wanted.has(key))return
    if(key[0]==='s'){cells.set(key,group(buf,key));selection=null}
    else upload(key,buf)
   }).catch(()=>{if(alive){bad.add(key);problem()}}).finally(()=>{
    pending.delete(key)
    if(alive){revision++;pump();paint()}
   })
  }
 }
 function plan(cam){
  const view=[cx,cy,k,w,h,cam.c,cam.s,cam.a,cam.anchor,cam.gain,field.scope?.revision,field.detail?.id,field.detail?.level].join()
  const tag=view+':'+revision
  if(tag===stamp||cam.flight&&scopeRevision===field.scope?.revision)return
  scopeRevision=field.scope?.revision
  stamp=tag
  placed.clear()
  const {c,s,a,b,gain,anchor}=cam
  const screenW=(w/2+48)/k,screenH=(h/2+48)/k
  function intersects(x,y,z,r){
   const dx=x-cx,dy=-z-cy
   return Math.abs(c*dx-s*dy)<=screenW+r&&Math.abs((s*dx+c*dy)*a+(y-anchor)*gain*b)<=screenH+r*gain
  }
  const list=[]
  if(k>=(sky ? .215 : .19))for(const [id,count,x,y,z,X,Y,Z] of zones){
   if(sky&&field.scope.group&&!field.catalog[4].cells[id].includes(field.scope.group))continue
   const u=(x+X)/2,v=(z+Z)/2
   if(!intersects(u,(y+Y)/2,v,Math.hypot(X-x,Y-y,Z-z)*.5))continue
   const center=sky?Math.hypot(u-cx,v+cy,((y+Y)/2-anchor)*b):Math.hypot(u-cx,v+cy)
   list.push([id,center])
  }
  list.sort((a,b)=>a[1]-b[1])
  // Upload completion does not change visibility. Reuse the sorted candidate
  // list until a sector arrives or the camera moves.
  const reuse=sky&&selection?.view===view
  const items=reuse?selection.items:[]
  wanted=new Set()
  for(const [id] of list.slice(0,zoneLimit)){
   const key='s'+id
   wanted.add(key)
   if(reuse)continue
   for(const item of cells.get(key)||[]){
    const {x,y,z,r}=item
    if(sky&&!field.scope.allows(item.t.owner,y,item.half))continue
    if(r*k<(sky?(item.main?0:2.8):1.35)||!intersects(x,y,z,r))continue
    if(item.rock&&!depthRockSupported(item,field))continue
    const d=sky?Math.hypot((x-cx)*c+(z+cy)*s,((x-cx)*s-(z+cy)*c)*a+(y-anchor)*gain*b):
      Math.hypot(x-cx,z+cy)
    const weight=sky?(item.main ? .005 : item.tree?4:1):1
    items.push({item,d,score:weight*(35+Math.max(0,d-r))/(1+Math.sqrt(r))})
   }
  }
  for(const key of cells.keys())if(!wanted.has(key))cells.delete(key)
  if(!reuse)items.sort((a,b)=>a.score-b.score)
  if(sky)selection={view,items}
  const batch=new Map(),seen=new Set()
  let tris=0,cost=0
  visible=0;near=0
  for(const {item:{id,t,r,uid},d} of items){
   const [,hi,lo]=models[id]
   const close=k>=nearZoom&&d-r<Math.max(130,Math.min(600,Math.max(w,h)*.64/k))
   let key,tri
   for(const tier of close&&lo?[0,1]:[lo?1:0]){
    const idx='m'+(id*2+tier),count=tier?lo:hi
    if(bad.has(idx)||tris+count>maxTriangles||!seen.has(idx)&&cost+60*count>budget)continue
    key=idx;tri=count;break
   }
   if(!key)continue
   tris+=tri
   if(!seen.has(key)){seen.add(key);cost+=60*tri;wanted.add(key)}
   if(!cache.has(key)&&lo){
    const alt='m'+(id*2+(key==='m'+id*2?1:0))
    const extra=seen.has(alt)?0:cache.get(alt)?.n*20
    if(cache.has(alt)&&cost+extra<=budget){
     key=alt;wanted.add(alt);seen.add(alt);cost+=extra
    }
   }
   if(!cache.has(key))continue
   if(sky&&cache.get(key).n)placed.add(uid)
   if(key==='m'+id*2)near++
   if(!batch.has(key))batch.set(key,[])
   batch.get(key).push(t);visible++
  }
  draws=[]
  for(const [key,placements] of batch){
   const mesh=cache.get(key)
   cache.delete(key);cache.set(key,mesh)
   const instances=new Float32Array(12*placements.length)
   placements.forEach((m,i)=>instances.set(m,i*12))
   draws.push({mesh,instances,placements:sky?placements:null})
  }
  // Reserve space for outstanding uploads before fetching the next batch.
  let reserve=0
  for(const key of seen)if(!cache.has(key)){
   const id=+key.slice(1)
   reserve+=60*models[id>>1][1+(id&1)]
  }
  for(const [key,mesh] of cache)if(!wanted.has(key)&&(!list.length||bytes+reserve>budget))dispose(key,mesh)
  ordered=Array.from(wanted).filter(key=>!cells.has(key)&&!cache.has(key)&&!bad.has(key))
  pump()
 }
 function draw(cam,terrain,brightness){
  triangles=0
  if(!draws.length)return
  gl.useProgram(program);gl.uniform1i(uniforms.strata,4)
  gl.uniform1f(uniforms.brightness,brightness/100)
  if(sky)gl.uniform2f(uniforms.altitudeCut,field.scope.floor,field.scope.ceiling)
  if(sky)gl.uniform2f(uniforms.skyTone,cam.light.tone[2],cam.climate[1])
  if(sky)gl.uniform4f(uniforms.sunshine,...cam.light.slope,cam.light.tone[1],1)
  gl.uniform4f(uniforms.rotation,cam.c,cam.s,cam.a,cam.b)
  gl.uniform3f(uniforms.center,cx,cy,cam.anchor)
  gl.uniform3f(uniforms.scale,2*k/cam.width,2*k/cam.height,cam.gain)
  gl.uniform3f(uniforms.eye,-cam.s*cam.b,cam.a,cam.c*cam.b)
  gl.bindBuffer(gl.ARRAY_BUFFER,transforms)
  for(const {mesh,instances} of draws){
   if(!mesh.n)continue
   gl.bindVertexArray(mesh.vao)
   gl.bufferData(gl.ARRAY_BUFFER,instances,gl.STREAM_DRAW)
   gl.drawArraysInstanced(gl.TRIANGLES,0,mesh.n,instances.length/12)
   triangles+=mesh.n*instances.length/36
  }
  gl.bindVertexArray(null);gl.useProgram(terrain)
 }
 function release(){
  alive=false;ordered=[];wanted.clear();draws=[]
  for(const [key,mesh] of cache)dispose(key,mesh)
  gl.deleteBuffer(transforms);gl.deleteProgram(program);cells.clear()
 }
 function pick(ray){
  for(const {mesh,placements} of draws){
   for(const t of placements)if(ray.near(t.bounds))ray.mesh(mesh.vertices,t)
  }
 }
 return {plan,draw,release,pick,placed,get loading(){return pending.size},get revision(){return revision},
  get stats(){return {bytes,triangles,near,visible,cells:cells.size,types:draws.length}}}
}
