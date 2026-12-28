// A cell owns each building exactly once, even when it spans several cells.
// The bounds in the directory include these overhangs. Retain the other level
// of a visible cell until its requested replacement is completely uploaded.
function makeBuildingStream(gl,quality){
 const [cacheMiB,maxCells,nearZoom,triLimit]={
  low:[23,22,2.8,475000],medium:[38,34,1.35,780000],auto:[58,48,.69,1300000],
  high:[72,58,.6,1800000],ultra:[104,76,.43,2600000]
 }[quality]
 const limit=cacheMiB*1048576
 const cache=new Map(),errors=new Set(),pending=new Map()
 let alive=true,revision=0,queue=[],wanted=new Set(),used=0,tiles=[]
 function dispose(cell){
  gl.deleteBuffer(cell.vertex);gl.deleteBuffer(cell.element);gl.deleteVertexArray(cell.vao)
  used-=cell.bytes
  cache.delete(cell.key)
 }
 function upload(request,raw){
  const {key,id,info}=request
  const view=new DataView(raw)
  const check=ok=>{if(!ok)throw Error('Bad building cell')}
  check(raw.byteLength===info[0]&&view.getUint32(0)===0x48594332)
  const header=view.getUint32(4,true),n=view.getUint32(8,true),count=view.getUint32(12,true)
  const vStart=16+header,eStart=vStart+16*n
  check(header%4===0&&header<1048576&&count===info[1]*3&&n>0&&eStart+count*4===raw.byteLength)
  const groups=JSON.parse(new TextDecoder().decode(new Uint8Array(raw,16,header)))
  check(Array.isArray(groups)&&groups.length===info[2])
  let end=0
  for(const group of groups){
   check(Array.isArray(group)&&group.length===9&&group.every(Number.isFinite))
   check(group[0]===end&&group[1]>0&&group[1]%3===0&&group[2]<=group[5]&&group[3]<=group[6]&&group[4]<=group[7])
   end+=group[1]
  }
  check(end===count)
  const indices=new Uint32Array(raw,eStart,count)
  for(let i=0;i<indices.length;i++)check(indices[i]<n)
  const vao=gl.createVertexArray(),vertex=gl.createBuffer(),element=gl.createBuffer()
  gl.bindVertexArray(vao)
  gl.bindBuffer(gl.ARRAY_BUFFER,vertex)
  gl.bufferData(gl.ARRAY_BUFFER,new Uint8Array(raw,vStart,16*n),gl.STATIC_DRAW)
  gl.enableVertexAttribArray(0);gl.vertexAttribPointer(0,4,gl.SHORT,false,16,0)
  gl.enableVertexAttribArray(1);gl.vertexAttribPointer(1,4,gl.UNSIGNED_BYTE,true,16,8)
  gl.enableVertexAttribArray(2);gl.vertexAttribPointer(2,3,gl.BYTE,true,16,12)
  gl.enableVertexAttribArray(3);gl.vertexAttribPointer(3,1,gl.UNSIGNED_BYTE,true,16,15)
  gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER,element);gl.bufferData(gl.ELEMENT_ARRAY_BUFFER,indices,gl.STATIC_DRAW)
  gl.bindVertexArray(null)
  const tile={vao,vertex,element,key,groups,count,x:id%30*400-5800,z:Math.floor(id/30)*400-4800,bytes:info[0]}
  used+=tile.bytes
  cache.set(key,tile)
 }
 function trim(){
  for(const tile of cache.values()){
   if(used<=limit)break
   if(!wanted.has(tile.key))dispose(tile)
  }
 }
 function pump(){
  while(alive&&queue.length&&pending.size<2){
   const task=queue.shift(),key=task.key
   if(cache.has(key)||pending.has(key)||errors.has(key))continue
   const controller=new AbortController()
   pending.set(key,controller)
   fetch('/terrain/cell/'+key,{headers:auth,signal:controller.signal})
    .then(r=>{
     if(!r.ok||+r.headers.get('Content-Length')!==task.info[0])throw Error('Missing building cell')
     return r.arrayBuffer()
    }).then(bytes=>{
     if(!alive||!wanted.has(key))return
     upload(task,bytes);trim()
    }).catch(e=>{
     if(!alive||e.name==='AbortError')return
     errors.add(key)
     if(errors.size===1)notify('部分建筑数据无法读取，已保留其他地图内容。')
    }).finally(()=>{
     pending.delete(key)
     if(!alive)return
     revision++;pump();paint()
    })
  }
 }
 function stop(){
  wanted.clear();queue=[];tiles=[]
  for(const c of pending.values())c.abort()
  for(const tile of cache.values())dispose(tile)
 }
 function plan(cam,enabled){
  if(!enabled||!cityCells.length){stop();return []}
  if(cam.flight)return tiles
  const list=[]
  for(const [id,hi,lo] of cityCells){
   const [, , ,x0,y0,z0,x1,y1,z1]=hi||lo
   const r=(x1-x0)/2,s=(z1-z0)/2
   const a=(x0+x1)/2-cx,b=-(z0+z1)/2-cy
   const u=cam.c*a-cam.s*b,v=(cam.s*a+cam.c*b)*cam.a+((y0+y1)/2-cam.anchor)*cam.gain*cam.b
   const dx=Math.max(0,Math.abs(u)-Math.abs(cam.c)*r-Math.abs(cam.s)*s)
   const dy=Math.max(0,Math.abs(v)-(Math.abs(cam.s)*r+Math.abs(cam.c)*s)*cam.a-(y1-y0)/2*cam.gain*cam.b)
   if(dx*k>w/2+68||dy*k>h/2+72)continue
   const distance=Math.hypot(Math.max(0,Math.abs(a)-r),Math.max(0,Math.abs(b)-s))
   const score=Math.hypot(dx,dy)+.27*distance
   list.push({id,hi,lo,score,distance})
  }
  list.sort((a,b)=>a.score-b.score||a.id-b.id)
  const picks=[],active=[],keep=new Set()
  let bytes=0,tris=0
  for(const {id,hi,lo,distance} of list){
   if(picks.length>=maxCells)break
   const close=k>=nearZoom&&distance<Math.min(1050,270+.55*Math.max(w,h)/k)
   const tiers=close?[1,0]:[0,1]
   for(const tier of tiers){
    const info=tier?hi:lo,key=id+'-'+tier
    if(!info||errors.has(key))continue
    if(!close&&tier===1&&!lo&&k<.6)continue
    if(picks.length&&(bytes+info[0]>limit*.91||tris+info[1]>triLimit))continue
    bytes+=info[0];tris+=info[1]
    const pick={id,key,info}
    picks.push(pick);keep.add(key)
    const tile=cache.get(key)||cache.get(id+'-'+(1-tier))
    if(tile){
     keep.add(tile.key);active.push(tile)
     cache.delete(tile.key);cache.set(tile.key,tile)
    }
    break
   }
  }
  tiles=active.sort((a,b)=>a.key.localeCompare(b.key))
  wanted=keep
  queue=picks.filter(t=>!cache.has(t.key)&&!pending.has(t.key))
  trim();pump()
  return tiles
 }
 return {plan,release(){alive=false;stop()},
  get busy(){return pending.size>0||queue.length>0},
  get revision(){return revision},
  get stats(){return {visible:tiles.length,near:tiles.filter(t=>t.key.endsWith('-1')).length,
   parts:tiles.reduce((n,t)=>n+t.groups.length,0),bytes:used,failed:errors.size}}}
}
