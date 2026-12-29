// Run with node tests/test_depth_terrain.cjs. The optional whole-world
// sweep is invoked by tests/test_depths.py --audit on the local cache.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict')
const web=path.join(__dirname,'../src/web')
const sources=['ground-builder.js','relief-surface.js','depths.js','depth-builder.js','depth-stream.js','depth-models.js','relief.js']
const code=sources.map(name=>fs.readFileSync(path.join(web,name),'utf8').split('const relief=(()=>')[0]).join('\n')
const {depthPage,cleanDepthPage,buildDepthPatch,depthCubic,triangleSample,reliefField,trimDepthNeedles,depthRockSupported,depthBounds,depthStrips}=
 new Function('document','clamp',code+'\nreturn {depthPage,cleanDepthPage,buildDepthPatch,depthCubic,triangleSample,reliefField,trimDepthNeedles,depthRockSupported,depthBounds,depthStrips}')({},(s,a,b)=>Math.max(a,Math.min(b,s)))

function seam(p,src){
 const {n,factor,size,u,v,values}=p
 let error=0
 function edge(i,j){
  const x=Math.min(size-1,Math.floor(i/factor)),y=Math.min(size-1,Math.floor(j/factor))
  const ref=triangleSample(src,1200,(v+y)*1200+u+x,1,1,i/factor-x,j/factor-y)
  error=Math.max(error,Math.abs(values[j*n+i]-ref))
 }
 for(let i=0;i<n;i++){edge(i,0);edge(i,n-1);edge(0,i);edge(n-1,i)}
 assert(error<.00015,'Detail does not meet its coarse edge')
 return error
}

// Include the top and bottom samples shared by neighbouring strips. A
// cliff may be visible from a low pitch even if its base is off screen.
function testCulling(){
 const n=385,factor=16,p={n,factor,values:new Float32Array(n*n).fill(-600),x0:-120,z0:-120}
 for(let i=0;i<90;i++)p.values[128*n+128+i]=-390
 Object.assign(p,depthBounds(p.values,n,factor))
 for(const pitch of [12,37,90])for(const yaw of [-125,0,45,87])for(const level of [1,2,4,8]){
  p.level=level
  const p1=pitch*Math.PI/180,p2=yaw*Math.PI/180
  const cam={a:Math.sin(p1),b:Math.cos(p1),c:Math.cos(p2),s:Math.sin(p2),anchor:-520,gain:1}
  const view={dx:52,dy:36,x:-3,y:32}
  const strips=[]
  depthStrips(p,cam,view,0,0,n-1,n-1,(x,y,u,v,stride)=>{
   assert.equal(level,stride)
   assert(x<u&&y<v&&x%level===0&&y%level===0&&u%level===0&&v%level===0)
   strips.push([x,y,u,v])
  })
  for(let j=0;j<n;j+=level)for(let i=0;i<n;i+=level){
   const x=i*.625+p.x0-view.x,y=-j*.625-p.z0-view.y,z=p.values[j*n+i]-cam.anchor
   if(Math.abs(cam.c*x-cam.s*y)>view.dx||Math.abs((cam.s*x+cam.c*y)*cam.a+z*cam.b)>view.dy)continue
   assert(strips.some(([l,t,r,b])=>l<=i&&i<=r&&t<=j&&j<=b),'Visible vertex lost')
  }
 }
}

function synthetic(){
 testCulling()
 const data=new Float32Array(260*260).fill(-550),k=77*260+94
 data[k]=-860;data[k+1]=NaN
 for(let i=80;i<100;i++)data.fill(-745,i*260+85,i*260+113)
 cleanDepthPage(data)
 assert(Number.isNaN(data[k]))
 assert.equal(data[82*260+85],-745)
 assert.equal(data[82*260+84],-550)
 assert.throws(()=>depthPage(new ArrayBuffer(12)))
 for(let i=0;i<=100;i++){
  assert.equal(depthCubic(-910,-800,-800,-350,i/100),-800)
  const z=depthCubic(-400,-810,-680,-1000,i/100)
  assert(z>=-810&&z<=-680)
 }

 const src=new Float32Array(1200000).fill(-620)
 const coverage=new Uint8Array(src.length).fill(255)
 const t=1200*550+380
 for(let j=0;j<4;j++)src.fill(-225,t+j*1200,t+j*1200+2)
 src[t+20]=-800;src[t+21]=-798
 src.fill(-360,t+60,t+68)
 trimDepthNeedles(src,coverage)
 assert.equal(src[t+1201],-620)
 assert.equal(src[t+21],-620)
 assert.equal(src[t+63],-360,'Supported ridge lost')
 // Keep a broad, level deck even when the detailed layer sees the seabed.
 const pages=new Map(),id=820
 const lower=new Float32Array(67600).fill(-657)
 for(let j=-2;j<=2;j++)for(let i=-2;i<=2;i++)pages.set(id+j*40+i,lower)
 const p=buildDepthPatch({id,src,coverage,pages,anchors:[]})
 assert.equal(p.n,1985)
 assert.equal(p.factor,16)
 assert.equal(p.values[(p.values.length-1)/2],-620)
 seam(p,src)
 // A freestanding boulder needs terrain contact. Keep rocks embedded
 // sideways in a cliff even when they overhang the ground at the centre.
 const rock={t:[0,0,0,1,0,0,0,1,0,0,0,1],x:20,y:-580,z:0,rock:[8,5,6]}
 const support={valid:()=>true,height:()=>-620}
 assert(!depthRockSupported(rock,support))
 support.height=x=>x<14?-581:-620
 assert(depthRockSupported(rock,support))
 console.log('PASS cutouts, shelves, plateaus, landing edges, rock support and isolated artifacts')
}

