// Decode only the occupied pages of the floating terrain. Empty samples and
// large vertical steps are real openings. The island meshes supply their walls.
function skyPage(buffer){
 if(buffer.byteLength!==270400)throw Error('Sky page length')
 const src=new Uint8Array(buffer),out=new Uint16Array(256*256)
 for(let row=0;row<256;row++){
  let value=0,base=0,overlay=0
  for(let x=0;x<258;x++){
   const i=(row+2)*260+x,p=i>>1,shift=x%2?0:4
   value=(value+((src[p]>>shift)&15)-8+16*(((src[p+33800]>>shift)&15)-7)+src[i+67600]*256)&65535
   // The two material layers have separate row predictors. Faron uses
   // the second mask even where the first material is painted across air.
   base=(base+src[i+135200])&255
   overlay=(overlay+src[i+202800])&255
   if(x>=2&&!((base|overlay)&128))out[row*256+x-2]=value
  }
 }
 return out
}

function skyTerrain(pages,frame){
 const [ox,oy,oz,scale=1100]=frame,spacing=2000/4096
 const world=(u,v)=>[ox+(u-2048)*spacing,oz+(v-2048)*spacing]
 function sample(u,v){
  if(u<0||u>=4096||v<0||v>=4096)return 0
  const page=pages.get(1+(u>>8)+16*(v>>8)),q=page?.[256*(v&255)+(u&255)]
  return q>=128&&q<=63500?oy+q*scale/65536:0
 }
 const patches=[]
 function patch(number){
  const x0=((number-1)%16)*256,z0=((number-1)>>4)*256
  const points=[],ids=new Int32Array(129*129).fill(-1)
  let low=Infinity,high=-Infinity
  for(let j=0;j<=128;j++)for(let i=0;i<=128;i++){
   const u=x0+2*i,v=z0+2*j,y=sample(u,v)
   if(!y)continue
   // Reject isolated edge interpolation samples before calculating normals.
   const l=sample(u-2,v),r=sample(u+2,v),t=sample(u,v-2),b=sample(u,v+2)
   const left=Math.abs(l-y)<6,right=Math.abs(r-y)<6,top=Math.abs(t-y)<6,bottom=Math.abs(b-y)<6
   if(!(left||right)||!(top||bottom))continue
   const dx=((left?l:y)-(right?r:y))/((left&&right?4:2)*spacing)
   const dz=((top?t:y)-(bottom?b:y))/((top&&bottom?4:2)*spacing)
   const len=Math.hypot(dx,1,dz)
   ids[j*129+i]=points.length/7
   const [x,z]=world(u,v)
   points.push(x,y,z,dx/len,1/len,dz/len,scale===800?-1:0)
   low=Math.min(low,y);high=Math.max(high,y)
  }
  if(!points.length)return
  const indices=[],levels=[]
  for(const step of [1,2,4]){
   const start=indices.length
   const delta=(a,b)=>a<0||b<0?Infinity:Math.abs(points[a*7+1]-points[b*7+1])
   function tri(a,b,c,limit){
    if(Math.max(delta(a,b),delta(b,c),delta(c,a))<limit)indices.push(a,b,c)
   }
   function cell(p,width){
    const a=ids[p],b=ids[p+width],c=ids[p+129*width],d=ids[p+130*width]
    // A coarse quad can have four solid corners and a narrow crevice
    // through its middle. Follow the full-resolution rim in mixed cells.
    if(width>1){
     let occupied=0
     for(let y=0;y<=width;y++)for(let x=0;x<=width;x++)occupied+=ids[p+129*y+x]>=0
     if(!occupied)return
     if(occupied<(width+1)**2||Math.max(delta(a,d),delta(b,c))>=12){
      const half=width/2
      cell(p,half);cell(p+half,half);cell(p+129*half,half);cell(p+130*half,half)
      return
     }
    }
    const limit=Math.min(16,6*width)
    if(delta(a,d)<delta(b,c)){tri(a,c,d,limit);tri(a,d,b,limit)}
    else{tri(a,c,b,limit);tri(b,c,d,limit)}
   }
   for(let j=0;j<128;j+=step)for(let i=0;i<128;i+=step)cell(j*129+i,step)
   levels.push([start,indices.length-start])
  }
  if(!indices.length)return
  const [x,z]=world(x0+128,z0+128)
  patches.push({v:new Float32Array(points),i:new Uint32Array(indices),levels,
   box:[x,(low+high)/2,z,Math.hypot(89,(high-low)/2)]})
 }
 for(const id of pages.keys())patch(id)
 return patches
}

