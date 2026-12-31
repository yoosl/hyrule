if(typeof document==='undefined')importScripts('/terrain-builder.js')

// The final two samples on each side overlap the adjacent 250 m page.
// Decode the two interleaved delta planes directly in the worker.
function depthPage(buffer){
 if(buffer.byteLength!==135200)throw Error('Bad Depths page')
 const src=new Uint8Array(buffer),dst=new Float32Array(67600)
 for(let i=0;i<67600;i+=260){
  let height=0
  for(let k=i;k<i+260;k++){
   const p=k>>1,shift=k%2?0:4
   height=(height+((src[p]>>shift)&15)-8+16*(((src[p+33800]>>shift)&15)-7)+src[k+67600]*256)&65535
   dst[k]=height<=1536||height>=65400?NaN:height*(1100/65536)-1406
  }
 }
 return cleanDepthPage(dst)
}

// Keep the bearing surface continuous across the 10 m overview and the
// moving detail grid. A platform can sit well above a lower tunnel or seabed.
function seatDepths(values,width,height,x0,z0,step,anchors){
 for(const [ax,ay,az,r,profile] of anchors){
  const arena=profile==='arena',foot=profile==='foot'
  const x=(ax-x0)/step,y=(az-z0)/step
  if(x<0||y<0||x>width-1||y>height-1)continue
  const diff=ay-values[Math.round(y)*width+Math.round(x)]
  if(Math.abs(diff)>220)continue
  const span=(arena?r+14:foot?Math.max(r*2.1,Math.min(45,18+Math.abs(diff)*.42)):r*1.6)/step
  const core=r*(arena?.96:.65)/step
  for(let j=Math.max(0,Math.floor(y-span));j<=Math.min(height-1,y+span);j++)
  for(let i=Math.max(0,Math.floor(x-span));i<=Math.min(width-1,x+span);i++){
   const d=Math.sqrt((i-x)**2+(j-y)**2),p=j*width+i
   if(d>span)continue
   const q=Math.min(1,(span-d)/(span-core))
   const edge=step<10?Math.min(1,Math.min(i,j,width-1-i,height-1-j)*step/55):1
   // The coliseum mesh already contains its sloping shell and arena floor.
   const under=ay-(arena?1.45:foot?.27:1)-values[p]
   const limit=under<0&&!foot&&!arena?58:220
   const reach=Math.max(0,Math.min(1,(limit-Math.abs(under))/(limit*.45)))
   // The inner landing uses the observed building datum even over a deep
   // cavity. Apply the cutoff only on the skirt where it meets a cliff.
   const support=q*q*(3-2*q)
   values[p]+=under*support*(reach+(1-reach)*support)*edge*edge*(3-2*edge)
  }
 }
}

// Pages have a two-sample halo on each side. Reject isolated drops at a
// missing-data boundary BEFORE resampling. Otherwise a single low reading
// contaminates several interpolants that look like genuine cliff faces.
function cleanDepthPage(a){
 const offsets=[-261,-260,-259,-1,1,259,260,261],bad=[]
 for(let j=2;j<258;j++)for(let t=j*260+2;t<j*260+258;t++){
  const z=a[t]
  if(!Number.isFinite(z))continue
  if(Math.abs(a[t+1]-z)<12&&Math.abs(a[t-1]-z)<12&&
     Math.abs(a[t+260]-z)<12&&Math.abs(a[t-260]-z)<12)continue
  let up=0,down=0,empty=0,close=0
  for(const d of offsets){
   const v=a[t+d]
   if(!Number.isFinite(v))empty++
   else if(v>z+18)up++
   else if(v<z-18)down++
   else close++
  }
  // Do not discard a shelf supported on its own side of a cliff.
  if(up>=6||down>=6||empty&&close<2&&(up>=2||down>=2))bad.push(t)
 }
 for(const t of bad)a[t]=NaN
 return a
}

