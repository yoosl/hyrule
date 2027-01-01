// Sample a regular mesh split along its NE/SW diagonal (same strips as WebGL).
function triangleSample(data,width,i,dx,dy,a,b){
 const l=data[i+dy*width],r=data[i+dx]
 return a+b<=1?(1-a-b)*data[i]+r*a+l*b:
        (a+b-1)*data[i+dx+dy*width]+r*(1-b)+l*(1-a)
}

// At the Spring of Courage the overhead survey alternates between the
// dragon's stone head and the walkable ramp underneath it. Resolve the
// passage before computing normals, picking heights or the fine-grid blend.
function seatSpring(src,area){
 const {values,n,x0,z0,factor}=area||{values:src,n:1200,x0:-5995,z0:-4995,factor:1}
 const step=10/factor
 const left=Math.max(0,Math.ceil((826-x0)/step)),right=Math.min(n-1,Math.floor((936-x0)/step))
 const top=Math.max(0,Math.ceil((2325-z0)/step)),bottom=Math.min(values.length/n-1,Math.floor((2492-z0)/step))
 if(left>right||top>bottom)return
 const at=(x,z)=>src[(z+4995)/10*1200+(x+5995)/10]
 // Both reference samples are outside the repair, so every detail window
 // uses the same levels as the original 10 m grid.
 const pool=at(875,2355),court=at(855,2465)
 if(!(Math.abs(pool-16.75)<1&&Math.abs(court-10.75)<1&&at(925,2325)>85))return
 const smooth=t=>t<=0?0:t>=1?1:t*t*(3-2*t)
 for(let j=top;j<=bottom;j++){
  const dz=z0+j*step-2358.8
  for(let i=left;i<=right;i++){
   // Local metres along and across the tilted axis of the stone stair.
   const dx=x0+i*step-874.7,s=.987*dz+.158*dx,d=Math.abs(.987*dx-.158*dz)
   const k=j*n+i,h=values[k]
   let weight,target
   if(s>10&&s<127&&d<36){
    // Keep a little clearance below the pavement. The lower court widens
    // on either side of the final flight of stairs.
    const ramp=pool-1-(s-56)*.04,side=Math.min(10,Math.max(0,d-8))
    const stairs=Math.max(court-.35,pool-2.6-(s-90+side)*.4)
    target=Math.min(h,pool-.9,ramp,stairs)
    const passage=smooth((24-d)/8)*smooth((s-10)/15)
    const landing=smooth((36-d)/5)*smooth((s-89)/6)
    weight=Math.max(passage,landing)*smooth((127-s)/8)
   }else if(area&&s< -5&&s> -24&&d<44){
    // The bare bed has a near-vertical step behind the statue. Roll it
    // into the back terrace, leaving the independent cliff mesh intact.
    target=pool+17.25*smooth((-s-7)/16)
    weight=smooth((44-d)/8)*smooth((s+24)/4)*smooth((-5-s)/4)*smooth((48-h)/12)
   }else continue
   if(area)weight*=smooth(Math.min(i,j,n-1-i,n-1-j)*step/50)
   values[k]=h+(target-h)*weight
  }
 }
}

