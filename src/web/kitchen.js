// Pure rules shared by the WebView and offline regression tests. No save writes.
const fieldRules=data=>{
 const idMap=Object.fromEntries([...data.weapons,...data.materials,...data.devices,...data.monsters].map(x=>[x.id,x]))
 const has=(x,t)=>x.tags.includes(t)
 const bad='Item_Cook_O_01',rock='Item_Cook_O_02',elixir='Item_Cook_C_17',fairy='Item_Cook_C_16'
 // Keep game priority. A material cannot fill two different required slots.
 const tokens=new Map(data.materials.map(x=>[x.id,new Set([x.id,...x.tags])]))
 function compile(table){
  return table.map(([id,slots,hp])=>[id,slots.map(s=>new Set(data.materials.filter(x=>s.some(k=>tokens.get(x.id).has(k))).map(x=>x.id))),hp])
 }
 const one=compile(data.single),many=compile(data.recipes)
 function fits(slots,items,i=0,used=0){
  if(i===slots.length)return true
  if(slots.length>items.length)return false
  return items.some((x,j)=>!(used&(1<<j))&&slots[i].has(x.id)&&fits(slots,items,i+1,used|(1<<j)))
 }
 function dish(distinct){
  const row=(distinct.length===1?one:many).find(([,s])=>fits(s,distinct))
  if(row)return row
  const plain=distinct.filter(x=>!has(x,'CookSpice'))
  if(plain.length===1)return one.find(([,s])=>fits(s,plain))||[bad,[],0]
  return [bad,[],0]
 }
 const sum=(list,fn)=>list.reduce((n,x)=>n+fn(x),0)
 function cook(ids){
  if(!ids.length||ids.length>5||ids.some(k=>!idMap[k]?.tags))return null
  const distinct=[...new Set(ids)].map(k=>idMap[k]),all=ids.map(k=>idMap[k])
  let [id,,bonus]=dish(distinct)
  const active=all.filter(x=>x.effect!=='None'),mix=new Set(active.map(x=>x.effect)).size>1
  let effect=mix||id===fairy?'':active[0]?.effect||''
  if(id===elixir&&!effect)id=bad
  const failed=id===bad||id===rock
  if(failed)effect=''
  const [rate,base,max]=data.effects[effect]||[0,0,0]
  const power=sum(active,x=>x.potency)*rate
  let level=effect?Math.min(max,Math.max(1,Math.floor(power+1e-6))):0
  if(['LifeMaxUp','LifeRepair'].includes(effect))level=Math.max(1,Math.round(level/4))
  const spices=distinct.filter(x=>!has(x,'CookEnemy'))
  const seconds=base?Math.min(1800,base*active.length+30*all.length+
    sum(spices,x=>x.seconds)+sum(all,x=>has(x,'CookEnemy')?x.seconds:0)):0
  const hp=id===bad?4:id===rock?1:Math.max(effect?0:1,2*sum(all,x=>x.hp)+sum(spices,x=>x.boost)+bonus)
  const price=failed||id===fairy?2:Math.max(3,Math.floor(sum(all,x=>has(x,'CookLowPrice')?1:(x.price??0))*[0,12,13,14,16,18][ids.length]/10))
  return {id,ids,effect,failed,mix,level,seconds,hp,full:effect==='LifeMaxUp'||hp>120,price,
    cost:sum(all,x=>x.price??0),random:ids.includes('Item_Material_08'),critical:distinct.some(x=>x.crit>=100)}
 }
 // Enumerate target ingredients as bounded multisets. Include monster catalysts,
 // duration boosters and healing sides without enumerating 251^5 combinations.
 function suggest(stock,goal,limit=5,economy=false){
  if(!stock||!goal||!(limit>=1&&limit<=5))return []
  const available=data.materials.filter(x=>stock[x.id]>0&&x.id!=='Item_Material_08')
  const neutral=available.filter(x=>x.effect==='None')
  const best=(rows,score,n)=>rows.slice().sort((a,b)=>score(b)-score(a)||a.price-b.price).slice(0,n)
  const solid=x=>x.tags.some(v=>/^Cook(Meat|Fish|Plant|Fruit|Mushroom|Other)$/.test(v))
  const mains=goal==='heal'?Array.from(new Set([...best(available.filter(solid),x=>x.hp,7),
    ...best(available.filter(x=>solid(x)&&x.hp),x=>x.hp/(x.price||1),3)])):available.filter(x=>x.effect===goal)
  const enemies=neutral.filter(x=>has(x,'CookEnemy'))
  const options=Array.from(new Set([...best(enemies,x=>x.seconds,2),...best(enemies,x=>-x.price,1),
    ...best(neutral.filter(x=>has(x,'CookSpice')||solid(x)),x=>x.seconds,2),
    ...best(neutral.filter(x=>solid(x)&&!has(x,'CookOther')),x=>x.hp,1),
    ...best(neutral.filter(x=>solid(x)&&!has(x,'CookOther')),x=>-x.price,1)]))
  const results=[],used={},path=[]
  function test(){
   const r=cook(path.slice())
   if(!r||r.failed||(goal==='heal'?!r.hp:r.effect!==goal))return
   results.push(r)
  }
  function visit(start){
   if(path.length){
    test()
    if(path.length<limit&&goal!=='heal')for(const x of options){
     if(used[x.id]>=stock[x.id])continue
     const repeats=has(x,'CookEnemy')?Math.min(limit-path.length,stock[x.id]):1
     for(let n=0;n<repeats;n++){path.push(x.id);test()}
     path.length-=repeats
    }
   }
   if(path.length>=limit)return
   for(let i=start;i<mains.length;i++){
    const k=mains[i].id
    if((used[k]||0)>=stock[k])continue
    used[k]=(used[k]||0)+1;path.push(k);visit(i);path.pop();used[k]--
   }
  }
  visit(0)
  const score=r=>goal==='heal'?(r.full?160:r.hp):r.level
  results.sort((a,b)=>score(b)-score(a)||(economy?a.cost-b.cost||a.ids.length-b.ids.length:0)||
   b.seconds-a.seconds||b.hp-a.hp||a.cost-b.cost||a.ids.length-b.ids.length)
  const seen=new Set()
  return results.filter(r=>{
   const key=[r.id,r.level,r.hp,r.seconds,r.ids.length].join('/')
   if(seen.has(key))return false
   seen.add(key);return true
  }).slice(0,10)
 }
 function compatible(w,m){
  return !!w?.kind&&w.kind!=='Arrow'&&m?.fuse!=null&&(w.kind!=='Bow'||!!m.tags)
 }
 function fuse(w,m,condition=false){
  if(!compatible(w,m))return null
  if(w.kind==='Shield')return {guard:w.attack,bash:m.bash}
  const bow=w.kind==='Bow',base=w.attack
  const multiplier=bow?m.arrow??1:w.mul
  const part=Math.floor(m.fuse*multiplier)
  const bonus=w.extra&&(m.traits.includes('Zonau')||m.id.startsWith('SpObj_'))?w.extra:0
  const conditional=w.boosts.find(t=>['WaterDamageUp','HystericalStrength','RicketyDamageUp'].includes(t))
  const factor=conditional&&condition?2:1
  return {base,part,bonus,multiplier,conditional,factor,attack:(base+part+bonus)*factor,shots:w.shots}
 }
 return {idMap,cook,suggest,fuse,compatible}
}