// The map survey can hit a rail or the roof of a mine. A thin elevated
// line can appear as rock columns. Take the lower floor only where the
// native survey confirms it on both sides. Protect broad, level decks and
// lake surfaces over a second, lower stratum.
function depthGuide(src,coverage,u,v,pages,id){
 const floor=new Float32Array(127*127),flat=new Float32Array(floor.length)
 const support=new Float32Array(floor.length),crests=new Map()
 const near=[-1201,-1200,-1199,-1,1,1199,1200,1201]
 const axes=[[1,1],[1200,260],[1199,259],[1201,261]]
 function agreement(z,h){return Math.max(0,Math.min(1,(45-Math.abs(z-h))/35))}
 for(let j=-1;j<=125;j++)for(let i=-1;i<=125;i++){
  const t=(j+1)*127+i+1,p=(v+j)*1200+u+i,z=src[p]
  floor[t]=z
  if(coverage[p]!==255)continue
  let level=0,lower=0,lo=Infinity,hi=-Infinity
  for(const d of near){
   if(coverage[p+d]!==255)continue
   const delta=z-src[p+d]
   if(Math.abs(delta)<.45)level++
   if(delta>45){lower++;lo=Math.min(lo,src[p+d]);hi=Math.max(hi,src[p+d])}
  }
  flat[t]=Math.min(1,Math.max(0,(level-3)/3))
  if(i<0||i>124||j<0||j>124)continue
  const x=Math.round((i+.5)*256/25),y=Math.round((j+.5)*256/25)
  const q=pages.get(id-82+(y>>8)*40+(x>>8))
  if(!q)continue
  const k=((y&255)+2)*260+(x&255)+2,h=q[k]
  if(!Number.isFinite(h))continue
  // Measure agreement at survey vertices, not just at pixels on the
  // interpolated ramp. Both banks of a real cliff can agree with the
  // detailed survey even when the interpolated ramp is far from either.
  support[t]=agreement(z,h)
  if(z<=h+45)continue
  let visible=0
  if(lower>=4)for(const [step,d] of axes){
   if(coverage[p+step]!==255||coverage[p-step]!==255)continue
   const a=src[p+step],b=src[p-step]
   const ridge=z-Math.max(a,b)
   // A thin return above two unequal banks may cross a real slope. The
   // measured altitude can lie anywhere between those banks.
   if(ridge>45&&(Math.abs((a+b)*.5-h)<30||
      ridge>110&&lower>=6&&h>=Math.min(a,b)&&h<=Math.max(a,b))&&
      Math.abs(q[k-d]-h)<12&&Math.abs(q[k+d]-h)<12)visible++
  }
  const consistent=hi-lo<28&&Math.abs((hi+lo)*.5-h)<15
  if(visible>=2||visible&&(lower>=5||consistent)){
   floor[t]=h;support[t]=1
  }else if(near.every(d=>coverage[p+d]===255)){
   crests.set(t,h)
  }
 }
 // Removing a narrow rail can leave one to three disconnected roof hits
 // on a slope. Check the entire cluster against the completed floor. A
 // connection to a wider shelf or a measured high point vetoes the cut.
 const steps=[-128,-127,-126,-1,1,126,127,128],caps=[]
 scan:for(const t of crests.keys()){
  const z=floor[t],group=[t]
  let lo=Infinity,hi=-Infinity
  for(const i of group)for(const d of steps){
   const j=i+d,y=floor[j]
   if(y<z-24){lo=Math.min(lo,y);hi=Math.max(hi,y);continue}
   if(group.includes(j))continue
   // Start only at the highest cell, breaking ties by grid index.
   if(y>z||y===z&&j<t||group.length===3||!crests.has(j))continue scan
   group.push(j)
  }
  if(z-hi<=35)continue
  // A roof straddling two distinct banks must not cut through the
  // upper shelf to a much deeper floor. Keep the whole group together.
  const onShelf=group.some(i=>z-hi<(z-crests.get(i))/3)
  for(const i of group){
   const measured=crests.get(i)
   caps.push([i,onShelf?hi:Math.max(lo,Math.min(hi,measured)),measured])
  }
 }
 // Apply together so scan direction cannot change the result.
 function apply(){
  for(const [t,z,h] of caps){
   floor[t]=z
   support[t]=agreement(z,h)
   crests.delete(t)
  }
  caps.length=0
 }
 apply()
 // Two adjacent returns can have very different altitudes. If trimming
 // the taller one leaves a tip with at most one diagonal contact, cap
 // it at its highest adjoining bank. Never shorten a connected ridge.
 for(const [t,h] of crests){
  const z=floor[t]
  const bank=Math.max(floor[t-1],floor[t+1],floor[t-127],floor[t+127])
  if(z-bank<=45)continue
  let corners=0
  for(const d of [-128,-126,126,128])if(floor[t+d]>=z-45)corners++
  if(corners<2)caps.push([t,Math.max(bank,h),h])
 }
 apply()
 return {floor,flat,support}
}

