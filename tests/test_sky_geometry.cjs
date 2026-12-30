// No game assets needed. Verify stacked surfaces, hits in rotated views
// and the distinction between empty air and a valid landing.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path')
const ctx=vm.createContext({})
for(const file of ['sky.js','sky-builder.js','sky-air.js']){
 vm.runInContext(fs.readFileSync(path.join(__dirname,'..','src','web',file),'utf8'),ctx)
}
const grid=new Int16Array(1200000)
grid[600+500*1200]=4*1400
const field=ctx.skySurvey(grid)
assert.equal(field.cameraHeight(5,-5),1400)
assert.equal(field.height(5,-5,1,975),975)
assert.equal(field.height(5,-5,1,1850),1850)
assert.equal(field.target(500,500,1200),1200)
field.aim(0,0,1050)
assert.equal(field.target(0,0,1200),1050)
const triangle=new Float32Array([-8,0,-8,0,0,8,0,-8,0,0,0,0,8,0,0])
const at=h=>[5,h,5,1,0,0,0,1,0,0,0,1]
const top=ctx.skyRay(5,-5,1300,0,0)
top.mesh(triangle,at(1400))
top.mesh(triangle,at(1100))
assert.equal(top.result().h,1400)
const lower=ctx.skyRay(-95,45,1300,.5,-.25)
lower.mesh(triangle,at(1400))
lower.mesh(triangle,at(1100))
assert.equal(lower.result().h,1100)
assert.equal(lower.result().x,5)
assert.equal(lower.result().y,-5)
assert.equal(ctx.skyRay(100,100,1400,0,0).result(),null)
const p=new Uint16Array(65536)
p.fill(10000)
for(let j=0;j<256;j++){
 p.fill(0,256*j+64,256*j+84)
 p.fill(50000,256*j+180,256*(j+1))
}
const [patch]=ctx.skyTerrain(new Map([[1,p]]),[400,1314,1300,1100])
for(const [start,count] of patch.levels){
 assert(count>1000)
 for(let k=start;k<start+count;k+=3){
  const a=patch.i[k]*7,b=patch.i[k+1]*7,c=patch.i[k+2]*7
  assert.equal(patch.v[a+1],patch.v[b+1])
  assert.equal(patch.v[b+1],patch.v[c+1])
  for(const t of [a,b,c])assert(patch.v[t]<=-568.75||patch.v[t]>=-559)
 }
}
const hit=ctx.skyRay(-584,-350,1500,0,0)
hit.terrain(patch,...patch.levels[0])
assert(hit.result().h>1400)
const clear=ctx.skyRay(-564,-350,1500,0,0)
clear.terrain(patch,...patch.levels[0])
assert.equal(clear.result(),null)
assert.throws(()=>ctx.skyPage(new ArrayBuffer(100)))
// A nonzero terrain sample can be hidden by either material channel.
const page=new Uint8Array(270400)
page.fill(0x88,0,33800)
page.fill(0x77,33800,67600)
page[67600+520]=20
page[135200+523]=128;page[135200+524]=128
page[202800+525]=128;page[202800+526]=128
assert.deepEqual([...ctx.skyPage(page.buffer).slice(0,5)],[5120,0,5120,0,5120])
const thin=new Uint16Array(65536).fill(16384)
for(let row=0;row<256;row++)thin[256*row+66]=0
const [edge]=ctx.skyTerrain(new Map([[137,thin]]),[0,400,0,800])
for(const level of edge.levels){
 const gap=ctx.skyRay(66*2000/4096,-25,600,0,0)
 gap.terrain(edge,...level)
 assert.equal(gap.result(),null)
 const ground=ctx.skyRay(20,-25,600,0,0)
 ground.terrain(edge,...level)
 assert.equal(ground.result().h,600)
}
// Distant and detailed meshes must address exactly the same placement.
const proxy=new Uint32Array(17),coords=new Float32Array(proxy.buffer)
proxy.set([301,0,4,3,3])
coords.set([0,640,0,8,640,0,0,640,8],5)
proxy.set([0,1,2],14)
const zones=[[301,1,0,640,0,8,640,8]]
const [far]=ctx.skyOutlines(proxy.buffer,zones)
const instances=new Float32Array([0,0,640,0,1,0,0,0,1,0,0,0,1])
const [near]=ctx.skyPlacements(instances.buffer,[['test',1,0,0,0,0,8,0,8]],301)
assert.equal(far.entries[0].id,near.uid)
const surface=ctx.skyRay(1,-1,640,0,0)
surface.terrain(far,0,3)
assert.equal(surface.result().h,640)
// Legacy caches still support slices. New caches keep a stable group ID at
// every LOD, even when there are two islands on the same ray.
const legacy=ctx.skyScope(undefined,zones)
assert.equal(legacy.available,false)
assert.equal(legacy.owner(301,0),0)
const catalog={terrain:[1,2],cells:{301:[3]},bounds:[[3,0,630,0,8,650,8]]}
const scope=ctx.skyScope(catalog,zones)
assert.throws(()=>ctx.skyScope({...catalog,cells:{301:[]}},zones))
const [island]=ctx.skyOutlines(proxy.buffer,zones,catalog)
const [piece]=ctx.skyPlacements(instances.buffer,[['test',1,0,0,0,0,8,0,8]],301,scope)
assert.equal(island.entries[0].group,3)
assert.equal(piece.t.owner,3)
const distant=ctx.skyRay(1,-1,640,0,0,scope)
distant.terrain(island,0,3)
assert.equal(distant.owner,3)
scope.set(3,true,600,650)
assert(scope.point(5,-5,640))
assert(!scope.point(5,-5,900)&&!scope.point(65,-5,640))
assert(scope.allows(3,675,25)&&!scope.allows(3,676,25))
assert(!scope.allows(4,640,100))
const sliced=ctx.skyRay(1,-1,640,0,0,scope)
sliced.mesh(triangle,Object.assign(at(870),{owner:3}))
sliced.mesh(triangle,Object.assign(at(649),{owner:4}))
assert.equal(sliced.result(),null)
sliced.mesh(triangle,piece.t)
assert.equal(sliced.owner,3)
assert.equal(sliced.result().h,640)
scope.set()
assert.equal(scope.revision,2)
assert.equal(scope.active,false)
assert(ctx.skyClimate('clear')[0]<ctx.skyClimate('cloudy')[0])
assert(ctx.skyClimate('thunderRain')[2]>0&&ctx.skyClimate('thunderRain')[3]===0)
assert(ctx.skyClimate('blizzard')[2]===0&&ctx.skyClimate('blizzard')[3]>0)
proxy[14]=3
assert.throws(()=>ctx.skyOutlines(proxy.buffer,zones))
proxy[14]=0;proxy[1]=1
assert.throws(()=>ctx.skyOutlines(proxy.buffer,zones))
assert.notEqual(ctx.skyPigment('DgnObj_LargeDungeonWater_A_01','Mt_Rock_LargeDungeonWater_Block')[3],9)
assert.equal(ctx.skyPigment('FldObj_WaterPlane_A_01','Mt_TerraWater_A')[3],9)
console.log('PASS Sky decks, masked terrain, crevices, distant geometry and local instance selection.')
