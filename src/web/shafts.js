// The map's height grid contains absent samples as well as distant cave floors.
// Rebuild the lip before filtering. The floor is represented by a separate mesh,
// so centering the map never follows a bad sample hundreds of metres down.
function indexShafts(){return openings.map(([name,x,z,base,profile],row)=>{
 const max=Math.max(...profile),well=name.startsWith('Well_')
 return {name,x,z,base,profile,row,max,well}
})}
const shafts=indexShafts()
function shoreUpMouths(values){
 for(const {x,z,base,max,name,well} of shafts){
  if(well||name==='CentralHyrule_0004')continue
  const u=(x+5995)*.1,v=(z+4995)*.1,r=Math.ceil(max*.17+2)
  for(let j=Math.floor(v)-r;j<=Math.ceil(v)+r;j++)for(let i=Math.floor(u)-r;i<=Math.ceil(u)+r;i++){
   const d=Math.hypot(u-i,v-j)*10
   if(d>max*1.65+11)continue
   const idx=j*1200+i,h=values[idx]
   const weight=clamp((max+13-d)/14,0,1)
   // Damage can extend beyond the painted opening, notably at East Akkala.
   if(h<base-36&&(d<max+5||name==='Akkala_0013'||(h< -112&&max>10)
     ||(name==='GerudoDesert_0042'||name==='GerudoHighlands_0015')&&d<max+14))values[idx]=base
   else if(Math.abs(h-base)<73||d<=max*.8)values[idx]=h+(base-h)*weight
  }
 }
}

// Camera only. Never flatten the surfaces used for markers or ray picking.
// A pan can see the underside and roof on consecutive pixels. Keep a single
// reference elevation across each opening and ease into the surrounding land.
function shaftFocus(values,platform){
 const sites=shafts.slice()
 if(platform&&!sites.some(s=>s.name==='CentralHyrule_0004'))
  sites.push({name:'CentralHyrule_0004',x:-254,z:-1012,max:110,base:29})
 const at=(x,z)=>{
  const u=clamp((x+5995)/10,0,1198.9999),v=clamp((z+4995)/10,0,998.9999)
  return triangleSample(values,1200,Math.floor(v)*1200+Math.floor(u),1,1,u%1,v%1)
 }
 const smooth=t=>t<=0?0:t>=1?1:t*t*(3-2*t)
 const zones=sites.map(({x,z,max,base,name})=>{
  const roof=name==='CentralHyrule_0004'&&platform?.roof((x+5995)/10,(z+4995)/10)
  const ring=[]
  for(let i=0;i<24;i++){
   const a=i*Math.PI/12,r=max+Math.max(16,max*.85)
   ring.push(at(x+r*Math.cos(a),z+r*Math.sin(a)))
  }
  ring.sort((a,b)=>a-b)
  // A low cave datum under a plateau isn't a safe pivot for the camera.
  const lip=roof||(ring[12]>base+65?ring[12]:base)
  const inner=max+(roof?12:4),span=roof?190:Math.max(48,Math.min(110,max*2.4))
  return {x,z,inner,span,lip,reach:inner+span+60}
 })
 return (x,y,surface)=>{
  let chosen,weight=0,dist
  for(const site of zones){
   const dx=x-site.x,dz=y+site.z
   if(Math.max(Math.abs(dx),Math.abs(dz))>=site.reach)continue
   const d=Math.hypot(dx,dz),t=(site.reach-d)/(site.reach-site.inner)
   if(t>weight){chosen=site;weight=t;dist=d}
  }
  if(!chosen)return surface
  const {lip,inner,span,reach}=chosen
  if(dist<=inner)return lip
  // Sample the repaired lower grid, independent of the current mesh tier,
  // tile arrival order, and the castle's discontinuous upper mask.
  let sum=0,total=0
  for(let i=-4;i<=4;i++)for(let j=-4;j<=4;j++){
   const a=(5-Math.abs(i))*(5-Math.abs(j))
   sum+=a*at(x+i*10,-y+j*10);total+=a
  }
  const h=lip+(sum/total-lip)*smooth((dist-inner)/span)
  return h+(surface-h)*smooth((dist-reach+60)/60)
 }
}

