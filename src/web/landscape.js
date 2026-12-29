// Local sample data uses east/south coordinates. Only one region is resident.
// Outside the sample areas both the ordinary atlas and its complete route UI stay available.
// A soft 3x3 reconstruction followed by a continuous, bounded ink transition.
// Work in the base colours of the local tile, preserving the original palette.
const mapInk=`
 vec3 ink(vec3 uv){
   vec3 u=vec3(1./600.,0.,0.),v=u.yxz;
   vec3 c=sampleInk(uv);
   vec3 a=sampleInk(uv-u),b=sampleInk(uv+u),d=sampleInk(uv-v),e=sampleInk(uv+v);
   vec3 surround=sampleInk(uv-u-v)+sampleInk(uv+u-v)+sampleInk(uv+u+v)+sampleInk(uv-u+v);
   vec3 mean=(surround+2.*(a+b+d+e)+4.*c)/16.;
   vec3 lo=min(c,min(min(a,b),min(d,e))),hi=max(c,max(max(a,b),max(d,e)));
   vec3 span=hi-lo;
   vec3 mask=smoothstep(.028,.13,span);
   vec3 t=(mean-lo)/max(vec3(.002),span);
   vec3 edge=mix(lo,hi,smoothstep(.30,.70,t));
   return mix(c+clamp((c-mean)*.41,vec3(-.025),vec3(.025)),edge,mask*.88);
 }`
function inkRenderer(){
 const canvas=new OffscreenCanvas(1200,1200)
 const gl=canvas.getContext('webgl2',{antialias:false,alpha:false,depth:false,stencil:false})
 if(!gl)return null
 const prog=gl.createProgram()
 const stage=(type,src)=>{
  const sh=gl.createShader(type)
  gl.shaderSource(sh,'#version 300 es\nprecision highp float;\n'+src)
  gl.compileShader(sh);gl.attachShader(prog,sh);gl.deleteShader(sh)
 }
 stage(gl.VERTEX_SHADER,`
   out vec2 uv;
   void main(){
     vec2 p=vec2(gl_VertexID==1?2.:0.,gl_VertexID==2?2.:0.);
     uv=vec2(p.x,1.-p.y);gl_Position=vec4(p*2.-1.,0.,1.);
   }`)
 stage(gl.FRAGMENT_SHADER,`
   uniform sampler2D tile;
   in vec2 uv;
   out vec4 result;
   vec3 sampleInk(vec3 p){return textureLod(tile,p.xy,0.).rgb;}
   ${mapInk}
   void main(){result=vec4(ink(vec3(uv,0.)),1.);}`)
 gl.linkProgram(prog)
 if(!gl.getProgramParameter(prog,gl.LINK_STATUS))return null
 gl.useProgram(prog)
 const t=gl.TEXTURE_2D
 gl.bindTexture(t,gl.createTexture())
 gl.texParameteri(t,gl.TEXTURE_MIN_FILTER,gl.LINEAR)
 gl.texParameteri(t,gl.TEXTURE_MAG_FILTER,gl.LINEAR)
 gl.texParameteri(t,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE)
 gl.texParameteri(t,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE)
 return img=>{
  if(gl.isContextLost())return null
  gl.texImage2D(t,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,img)
  gl.drawArrays(gl.TRIANGLES,0,3)
  if(gl.getError()!==gl.NO_ERROR)return null
  return canvas.transferToImageBitmap()
 }
}