function cliffCover(area){
 const {faces,n,x0,z0}=area
 if(!faces.length)return
 const roof=area.roof=new Uint16Array(n*n)
 for(const {vertices:v,indices:idx,x,z} of faces){
  const u=(x-6000-x0)*32,w=(z-5000-z0)*32
  for(let t=0;t<idx.length;t+=3){
   const i=idx[t]*4,j=idx[t+1]*4,k=idx[t+2]*4
   const ax=v[i]+u,ay=v[i+1]+w,bx=v[j]+u,by=v[j+1]+w,cx=v[k]+u,cy=v[k+1]+w
   const dx=bx-ax,dy=by-ay,ex=cx-ax,ey=cy-ay,det=dx*ey-dy*ex
   if(!det)continue
   const l=Math.max(0,Math.ceil(Math.min(ax,bx,cx)/20)),r=Math.min(n-1,Math.floor(Math.max(ax,bx,cx)/20))
   const a=Math.max(0,Math.ceil(Math.min(ay,by,cy)/20)),b=Math.min(n-1,Math.floor(Math.max(ay,by,cy)/20))
   if(l>r||a>b)continue
   // Integer edge functions prevent pinholes on diagonal and shared edges.
   const sign=det<0?-1:1,stepU=20*ey*sign,stepV=-20*dy*sign
   const h=v[i+2],du=(v[j+2]-h)/Math.abs(det),dv=(v[k+2]-h)/Math.abs(det)
   for(let y=a;y<=b;y++){
    let m=((l*20-ax)*ey-(y*20-ay)*ex)*sign,q=((y*20-ay)*dx-(l*20-ax)*dy)*sign
    for(let x=l;x<=r;x++,m+=stepU,q+=stepV){
     if(m<0||q<0||m+q>Math.abs(det))continue
     const at=y*n+x,height=Math.round(h+4096+m*du+q*dv)
     if(height>roof[at])roof[at]=height
    }
   }
  }
 }
 // A steep wall bleeds into adjacent triangles in the 10 m survey. Fade
 // those triangles back to the bare bed around the new rock, not through it.
 const apron=new Uint8Array(n*n)
 for(let i=0;i<roof.length;i++){
  apron[i]=roof[i]?28:Math.max(0,i%n?apron[i-1]-1:0,i>=n?apron[i-n]-1:0)
 }
 for(let i=roof.length-1;i>=0;i--){
  apron[i]=Math.max(apron[i],(i+1)%n?apron[i+1]-1:0,i+n<roof.length?apron[i+n]-1:0)
 }
 return apron
}

