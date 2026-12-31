// Restrict high-density strips to projected 80 m blocks. Merge contiguous
// rows to bound the draw calls. Clipping always happens at a shared vertex,
// using the same stride on both sides of every strip.
function depthStrips(p,cam,view,left,top,right,bottom,draw){
 if(left>=right||top>=bottom)return
 const {span,cols,bounds,n,factor,level}=p
 right=Math.min(n-1,right);bottom=Math.min(n-1,bottom)
 const {c,s,a,b,anchor,gain}=cam,ac=Math.abs(c),as=Math.abs(s)
 const half=5/factor,px=view.dx+2,py=view.dy+2
 let start=0,end=0,first=0
 for(let y=top;y<bottom;){
  const row=Math.floor(y/span),v=Math.min(bottom,(row+1)*span)
  const cy=-p.z0-(y+v)*half-view.y,ry=(v-y)*half
  let from=0,to=0
  for(let x=left;x<right;){
   const col=Math.floor(x/span),u=Math.min(right,(col+1)*span)
   const cx=p.x0+(x+u)*half-view.x,rx=(u-x)*half
   const k=(row*cols+col)*2,h=(s*cx+c*cy)*a,pad=py+(as*rx+ac*ry)*a
   if(Math.abs(c*cx-s*cy)<=px+ac*rx+as*ry&&
      h+(bounds[k]-anchor)*b*gain<=pad&&h+(bounds[k+1]-anchor)*b*gain>=-pad){
    if(!to)from=x
    to=u
   }
   x=u
  }
  if(from!==start||to!==end){
   if(end)draw(start,first,end,y,level)
   first=y;start=from;end=to
  }
  y=v
 }
 if(end)draw(start,first,end,bottom,level)
}

// The two diagonals meet at their averaged midpoint. Each cubic is
// limited to its endpoints so that the existing block bounds still hold.
function depthVertex(values,n,i,j){
 const x=i>>1,y=j>>1,t=y*n+x,dx=i&1,dy=j&1
 if(!(dx||dy))return values[t]
 if(!dx&&(x===0||x===n-1)||!dy&&(y===0||y===n-1))return (values[t]+values[t+dx+n*dy])*.5
 function mid(x,y,a,b){
  const u=y*n+x,v=a+b*n
  const l=Math.max(0,y-b)*n+clamp(x-a,0,n-1)
  const r=Math.min(n-1,y+2*b)*n+clamp(x+2*a,0,n-1)
  const lo=values[u],hi=values[u+v]
  return Math.min(Math.max(lo,hi),Math.max(Math.min(lo,hi),(9*(lo+hi)-values[l]-values[r])/16))
 }
 const z=mid(x,y,dx,dy)
 return dx&&dy?(z+mid(x+1,y,-1,1))*.5:z
}

function depthSample(p,x,y){
 const {u,v,factor,level,n,values}=p
 const dx=(x-u)*factor,dy=(y-v)*factor
 if(dx<0||dy<0||dx>=n-1||dy>=n-1)return null
 const i=Math.floor(dx/level),j=Math.floor(dy/level)
 const a=dx/level-i,b=dy/level-j
 if(level>=1)return triangleSample(values,n,(n*j+i)*level,level,level,a,b)
 const r=depthVertex(values,n,i+1,j),l=depthVertex(values,n,i,j+1)
 return a+b<=1?(1-a-b)*depthVertex(values,n,i,j)+r*a+l*b:
  (a+b-1)*depthVertex(values,n,i+1,j+1)+r*(1-b)+l*(1-a)
}

// Keep a small moving height window and independently stream visible sets of
// structures. Old cells and completed patches survive a short camera flight.
function depthStream(gl,field,quality){
 const base='/terrain/under/'+field.version+'/',controller=new AbortController()
 const signal=controller.signal
 const options=landscape.options
 let worker=null,failed=0,epoch=0,current=null,pending=null,queued=null,timer
 let objects=null,disabled=false
 function problem(){
  if(!signal.aborted&&!failed++)notify('部分地底细节无法读取，已保留基础地图。')
 }
 async function fetchData(key){
  const r=await fetch(base+key,{headers:auth,signal})
  if(!r.ok)throw Error('Depths record')
  return r.arrayBuffer()
 }
 const [models,zones,refs]=field.catalog
 if(options.depthBuildings){
  try{objects=depthModels(gl,quality,models,zones,fetchData,problem,field)}
  catch{problem()}
 }
 function stop(){
  clearTimeout(timer);worker?.terminate();worker=null
  current=pending=queued=null;epoch++
 }
 function fail(){stop();disabled=true;problem();paint()}
 function assemble(id){
  if(!worker){
   worker=new Worker('/depth-builder.js')
   worker.postMessage({base,headers:auth,src:field.values,coverage:field.coverage,
    anchors:options.depthBuildings?refs:[]})
   worker.onmessage=({data:patch})=>{
    clearTimeout(timer)
    if(!patch){fail();return}
    pending=null
    if(queued!==null&&queued!==patch.id){assemble(queued);return}
    patch.sample=(x,y)=>depthSample(patch,x,y)
    current=patch;epoch++;paint()
   }
   worker.onerror=e=>{e.preventDefault();fail()}
   worker.onmessageerror=fail
  }
  queued=null;pending=id
  worker.postMessage({id})
  timer=setTimeout(fail,20000)
 }
 function combine(cam){
  if(!options.depthDetail||disabled)return null
  if(cam.flight)return k>=.58?current:null
  if(k<.58){
   if(worker)stop()
   return null
  }
  const i=clamp(Math.floor((cx+5000)/250),2,37),j=clamp(Math.floor((4000-cy)/250),2,29)
  const next=i+40*j
  if(pending!==null)queued=next
  else if(!current||next!==current.id&&(Math.abs(cx-current.x0-620)>150||Math.abs(-cy-current.z0-620)>150)){
   try{assemble(next)}catch{fail()}
  }
  return current
 }
 return {combine,prepare:(_,program,cam)=>objects?.plan(cam),
  draw:(cam,program)=>objects?.draw(cam,program,options.brightness),
  release(){controller.abort();stop();objects?.release()},
  get revision(){return epoch+':'+(objects?.revision||0)},
  get loading(){return pending!==null||!!objects?.loading},
  get stats(){return {depths:true,...objects?.stats,failed,patch:current?.id??-1,
   pages:current?.cached||0,samples:current?.valid||0,rims:field.rims||0,
   spacing:current?10*current.level/current.factor:0}}}
}