// Match the 256 intervals of each 250 m page to the atlas grid. At native
// scale an unmeasured sample, a subfloor and a real cliff need different
// treatment. Interpolate only *after* choosing the visible stratum.
function depthHeights(pages,id,src,coverage,u,v){
 const {floor,flat,support}=depthGuide(src,coverage,u,v,pages,id)
 const side=1280,heights=new Float32Array(side*side)
 const tmp=new Float32Array(heights.length),edge=new Uint8Array(heights.length)
 const index=new Int32Array(side),fraction=new Float32Array(side)
 for(let i=0;i<side;i++){
  const q=i*25/256-.5
  index[i]=Math.floor(q);fraction[i]=q-index[i]
 }
 let valid=0
 for(let row=0;row<5;row++)for(let col=0;col<5;col++){
  const page=pages.get(id-82+row*40+col)
  for(let j=row*256;j<(row+1)*256;j++){
   const start=(v+index[j])*1200+u,b=fraction[j],line=((j&255)+2)*260+2
   for(let i=col*256;i<(col+1)*256;i++){
    const cell=start+index[i],a=fraction[i],t=j*side+i
    const p=(index[j]+1)*127+index[i]+1
    const z0=floor[p],z1=floor[p+1],z2=floor[p+127],z3=floor[p+128]
    const bed=((1-a)*z0+a*z1)*(1-b)+((1-a)*z2+a*z3)*b
    tmp[t]=bed
    const h=page?.[line+(i&255)]
    if(!Number.isFinite(h)){heights[t]=bed;continue}
    const terrain=((1-a)*coverage[cell]+a*coverage[cell+1])*(1-b)+
                  ((1-a)*coverage[cell+1200]+a*coverage[cell+1201])*b
    const mask=Math.min(1,Math.max(0,(terrain-138)/117))
    const delta=h-bed
    // The chart includes platforms, while the fine survey can see the
    // floor far below them. A high gradient with two measured banks is
    // different from a large deviation on an otherwise flat plateau.
    // Estimate relief continuously across grid lines. Using just min/max
    // of the four corners changes the acceptance threshold in a single row.
    const relief=a*(1-a)*((1-b)*Math.abs(z0-z1)+b*Math.abs(z2-z3))+
                 b*(1-b)*((1-a)*Math.abs(z0-z2)+a*Math.abs(z1-z3))
    const distance=Math.abs(delta)-Math.min(Math.abs(delta)*.48,relief)
    const level=((1-a)*flat[p]+a*flat[p+1])*(1-b)+((1-a)*flat[p+127]+a*flat[p+128])*b
    const protect=level*Math.max(0,Math.min(1,(Math.abs(delta)-1.5)/5))
    // Across platforms and cut rock the two surveys sometimes describe
    // different floors. Avoid a sharp transition partway up every 10 m
    // cell. Keep small relief and steep cliffs supported by both banks.
    const agree=((1-a)*support[p]+a*support[p+1])*(1-b)+((1-a)*support[p+127]+a*support[p+128])*b
    const mismatch=Math.max(0,distance-9)
    const blend=1/(1+mismatch*mismatch*.002)
    const w=mask*(1-protect)*Math.min(Math.max(0,(89-distance)/54),blend+(1-blend)*agree)
    heights[t]=bed+delta*w*w*(3-2*w)
    edge[t]=10
    if(w>.8)valid++
   }
  }
 }
 // High-resolution data often stops several metres inside the charted
 // ledge. Feather its residual into the base across the last few metres
 // instead of dropping back to the coarse altitude in a single sample.
 // The distance transform spans all pages. Never darken a page seam.
 for(let y=1;y<side;y++)for(let t=y*side+1;t<(y+1)*side;t++)
  edge[t]=Math.min(edge[t],edge[t-1]+1,edge[t-side]+1)
 for(let y=side-2;y>=0;y--)for(let t=(y+1)*side-2;t>=y*side;t--){
  const d=edge[t]=Math.min(edge[t],edge[t+1]+1,edge[t+side]+1)
  if(d>0&&d<10){
   const q=d/10
   heights[t]=tmp[t]+(heights[t]-tmp[t])*q*q*(3-2*q)
  }
 }
 // Preserve contiguous slopes and small relief. On sharp breaks use the
 // surrounding samples to round off single-texel teeth in either direction.
 for(let pass=0;pass<3;pass++){
  const a=pass%2?tmp:heights,out=pass%2?heights:tmp
  // A wider final stencil rounds the tips of unsupported cones. Both
  // flat ground and a continuous ramp have zero second difference.
  const stride=pass===2?2:1,dy=stride*side,margin=pass+stride,start=pass===2?3:.6
  for(let y=margin;y<side-margin;y++)for(let t=y*side+margin;t<(y+1)*side-margin;t++){
   const z=a[t],l=a[t-stride],r=a[t+stride],s=a[t+dy],n=a[t-dy]
   const d=Math.max(Math.abs(l+r-2*z),Math.abs(n+s-2*z))
   // The final pass only affects abrupt ledges, not subtle changes in
   // measured relief or flat water. Use the same margin on all sides.
   if(d<=start){out[t]=z;continue}
   const sum=a[t-dy-stride]+a[t-dy+stride]+a[t+dy-stride]+a[t+dy+stride]
   const blend=Math.min(1,(d-start)/(pass===2?10:5))
   out[t]=z+blend*((sum+2*(l+r+s+n)+z*4)/16-z)
  }
 }
 return {heights:tmp,valid}
}

