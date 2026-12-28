// A single high sample beside a pit can turn into a thin spike. Only correct
// outliers isolated on every side. Long ridges and coherent cliffs stay intact.
function repairSpikes(height){
 const near=[-1201,-1200,-1199,-1,1,1199,1200,1201],fix=[]
 for(let y=1;y<999;y++)for(let i=y*1200+1;i<y*1200+1199;i++){
  const z=height[i]
  if(Math.abs(z-height[i-1])<56||Math.abs(z-height[i+1])<56)continue
  let lo=Infinity,hi=-Infinity,total=0
  for(const d of near){
   const v=height[i+d]
   lo=Math.min(lo,v);hi=Math.max(hi,v);total+=v
  }
  if(z>hi+56||z<lo-56)fix.push(i,total/8)
 }
 for(let i=0;i<fix.length;i+=2)height[fix[i]]=fix[i+1]
}

// Sample a regular mesh split along its NE/SW diagonal (same strips as WebGL).
function triangleSample(data,width,i,dx,dy,a,b){
 const l=data[i+dy*width],r=data[i+dx]
 return a+b<=1?(1-a-b)*data[i]+r*a+l*b:
        (a+b-1)*data[i+dx+dy*width]+r*(1-b)+l*(1-a)
}

// The map contains one elevation per column. At Hyrule Castle the upper
// platform replaces the ground sample. Split its measured footprint at the
// gap between the two height bands. Underside and shadow are illustrative.
function castleSurface(values,raw){
 const x0=552,y0=376,width=46,height=44,n=width*height
 const index=i=>(y0+Math.floor(i/width))*1200+x0+i%width
 const top=new Float32Array(n),mask=new Uint8Array(n),floor=new Float32Array(n)
 const adjacent=[-width-1,-width,-width+1,-1,1,width-1,width,width+1]
 let count=0
 for(let i=0;i<n;i++){
  const z=values[index(i)]
  floor[i]=z
  if(z<=165)continue
  if(i%width===0||i%width===width-1||i<width||i>=n-width||z>500)return null
  mask[i]=1;top[i]=z;count++
 }
 // A different height source must never receive a fabricated castle.
 if(count<450||count>1100)return null
 for(let i=width+1;i<n-width-1;i++){
  if(mask[i]||raw[index(i)]!==-32768)continue
  const ring=adjacent.map(d=>top[i+d]).filter(z=>z>0).sort((a,b)=>a-b)
  if(ring.length>=4){mask[i]=1;top[i]=ring[Math.floor(ring.length/2)]}
 }
 // Extend the upper lip half a cell past its last measured point. Solve the
 // hidden ground from boundary heights without copying the overhead colours.
 const inside=[]
 for(let i=0;i<n;i++){
  if(mask[i]){inside.push(i);floor[i]=60;continue}
  let sum=0,weight=0
  for(const d of adjacent)if(mask[i+d]){sum+=top[i+d];weight++}
  if(weight)top[i]=sum/weight
 }
 for(let pass=0;pass<54;pass++){
  for(const i of inside)floor[i]=(floor[i-1]+floor[i+1]+floor[i-width]+floor[i+width])*.25
 }
 for(const i of inside)values[index(i)]=floor[i]
 // Distance to the edge lets the undercroft recede softly into the crater
 // instead of leaving a solid, raised silhouette of the platform below it.
 const depth=mask.slice()
 for(let r=1;r<=12;r++){
  for(const i of inside){
   if(depth[i]===r&&adjacent.every(d=>depth[i+d]>=r))depth[i]++
  }
 }
 for(const i of inside){
  const t=Math.min(1,(depth[i]-.5)/7)
  values[index(i)]-=t*t*(3-2*t)*Math.min(78,floor[i]+4)
 }
 const vertices=[]
 const point=i=>[(x0+i%width)*10+5,(y0+Math.floor(i/width))*10+5,top[i],0]
 function side(p,t){
  // A tapered section below the lip keeps the floating mass visibly separate.
  const [u,v,z]=p
  const rough=Math.sin(u*.153+v*.121)*4+Math.cos(v*.237-u*.051)*3
  const r=[1,.96,.75,.42,0][t]
  const bottom=164+rough
  const dz=[z,Math.max(bottom+9,z-22+rough),bottom+(z-bottom)*.38,
            bottom+(z-bottom)*.13,159][t]
  return [5746+(u-5746)*r,3985+(v-3985)*r,dz,1]
 }
 function triangle(a,b,c){
  const ids=[a,b,c],sum=mask[a]+mask[b]+mask[c]
  if(!sum)return
  if(sum===3){vertices.push(...point(a),...point(b),...point(c));return}
  const face=[],edge=[]
  for(let j=0;j<3;j++){
   const i=ids[j],k=ids[(j+1)%3]
   const p=point(i)
   if(mask[i])face.push(p)
   if(mask[i]!==mask[k]){
    const q=point(k),mid=p.map((v,d)=>(v+q[d])*.5)
    face.push(mid);edge.push(mid)
   }
  }
  for(let j=2;j<face.length;j++)vertices.push(...face[0],...face[j-1],...face[j])
  let u=side(edge[0],0),v=side(edge[1],0)
  for(let j=1;j<=4;j++){
   const l=side(edge[0],j),r=side(edge[1],j)
   vertices.push(...u,...v,...l)
   if(j<4)vertices.push(...l,...r,...v)
   u=l;v=r
  }
 }
 for(let j=0;j<height-1;j++)for(let i=j*width;i<(j+1)*width-1;i++){
  triangle(i,i+1,i+width);triangle(i+1,i+width+1,i+width)
 }
 function roof(u,v){
  u-=x0;v-=y0
  if(u<0||v<0||u>=width-1||v>=height-1)return null
  const x=Math.floor(u),y=Math.floor(v),i=y*width+x
  if(triangleSample(mask,width,i,1,1,u-x,v-y)<.5)return null
  return triangleSample(top,width,i,1,1,u-x,v-y)
 }
 return {x0,y0,width,height,mask,top,roof,depth,vertices:new Float32Array(vertices)}
}
