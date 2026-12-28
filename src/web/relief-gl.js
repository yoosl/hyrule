// One height texture, instanced grid strips, and bounded texture caches.
// Level 3 stays resident under the detailed tiles, even while the camera moves.
function makeReliefRenderer(canvas,field,quality){
 const gl=canvas.getContext('webgl2',{alpha:true,antialias:false,depth:true,stencil:false,premultipliedAlpha:false})
 if(!gl||gl.isContextLost())throw Error('WebGL2')
 const preset={
  low:[1,1.2,64,10,4.5],medium:[1.35,2,92,20,3.2],
  high:[1.65,3.4,128,36,2.3],ultra:[2,6,180,64,1.5],
  auto:[2,3,120,30,2.5]
 }[quality]
 let live=true
 const resources=[],program=gl.createProgram()
 function shader(type,src){
  const sh=gl.createShader(type)
  gl.shaderSource(sh,src);gl.compileShader(sh)
  if(!gl.getShaderParameter(sh,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(sh))
  gl.attachShader(program,sh);gl.deleteShader(sh)
 }
 shader(gl.VERTEX_SHADER,`#version 300 es
 precision highp float;
 uniform highp sampler2D heights;
 layout(location=0) in vec4 slab;
 uniform bool floating;
 uniform ivec3 grid;
 uniform vec4 rotation;
 uniform vec3 center;
 uniform vec3 scale;
 out vec2 mapUV;
 out float light;
 out float altitude;
 out float grade;
 flat out float part;
 float heightAt(ivec2 p){
   return texelFetch(heights,clamp(p,ivec2(0),ivec2(1199,999)),0).r;
 }
 void main(){
   ivec2 cell=ivec2(gl_VertexID/2,gl_InstanceID+gl_VertexID%2);
   ivec2 p=min(grid.xy+cell*grid.z,ivec2(1199,999));
   mapUV=floating?slab.xy:vec2(p)*10.0+5.0;
   float z=floating?slab.z:heightAt(p);
   altitude=z;
   part=floating?1.+slab.w:0.;
   vec2 d=vec2(mapUV.x-6000.,5000.-mapUV.y)-center.xy;
   float x=rotation.x*d.x-rotation.y*d.y;
   float y=rotation.y*d.x+rotation.x*d.y;
   float up=(z-center.z)*scale.z;
   gl_Position=vec4(x*scale.x,(y*rotation.z+up*rotation.w)*scale.y,
                    (y*rotation.w-up*rotation.z)/22000.,1.);
   if(floating){
     light=mix(1.06,.72,slab.w);
     grade=slab.w;
     return;
   }
   // Sun in the northwest. Sample the horizon towards it so ridgelines
   // cast soft shadows into neighbouring valleys as well as facing slopes.
   float dx=heightAt(p+ivec2(1,0))-heightAt(p-ivec2(1,0));
   float dy=heightAt(p-ivec2(0,1))-heightAt(p+ivec2(0,1));
   vec3 normal=normalize(vec3(-dx*scale.z,-dy*scale.z,20.));
   grade=smoothstep(13.,43.,length(vec2(dx,dy))*min(scale.z,1.45));
   float diffuse=dot(normal,normalize(vec3(-.65,.48,.68)));
   float horizon=0.;
   for(int i=1;i<=32;i*=2){
     float rise=heightAt(p-ivec2(i,(i*3+2)/4))-z;
     horizon=max(horizon,rise*scale.z/(12.5*float(i)));
   }
   light=clamp(.79+.46*diffuse-.19*smoothstep(.55,1.4,horizon),.48,1.34);
 }`)
 shader(gl.FRAGMENT_SHADER,`#version 300 es
 precision highp float;
 uniform highp sampler2DArray baseMap;
 uniform highp sampler2DArray hdMap;
 uniform highp usampler2D slots;
 uniform int detailLevel;
 in vec2 mapUV;
 in float light;
 in float altitude;
 in float grade;
 flat in float part;
 uniform highp sampler3D strata;
 uniform highp sampler2D footprint;
 uniform vec4 cut;
 out vec4 color;
 vec3 paper(){
   vec2 q=mapUV/200.;
   int id=int(texelFetch(slots,ivec2(q)+ivec2(0,75),0).r);
   if(detailLevel==7&&id>0)return texture(hdMap,vec3(fract(q),float(id-1))).rgb;
   q=mapUV/256.;
   for(int z=0;z<4;z++){
     int row=z==0?35:z==1?15:z==2?5:0;
     id=int(texelFetch(slots,ivec2(q)+ivec2(0,row),0).r);
     if(detailLevel>=6-z&&id>0)return texture(baseMap,vec3(fract(q),float(id-1))).rgb;
     q*=.5;
   }
   return vec3(.15,.23,.22);
 }
 // Rock grain is anchored to the world in three dimensions. Contours,
 // river edges and chasm ink belong to the horizontal paper, never to a wall.
 float grain(vec3 p){return textureLod(strata,p/64.,0.).r-.5;}
 vec3 stone(vec3 p,vec3 n,float side){
   float warp=grain(p/34.)*9.+grain(p/12.)*2.6;
   float bed=grain(vec3(p.xy*.046,(p.z+warp)*.23));
   float vein=grain(p*.13)+.46*grain(p*.38);
   float seam=smoothstep(.13,.32,bed+vein*.19);
   float ledge=grain(vec3(p.xy*.023,(p.z+warp)*.061));
   vec3 rock=mix(vec3(.285,.223,.117),vec3(.52,.435,.255),.5+ledge);
   rock*=.98+.16*grain(vec3(p.xy*.082,p.z*.017));
   float snow=smoothstep(425.,700.,p.z+ledge*70.);
   rock=mix(rock,vec3(.51,.50,.437),snow);
   rock=mix(rock,vec3(.31,.276,.223)+ledge*.12,side*.72);
   float facet=dot(n,normalize(vec3(-.66,-.48,.70)));
   float sun=.80+.37*facet;
   float shade=mix(.88*light+.095,sun,.28+.48*side);
   return rock*(shade+.18*bed+.155*vein-.115*seam);
 }
 void main(){
   vec3 p=vec3(mapUV,altitude);
   vec3 n=-normalize(cross(dFdx(p),dFdy(p)));
   float side=step(1.5,part);
   float face=1.-smoothstep(.33,.69,abs(n.z));
   float cliff=part>.5?max(side,face):mix(grade,face,.25+.75*face*face*face);
   vec3 c=paper();
   c=mix(vec3(dot(c,vec3(.21,.72,.07))),c,1.09);
   if(part>.5){
     // Only the clipped island top can receive the overhead cartography.
     float lum=dot(c,vec3(.24,.64,.12));
     float ink=max(smoothstep(-.02,.025,c.b-c.g),smoothstep(.15,.3,c.r-c.g));
     vec3 wash=vec3(1.07,.95,.69)*(.12+.79*lum);
     c=mix(c,wash,.52+.48*ink);
   }
   vec3 result=c*light+max(light-1.,0.)*.17;
   if(cliff>.001){
     vec3 rock=stone(p,n,side);
     result=mix(result,rock,cliff);
   }
   if(part<.5&&cut.z>0.){
     vec2 uv=(mapUV*.1-cut.xy)/cut.zw;
     if(all(greaterThanEqual(uv,vec2(0)))&&all(lessThanEqual(uv,vec2(1)))){
       float depth=textureLod(footprint,uv,0.).r;
       float shadow=smoothstep(0.,.10,depth);
       float grainy=grain(p*.07)+.4*grain(p*.27);
       float rim=smoothstep(.01,.54,depth+grainy*.055);
       float gloom=smoothstep(.05,.35,c.r-c.g)*(1.-.85*cliff);
       vec3 pit=mix(vec3(.34,.242,.134)*light,vec3(.085,.047,.063),rim);
       pit+=vec3(.11,.076,.059)*grainy+vec3(.125,.028,.014)*gloom;
       result=mix(result,pit,shadow);
     }
   }
   color=vec4(result,1.);
 }`)
 gl.linkProgram(program)
 if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
 gl.useProgram(program)
 const loc=name=>gl.getUniformLocation(program,name)
 const detailLevel=loc('detailLevel'),grid=loc('grid'),rotation=loc('rotation'),center=loc('center'),scale=loc('scale')
 function texture(unit,name,target,filter){
  const t=gl.createTexture()
  resources.push(t)
  gl.activeTexture(gl.TEXTURE0+unit);gl.bindTexture(target,t)
  gl.uniform1i(loc(name),unit)
  gl.texParameteri(target,gl.TEXTURE_MIN_FILTER,filter);gl.texParameteri(target,gl.TEXTURE_MAG_FILTER,filter)
  gl.texParameteri(target,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(target,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE)
  return t
 }
 const flat=gl.TEXTURE_2D,stack=gl.TEXTURE_2D_ARRAY
 texture(0,'heights',flat,gl.NEAREST)
 gl.texImage2D(flat,0,gl.R32F,1200,1000,0,gl.RED,gl.FLOAT,field.values)
 const slots=new Uint8Array(60*125)
 texture(1,'slots',flat,gl.NEAREST)
 gl.texStorage2D(flat,1,gl.R8UI,60,125)
 function bank(unit,name,size,count){
  texture(unit,name,stack,gl.LINEAR)
  gl.texStorage3D(stack,1,gl.RGBA8,size,size,count)
  return {unit,size,count,loaded:new Map()}
 }
 const base=bank(2,'baseMap',256,preset[2]),hd=bank(3,'hdMap',600,preset[3])
 // A small, tileable scalar field avoids allocating a second map texture set.
 const noise=new Uint8Array(64**3)
 let seed=1342
 for(let i=0;i<noise.length;i++){
  seed=(Math.imul(1664525,seed)+1013904223)>>>0
  noise[i]=seed>>>24
 }
 texture(4,'strata',gl.TEXTURE_3D,gl.LINEAR)
 for(const axis of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T,gl.TEXTURE_WRAP_R])
  gl.texParameteri(gl.TEXTURE_3D,axis,gl.REPEAT)
 gl.texImage3D(gl.TEXTURE_3D,0,gl.R8,64,64,64,0,gl.RED,gl.UNSIGNED_BYTE,noise)
 const island=field.platform,floating=loc('floating')
 const mesh=island?gl.createBuffer():null
 texture(5,'footprint',flat,gl.LINEAR)
 if(island){
  const {width,height,x0,y0,depth,vertices}=island
  gl.pixelStorei(gl.UNPACK_ALIGNMENT,1)
  gl.texImage2D(flat,0,gl.R8,width,height,0,gl.RED,gl.UNSIGNED_BYTE,depth.map(v=>Math.min(255,v*38)))
  gl.pixelStorei(gl.UNPACK_ALIGNMENT,4)
  gl.uniform4f(loc('cut'),x0,y0,width,height)
  gl.bindBuffer(gl.ARRAY_BUFFER,mesh)
  gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.STATIC_DRAW)
  gl.vertexAttribPointer(0,4,gl.FLOAT,false,0,0)
 }else gl.texImage2D(flat,0,gl.R8,1,1,0,gl.RED,gl.UNSIGNED_BYTE,null)
 gl.enable(gl.DEPTH_TEST)
 gl.clearColor(0,0,0,0)
 if(gl.getError()!==gl.NO_ERROR){release();throw Error('Terrain textures')}
 const row=[0,5,15,35,75],pending=new Set(),failed=new Set()
 let wanted=new Set(),changed=true,last='',queued=[],stamp='',level=1,focusHeight=0
 let lastFrame=0,slow=0,fast=0,budgetScale=1
 function release(){
  live=false
  for(const t of resources)gl.deleteTexture(t)
  if(mesh)gl.deleteBuffer(mesh)
  gl.deleteProgram(program)
 }
 function upload(tile,img){
  const {cache,id}=tile
  if(!wanted.has(id)||cache.loaded.has(id))return
  let index=cache.loaded.size
  if(index===cache.count){
   const old=Array.from(cache.loaded.keys()).find(key=>!wanted.has(key))
   if(old===undefined)return
   index=cache.loaded.get(old)
   cache.loaded.delete(old);slots[old]=0
  }
  gl.activeTexture(gl.TEXTURE0+cache.unit)
  gl.texSubImage3D(stack,0,0,0,index,cache.size,cache.size,1,gl.RGBA,gl.UNSIGNED_BYTE,img)
  cache.loaded.set(id,index);slots[id]=index+1;changed=true
 }
 function pump(){
  while(live&&pending.size<6&&queued.length){
   const tile=queued.shift(),id=tile.id
   if(pending.has(id)||slots[id]||failed.has(id))continue
   const img=new Image()
   pending.add(id)
   img.decoding='async'
   img.onload=img.onerror=()=>{
    if(!live)return
    pending.delete(id)
    if(img.naturalWidth===tile.cache.size&&img.naturalHeight===tile.cache.size)upload(tile,img)
    else failed.add(id)
    pump()
    if(changed||!pending.size)paint()
   }
   img.src=tile.url
  }
 }
 function candidate(z,x,y){
  const span=z===7?200:256*2**(6-z)
  const dx=(x+.5)*span-(6000+cx),dy=(y+.5)*span-(5000-cy)
  return {cache:z===7?hd:base,id:(row[z-3]+y)*60+x,dist:dx*dx+dy*dy,
    url:z===7?'/hd/ground/'+x+'_'+y+'.webp':tiles['ground/'+z+'/'+x+'_'+y]}
 }
 const coarse=[]
 for(let x=0;x<6;x++)for(let y=0;y<5;y++)coarse.push(candidate(3,x,y))
 // Each 100 m block has tight vertical bounds. A tall mountain can project
 // into the viewport even when its base lies beyond the flat map bounds.
 function visible(cam,box,z){
  const span=z===7?200:256*2**(6-z),set=new Set(),list=[]
  const {c,s,a,b,gain,anchor}=cam
  const px=w/(2*k)+92,py=h/(2*k)+92
  for(let j=Math.floor(box.y0/10);j<=Math.floor(box.y1/10);j++){
   for(let i=Math.floor(box.x0/10);i<=Math.floor(box.x1/10);i++){
    const x=i*100-5950-cx,y=4950-j*100-cy
    if(Math.abs(c*x-s*y)>px)continue
    const off=(s*x+c*y)*a,id=(j*120+i)*2
    if(off+(field.range[id]-anchor)*b*gain>py||off+(field.range[id+1]-anchor)*b*gain< -py)continue
    for(let tx=Math.floor(i*100/span);tx<=Math.floor((i*100+99)/span);tx++){
     for(let ty=Math.floor(j*100/span);ty<=Math.floor((j*100+99)/span);ty++){
      const key=ty*60+tx
      if(!set.has(key)){set.add(key);list.push(candidate(z,tx,ty))}
     }
    }
   }
  }
  return list.sort((a,b)=>a.dist-b.dist)
 }
 function plan(cam,box,res){
  const budget=base.count-coarse.length
  let z=clamp(Math.ceil(Math.log2(res)+6),3,6),tileset=[]
  while(z>3){
   tileset=visible(cam,box,z)
   if(tileset.length<=budget)break
   z--
  }
  const detail=res>=1.05?visible(cam,box,7).slice(0,hd.count):[]
  gl.uniform1i(detailLevel,detail.length?7:z)
  const fine=z===3?[]:tileset.slice(0,budget)
  queued=coarse.concat(fine,detail)
  wanted=new Set(queued.map(t=>t.id))
  // Touch visible tiles for least-recently-used eviction.
  for(const {id,cache} of queued)if(slots[id]){
   cache.loaded.delete(id);cache.loaded.set(id,slots[id]-1)
  }
  pump()
 }
 function draw(cam){
  // In Auto, adjust the render resolution only after sustained movement.
  // Discrete tiers keep the drawing buffer stable when frame times fluctuate.
  const now=performance.now(),dt=now-lastFrame
  lastFrame=now
  if(quality==='auto'&&dt>1&&dt<120){
   slow=dt>31?slow+1:0;fast=dt<18?fast+1:0
   if(slow>=12){budgetScale=Math.max(.6,budgetScale-.2);slow=0}
   if(fast>=100){budgetScale=Math.min(1,budgetScale+.2);fast=0}
  }else slow=fast=0
  const ratio=Math.min(dpr,preset[0],Math.sqrt(preset[1]*1e6/(w*h)))*budgetScale
  const width=Math.max(1,Math.round(w*ratio)),height=Math.max(1,Math.round(h*ratio))
  const {c,s,a,b,gain}=cam,res=k*ratio
  level=res*10>=preset[4]?1:res*20>=preset[4]?2:res*40>=preset[4]?4:8
  // Pan across the gap in one continuous flight, including interrupted flights.
  // Sampling the highest surface every frame would snap up at the first ledge.
  const f=cam.flight
  if(f){
   f.reliefStart??=last?focusHeight:field.height(f.x0,f.y0,level)
   focusHeight=f.reliefStart+(field.height(f.x,f.y,level)-f.reliefStart)*f.progress
  }else focusHeight=field.height(cx,cy,level)
  cam.anchor=focusHeight
  const key=[width,height,cx,cy,k,c,s,a,gain,focusHeight].join()
  if(key===last&&!changed)return
  const box=cam.box(focusHeight)
  if(stamp!==key){plan(cam,box,res);stamp=key}
  const id=60*(75+clamp(Math.floor((5000-cy)/200),0,49))+clamp(Math.floor((6000+cx)/200),0,59)
  $('hdBadge').hidden=res<1.05||!slots[id]
  // Synchronous status reads stall the GPU command queue during rotation.
  // Check initial allocation and resizes, then rely on webglcontextlost.
  const resizing=canvas.width!==width||canvas.height!==height
  const check=!last||resizing
  last=key
  if(resizing){canvas.width=width;canvas.height=height}
  if(changed){
   gl.activeTexture(gl.TEXTURE1)
   gl.texSubImage2D(flat,0,0,0,60,125,gl.RED_INTEGER,gl.UNSIGNED_BYTE,slots)
   changed=false
  }
  gl.viewport(0,0,width,height);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT)
  gl.uniform4f(rotation,c,s,a,b);gl.uniform3f(center,cx,cy,focusHeight)
  gl.uniform3f(scale,2*k/w,2*k/h,gain)
  const u=Math.floor(box.x0/level)*level,v=Math.floor(box.y0/level)*level
  gl.uniform3i(grid,u,v,level)
  gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,2*(1+Math.ceil((box.x1-u)/level)),Math.ceil((box.y1-v)/level))
  if(island&&box.x1>=island.x0&&box.x0<island.x0+island.width&&
     box.y1>=island.y0&&box.y0<island.y0+island.height){
   gl.uniform1i(floating,1);gl.enableVertexAttribArray(0)
   gl.drawArrays(gl.TRIANGLES,0,island.vertices.length/4)
   gl.disableVertexAttribArray(0);gl.uniform1i(floating,0)
  }
  if(check&&gl.getError()!==gl.NO_ERROR)throw Error('Terrain draw')
 }
 return {draw,release,get step(){return level},get anchor(){return focusHeight},get loading(){return pending.size}}
}