// Limit the cubic to the segment endpoints so no new pits or peaks appear
// next to a flat lake, an excavation or the foot of a retaining wall.
function depthCubic(a,b,c,d,f){
 const p=b+.5*f*((c-a)+f*((2*a-5*b+4*c-d)+f*(3*(b-c)+d-a)))
 return Math.max(Math.min(b,c),Math.min(Math.max(b,c),p))
}

// Bounds include the shared last vertex of each block. At a grazing angle
// a distant cliff can be on screen while its entire footprint is off screen.
function depthBounds(values,n,factor){
 const span=factor*8,cols=Math.ceil((n-1)/span)
 const bounds=new Float32Array(cols*cols*2)
 for(let row=0;row<cols;row++)for(let col=0;col<cols;col++){
  const end=Math.min(n-1,(row+1)*span),right=Math.min(n-1,(col+1)*span)
  let lo=Infinity,hi=-Infinity
  for(let j=row*span;j<=end;j++){
   const offset=j*n
   for(let i=col*span;i<=right;i++){
    const z=values[offset+i]
    lo=Math.min(lo,z);hi=Math.max(hi,z)
   }
  }
  const i=(row*cols+col)*2
  bounds[i]=lo;bounds[i+1]=hi
 }
 return {span,cols,bounds}
}

function buildDepthPatch({pages,src,coverage,anchors,id}){
 const x=id%40-2,y=Math.floor(id/40)-2,u=100+25*x,v=100+25*y
 const size=124,factor=16,n=size*factor+1,x0=u*10-5995,z0=v*10-4995
 const {heights,valid}=depthHeights(pages,id,src,coverage,u,v)
 const values=new Float32Array(n*n)
 const index=new Int32Array(n),f=new Float32Array(n)
 for(let i=0;i<n;i++){
  const p=(i/factor+.5)*256/25
  index[i]=Math.floor(p);f[i]=p-index[i]
 }
 // Four reusable rows keep the resample bounded even at 0.625 m spacing.
 const rows=Array.from({length:4},()=>new Float32Array(n))
 let last=index[0]-2
 for(let j=0;j<n;j++){
  const row=index[j]
  while(last<row+2){
   const k=++last,line=rows[k&3],p=k*1280
   for(let i=0;i<n;i++){
    const t=p+index[i]
    line[i]=depthCubic(heights[t-1],heights[t],heights[t+1],heights[t+2],f[i])
   }
  }
  const a=rows[(row-1)&3],b=rows[row&3],c=rows[(row+1)&3],d=rows[(row+2)&3]
  const edgeY=Math.min(j,n-1-j)
  const gy=Math.min(size-1,Math.floor(j/factor)),start=(v+gy)*1200+u
  for(let i=0;i<n;i++){
   const z=depthCubic(a[i],b[i],c[i],d[i],f[j])
   const edge=Math.min(i,n-1-i,edgeY)*10/factor
   if(edge>=55){values[j*n+i]=z;continue}
   // The outermost edges reproduce the exact two triangles used outside
   // this window, at every LOD and for both sides of a page crossing.
   const gx=Math.min(size-1,Math.floor(i/factor))
   const ref=triangleSample(src,1200,start+gx,1,1,i/factor-gx,j/factor-gy)
   const w=edge/55
   values[j*n+i]=ref+(z-ref)*w*w*(3-2*w)
  }
 }
 seatDepths(values,n,n,x0,z0,10/factor,anchors)
 return {id,n,size,u,v,values,x0,z0,level:1,factor,valid,...depthBounds(values,n,factor)}
}

if(typeof document==='undefined'){
 const cache=new Map()
 // The reference survey lives for the lifetime of this layer. A camera
 // move only changes the requested patch, not the six-megabyte survey.
 let field
 self.onmessage=async({data:t})=>{
  if(t.src){field=t;return}
  try{
   const pages=new Map(),queue=[]
   for(let j=-2;j<=2;j++)for(let i=-2;i<=2;i++){
    const key=t.id+j*40+i
    if(cache.has(key)){
     const page=cache.get(key);cache.delete(key);cache.set(key,page);pages.set(key,page)
    }else queue.push(key)
   }
   async function loader(){
    while(queue.length){
     const key=queue.pop(),res=await fetch(field.base+'h'+key,{headers:field.headers})
     if(!res.ok)throw Error('No Depths page')
     const page=depthPage(await res.arrayBuffer())
     cache.set(key,page);pages.set(key,page)
    }
   }
   await Promise.all([loader(),loader(),loader(),loader()])
   while(cache.size>42)cache.delete(cache.keys().next().value)
   const patch=buildDepthPatch({...field,id:t.id,pages})
   patch.cached=cache.size
   self.postMessage(patch,[patch.values.buffer,patch.bounds.buffer])
  }catch{self.postMessage(null)}
 }
}
