// A moving 3×3 window of surveyed ground. Cell boundaries coincide exactly
// with the coarse 10 m triangles. Keep the previous window during a flight.
const groundStream=(()=>{
 const available=new Set(groundCells),cache=new Map(),errors=new Set()
 const SIDE=641,STEP=16
 let active=null,target=-1,epoch=0,busy=false,assembled=null,generation=0
 function decode(bytes){
  if(bytes.byteLength!==2*SIDE*SIDE)throw Error('Invalid height tile')
  const words=new Uint16Array(bytes)
  for(let i=SIDE;i<words.length;i++)words[i]+=words[i-SIDE]
  for(let start=0;start<words.length;start+=SIDE){
   for(let i=start+1;i<start+SIDE;i++)words[i]+=words[i-1]
  }
  return words
 }
 async function read(id){
  const revision=generation
  if(errors.has(id)||!available.has(id))return
  if(cache.has(id)){
   const data=cache.get(id)
   cache.delete(id);cache.set(id,data)
   return
  }
  try{
   const res=await fetch('/terrain/ground/'+id,{headers:auth})
   if(!res.ok)throw Error('No local tile')
   const buf=await res.arrayBuffer(),bytes=2*SIDE*SIDE
   const words=decode(buf.byteLength===bytes?buf:buf.slice(0,bytes))
   if(revision!==generation)return
   cache.set(id,{words,face:cliffPage(buf,bytes+2,id)})
  }catch{if(revision===generation)errors.add(id)}
 }
 async function fill(id){
  const revision=generation
  busy=true
  try{
   const list=[0,-1,1,-30,30,-31,-29,29,31].map(delta=>id+delta)
   for(let i=0;i<list.length&&target===id&&revision===generation;i+=3){
    await Promise.all(list.slice(i,i+3).map(read))
   }
   if(revision!==generation)return
   if(target===id){
    active=cache.has(id)?id:null
    if(active===null)assembled=null
    epoch++
   }
   while(cache.size>16)cache.delete(cache.keys().next().value)
  }finally{
   busy=false
   if(target<0)cache.clear()
   else if(target!==id||revision!==generation)fill(target)
   paint()
  }
 }
 function locate(on){
  if(!available.size)return
  if(!on||k<.65){
   if(target>=0){cancelBuild();active=null;target=-1;assembled=null;cache.clear();epoch++}
   return
  }
  if(target>=0&&Math.abs(cx-(target%30*400-5795))<236&&Math.abs(-cy-(Math.floor(target/30)*400-4795))<236)return
  const i=clamp(Math.floor((cx+5995)/400),1,28)
  const j=clamp(Math.floor((4995-cy)/400),1,23)
  const next=i+j*30
  if(target!==next){target=next;if(!busy)fill(target)}
 }
 // Assembling the 3.7 million samples and the rock envelope can be
 // expensive. Keep drawing the last complete window while a worker builds
 // its replacement. At most one request can be in flight.
 let worker=null,pending=null,disabled=false
 function cancelBuild(){
  if(pending)clearTimeout(pending.timer)
  pending=null;worker?.terminate();worker=null
 }
 function request(field,models){
  const pages=new Map(),faces=[]
  for(let j=-1;j<=1;j++)for(let i=-1;i<=1;i++){
   const id=active+30*j+i,tile=cache.get(id)
   if(!tile)continue
   pages.set(id,tile)
   if(tile.face)faces.push(tile.face)
  }
  const task={active,cache:pages,src:field.values,models,cities:!!cityCells.length,shafts}
  pending=task
  function finish(area){
   if(pending!==task)return
   clearTimeout(task.timer);pending=null
   if(area&&task.active===active&&target===active){
    area.source=task.src;area.faces=faces
    attachSampler(area)
    assembled=area;epoch++
   }
   paint()
  }
  function fallback(){
   if(pending!==task)return
   disabled=true;worker?.terminate();worker=null
   finish(target===task.active?buildGround(task):null)
  }
  if(disabled||typeof Worker==='undefined'){fallback();return}
  try{
   worker??=new Worker('/terrain-builder.js')
   worker.onmessage=e=>finish(e.data)
   worker.onerror=e=>{e.preventDefault();fallback()}
   worker.onmessageerror=fallback
   worker.postMessage(task)
   task.timer=setTimeout(fallback,15000)
  }catch{fallback()}
 }
 function combine(field,legacy,models){
  if(active===null||k<.65)return legacy
  const current=assembled?.source===field.values&&assembled.models===models
  if(!pending&&target===active&&(!current||assembled.active!==active))request(field,models)
  if(!assembled||assembled.source!==field.values)return legacy
  assembled.upper=legacy?.upper||[]
  return assembled
 }
 function attachSampler(area){
  const {n,u,v,values}=area
  area.sample=(x,y)=>{
   const step=area.level,dx=(x-u)*STEP,dy=(y-v)*STEP
   if(dx<0||dy<0||dx>=n-1||dy>=n-1)return null
   const ix=Math.floor(dx/step)*step,iy=Math.floor(dy/step)*step
   const t=iy*n+ix,a=(dx-ix)/step,b=(dy-iy)/step
   const bottom=triangleSample(values,n,t,step,step,a,b)
   if(!area.roof)return bottom
   // The rock mesh is independent of the current bed tessellation.
   const i=Math.floor(dx),j=Math.floor(dy)
   const top=triangleSample(area.roof,n,j*n+i,1,1,dx-i,dy-j)/32-128
   const edge=clamp(Math.min(dx,dy,n-1-dx,n-1-dy)/80,0,1)
   return bottom+Math.max(0,top-bottom)*edge*edge*(3-2*edge)
  }
 }
 function reindex(){
  generation++;cancelBuild();target=-1;active=assembled=null
  cache.clear();available.clear();errors.clear()
  for(const id of groundCells)available.add(id)
  epoch++
 }
 return {reindex,locate,combine,decode,get busy(){return busy||!!pending},get revision(){return epoch},
  get background(){return !!worker},
  get triangles(){return assembled?.faces.reduce((n,f)=>n+f.indices.length/3,0)||0},
  get status(){return [active,cache.size,errors.size,assembled?.factor||0,assembled?.level||0]}}
})()
