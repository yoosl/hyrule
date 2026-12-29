// Field guide: all selections live in memory. Collection and stock are derived
// exclusively from the current Workshop snapshot, including manual slot changes.
const handbook=(()=>{
 const data=read('guideData'),rules=fieldRules(data),db=rules.idMap
 const t=(zh,en,ja)=>languageUI.locale==='en'?en:languageUI.locale==='ja'?(ja||languageUI.japanese(zh)):zh
 const word=a=>a?t(...a):''
 const label=x=>t(x.zh,x.en,x.ja)+(x.pristine?t(' ✦ 无锈',' ✦ Pristine'):'')
 const groups=['weapons','monsters','materials','cook','suggest','fuse']
 const titles=[['武器图鉴','Weapons'],['怪物图鉴','Monsters'],['材料百科','Materials'],['料理模拟','Cooking pot'],['料理推荐','Meal ideas'],['余料建造','Fuse']]
 const kinds={SmallSword:['单手武器','One-handed'],LargeSword:['双手武器','Two-handed'],Spear:['长枪','Spears'],Bow:['弓','Bows'],Shield:['盾牌','Shields'],Arrow:['箭','Arrows']}
 const effects={
 heal:['回复心心','Healing'],None:['无附加效果','No effect'],AttackUp:['攻击提升','Attack up'],DefenseUp:['防御提升','Defense up'],
 LifeMaxUp:['额外心心','Extra hearts'],LifeRepair:['修复瘴气损伤','Gloom recovery'],StaminaRecover:['精力回复','Stamina recovery'],ExStaminaMaxUp:['额外精力','Extra stamina'],
 ResistHot:['耐热','Heat resistance'],ResistCold:['耐寒','Cold resistance'],ResistElectric:['电麻防护','Shock resistance'],ResistBurn:['耐火','Flame guard'],
 AllSpeed:['移动速度提升','Speed up'],QuietnessUp:['安静性提升','Stealth up'],LightEmission:['发光','Glow'],NotSlippy:['防滑','Slip resistance'],
 SwimSpeedUp:['游泳加速','Swim speed'],AttackUpCold:['低温时冷气攻击','Cold weather attack'],AttackUpHot:['高温时火焰攻击','Hot weather attack'],
 AttackUpThunderstorm:['雷雨时电击攻击','Stormy weather attack'],MiasmaGuard:['瘴气防护','Gloom resistance']
 }
 const features={
 WaterDamageUp:['沾水时攻击翻倍','Double when wet'],ZonauDamageUp:['左纳乌组合强化','Zonai synergy'],AttachmentDamageUp:['余料攻击翻倍','Double Fuse power'],
 HystericalStrength:['只剩一颗心或更少时翻倍','Double at one heart or less'],RicketyDamageUp:['即将损坏时翻倍','Double near breaking'],
 RushDamageUp:['突击强化','Improved Flurry Rush'],AttackUpByLife:['随心心数量变化','Scales with hearts'],Reuse:['可重复使用','Reusable'],
 StealthAttackUp:['偷袭强化','Improved sneakstrike'],MasterSword:['对瘴气时会觉醒','Awakens near gloom'],CreateWind:['起风','Wind burst'],
 ShatterLevelUp:['破岩强化','Improved demolition'],ChargeSpeedUp:['快速蓄力','Quick charge'],Miasma:['瘴气侵蚀','Gloom toll'],Boomerang:['回旋','Returns'],
 Bone:['骨制','Bone'],BatteryUser:['耗电','Uses energy'],HighDurability:['高耐久','High durability'],DecreaseChargeAttackStamina:['蓄力省力','Efficient charged attack'],
 ZonauEnergyEfficiencyUp:['节约能源','Energy efficient'],Torch:['火把','Torch'],Katana:['居合斩','Wind razor'],DefeatMiasma:['破瘴','Anti-gloom'],
 ChemicalAttackFire:['火焰攻击','Fire'],ChemicalAttackIce:['冰冻攻击','Ice'],ChemicalAttackElectric:['电击','Shock'],ChemicalExplosionFire:['火焰爆发','Fire burst'],
 ChemicalExplosionElectric:['电击爆发','Electric burst'],ChemicalExplosionIce:['寒气爆发','Ice burst'],ChemicalExplosionWater:['水花','Splash'],
 ChemicalExplosionBomb:['爆炸','Explosion'],ChemicalExplosionLight:['闪光','Flash'],ChemicalFireInf:['火属性','Fire element'],ChemicalIceInf:['冰属性','Ice element'],
 ChemicalElectricInf:['雷属性','Electric element'],Rod:['宝石魔法','Gem magic'],Warm:['保暖','Warming'],Cold:['降温','Cooling'],Homing:['追踪','Homing'],
 LongThrow:['远射','Long range'],ShieldSurfingSpring:['盾滑弹跳','Shield bounce'],ShatterWeaponLv3:['强力破岩','Heavy demolition'],ShatterWeaponLv2:['碎岩','Rock breaker'],
 ShatterWeapon:['碎石','Stone breaker'],PowHammer:['锤击','Hammer'],LifeHeal:['攻击回血','Life steal'],TreeCutter:['伐木','Woodcutting'],ConfuseEffect:['混乱','Confusion'],
 AtExpandExLarge:['延长攻击距离','Long reach'],Fan:['扇风','Gust'],AncientWeapon:['古代之力','Ancient power'],Zonau:['左纳乌素材','Zonai part'],
 GuardJustEnhance:['盾反强化','Improved parry'],BalloonFloat:['浮力','Buoyancy'],Beehive:['蜂群','Bees'],GuardEnhance:['防护强化','Guard boost']
 }
 const classes={boss:['首领与大型怪物','Bosses & large enemies'],dragon:['龙','Dragons'],zonai:['左纳乌魔像','Constructs'],yiga:['依盖队','Yiga'],undead:['骷髅','Stal enemies'],wild:['其他生物与怪物','Other creatures']}
 const monster=x=>/Dragon_/.test(x.id)?'dragon':/DungeonBoss|Ganondorf|PhantomGanon|Giant_|Drake_|Mogurudo|^Enemy_Golem_(?!Little)|BlockMaster|Lynel|MiddleBoss|Sandworm|Assassin_Senior/.test(x.id)?'boss':/Assassin/.test(x.id)?'yiga':/Zonau|CDungeon/.test(x.id)?'zonai':/Bone/.test(x.id)?'undead':'wild'
 const sources={chest:['宝箱','Chest'],shrine:['神庙宝箱入口','Shrine chest entrance'],field:['野外拾取','Field pickup'],wild:['出没位置','Habitat'],wield:['携带者','Carried by enemies'],
 ghost:['地底武器候选','Depths weapon pool'],scale:['等级变化参考','Scaled encounter'],rail:['飞行路线参考','Flight path'],training:['训练神庙入口','Training shrine'],
 gloom:['瘴气之手线索','Gloom Spawn clue'],hunt:['击败怪物线索','Enemy loot clue'],region:['区域线索','Regional clue'],exchange:['兑换参考','Exchange'],shop:['杂货店参考','General store']}
 const cookTypes={CookFruit:['水果','Fruit'],CookFish:['鱼贝','Seafood'],CookMeat:['肉类','Meat'],CookPlant:['植物','Plants'],CookMushroom:['蘑菇','Mushrooms'],CookSpice:['调味料','Seasoning'],CookInsect:['药用生物','Critters'],CookEnemy:['怪物材料','Monster parts'],CookOre:['矿石','Ore'],misc:['其他材料','Other materials']}
 const type=x=>x.kind||x.loot&&monster(x)||x.tags?.find(k=>cookTypes[k])||(x.tags?'misc':'device')
 const category=x=>word(kinds[type(x)]||classes[type(x)]||cookTypes[type(x)]||['左纳乌装置','Zonai devices'])
 const tags=(x,part=false)=>[...new Set([...(part?x.traits:x.boosts||x.traits||[]).map(k=>word(features[k])),x.id==='SmokeFruit'?t('烟雾隐蔽','Smoke cloud'):''].filter(Boolean))]
 const fmtTime=s=>Math.floor(s/60)+':'+String(s%60).padStart(2,'0')
 const hearts=n=>(Math.floor(n/4)||'')+['','¼','½','¾'][n%4]||'0'
 const album=x=>forge.bag?.album?.[x.id]
 function count(x){
  if(x.tags)return ownedMaterial(x.zh)
  if(!x.kind)return null
  const row=forge.bag?.equipment?.[({Bow:'bow',Shield:'shield',Arrow:'arrow'})[x.kind]||'melee']
  return row?row[x.id]||0:null
 }
 const albumLabel=x=>[t('未登记','Missing'),t('已拍摄','Photo'),t('已购买','Purchased')][album(x)]||t('未读取','Unknown')
 const state={tab:'weapons',selected:{weapons:'Weapon_Sword_106',monsters:'Enemy_Bokoblin_Junior',materials:'Item_Fruit_A'},query:{},filter:{},
  gate:{},pot:[],goal:'AttackUp',max:5,budget:false,manual:{},demo:false,part:false,base:'Weapon_Sword_106',addon:'Item_Enemy_77',condition:false}
 const getGroup=x=>x.kind?'weapons':x.loot?'monsters':'materials'
 const key=()=>state.tab==='fuse'?(state.part?'part':'base'):state.tab
 const pic=(x,c='')=>`<img class="hbPic ${c}" loading="lazy" alt="" src="/guide/${x.id||x}.webp">`
 const options=(rows,current)=>Object.entries(rows).map(([v,n])=>`<option value="${esc(v)}" ${v===current?'selected':''}>${esc(word(n))}</option>`).join('')
 const select=(id,rows,current,label)=>`<select id="${id}" aria-label="${label}">${options(rows,current)}</select>`
 const btn=(a,v,html,c='',extra='')=>`<button class="${c}" data-b="${a}" data-bv="${esc(v)}" ${extra}>${html}</button>`
 const active=y=>'aria-pressed="'+!!y+'"'
 const note=v=>'<div class="hbNote">'+v+'</div>'
 const title=v=>'<h3>'+v+'</h3>'
 const chips=labels=>'<div class="hbChips">'+labels.map(k=>'<span>'+esc(k)+'</span>').join('')+'</div>'
 const stats=rows=>'<div class="hbStats">'+rows.filter(x=>x&&x[1]!=null).map(([k,v])=>'<div><small>'+k+'</small><b>'+esc(v)+'</b></div>').join('')+'</div>'
 const link=x=>btn('jump',x.id,pic(x)+esc(label(x))+(count(x)!=null?' ×'+count(x):''),'hbLink')
 const empty=text=>'<div class="hbEmpty">'+text+'</div>'
 const pageKey=()=>groups.indexOf(state.tab)
 const allStock=()=>state.demo?state.manual:forge.bag?.stock==null?null:Object.fromEntries(data.materials.map(x=>[x.id,count(x)]))
 const effectList=Object.fromEntries(Object.entries(effects).filter(([k])=>k!=='None'))
 function shell(){
  return `<div class="hbTabs">${groups.map((k,i)=>btn('tab',k,word(titles[i]),'',active(k===state.tab))).join('')}</div>
  <div class="hbGrid"><div class="hbPicker"><div id="hbControls"></div><div id="hbCount"></div><div id="hbList"></div></div>
  <div id="hbDetail"></div></div>`
 }
 function controls(){
  const k=key(),s=state,isStock=k==='suggest',isBook=pageKey()<3
  const filters=k==='weapons'||k==='base'?{...kinds}:k==='monsters'?classes:k==='part'?{...cookTypes,equipment:['装备','Equipment'],device:['左纳乌装置','Devices']}:{...cookTypes}
  if(k==='base')delete filters.Arrow
  const gates={'':['全部状态','Any status']}
  if(isBook)Object.assign(gates,{known:['已登记','Registered'],missing:['未登记','Missing']})
  if(k!=='monsters')gates.have=['已持有','In inventory']
  if(k==='weapons')gates.pristine=['无锈','Pristine']
  if(['materials','cook','suggest'].includes(k))Object.assign(gates,Object.fromEntries(Object.entries(effects).filter(([k])=>k!=='heal')))
  const placeholder=t('搜索名称、效果、编号…','Name, effect or ID…')
  return (isStock?select('hbSource',{'save':['存档背包 · 只读','Save inventory · read only'],manual:['手动试算 · 临时','Manual inventory · temporary']},s.demo?'manual':'save',t('库存来源','Inventory source')):'')+
   (k==='base'||k==='part'?'<div class="hbToggle">'+btn('side','base',t('选基础装备','Choose base'),'',active(!s.part))+btn('side','part',t('选余料','Choose part'),'',active(s.part))+'</div>':'')+
   `<input id="hbSearch" type="search" value="${esc(s.query[k])}" placeholder="${placeholder}" aria-label="${placeholder}" autocomplete="off">
    <div class="hbToggle">${select('hbFilter',{'':['全部类型','All types'],...filters},s.filter[k]||'',t('类型','Type'))}
    ${select('hbGate',gates,s.gate[k]||'',t('筛选','Filter'))}</div>`
 }
 const searches=new Map()
 function matches(x,q){
  if(!q)return true
  if(!searches.has(x.id))searches.set(x.id,norm(searchNames([x.zh,x.en,x.ja,x.id,x.kind,x.pristine?'无锈 pristine':'',...(x.zones||[]).flat(),...(x.loot||[]).map(v=>db[v]?.zh+db[v]?.en),
   ...(effects[x.effect]||[]),...(x.boosts||x.traits||[]).flatMap(b=>features[b]||[])].join(' '))))
  return searches.get(x.id).includes(q)
 }
 function list(reset=false){
  const s=state,k=key(),q=norm(s.query[k]),gate=s.gate[k],filter=s.filter[k],stock=allStock()
  const rows=k==='base'?data.weapons.filter(x=>x.kind!=='Arrow'):k==='part'?[...data.materials,...data.devices,...data.weapons].filter(m=>rules.compatible(db[s.base],m)):data[k]||data.materials
  const amount=x=>k==='suggest'||k==='cook'?stock?.[x.id]:count(x)
  const valid=x=>matches(x,q)&&(!filter||filter===(k==='part'&&x.kind?'equipment':type(x)))&&(!gate||
    (gate==='have'?amount(x)>0:gate==='known'?album(x)>0:gate==='missing'?album(x)===0:gate==='pristine'?x.pristine:x.effect===gate))
  const dataRows=rows.filter(valid)
  const book=pageKey()<3,chosen=book?s.selected[k]:s[k],el=$('hbList'),y=reset?0:el.scrollTop
  if(book&&dataRows.length&&!dataRows.some(x=>x.id===chosen))s.selected[k]=dataRows[0].id
  let suffix=''
  if(book){
   const total=rows.filter(x=>x.photo)
   suffix=total.some(x=>album(x)!=null)?t('图鉴登记 ','Registered ')+total.filter(x=>album(x)>0).length+' / '+total.length:t('图鉴未读取','No album data')
  }else if(k==='suggest'&&s.demo)suffix=btn('emptyStock','',t('清空试算','Reset quantities'),'hbSmall')
  $('hbCount').innerHTML='<span>'+dataRows.length+' / '+rows.length+'</span><span>'+suffix+'</span>'
  el.innerHTML=dataRows.map(x=>{
   const qty=amount(x),num=qty==null?'':(s.demo&&k==='cook'?t('手填 ','Manual '):t('持有 ','Held '))+qty
   const sub=k==='part'?'+'+x.fuse+' '+t('余料','Fuse'):x.kind?category(x)+(x.attack!=null?' · '+x.attack+(x.shots>1?' ×'+x.shots:''):''):x.loot?category(x):word(effects[x.effect==='None'?'':x.effect])||category(x)
   const body=pic(x)+`<span><b>${esc(label(x))}</b><small>${esc(sub)}</small></span>`
   if(k==='suggest'&&s.demo)return `<label class="hbRow">${body}<input aria-label="${esc(label(x))}" type="number" min="0" max="999" step="1" data-qty="${x.id}" value="${qty||0}"></label>`
   return btn('row',x.id,body+'<small>'+[book&&album(x)>0?albumLabel(x):'',num,k==='cook'?'＋':''].filter(Boolean).join('<br>')+'</small>','hbRow',active((book?s.selected[k]:chosen)===x.id)+(k==='cook'&&s.pot.length===5?' disabled':''))
  }).join('')||empty(t('没有匹配项，请调整筛选条件。','No matches. Try a different filter.'))
  el.scrollTop=y
  if(reset&&book)el.querySelector('[aria-pressed=true]')?.scrollIntoView({block:'center'})
  if(book)detail(reset,!dataRows.length)
 }

 function mapIntro(x){
  const points=data.sites[x.id]||[],types=[...new Set(points.map(p=>p[4]))]
  const notes=[]
  if(types.includes('ghost')&&!['Weapon_Sword_001','Weapon_Lsword_001','Weapon_Spear_001'].includes(x.id)){
   const broken=forge.bag?.broken?.[x.id]
   notes.push(t('先用坏对应的腐朽武器，再到地底同类士兵石冢寻找。武器池随机。','Break the decayed version first, then check matching soldier cairns in the Depths. The weapon pool is random.'))
   if(broken!=null)notes.push(t('对应武器损坏记录 ','Break count ')+broken)
  }
  if(types.includes('ghost')&&!notes.length)notes.push(t('地底士兵石冢的武器随机出现。','Weapons at soldier cairns in the Depths are random.'))
  if(types.includes('shrine'))notes.push(t('神庙内宝箱标在入口。','Shrine chests use the entrance location.'))
  if(types.includes('region')||types.includes('exchange')||types.includes('shop'))notes.push(t('区域、商店和兑换点仅供参考，请确认任务进度及库存。','Regional clues, shops and exchanges depend on quests and stock.'))
  if(types.includes('rail'))notes.push(t('路线点仅表示飞行路径。','Route markers indicate the flight path only.'))
  if(types.some(k=>['scale','wield','wild','hunt','gloom'].includes(k)))notes.push(t('等级、携带装备和出现条件会随进度变化。','Levels, equipment and spawns may change with progress.'))
  return notes.join(' ')
 }
 function sites(x){
  const info=mapIntro(x)
  return (data.sites[x.id]||[]).map(([i,east,north,h,k,rule],n)=>{
   const box=k==='chest'||k==='shrine',state=box?pointStatus({rule}):null
   const source=word(sources[k]),prefix=box?(state===true?t('已开箱','Opened'):state===false?t('未开箱','Unopened'):t('开箱状态未知','Chest status unknown')):''
   return {id:'s'+n,l:planes[i],x:east,y:north,h,rule,forage:true,near:'',name:label(x)+(prefix?' · '+prefix:''),
    info:[source,prefix,info].filter(Boolean).join(' · '),t:{id:'material',symbol:box?'chest':x.kind?'pin':'swords',
     color:state===true?'#9baea8':box?'#f5d78f':x.kind?'#8aebce':'#ffb59e',label:source,verb:'开箱'}}
  })
 }
 function siteHeading(x){
  return '<div class="forgeTitle" translate="no"><h3>'+esc(label(x))+'</h3><button id="hbReturn">'+t('返回百科','Back to guide')+'</button></div>'+
    '<p class="forgeNote" translate="no">'+esc(mapIntro(x))+'</p>'
 }
 function locations(x){
  const regions=(x.zones||[]).map(word).filter(Boolean)
  const marks=data.sites[x.id]||[],nums={}
  for(const p of marks)nums[p[4]]=(nums[p[4]]||0)+1
  const points=Object.entries(nums).map(([k,n])=>word(sources[k])+' · '+n)
  return title(t('分布与获取','Locations & sources'))+chips([...regions,...points])+
   note(mapIntro(x))+btn('map',x.id,ico('map')+t('在地图上查看','Show on map')+(marks.length?' · '+marks.length:''),'hbPrimary')
 }
 function upgradeUses(x){
  const row=calculateForge().rows.find(r=>r.name===x.zh),out=[]
  for(const [id,profiles] of Object.entries(gearBook)){
   const a=byId.get(id),style=profiles[shelfStyle()]?shelfStyle():profiles.zgw?'zgw':'base'
   if(!a||!profiles[style])continue
   const parts=[]
   profiles[style].levels.forEach((level,i)=>{
    const need=level.items.find(([k])=>k===x.zh)
    if(need)parts.push((i+1)+'★ ×'+need[1])
   })
   if(parts.length)out.push(btn('gear',id,'<span>'+esc(languageUI.text(displayGear(a,style).name))+'</span><small>'+parts.join('　')+'</small>','hbUse'))
  }
  return title(t('防具强化需求','Armor upgrades')+' · '+out.length)+
   (row?note(t('当前计划需要 ','Plan requires ')+row.need+(row.missing!=null?t(' · 还缺 ',' · Short by ')+row.missing:'')):'')+
   (out.join('')||note(t('没有对应的防具强化配方。','No matching armor upgrades.')))
 }
 function about(x){
  const mat=x.tags,food=mat&&word(effects[x.effect]),rows=[]
  if(x.kind)rows.push([x.kind==='Shield'?t('防御力','Guard'):t('攻击力','Power'),x.attack],[t('耐久','Durability'),x.life],x.shots>1&&[t('每次发射','Shots'),x.shots])
  if(x.loot)rows.push([t('基础体力','Base HP'),x.life||null])
  if(mat)rows.push([t('出售价格','Sell price'),x.price==null?t('不可出售','Not for sale'):x.price+t(' 卢比',' rupees')],[t('原料回复','Raw healing'),hearts(x.hp)+' ♥'])
  if(!x.loot)rows.push([t('背包持有','Inventory'),count(x)??'—'])
  if(x.photo)rows.push([t('图鉴','Compendium'),albumLabel(x)])
  let html=`<div class="hbHero">${pic(x,'hbBig')}<div><small>${category(x)}</small><h2>${esc(label(x))}</h2><small>${x.id}</small></div></div>`+
    stats(rows)+chips(tags(x))+'<p>'+esc(word(x.desc))+'</p>'
  if(x.kind&&x.kind!=='Arrow')html+=btn('fuseBase',x.id,ico('enhance')+t('试装余料','Test a Fuse combination'),'hbAction')
  if(mat){
   html+=title(t('材料用途','Uses'))+stats([[t('料理效果','Cooking effect'),food],[t('效果点数','Potency'),x.potency||null],[t('加时','Added time'),x.seconds?fmtTime(x.seconds):null],[t('余料攻击','Fuse power'),x.fuse],[t('附箭加成','Arrow bonus'),x.fuse!=null?'+'+Math.floor(x.fuse*x.arrow):null]])
   html+='<div class="hbFlex">'+btn('add',x.id,t('放入锅中','Add to pot'),'hbAction',state.pot.length>=5?'disabled':'')+
    btn('tab','cook',t('查看锅中食材','View pot')+' '+state.pot.length+'/5','hbAction')+
    (x.fuse!=null?btn('fusePart',x.id,t('试作余料','Test as attachment'),'hbAction'):'')+'</div>'
   const drops=data.monsters.filter(m=>m.loot.includes(x.id))
   if(drops.length)html+=title(t('相关怪物','Dropped by'))+'<div class="hbFlex">'+drops.map(link).join('')+'</div>'
  }
  if(x.loot){
   const drops=x.loot.map(id=>db[id]).filter(Boolean)
   html+=title(t('可能获得的物品','Possible drops'))+'<div class="hbFlex">'+drops.map(link).join('')+chips(x.other.map(word))+'</div>'+
    note(drops.length||x.other.length?t('数字为当前背包数量。实际掉落依条件而定。','Quantities show current inventory. Drops vary.'):t('图鉴未列出固定掉落。','No regular drops listed in the compendium.'))
   if(x.carried.length)html+='<details class="hbHeld"><summary>'+t('可能携带的装备和余料','Possible equipment and attachments')+' · '+x.carried.length+'</summary>'+
    note(t('根据地图中的初始配置整理，同一怪物的不同个体可能携带不同装备。','Based on initial map placements. Individual loadouts vary.'))+
    '<div class="hbFlex">'+x.carried.map(k=>link(db[k])).join('')+'</div></details>'
  }
  return html+locations(x)+(mat?upgradeUses(x):'')
 }
 function power(r){
  if(!r.effect)return t('无附加效果','No effect')
  const unit=({LifeRepair:' ♥',LifeMaxUp:' ♥',StaminaRecover:'/5 '+t('圈','wheel'),ExStaminaMaxUp:'/10 '+t('圈','wheel')})[r.effect]
  return word(effects[r.effect])+' '+(unit?r.level+unit:t('等级 ','Lv. ')+r.level)+(r.seconds?' · '+fmtTime(r.seconds):'')
 }
 function servings(ids){
  return [...new Set(ids)].map(k=>label(db[k])+' ×'+ids.filter(i=>i===k).length).join(' · ')
 }
 function cooked(r){
  const icon=r.id==='Item_Cook_C_17'?r.id+'_'+r.effect:r.id
  return `<div class="hbHero">${pic(icon,'hbBig')}<div><small>${t('常规烹饪预测','Standard result')}</small>
    <h2>${esc(word(data.dishes[r.id]))}</h2><strong>${power(r)}</strong></div></div>`+
    stats([[t('回复','Healing'),r.full?t('完全回复','Full'):hearts(r.hp)+' ♥'],[t('预计售价','Est. sale'),r.price+t(' 卢比',' rupees')],[t('原料价值','Ingredients'),r.cost+t(' 卢比',' rupees')]])+
    (r.mix?note(t('不同增益相互抵消。','Different effects cancel out.')):'')+
    (r.failed?note(t('配方不成立。药需要药用生物和怪物材料，食物应避开药材和矿石。','Invalid recipe. Pair critters with monster parts for elixirs. Keep them and ores out of meals.')):'')+
    (r.random?note(t('含怪物精华，结果随机变化。','Monster Extract randomizes the result.')):'')+
    (r.critical?note(t('含大成功素材，实际增益可能更高。','A critical ingredient can improve this result.')):'')
 }
 function pot(){
  const ids=state.pot,r=rules.cook(ids),stock=allStock()
  const missing=stock?[...new Set(ids)].filter(k=>ids.filter(id=>id===k).length>(stock[k]||0)):[]
  return '<div class="hbBetween">'+title(t('料理锅','Cooking pot')+' · '+ids.length+' / 5')+btn('clear','',t('清空','Clear'),'hbAction')+'</div>'+
    '<div class="hbSlots">'+Array.from({length:5},(_,i)=>ids[i]?btn('remove',i,pic(db[ids[i]])+'<small>'+esc(label(db[ids[i]]))+'</small><i>×</i>','',`title="${t('移除','Remove')} ${esc(label(db[ids[i]]))}"`):'<div>＋</div>').join('')+'</div>'+
    note(t('点左侧食材加入，可重复添加。点锅中食材移除。','Choose ingredients on the left. Repeats are allowed. Select a slot to remove it.'))+
    (state.demo?note(t('数量来自手动试算。','Quantities use manual inventory.')):'')+
    (missing.length?note(t('库存不足，仍可模拟 · ','Simulation only, short of ')+esc(missing.map(k=>label(db[k])).join(' · '))):'')+
    (r?cooked(r):empty(t('选择一至五份食材，查看料理或药的效果。','Choose one to five ingredients to preview a meal or elixir.')))+
    note(t('仅供试算，不扣材料。未计入血月、随机大成功等变化。','Simulation only. No ingredients consumed. Blood moons and random critical bonuses are excluded.'))+
    btn('tab','suggest',t('按背包推荐料理','Find meals from inventory'),'hbPrimary')
 }
 function recommend(){
  const s=state,stock=allStock(),results=rules.suggest(stock,s.goal,s.max,s.budget)
  const limit=Object.fromEntries([1,2,3,4,5].map(n=>[String(n),['最多 '+n+' 份','Up to '+n]]))
  let html=title(t('想要什么效果？','Desired effect'))+'<div class="hbFlex">'+select('hbGoal',effectList,s.goal,t('目标效果','Effect'))+
    select('hbMax',limit,String(s.max),t('份数上限','Ingredient limit'))+
    select('hbOrder',{power:['优先时长','Duration first'],cost:['节省材料','Lower cost']},s.budget?'cost':'power',t('同等级排序','Tie-breaker'))+'</div>'
  if(!stock)return html+empty(t('尚未读取材料背包。请联动存档，或在左侧选择「手动试算」填写数量。','No material inventory. Link a save or choose Manual inventory and enter quantities.'))
  html+=note((s.demo?t('手动试算','Manual inventory'):t('当前存档','Current save'))+' · '+Object.values(stock).filter(n=>n>0).length+t(' 种材料。每种方案独立计算，优先效果强度，最多展示十种。',' materials. Each option is independent. Up to ten results, ranked by effect strength.'))
  return html+(results.length?results.map(r=>`<div class="hbRecipe">${pic(r.id==='Item_Cook_C_17'?r.id+'_'+r.effect:r.id)}
   <div><b>${esc(word(data.dishes[r.id]))}</b><strong>${power(r)} · ${r.full?t('完全回复','Full HP'):hearts(r.hp)+' ♥'}</strong><small>${esc(servings(r.ids))}</small>
   <small>${t('原料价值 ','Ingredient value ')}${r.cost}</small></div>${btn('load',r.ids.join(','),t('试做','Try'),'hbAction')}</div>`).join(''):
    empty(t('当前数量和份数下没有匹配方案。可增加对应食材、怪物材料或放宽份数。','No match. Add ingredients with this effect or monster parts, or raise the limit.')))
 }

 function fusion(){
  const s=state,w=db[s.base],m=db[s.addon],r=rules.fuse(w,m,s.condition)
  const slot=(x,k)=>btn('side',k,pic(x)+'<span><small>'+(k==='base'?t('基础装备','Base'):t('余料','Attachment'))+'</small><b>'+esc(label(x))+'</b></span>','hbPiece',active(s.part===(k==='part')))
  let html=title(t('余料建造模拟','Fuse preview'))+'<div class="hbPair">'+slot(w,'base')+'＋'+slot(m,'part')+'</div>'
  html+=note(t('选择上方任一栏，再从左侧列表更换。','Select a slot above, then pick an item on the left.'))
  if(!r)return html+empty(t('此组合不可用。','Incompatible combination.'))
  if(r.guard!=null){
   html+=stats([[t('盾牌防御力','Shield guard'),r.guard],[t('余料盾击值','Bash power'),r.bash??'—']])+note(t('盾击值与防御力分别显示。','Bash power is separate from guard.'))
  }else{
   const calc=r.base+' + '+m.fuse+(r.multiplier!==1?' × '+r.multiplier:'')+(r.bonus?' + '+r.bonus:'')
   html+='<div class="hbCalc"><span>'+t('预计面板攻击','Estimated power')+(w.kind==='Bow'?t(' · 每箭',' · per arrow'):'')+'</span><b>'+r.attack+(r.shots>1?' × '+r.shots:'')+'</b><span>'+(r.factor===2?'('+calc+') × 2':calc)+'</span></div>'
   if(r.conditional)html+=btn('condition','',(s.condition?'✓ ':'')+word(features[r.conditional]),'hbAction',active(s.condition))
   if(r.bonus)html+=note(t('含左纳乌组合加成 +','Includes Zonai bonus +')+r.bonus)
  }
  html+=title(t('装备与余料特性','Properties'))+chips([...tags(w),...tags(m,true)])+
   '<p>'+esc(word(m.desc))+'</p>'+note(t('按基础数值试算。属性伤害、耐久、临时词条、特殊战斗倍率及随心心变化的攻击力另计。','Base values only. Elemental damage, durability, modifiers, combat multipliers and heart scaling may alter results.'))+
   '<div class="hbFlex">'+link(w)+(m.tags||m.kind?link(m):'')+'</div>'
  return html
 }
 function detail(reset=true,none=false){
  const s=state,el=$('hbDetail'),y=reset?0:el.scrollTop
  el.innerHTML=none?empty(t('未找到条目','No entry selected')):pageKey()<3?about(db[s.selected[s.tab]]):s.tab==='cook'?pot():s.tab==='suggest'?recommend():fusion()
  el.scrollTop=y
 }
 function render(reset=true){
  const s=state,root=$('handbook'),focus=root.contains(document.activeElement)?document.activeElement:null
  const old=focus?.id,pos=old==='hbSearch'?focus.selectionStart:null
  if(reset)root.innerHTML=shell()
  $('hbControls').innerHTML=controls()
  list(reset)
  if(pageKey()>=3)detail(reset)
  if(!reset&&old&&$(old)){
   $(old).focus({preventScroll:true})
   if(pos!=null)$(old).setSelectionRange(pos,pos)
  }
 }
 function jump(x){
  const s=state,k=getGroup(x)
  s.tab=k;s.selected[k]=x.id;s.query[k]=s.gate[k]=s.filter[k]=''
 }
 function changeBase(x){
  state.base=x.id;state.condition=false
  if(!rules.compatible(x,db[state.addon]))state.addon='Item_Enemy_77'
 }
 function actions(e){
  const b=e.target.closest('[data-b]')
  if(!b)return
  const {b:a,bv:v}=b.dataset,x=db[v],s=state
  switch(a){
   case 'tab':s.tab=v;break
   case 'jump':jump(x);break
   case 'map':$('modal').close();openForge('sites',x.zh,x.tags?null:x);return
   case 'gear':$('modal').close();openItem(byId.get(v));return
   case 'row':
    if(pageKey()<3){s.selected[s.tab]=v;for(const n of all('#hbList button'))n.setAttribute('aria-pressed',n===b);detail();return}
    if(s.tab==='cook'){if(s.pot.length<5)s.pot.push(v)}
    if(s.tab==='suggest'){jump(x);break}
    if(s.tab==='fuse'){if(s.part)s.addon=v;else changeBase(x)}
    list();detail();return
   case 'add':if(s.pot.length<5)s.pot.push(v);s.tab='cook';break
   case 'load':s.pot=v.split(',');s.tab='cook';break
   case 'remove':s.pot.splice(+v,1);list();detail();return
   case 'clear':s.pot=[];list();detail();return
   case 'emptyStock':s.manual={};break
   case 'side':s.part=v==='part';break
   case 'condition':s.condition=!s.condition;detail();return
   case 'fuseBase':changeBase(x);s.tab='fuse';s.part=true;break
   case 'fusePart':if(!rules.compatible(db[s.base],x))changeBase(db.Weapon_Sword_106)
    s.addon=v;s.tab='fuse';s.part=false;break
  }
  render()
 }
 function open(x){
  if(x)jump(x)
  showModal('海拉鲁百科','<section id="handbook" translate="no"></section>')
  const root=$('handbook')
  root.onclick=actions
  root.oninput=e=>{
   const n=e.target
   if(n.id==='hbSearch'){state.query[key()]=n.value;list(true)}
   if(n.dataset.qty&&state.demo){
    const qty=Math.max(0,Math.min(999,Math.floor(+n.value||0)))
    state.manual[n.dataset.qty]=qty
    if(n.value!=='')n.value=qty
    detail()
   }
  }
  root.onchange=e=>{
   const n=e.target,v=n.value,s=state
   switch(n.id){
    case 'hbFilter':s.filter[key()]=v;list(true);return
    case 'hbGate':s.gate[key()]=v;list(true);return
    case 'hbSource':s.demo=v==='manual';s.gate.suggest='';render();return
    case 'hbGoal':s.goal=v;break
    case 'hbMax':s.max=+v;break
    case 'hbOrder':s.budget=v==='cost';break
    default:return
   }
   detail()
  }
  render()
 }
 $('handbookOpen').onclick=()=>open()
 document.addEventListener('click',e=>{if(e.target.closest('#hbReturn'))open(forge.entry)})
 document.addEventListener('bookinventory',e=>{
  if(e.detail.changed){state.demo=false;state.manual={};state.pot=[]}
  if($('modal').open&&$('handbook'))render(false)
 })
 return {sites,siteHeading,open,entry:id=>db[id],counts:['weapons','monsters','materials','devices'].map(k=>data[k].length)}
})()