// Shared between the worker and the fallback path on older hosts.
// This unit is pure and receives only the current map pages and elevation data.
function buildGround({active,cache,src,models,cities,shafts}){
 const SIDE=641,STEP=16,clamp=(v,a,b)=>Math.min(b,Math.max(a,v))
 // A lake bed can lie a hundred metres below the surface. Deep-water
 // ink, bridges and shadows can all interrupt the binary water mask.
 // Continue surveyed flat water levels across gaps in the mask. Extend
 // one coarse cell under a rocky shore so the wall meets the lake.
 function waterLevels(src,u,v,size){
  const observed=new Map(),landing=new Float32Array(size*size).fill(-Infinity)
  for(let j=1;j<size;j++)for(let i=1;i<size;i++){
   const tile=cache.get(active+Math.floor(j/40)*30+Math.floor(i/40)-31)?.words
   const word=tile?.[j%40*16*SIDE+i%40*16]
   if(!(word&32768))continue
   const t=(v+j)*1200+u+i,h=src[t]
   if(Math.abs(src[t-1]-h)>.76&&Math.abs(src[t+1]-h)>.76||
      Math.abs(src[t-1200]-h)>.76&&Math.abs(src[t+1200]-h)>.76)continue
   const key=Math.round(h)
   const rec=observed.get(key)||[0,0]
   rec[0]++;rec[1]+=h;observed.set(key,rec)
  }
  if(!observed.size)return landing
  for(let j=0;j<size;j++)for(let i=0;i<size;i++){
   const t=(v+j)*1200+u+i
   const h=Math.min(src[t],src[t+1],src[t+1200],src[t+1201])
   const rec=observed.get(Math.round(h))
   if(!rec||rec[0]<4)continue
   const level=rec[1]/rec[0]
   if(Math.abs(h-level)>.8)continue
   for(let b=Math.max(j-1,0);b<=Math.min(j+1,size-1);b++){
    for(let a=Math.max(i-1,0);a<=Math.min(i+1,size-1);a++){
     const ix=b*size+a
     if(landing[ix]<level)landing[ix]=level
    }
   }
  }
  return landing
 }
 // The final world sample lies 10 m before the edge of the last page.
 const u=(active%30-1)*40,v=(Math.floor(active/30)-1)*40
 const size=Math.min(120,1199-u,999-v)
 const x0=u*10-5995,z0=v*10-4995,n=size*STEP+1
 const values=new Float32Array(n*n)
 const area={u,v,size,x0,z0,n,values,level:1,active,models,factor:STEP}
 area.faces=[]
 for(let row=-1;row<=1;row++)for(let col=-1;col<=1;col++){
  const face=cache.get(active+row*30+col)?.face
  if(face)area.faces.push(face)
 }
 const apron=cliffCover(area),water=waterLevels(src,u,v,size)
 const summit=models&&cities&&Math.abs(x0+600-2536)<950&&Math.abs(z0+600+2604)<950
 const castle=Math.abs(x0+600+254)<860&&Math.abs(z0+600+1010)<860
 for(let row=0;row<3;row++)for(let col=0;col<3;col++){
  const tile=cache.get(active+(row-1)*30+col-1)?.words
  const from=col*640,to=Math.min(n,from+641)
  for(let j=row*640;j<Math.min(n,row*640+641);j++){
   const y=Math.min(j>>4,size-1),line=(j-row*640)*SIDE
   const z=z0+j*.625,rowEdge=Math.min(j,n-1-j)
   for(let i=from;i<to;i++){
    const x=Math.min(i>>4,size-1),off=(y+v)*1200+u+x
    const coarse=triangleSample(src,1200,off,1,1,i/STEP-x,j/STEP-y)
    const word=tile?.[line+i-from]||0,real=(word&32767)/32-128
    const at=j*n+i,lon=x0+i*.625,lake=water[y*size+x]
    const rim=Math.min(1,Math.min(i,n-1-i,rowEdge)/80)
    // Some cliffs are separate scene models. Bound the influence of
    // seabeds and cave floors without carving steps wherever the grids differ.
    const delta=(real-coarse)/26
    let weight=1/(1+delta*delta)
    // The overhead map includes the summit of the village and the tree.
    // With the meshes drawn, sample their foundations only once.
    if(models&&cities){
     if(Math.abs(lon+3620)<60&&Math.abs(z+1810)<66&&coarse>208&&real+36<coarse){
      values[at]=coarse+(Math.max(152,real)-coarse)*rim
      continue
     }
     if(Math.abs(lon-418)<50&&Math.abs(z+2188)<48&&real>127&&real+10<coarse)weight=1
    }
    if(!word||(word&32768)||real< -105)weight=0
    if(apron?.[at]&&(word&32767)&&real>=-105){
     const blend=Math.min(1,apron[at]/12)
     if(word&32768){
      // Keep lake surfaces level at the foot of a vertical shoreline.
      const shore=Number.isFinite(lake)?Math.min(coarse,lake):Math.min(src[off],src[off+1],src[off+1200],src[off+1201])
      values[at]=coarse+(Math.max(real,shore)-coarse)*rim*blend
      continue
     }
     weight+=(1-weight)*blend
    }
    if(summit&&real>495){
     const r2=(lon-2536)**2+(z+2604)**2
     if(r2<250*250)weight+=clamp((250*250-r2)/(250*250-145*145),0,1)*(1-weight)
    }
    if(castle)weight*=clamp((Math.hypot(lon+254,z+1010)-178)/48,0,1)
    weight*=rim
    values[at]=coarse+(Math.max(real,Math.min(lake,coarse))-coarse)*weight*weight*(3-2*weight)
   }
  }
 }
 seatSpring(src,area)
 // The fine grid contains cave floors instead of exposed ruins in a few
 // places. Keep the foundations anchored to the surveyed ring and blend
 // into the rock over several metres, independently of the grid spacing.
 for(const {x,z,base,max,name,well} of shafts){
  if(well||name==='CentralHyrule_0004'||name==='GerudoHighlands_0013')continue
  const r=max+(name==='Akkala_0012'?16:4)
  if(x<x0-r-10||x>x0+size*10+r+10||z<z0-r-10||z>z0+size*10+r+10)continue
  const reach=r+10
  const u0=(x-x0)/.625,v0=(z-z0)/.625,span=reach/.625
  const centre=name==='Akkala_0012'?216.6:base
  for(let j=Math.max(0,Math.floor(v0-span));j<Math.min(n,v0+span);j++){
   for(let i=Math.max(0,Math.floor(u0-span));i<Math.min(n,u0+span);i++){
    const d=Math.hypot(i-u0,j-v0)*.625
    if(d>reach)continue
    const off=j*n+i,alt=values[off]
    const mix=clamp((reach-d)/10,0,1)*clamp(Math.min(i,j,n-i-1,n-j-1)/80,0,1)
    const strength=clamp((d-r+4)/9,0,1)
    const target=centre+clamp(alt-centre,-.5,.6)*(1-strength)+(alt-centre)*strength
    values[off]=alt+(target-alt)*mix*mix*(3-2*mix)
   }
  }
 }
 delete area.faces
 return area
}

if(typeof document==='undefined'){
 self.onmessage=({data})=>{
  const area=buildGround(data)
  const list=[area.values.buffer]
  if(area.roof)list.push(area.roof.buffer)
  self.postMessage(area,list)
 }
}