// Each outline has the same (sector, instance) address as its detailed
// replacement. Keep the actual island silhouette until that mesh is drawable.
function skyOutlines(buffer,zones,grouping){
 if(buffer.byteLength%4||buffer.byteLength>32*1024*1024)throw Error('Sky outline size')
 const u=new Uint32Array(buffer),f=new Float32Array(buffer)
 const patches=[]
 let at=0,vertexCount=0,indexCount=0
 for(const [cell,count,x,y,z,X,Y,Z] of zones){
  const entries=[]
  let nv=0,ni=0,prev=-1
  while(at<u.length&&u[at]===cell){
   const row=u[at+1],type=u[at+2],vertices=u[at+3],indices=u[at+4]
   at+=5
   if(row<=prev||row>=count||type<1||type>5||!vertices||!indices||indices%3||
      at+vertices*3+indices>u.length)throw Error('Sky outline')
   entries.push({id:cell*100000+row,group:grouping?.cells[cell][row]||0,type,at,vertices,indices,start:ni})
   nv+=vertices;ni+=indices;at+=vertices*3+indices;prev=row
  }
  if(!entries.length)continue
  vertexCount+=nv;indexCount+=ni
  if(vertexCount>1100000||indexCount>4400000)throw Error('Sky outline budget')
  const v=new Float32Array(7*nv),i=new Uint32Array(ni)
  let offset=0
  for(const part of entries){
   let p=part.at
   for(let n=0;n<part.vertices;n++){
    const a=7*(n+offset),x=f[p++],y=f[p++],z=f[p++]
    if(!(Math.abs(x)<6000&&Math.abs(y)<5000&&Math.abs(z)<5000))throw Error('Sky point')
    v[a]=x;v[a+1]=y;v[a+2]=z;v[a+4]=1;v[a+6]=part.type
   }
   for(let n=0;n<part.indices;n++){
    if(u[p]>=part.vertices)throw Error('Sky face')
    i[part.start+n]=offset+u[p++]
   }
   offset+=part.vertices
  }
  patches.push({v,i,entries,box:[(x+X)/2,(y+Y)/2,(z+Z)/2,Math.hypot(X-x,Y-y,Z-z)/2+2]})
 }
 if(!patches.length||at!==u.length)throw Error('Unmapped Sky outline')
 return patches
}

if(typeof self!=='undefined'&&typeof document==='undefined')self.onmessage=async({data})=>{
 try{
  const {base,headers,frames,ids,zones,grouping}=data
  if(!Array.isArray(ids)||ids.length>512||new Set(ids).size!==ids.length||
     ids.some(i=>!Number.isInteger(i)||i<1||i>512))throw Error('Sky catalog')
  const pages=[new Map(),new Map()]
  async function read(key){
   const r=await fetch(base+key,{headers})
   if(!r.ok)throw Error('Sky page')
   return r.arrayBuffer()
  }
  const [survey,shapes]=await Promise.all([read('h0'),read('c0')])
  const overview=new Int16Array(survey)
  if(overview.length!==1200000)throw Error('Sky survey')
  let next=0
  async function load(){
   while(next<ids.length){
    const id=ids[next++]
    pages[(id-1)>>8].set(1+((id-1)&255),skyPage(await read('h'+id)))
   }
  }
  await Promise.all(Array.from({length:5},load))
  const patches=skyOutlines(shapes,zones,grouping)
  for(let i=0;i<frames.length;i++){
   const surface=skyTerrain(pages[i],frames[i])
   if(!surface.length)throw Error('Missing terrain')
   // Thunderhead Isles and Dragonhead Island share a single elevation
   // raster. Assign disconnected decks to their own architectural scene.
   for(const patch of surface){
    const primary=grouping?.terrain[i]||0
    patch.group=primary
    if(!grouping||i===0){patches.push(patch);continue}
    const [x,y,z,r]=patch.box
    const bands=grouping.bounds.filter(([g,u,v,w,U,V,W])=>g!==primary&&
     x+r>=u-8&&x-r<=U+8&&z+r>=w-8&&z-r<=W+8&&y+r>=v-5&&y-r<=V+5)
    if(!bands.length){patches.push(patch);continue}
    const parts=new Map()
    for(const [level,[start,count]] of patch.levels.entries()){
     for(let j=start;j<start+count;j+=3){
      const k=patch.i[j]*7,X=patch.v[k],Y=patch.v[k+1],Z=patch.v[k+2]
      const other=bands.find(([,u,v,w,U,V,W])=>X>=u-8&&X<=U+8&&Z>=w-8&&Z<=W+8&&Y>=v-5&&Y<=V+5)
      const group=other?.[0]||primary
      if(!parts.has(group))parts.set(group,[[],[],[]])
      parts.get(group)[level].push(patch.i[j],patch.i[j+1],patch.i[j+2])
     }
    }
    if(parts.size===1){
     patch.group=parts.keys().next().value
     patches.push(patch);continue
    }
    for(const [group,tiers] of parts){
     let offset=0
     const levels=tiers.map(t=>{const base=offset;offset+=t.length;return [base,t.length]})
     patches.push({v:patch.v.slice(),i:new Uint32Array(tiers.flat()),levels,box:patch.box,group})
    }
   }
  }
  self.postMessage({patches,overview},[overview.buffer,...patches.flatMap(p=>[p.v.buffer,p.i.buffer])])
 }catch{self.postMessage(null)}
}