const landscape=(()=>{
 const areas={...districts,castle:[-255,-995,520],village:[3415,2155,480],peaks:[1355,1755,600]}
 const failed=new Set(),enhanced=new Map(),jobs=new Map()
 let current=null,fetching=null,settings={},scheduled=false,epoch=0,generation=0
 function decode(bytes,id){
  const check=v=>{if(!v)throw Error('Invalid landscape cache')}
  check(bytes.byteLength>=8&&bytes.byteLength<=24*1024*1024)
  const view=new DataView(bytes)
  const header=view.getUint32(4,true)
  check(view.getUint32(0)===0x48594c31&&header<512000&&header%4===0)
  const m=JSON.parse(new TextDecoder().decode(new Uint8Array(bytes,8,header)))
  const {x,z,r,n,step,groups}=m
  check(m.id===id&&areas[id].every((v,i)=>v===[x,z,r][i])&&step===1.25&&n===r*2/step+1)
  check(m.platform===(id==='castle'?361*345:0)&&Array.isArray(groups)&&groups.length<2000)
  let pos=8+header
  const samples=new Int16Array(bytes,pos,n*n);pos+=n*n*2
  const upper=new Int16Array(bytes,pos,m.platform);pos+=m.platform*2
  const water=new Uint8Array(bytes,pos,n*n);pos=(pos+n*n+3)&~3
  check(Number.isInteger(m.vectors)&&m.vectors>=0&&m.vectors%4===0&&pos+m.vectors<=bytes.byteLength)
  const paths=new Int16Array(bytes,pos,m.vectors/2);pos+=m.vectors
  for(let i=0;i<paths.length;){
   const kind=paths[i++],count=paths[i++]&65535
   check(kind>=0&&kind<=8&&count>=2&&i+count*2<=paths.length)
   i+=count*2
  }
  const mesh=new Uint8Array(bytes,pos)
  let at=0
  for(const g of groups){
   check(Array.isArray(g)&&g.length===9&&g.every(Number.isFinite))
   check(g[0]===at&&g[1]>0&&g[1]%3===0&&g.slice(2).every(v=>Math.abs(v)<8000))
   at+=g[1]
  }
  check(at*12===mesh.byteLength)
  const x0=x-r,z0=z-r
  return {id,x,z,r,n,x0,z0,u:(x0+5995)/10,v:(z0+4995)/10,size:r/5,
   samples,upper,water,mesh,groups,paths,step,level:1}
 }
 function locate(){
  if((relief.active||!settings.sharp)&&enhanced.size)clearTiles()
  if(flight)return
  groundStream.locate(relief.surface&&settings.detail)
  const visible=relief.surface?(k>=.24&&((!cityCells.length&&settings.models)||settings.detail)):(k>=1.1&&settings.lines)
  if(layer!=='ground'||desk.mini||trail.open||!visible){
   if(current){current=null;epoch++}
   return
  }
  // Use the nearest square to avoid selecting the wrong district at a border.
  let id,best=Infinity
  for(const key of previewAreas){
   const [x,z,r]=areas[key],distance=Math.max(Math.abs(cx-x),Math.abs(cy+z))
   const gap=distance-r
   if(gap>240)continue
   const score=gap>0?gap:distance/r-1
   if(score<best){id=key;best=score}
  }
  if(id===current?.id)return
  if(!id){current=null;epoch++;return}
  if(fetching||failed.has(id))return
  const revision=generation
  fetching=id
  fetch('/terrain/region/'+id,{headers:auth}).then(r=>{
   if(!r.ok)throw Error('Region unavailable')
   return r.arrayBuffer()
  }).then(buf=>{
   if(revision===generation){current=decode(buf,id);epoch++}
  }).catch(()=>{
   if(revision!==generation)return
   failed.add(id);current=null;epoch++
   notify('本区域精细数据不可用，已保留基础地图。')
  }).finally(()=>{fetching=null;paint()})
 }
 function prepare(field){
  const a=current
  if(!a||k<.24||!settings.detail)return null
  const exposed=!!(cityCells.length&&settings.models&&a.id==='rito')
  if(a.values&&a.base===field.values&&a.exposed===exposed)return a
  a.exposed=exposed
  const {n,u,v,samples,water}=a,values=new Float32Array(n*n)
  // Respect the map's water plane, cave ceilings and sharp discontinuities.
  // The outer ring follows the coarse triangles exactly to close every seam.
  const src=field.values
  for(let j=0;j<n;j++)for(let i=0;i<n;i++){
   const x=Math.min(i>>3,a.size-1),y=Math.min(j>>3,a.size-1)
   const off=(v+y)*1200+u+x,index=j*n+i
   const coarse=triangleSample(src,1200,off,1,1,i/8-x,j/8-y)
   const real=samples[index]/32,delta=real-coarse
   let weight=Math.min(1,Math.min(i,j,n-1-i,n-1-j)/32)
   if(water[index]||real< -105||real>850)weight=0
   else if(a.id==='castle'){
    const d=Math.hypot(a.x0+i*1.25+254,a.z0+j*1.25+1010)
    weight*=clamp((d-178)/48,0,1)
   }
   // Rito's tall stone spire is baked into the legacy map and also exists as a
   // separate mesh. Use the actual island ground underneath the mesh once.
   if(exposed&&coarse>208&&coarse>real+36&&Math.abs(a.x0+i*1.25+3620)<60&&Math.abs(a.z0+j*1.25+1810)<66){
    values[index]=Math.max(152,real)
    continue
   }
   else weight*=clamp((72-Math.abs(delta))/40,0,1)
   values[index]=coarse+delta*weight*weight*(3-2*weight)
  }
  a.base=src;a.values=values
  a.sample=(x,y)=>{
   const step=a.level,dx=(x-u)*8,dy=(y-v)*8
   if(dx<0||dy<0||dx>=n-1||dy>=n-1)return null
   const ix=Math.floor(dx/step)*step,iy=Math.floor(dy/step)*step
   return triangleSample(values,n,iy*n+ix,step,step,(dx-ix)/step,(dy-iy)/step)
  }
  return a
 }
 function outlines(region){
  if(region.draw)return region.draw
  const paths=region.paths,draw=[]
  for(let i=0;i<paths.length;){
   const kind=paths[i++],count=paths[i++]&65535
   let side=0,angle=0,prevX,prevY
   let minX=Infinity,maxX=-Infinity,minY=Infinity,maxY=-Infinity
   const path=new Path2D()
   for(let j=0;j<count;j++){
    const x=paths[i++]/16,y=paths[i++]/16
    if(j){
     path.lineTo(x,y)
     if(kind===6||kind===5){
      const dx=x-prevX,dy=y-prevY,len=dx*dx+dy*dy
      if(len>side){angle=Math.atan2(dy,dx);side=len}
     }
    }else path.moveTo(x,y)
    prevX=x;prevY=y
    minX=Math.min(x,minX);maxX=Math.max(x,maxX);minY=Math.min(y,minY);maxY=Math.max(y,maxY)
   }
   if(kind>=4)path.closePath()
   draw.push({kind,path,minX,maxX,minY,maxY,angle})
  }
  return region.draw=draw
 }
 function lines(context){
  if(!current||layer!=='ground'||!settings.lines||k<1.1||desk.mini||trail.open)return
  const a=current,sx=(a.x0-cx)*k+w/2,sy=(a.z0+cy)*k+h/2
  const l=(-sx-3)/k,t=(-sy-3)/k,r=l+(w+6)/k,b=t+(h+6)/k
  const lists=Array.from({length:9},()=>new Path2D()),hatch=[]
  for(const item of outlines(a)){
   if(item.minX>r||item.maxX<l||item.minY>b||item.maxY<t)continue
   lists[item.kind].addPath(item.path)
   if((item.kind===5||item.kind===6)&&k>3.8)hatch.push(item)
  }
  context.save();context.translate(sx,sy);context.scale(k,k)
  context.beginPath();context.rect(0,0,a.r*2,a.r*2);context.clip()
  context.lineJoin='round';context.lineCap='round'
  context.globalAlpha=clamp((k-1.1)/2.5,0,1)
  function stroke(i,color,px){
   context.strokeStyle=color;context.lineWidth=px/k;context.stroke(lists[i])
  }
  stroke(2,'#24180873',.84);stroke(3,'#352211a8',1.24)
  function fill(i,color){context.fillStyle=color;context.fill(lists[i])}
  fill(7,'#3865747d');fill(8,'#d4b76f8a')
  context.save();context.clip(lists[7])
  stroke(0,'#79b4b226',12);stroke(0,'#a0e0dd32',6)
  context.restore()
  stroke(0,'#233c3cea',3.1);stroke(0,'#9bd6d6dc',1.2)
  stroke(1,'#563e1df2',3.1);stroke(1,'#f0d783fc',1.46)
  context.save();context.translate(2/k,3/k)
  fill(6,'#0c191e9d');fill(4,'#1f180c99');context.restore()
  fill(6,'#76523aee');stroke(6,'#271e10',2.9);stroke(6,'#f5c683',1.14)
  fill(4,'#664529ed');stroke(4,'#281b0cea',3.1);stroke(4,'#fde3a2f0',1.26)
  fill(5,'#a4613fde');stroke(5,'#3b2414c2',1.87);stroke(5,'#ffca87cc',.85)
  // Align planks and roof courses with each individual outline. All spacing
  // uses map metres so markings stay still while panning or zooming.
  for(const {path,angle,minX,minY,maxX,maxY,kind} of hatch){
   const reach=Math.hypot(maxX-minX,maxY-minY)/2
   context.save();context.clip(path)
   context.translate((minX+maxX)/2,(minY+maxY)/2)
   context.rotate(angle+(kind===5?Math.PI/2:0))
   context.globalAlpha*=clamp((k-3.8)/2,0,1)
   const ruling=new Path2D()
   for(let x=-reach;x<=reach;x+=kind===6 ? .78 : .91){
    ruling.moveTo(x,-reach);ruling.lineTo(x,reach)
   }
   context.lineWidth=.95/k;context.strokeStyle=kind===6?'#210e065e':'#5427144e';context.stroke(ruling)
   context.translate(1.12/k,0);context.strokeStyle='#ffe5ab2b';context.stroke(ruling)
   context.restore()
  }
  context.restore()
 }
 // Bound enhancement to 32 single-size or 8 double-size tiles, including
 // both levels during zoom changes. Discard offscreen work during fast pans.
 let renderer,cost=0
 function clearTiles(){
  for(const tile of enhanced.values())tile.close?.()
  enhanced.clear();jobs.clear();cost=0
 }
 function sharpen(key,img){
  let node
  if(key.startsWith('+')){
   try{
    if(renderer===undefined)renderer=inkRenderer()
    node=renderer?.(img)
   }catch{renderer=null}
  }
  if(!node)node=contrast(img)
  cost+=(node.width/600)**2
  while(cost>32&&enhanced.size){
   const first=enhanced.keys().next().value,out=enhanced.get(first)
   cost-=(out.width/600)**2
   out.close?.();enhanced.delete(first)
  }
  enhanced.set(key,node)
 }
 function contrast(img){
  const node=document.createElement('canvas'),size=600
  node.width=node.height=size
  const c=node.getContext('2d',{willReadFrequently:true})
  c.drawImage(img,0,0)
  const data=c.getImageData(0,0,size,size),rgb=data.data,gray=new Uint8Array(size*size)
  for(let p=0,j=0;p<gray.length;p++,j+=4)gray[p]=(rgb[j]*3+rgb[j+1]*6+rgb[j+2])*.1
  for(let y=1;y<size-1;y++)for(let i=y*size+1;i<(y+1)*size-1;i++){
   const d=gray[i]-(gray[i-1]+gray[i+1]+gray[i-size]+gray[i+size])*.25
   if(Math.abs(d)<1.5)continue
   const s=clamp(d*.61,-12,12),j=i*4
   rgb[j]+=s;rgb[j+1]+=s;rgb[j+2]+=s
  }
  c.putImageData(data,0,0)
  return node
 }
 function schedule(){
  scheduled=true
  requestIdleCallback(()=>{
   scheduled=false
   if(!settings.sharp||k*dpr<2.6||relief.active){jobs.clear();return}
   const next=jobs.entries().next().value
   if(next){
    const [key,img]=next
    jobs.delete(key)
    try{sharpen(key,img)}catch{jobs.clear();renderer=null;return}
    paint()
   }
   if(jobs.size)schedule()
  },{timeout:150})
 }
 function tile(img){
  if(!settings.sharp||k*dpr<2.6)return img
  const count=(Math.ceil(w/(200*k))+1)*(Math.ceil(h/(200*k))+1)
  if(count>32)return img
  const key=(k*dpr>5&&count<=8?'+':'-')+img.src
  const ready=enhanced.get(key)
  if(ready){enhanced.delete(key);enhanced.set(key,ready);return ready}
  if(!(flight||glide||pointers.size)&&jobs.size<32){
   jobs.set(key,img)
   if(!scheduled)schedule()
  }
  return img
 }
 // Replace the atlas indices together. Old fetches and worker results must
 // never repopulate the map after its files have been removed or replaced.
 function reindex([regions,cities,ground,mouths]){
  generation++;current=null;failed.clear()
  for(const [dest,src] of [[previewAreas,regions],[cityCells,cities],[groundCells,ground],[openings,mouths]]){
   dest.splice(0,dest.length,...src)
  }
  shafts.splice(0,shafts.length,...indexShafts())
  groundStream.reindex();epoch++
 }
 return {reindex,locate,lines,prepare,tile,decode,
  set options(o){settings=o;epoch++},
  get options(){return settings},
  get revision(){return epoch+groundStream.revision},
  get area(){return current},
  get busy(){return !!fetching||scheduled||groundStream.busy},
  get status(){return current?[current.id,current.groups.length,current.n,!!current.values]:null}}
})()