function audit(dir){
 const base=fs.readFileSync(path.join(dir,'grid.bin'))
 const catalog=JSON.parse(fs.readFileSync(path.join(dir,'catalog.json')))
 const anchors=catalog[2],field=reliefField(base.buffer.slice(base.byteOffset,base.byteOffset+base.byteLength),true,'audit',true,catalog,true)
 const raw=fs.openSync(path.join(dir,'pages.bin'),'r'),buffer=Buffer.alloc(135200)
 const seen=new Set(),cache=new Map()
 let count=0,vertices=0,impulses=0,worst=0,edge=0,landings=0
 function patch(id){
  const pages=new Map()
  for(let j=-2;j<=2;j++)for(let i=-2;i<=2;i++){
   const key=id+j*40+i
   if(!cache.has(key)){
    assert.equal(fs.readSync(raw,buffer,0,135200,key*135200),135200)
    cache.set(key,depthPage(buffer.buffer))
   }
   pages.set(key,cache.get(key));seen.add(key)
  }
  for(const key of cache.keys())if(!pages.has(key))cache.delete(key)
  return buildDepthPatch({id,pages,src:field.values,coverage:field.coverage,anchors})
 }
 // Assign each world metre to a single window. The overlap keeps every
 // interior measurement away from the skirt, including the final row.
 const xs=[2,6,10,14,18,22,26,30,34,37],ys=[2,6,10,14,18,22,26,29]
 for(const y of ys)for(const x of xs){
  const p=patch(y*40+x),{n,values:a,factor}=p
  edge=Math.max(edge,seam(p,field.values))
  for(let i=0;i<a.length;i++)if(!(a[i]>=-1500&&a[i]<=-120))assert.fail('Invalid depth at '+p.id+' / '+i)
  vertices+=a.length
  const left=x===2?1:x===37?370:120,right=x===37?1239:1119
  const top=y===2?1:y===29?370:120,bottom=y===29?1239:1119
  function sample(x,y){
   const u=x*factor/10,v=y*factor/10
   const i=Math.min(n-2,Math.floor(u)),j=Math.min(n-2,Math.floor(v))
   return triangleSample(a,n,j*n+i,1,1,u-i,v-j)
  }
  for(const [ax,ay,az] of anchors){
   const i=ax-p.x0,j=az-p.z0
   if(i<left||i>=right+1||j<top||j>=bottom+1)continue
   assert(Math.abs(field.height(ax,-az)-ay)<9,'Base datum at '+[ax,az])
   const error=Math.abs(sample(i,j)-ay)
   worst=Math.max(error,worst);landings++
   assert(error<9,'Fine datum at '+[ax,az])
  }
  const line=new Float32Array(1241*3)
  for(let j=top-1;j<=bottom+1;j++){
   const read=j%3*1241
   for(let i=left-1;i<=right+1;i++)line[read+i]=sample(i,j)
   if(j===top-1||j===top)continue
   const last=(j+2)%3*1241
   for(let i=left;i<=right;i++){
    const t=last+i,z=line[t],l=line[t-1],r=line[t+1],n=line[(j+1)%3*1241+i],s=line[read+i]
    count++
    if((z-Math.max(l,r,n,s)>5||Math.min(l,r,n,s)-z>5)&&field.valid(p.x0+i,-p.z0-j+1))impulses++
   }
  }
 }
 fs.closeSync(raw)
 assert.equal(seen.size,1280)
 assert.equal(landings,anchors.length)
 console.log({pages:seen.size,vertices,samples:count,impulses,landings,maxLandingError:worst,maxSeamError:edge})
 assert.equal(impulses,0,'Isolated height changes greater than 5 m at 1 m spacing')
}

synthetic()
if(process.argv[2])audit(process.argv[2])
