// Coarse and regional height grids, instanced strips and bounded texture caches.
// Level 3 stays resident under the detailed tiles, even while the camera moves.
function makeReliefRenderer(canvas,field,quality){
 const deep=field.deep,plane=deep?'depths':'ground'
 const gl=canvas.getContext('webgl2',{alpha:true,antialias:true,depth:true,stencil:false,premultipliedAlpha:false})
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
 ${lightUniforms}
 uniform highp sampler2D heights;
 uniform highp sampler2D samples;
 uniform bool fine;
 uniform vec2 corner;
 layout(location=0) in vec4 slab;
 uniform bool floating,voidWall,outcrop;
 uniform vec2 rockOrigin;
 uniform vec3 rockWindow;
 uniform int subdivision;
 uniform ivec3 grid;
 uniform vec4 rotation;
 uniform vec3 center;
 uniform vec3 scale;
 out vec2 mapUV;
 out float light;
 out float altitude;
 out float grade;
 ${deep?depthVertices:''}
 flat out float part;
 float heightAt(ivec2 p){
   if(fine)return ${deep?'depthAt(p)':'texelFetch(samples,clamp(p,ivec2(0),textureSize(samples,0)-1),0).r'};
   return texelFetch(heights,clamp(p,ivec2(0),ivec2(1199,999)),0).r;
 }
 void main(){
   ivec2 cell=ivec2(gl_VertexID/2,gl_InstanceID+gl_VertexID%2);
   ivec2 p=min(grid.xy+cell*grid.z,ivec2(1199,999));
   if(fine){
     p=grid.xy+cell*grid.z;
     ${deep?`if(refineDepth){
       offset=vec2(p%2)*.5;
       p=p/2;
     }`:''}
     p=min(p,textureSize(samples,0)-1);
   }
   mapUV=(floating||voidWall)?slab.xy:(fine?corner+(vec2(p)${deep?'+offset':''})*(10./float(subdivision)):vec2(p)*10.0+5.0);
   float z=(floating||voidWall)?slab.z:${deep?'(fine&&refineDepth?depthVertex(p):heightAt(p))':'heightAt(p)'};
   if(outcrop){
     mapUV=rockOrigin+slab.xy/32.;z=slab.z/32.;
     vec2 edge=mapUV-rockWindow.xy;
     edge=min(edge,rockWindow.zz-edge);
     float border=min(edge.x,edge.y);
     if(border<50.){
       ivec2 local=ivec2(clamp((mapUV-corner)*1.6,vec2(0.),vec2(textureSize(samples,0)-1)));
       float bed=texelFetch(samples,local,0).r;
       z=mix(bed-.1,z,smoothstep(0.,50.,border));
     }
   }
   altitude=z;
   part=floating?1.+slab.w:0.;
   vec2 d=vec2(mapUV.x-6000.,5000.-mapUV.y)-center.xy;
   float x=rotation.x*d.x-rotation.y*d.y;
   float y=rotation.y*d.x+rotation.x*d.y;
   float up=(z-center.z)*scale.z;
   gl_Position=vec4(x*scale.x,(y*rotation.z+up*rotation.w)*scale.y,
                    (y*rotation.w-up*rotation.z)/22000.,1.);
   if(outcrop){
     part=-1.;
     grade=1.-smoothstep(.29,.86,floor(slab.w/256.)/127.);
     light=mod(slab.w,256.)/128.;
     return;
   }
   if(voidWall){part=3.;grade=slab.w;light=1.;return;}
   if(floating){
     light=mix(1.06,.72,slab.w);
     grade=slab.w;
     return;
   }
   // The height grid advances south. The gradient below uses north;
   // convert the world light into that basis before taking the dot product.
   float dx=heightAt(p+ivec2(1,0))-heightAt(p-ivec2(1,0));
   float dy=heightAt(p-ivec2(0,1))-heightAt(p+ivec2(0,1));
   ${deep?`
   // Share the slope at a vertex across all adjoining triangles. Give
   // the axial differences twice the weight of each diagonal pair.
   float nw=heightAt(p+ivec2(-1,-1)),ne=heightAt(p+ivec2(1,-1));
   float sw=heightAt(p+ivec2(-1,1)),se=heightAt(p+ivec2(1,1));
   dx=.25*(2.*dx+ne+se-nw-sw);
   dy=.25*(2.*dy+nw+ne-sw-se);`:''}
   if(fine){dx*=float(subdivision);dy*=float(subdivision);}
   ${deep?'depthSlope=vec2(-dx,dy)*.05;':''}
   vec3 normal=normalize(vec3(-dx*scale.z,-dy*scale.z,20.));
   grade=smoothstep(13.,43.,length(vec2(dx,dy))*min(scale.z,1.45));
   vec3 sun=lightDir();
   vec3 key=tone.x>0.?vec3(sun.x,-sun.z,sun.y):normalize(vec3(-.65,.48,.68));
   float diffuse=dot(normal,key);
   float horizon=0.;
   float reach=max(length(castSlope),.001);
   vec2 bearing=-castSlope/reach;
   for(int i=1;i<=32;i*=2){
     ivec2 ray=tone.x>0.?ivec2(round(bearing*float(i*(fine?subdivision:1)))):-ivec2(i,(i*3+2)/4)*(fine?subdivision:1);
     float rise=heightAt(p+ray)-z;
     horizon=max(horizon,rise*scale.z/(float(i)*(tone.x>0.?10.:12.5)));
   }
   float occlusion=tone.x>0.?smoothstep(.68,1.26,horizon*reach):smoothstep(.55,1.4,horizon);
   light=clamp(.79+.46*diffuse-(.19-.08*tone.y)*occlusion,.48,1.34);
 }`)
 shader(gl.FRAGMENT_SHADER,`#version 300 es
 precision highp float;
 uniform highp sampler2DArray baseMap;
 uniform highp sampler2DArray hdMap;
 uniform highp usampler2D slots;
 uniform int detailLevel;
 uniform bool sharpen,contours;
 ${deep?'':sunShadow}
 in vec2 mapUV;
 in float light;
 in float altitude;
 in float grade;
 flat in float part;
 uniform highp sampler3D strata;
 uniform highp sampler2D footprint;
 uniform vec4 cut;
 uniform vec3 rockWindow;
 out vec4 color;
 vec3 sampleInk(vec3 p){return textureLod(hdMap,p,0.).rgb;}
 ${mapInk}
 vec3 paper(){
   vec2 q=mapUV/200.;
   int id=int(texelFetch(slots,ivec2(q)+ivec2(0,75),0).r);
   if(detailLevel==7&&id>0){
     vec3 uv=vec3(fract(q),float(id-1));
     vec3 c=texture(hdMap,uv).rgb;
     if(!sharpen)return c;
     vec2 dx=dFdx(q),dy=dFdy(q);
     float spread=max(length(dx),length(dy))*600.;
     if(spread>.94){
       vec3 dir=vec3(dot(dx,dx)>dot(dy,dy)?dx:dy,0.)*.32;
       return .4*c+.3*(textureLod(hdMap,uv+dir,0.).rgb+textureLod(hdMap,uv-dir,0.).rgb);
     }
     return mix(c,ink(uv),1.-smoothstep(.55,.94,spread));
   }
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
 `+(deep?depthFragment:`
 ${shaftShader}
 vec3 stone(vec3 p,vec3 n,float side,float exposure){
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
   float facet=dot(n,tone.x>0.?lightDir().xzy:normalize(vec3(-.66,-.48,.70)));
   float sun=.80+.37*facet;
   float shade=mix(.88*exposure+.095,sun,.28+.48*side);
   return rock*(shade+.18*bed+.155*vein-.115*seam);
 }
 void main(){
   vec3 p=vec3(mapUV,altitude);
   if(part>2.5){color=vec4(shaftRock(p,grade),1.);return;}
   float lip=part<.5?distanceToLip(mapUV):1.e4;
   vec3 n=-normalize(cross(dFdx(p),dFdy(p)));
   float side=step(1.5,part);
   float face=1.-smoothstep(.33,.69,abs(n.z));
   float cliff=part>.5?max(side,face):mix(grade,face,.25+.75*face*face*face);
   // Keep sloping shelves legible, but never extrude the overhead map
   // down a cliff. The very outer margin meets the coarser survey.
   if(part<-.5){
     vec2 edge=mapUV-rockWindow.xy;
     edge=min(edge,rockWindow.zz-edge);
     if(min(edge.x,edge.y)<0.)discard;
     cliff=mix(grade,face,.12+.24*face*face*face);
   }
   vec3 c=paper();
   c=mix(vec3(dot(c,vec3(.21,.72,.07))),c,1.09);
   if(part>.5){
     // Only the clipped island top can receive the overhead cartography.
     float lum=dot(c,vec3(.24,.64,.12));
     float stain=max(smoothstep(-.02,.025,c.b-c.g),smoothstep(.15,.3,c.r-c.g));
     vec3 wash=vec3(1.07,.95,.69)*(.12+.79*lum);
     c=mix(c,wash,.52+.48*stain);
   }
   // HCR1 faces contain baked northwest light. Reconstruct their moving
   // component from the actual triangle instead of baking new terrain files.
   float facing=dot(n,lightDir().xzy);
   float exposure=light;
   if(tone.x>0.&&(part<-.5||part>.5))exposure=mix(light,.79+.43*facing,.84);
   vec3 result=c*exposure+max(exposure-1.,0.)*.17;
   if(cliff>.001){
     vec3 rock=stone(p,n,side,exposure);
     if(part<-.5){
       float band=grain(vec3(p.xy*.095,p.z*.52))+.52*grain(p*.37);
       float fissure=smoothstep(.19,.42,band);
       rock*=1.08+.205*band-.16*fissure;
       rock*=.91+.12*exposure;
     }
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
   if(contours&&part<.5&&cliff<.66&&c.r>c.b){
     float aa=clamp(fwidth(altitude),.04,1.5);
     float stripe=abs(fract(altitude*.1+.5)-.5)*10.;
     float tint=1.-smoothstep(.1*aa,1.1*aa,stripe);
     result*=1.-.23*tint*(1.-cliff);
   }
   if(lip<0.)discard;
   if(lip<6.){
     float ridge=grain(p*.49)+.32*grain(p*1.4);
     float stain=1.-smoothstep(.34,3.8,lip+ridge*1.65);
     vec3 edge=mix(vec3(.135,.045,.068),vec3(.50,.061,.079),smoothstep(-.27,.37,ridge));
     result=mix(result,edge,stain*.88);
   }
   float shadow=daylight(vec3(mapUV.x-6000.,altitude,mapUV.y-5000.));
   result=skyTint(result*shadow,max(0.,facing)*shadow);
   color=vec4(result,1.);
 }`))
 gl.linkProgram(program)
 if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
 gl.useProgram(program)
 const lighting=bindMapLight(gl,program)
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
 texture(5,deep?'coverage':'footprint',flat,gl.LINEAR)
 if(deep)gl.texImage2D(flat,0,gl.R8,1200,1000,0,gl.RED,gl.UNSIGNED_BYTE,field.coverage)
 else if(island){
  const {width,height,x0,y0,depth,vertices}=island
  gl.pixelStorei(gl.UNPACK_ALIGNMENT,1)
  gl.texImage2D(flat,0,gl.R8,width,height,0,gl.RED,gl.UNSIGNED_BYTE,depth.map(v=>Math.min(255,v*38)))
  gl.pixelStorei(gl.UNPACK_ALIGNMENT,4)
  gl.uniform4f(loc('cut'),x0,y0,width,height)
  gl.bindBuffer(gl.ARRAY_BUFFER,mesh)
  gl.bufferData(gl.ARRAY_BUFFER,vertices,gl.STATIC_DRAW)
  gl.vertexAttribPointer(0,4,gl.FLOAT,false,0,0)
 }else gl.texImage2D(flat,0,gl.R8,1,1,0,gl.RED,gl.UNSIGNED_BYTE,null)
 const subpixel=deep&&quality!=='low'&&quality!=='medium'&&!!gl.getExtension('OES_texture_float_linear')
 const samples=texture(6,'samples',flat,subpixel?gl.LINEAR:gl.NEAREST)
 gl.texImage2D(flat,0,gl.R32F,1,1,0,gl.RED,gl.FLOAT,null)
 const cliffs=deep?null:makeCliffFaces(gl,program)
 const chasms=deep?null:makeShafts(gl,program,texture,field)
 const buildings=deep?(field.version?depthStream(gl,field,quality):null):makeArchitecture(gl,quality)
 let resident=null,capSource=null,islandVertices=island?.vertices,restTimer=0
 gl.enable(gl.DEPTH_TEST)
 gl.clearColor(0,0,0,0)
 if(gl.getError()!==gl.NO_ERROR){release();throw Error('Terrain textures')}
 const row=[0,5,15,35,75],pending=new Set(),failed=new Set()
 let wanted=new Set(),changed=true,last='',lastLight='',queued=[],stamp='',level=1,focusHeight=0
 let lastFrame=0,slow=0,fast=0,budgetScale=1
 function release(){
  live=false;clearTimeout(restTimer);buildings?.release();chasms?.release();cliffs?.release()
  field.detail=null;resident=null;capSource=null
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
    url:z===7?'/hd/'+plane+'/'+x+'_'+y+'.webp':tiles[plane+'/'+z+'/'+x+'_'+y]}
 }
 const coarse=[]
 for(let x=0;x<6;x++)for(let y=0;y<5;y++)coarse.push(candidate(3,x,y))
 // Each 100 m block has tight vertical bounds. A tall mountain can project
 // into the viewport even when its base lies beyond the flat map bounds.
 function visible(cam,box,z){
  const span=z===7?200:256*2**(6-z),set=new Set(),list=[]
  const {c,s,a,b,gain,anchor}=cam
  const px=cam.width/(2*k)+92,py=cam.height/(2*k)+92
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
  if(budgetScale<1){
   clearTimeout(restTimer)
   restTimer=setTimeout(()=>{if(live){budgetScale=1;slow=0;lastFrame=0;paint()}},195)
  }
  const ratio=Math.min(dpr,preset[0],Math.sqrt(preset[1]*1e6/(cam.width*cam.height)))*budgetScale
  const width=Math.max(1,Math.round(cam.width*ratio)),height=Math.max(1,Math.round(cam.height*ratio))
  const {c,s,a,b,gain}=cam,res=k*ratio
  level=res*10>=preset[4]?1:res*20>=preset[4]?2:res*40>=preset[4]?4:8
  if(deep)level=Math.min(level,2)
  const prefs=landscape.options
  const area=!deep&&level===1&&k>=.24?landscape.area:null
  const legacy=area?landscape.prepare(field):null
  const detail=field.detail=deep?(buildings?.combine(cam)||null):
    level===1&&prefs.detail?groundStream.combine(field,legacy,prefs.models):legacy
  // Coarse strips beside a detail window always use stride one. Picking
  // must follow that same surface even on low-resolution viewports.
  if(deep&&detail)level=1
  const factor=detail?.factor||8
  // Keep the extra subdivision for close views with sufficient projected
  // screen area. Low grazing angles and slower devices keep the normal grid.
  const refine=detail&&subpixel&&res*Math.sqrt(a)>=4.25
  const lod=detail&&deep?(refine?.5:res>=2.7?1:res>=1.3?2:res>=.72?4:8):detail?(factor===16&&res>=3?1:(res>=1.48?1:res>=.72?2:4)*factor/8):0
  if(detail)detail.level=lod
  // Pan across the gap in one continuous flight, including interrupted flights.
  // Sampling the highest surface every frame would snap up at the first ledge.
  const f=cam.flight
  // A smoothed datum can be hundreds of metres from the target at a
  // vertical shaft. Reserve the middle of the viewport for the target.
  // A manual pan keeps its own ray anchor, even when crossing this seam.
  function focus(x,y,zoom){
   const ref=field.cameraHeight(x,y)
   if(!deep||!field.valid(x,y))return ref
   const z=field.height(x,y,level),gap=h*.16/Math.max(.001,b*gain*zoom)
   return clamp(ref,z-gap,z+gap)
  }
  if(f){
   f.reliefStart??=last?focusHeight:focus(f.x0,f.y0,f.k0)
   focusHeight=f.reliefStart+(focus(f.x,f.y,f.goal)-f.reliefStart)*f.progress
  }else focusHeight=cam.manual?.z??focus(cx,cy,k)
  cam.anchor=focusHeight
  if(cam.reuseFrame(cam))return
  const key=[width,height,cx,cy,k,c,s,a,gain,focusHeight,deep?0:landscape.revision,lod,buildings?.revision,!!f].join()
  if(!cam.snapshot&&key===last&&cam.light.key===lastLight&&!changed)return
  if(cam.light.key!==lastLight){
   lighting(cam.light)
   if(deep)gl.uniform1f(loc('brightness'),prefs.brightness/100)
   lastLight=cam.light.key
  }
  if(detail!==resident||detail&&detail.uploaded!==detail.values){
   resident=detail
   if(detail){
    gl.activeTexture(gl.TEXTURE6);gl.bindTexture(flat,samples)
    gl.texImage2D(flat,0,gl.R32F,detail.n,detail.n,0,gl.RED,gl.FLOAT,detail.values)
    detail.uploaded=detail.values
    gl.uniform1i(loc('subdivision'),factor)
    gl.uniform2f(loc('corner'),detail.x0+6000,detail.z0+5000)
   }else{
    gl.activeTexture(gl.TEXTURE6);gl.bindTexture(flat,samples)
    gl.texImage2D(flat,0,gl.R32F,1,1,0,gl.RED,gl.FLOAT,null)
   }
  }
  // The castle overlay may arrive before or after the moving grid.
  const cap=legacy?.upper.length?legacy:null
  if(island&&cap!==capSource){
   capSource=cap
   islandVertices=cap?(cap.cap??=island.refine(cap.upper)):island.vertices
   gl.bindBuffer(gl.ARRAY_BUFFER,mesh)
   gl.bufferData(gl.ARRAY_BUFFER,islandVertices,gl.STATIC_DRAW)
  }
  buildings?.prepare(prefs.models?area:null,program,cam,prefs.models&&k>=.18,key!==last)
  chasms?.prepare(cam,level)
  gl.uniform1i(loc('sharpen'),prefs.sharp?1:0)
  gl.uniform1i(loc('contours'),prefs.lines&&res>2.5&&detail?1:0)
  const box=cam.box(focusHeight,cam.width,cam.height)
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
  gl.uniform3f(scale,2*k/cam.width,2*k/cam.height,gain)
  function strip(x0,y0,x1,y1,stride){
   if(x0>=x1||y0>=y1)return
   const x=Math.floor(x0/stride)*stride,y=Math.floor(y0/stride)*stride
   if(stride===.5)gl.uniform3i(grid,x*2,y*2,1)
   else gl.uniform3i(grid,x,y,stride)
   gl.drawArraysInstanced(gl.TRIANGLE_STRIP,0,2*(1+Math.ceil((x1-x)/stride)),Math.ceil((y1-y)/stride))
  }
  const {x0,y0,x1,y1}=box
  if(detail){
   const {u,v,size}=detail,l=Math.max(x0,u),t=Math.max(y0,v),r=Math.min(x1,u+size),b=Math.min(y1,v+size)
   strip(x0,y0,x1,Math.min(y1,t),1);strip(x0,Math.max(y0,b),x1,y1,1)
   strip(x0,t,Math.min(x1,l),b,1);strip(Math.max(x0,r),t,x1,b,1)
   if(deep)gl.uniform1i(loc('refineDepth'),refine?1:0)
   gl.uniform1i(loc('fine'),1)
   if(deep)depthStrips(detail,cam,{x:cx,y:cy,dx:cam.width/(2*k),dy:cam.height/(2*k)},
    (l-u)*factor,(t-v)*factor,(r-u)*factor,(b-v)*factor,strip)
   else strip((l-u)*factor,(t-v)*factor,(r-u)*factor,(b-v)*factor,lod)
   gl.uniform1i(loc('fine'),0)
  }else strip(x0,y0,x1,y1,level)
  if(island&&box.x1>=island.x0&&box.x0<island.x0+island.width&&
     box.y1>=island.y0&&box.y0<island.y0+island.height){
   gl.uniform1i(floating,1);gl.enableVertexAttribArray(0)
   gl.drawArrays(gl.TRIANGLES,0,islandVertices.length/4)
   gl.disableVertexAttribArray(0);gl.uniform1i(floating,0)
  }
  cliffs?.draw(detail,cam)
  chasms?.draw()
  buildings?.draw(cam,program)
  if(check&&gl.getError()!==gl.NO_ERROR)throw Error('Terrain draw')
 }
 return {draw,release,get ready(){return coarse.every(t=>slots[t.id]||failed.has(t.id))},get step(){return level},get anchor(){return focusHeight},get loading(){return pending.size||buildings?.loading||0},get mouths(){return chasms?.visible||[]},get buildings(){return buildings?.stats}}
}