const shaftShader=`
 uniform highp sampler2D profiles;
 uniform int mouthCount;
 uniform vec4 mouths[12];
 float distanceToLip(vec2 pos){
   float dist=1.e4;
   for(int i=0;i<12;i++){
     if(i>=mouthCount)break;
     vec4 m=mouths[i];
     vec2 d=pos-m.xy;
     if(max(abs(d.x),abs(d.y))>m.z+6.)continue;
     if(dot(d,d)<.01)return -1.;
     float turn=atan(d.y,d.x)*20.37183271576;
     int j=int(floor(turn))&127;
     float r=mix(texelFetch(profiles,ivec2(j,int(m.w)),0).r,
                 texelFetch(profiles,ivec2((j+1)&127,int(m.w)),0).r,fract(turn));
     dist=min(dist,length(d)-r);
   }
   return dist;
 }
 vec3 shaftRock(vec3 p,float depth){
   float bed=grain(vec3(p.xy*.10,p.z*.54));
   float crack=grain(vec3(p.xy*.42,p.z*.085));
   float striation=grain(vec3(p.xy*.91,p.z*.21));
   float tint=smoothstep(.11,.41,crack+.26*striation-.18*bed);
   float pulse=.49+.5*grain(vec3(p.xy*.32,p.z*.22));
   float heat=(1.-smoothstep(0.,.62,depth))*tint*(.30+.93*pulse);
   vec3 rock=vec3(.173,.092,.098)*(1.+bed*.42+crack*.65+striation*.16);
   rock*=.91+.41*grain(vec3(p.xy*.18,p.z*.055));
   rock+=vec3(.36,.037,.028)*heat;
   return mix(rock,vec3(.021,.009,.026),smoothstep(.018,.68,depth));
 }`

function makeShafts(gl,program,texture,field){
 const loc=name=>gl.getUniformLocation(program,name)
 const count=loc('mouthCount'),walls=loc('voidWall'),rows=loc('mouths[0]')
 const data=new Float32Array(Math.max(1,shafts.length)*128)
 for(const entry of shafts)data.set(entry.profile,entry.row*128)
 texture(8,'profiles',gl.TEXTURE_2D,gl.NEAREST)
 gl.texImage2D(gl.TEXTURE_2D,0,gl.R32F,128,data.length/128,0,gl.RED,gl.FLOAT,data)
 const vao=gl.createVertexArray(),buffer=gl.createBuffer()
 gl.bindVertexArray(vao);gl.bindBuffer(gl.ARRAY_BUFFER,buffer)
 gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,4,gl.FLOAT,false,0,0)
 gl.bindVertexArray(null)
 let key=null,vertices=0,source=null,visible=[]
 function build(selected,level){
  const batch=[]
  for(const {x,z,profile,max,well,base} of selected){
   const length=well?14:Math.max(48,Math.min(235,max*4.5))
   const rings=[]
   for(let i=0;i<128;i++){
    const a=i*Math.PI/64,c=Math.cos(a),s=Math.sin(a),r=profile[i]
    const h=field.height(x+c*r,-z-s*r,level,-Infinity)
    const wobble=.023*Math.sin(a*9)+.012*Math.cos(a*15)
    const p=(t,b,d)=>[x+c*r*t+6000,z+s*r*t+5000,h+b,d]
    // A short cap spans the subpixel gap between the linearly interpolated
    // angular profile and its polygon. The inner wall then falls to darkness.
    rings.push([p(1.014,.14,0),p(.974,.09,.012),p(.94+wobble,-length*.047,.047),
                p(.91+wobble,-length*.18,.18),p(.77+wobble*2,-length*.43,.43),
                p(.61+wobble,-length*.86,.86),[x+6000,z+5000,base-length-120,1]])
   }
   for(let i=0;i<128;i++){
    const a=rings[i],b=rings[(i+1)&127]
    for(let j=0;j<6;j++){
     batch.push(...a[j],...b[j],...a[j+1])
     if(j<5)batch.push(...a[j+1],...b[j],...b[j+1])
    }
   }
  }
  vertices=batch.length/4
  gl.bindBuffer(gl.ARRAY_BUFFER,buffer)
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(batch),gl.DYNAMIC_DRAW)
 }
 function prepare(cam,level){
  const selected=shafts.filter(t=>{
   if(t.max*k<1.2)return false
   const x=t.x-cx,y=-t.z-cy
   const px=cam.c*x-cam.s*y,py=(cam.s*x+cam.c*y)*cam.a+(t.base-cam.anchor)*cam.b*cam.gain
   return Math.abs(px)<cam.width/(2*k)+t.max+40&&Math.abs(py)<cam.height/(2*k)+t.max+185*cam.gain
  }).sort((a,b)=>Math.hypot(a.x-cx,a.z+cy)-Math.hypot(b.x-cx,b.z+cy)).slice(0,12)
  const next=[level,field.detail?.level,...selected.map(t=>t.row)].join(',')
  if(next===key&&field.detail===source)return
  key=next;source=field.detail
  visible=selected.map(t=>t.name)
  gl.uniform1i(count,selected.length)
  vertices=0
  if(!selected.length)return
  gl.uniform4fv(rows,selected.flatMap(t=>[t.x+6000,t.z+5000,t.max,t.row]))
  build(selected,level)
 }
 function draw(){
  if(!vertices)return
  gl.uniform1i(walls,1);gl.bindVertexArray(vao)
  gl.drawArrays(gl.TRIANGLES,0,vertices)
  gl.bindVertexArray(null);gl.uniform1i(walls,0)
 }
 return {prepare,draw,get visible(){return visible},release(){gl.deleteBuffer(buffer);gl.deleteVertexArray(vao)}}
}
