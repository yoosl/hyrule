"""H1-H10 regression tests using disposable save copies only."""
import json,struct,time
from saves import parse_save,ARMOR,ENTRY,MATERIAL_NAME,MATERIAL_STOCK,RUPEE,U32


def edited_gear(original,rupees,quantity,actor='Armor_002_Head'):
    raw=bytearray(original)
    fields={k:(i,v) for i in range(32,U32.unpack_from(raw,8)[0],8) for k,v in [ENTRY.unpack_from(raw,i)]}
    U32.pack_into(raw,fields[RUPEE][0]+4,rupees)
    addr=fields[ARMOR][1]
    n=U32.unpack_from(raw,addr)[0]
    raw[addr+4:addr+4+64*n]=bytes(64*n)
    for i,key in enumerate(['Armor_001_Head','Armor_001_Upper','Armor_001_Lower',actor]):
        struct.pack_into('<64s',raw,addr+4+64*i,key.encode())
    names=fields[MATERIAL_NAME][1]
    stock=fields[MATERIAL_STOCK][1]
    n=U32.unpack_from(raw,names)[0]
    raw[names+4:names+4+64*n]=bytes(64*n)
    raw[stock+4:stock+4+4*n]=b'\xff'*(4*n)
    for i,(k,v) in enumerate([(b'Item_Enemy_77',quantity),(b'Item_Ore_F',5),(b'Item_Enemy_77',2)]):
        struct.pack_into('<64s',raw,names+4+64*i,k)
        U32.pack_into(raw,stock+4+i*4,v)
    return raw


def check_stock(app,original):
    index=app.assets.lookup
    fixture=edited_gear(original,85,3)
    inv=parse_save(fixture,index)['inventory']
    assert inv['rupees']==85 and inv['stock']=={'波克布林的犄角':5,'琥珀':5},inv
    assert inv['ranks']=={'Armor_001_Head':1,'Armor_001_Upper':0,'Armor_001_Lower':0}
    assert set(inv['equipment'])=={'bow','melee','shield','arrow'}
    assert all(isinstance(v,dict) for v in inv['equipment'].values())
    assert len(inv['album'])==452 and len(inv['broken'])==31
    assert len(app.assets.guide_icons)==724 and not app.assets.guide.testzip()
    fields=dict(ENTRY.iter_unpack(fixture[32:U32.unpack_from(fixture,8)[0]]))
    positions={ENTRY.unpack_from(fixture,i)[0]:i+4 for i in range(32,U32.unpack_from(fixture,8)[0],8)}
    U32.pack_into(fixture,positions[1472800933],2585752812)
    U32.pack_into(fixture,positions[2324465008],3202296373)
    U32.pack_into(fixture,positions[2031897099],3)
    updated=parse_save(fixture,index)['inventory']
    assert updated['album']['Enemy_Bokoblin_Junior']==1
    assert updated['album']['Weapon_Sword_101']==2
    assert updated['equipment']['bow'] is None and updated['equipment']['melee']==inv['equipment']['melee']
    print('PASS compendium, weapon pouches, arrows, invalid optional offset and offline icons.')
    U32.pack_into(fixture,fields[MATERIAL_STOCK],2)
    unknown=parse_save(fixture,index)['inventory']
    assert unknown['stock'] is None and unknown['rupees']==85
    for obj in ({'scope':'../bad'},{'scope':'manual','gear':{'Armor_001_Head':['base',5]},'extra':{}},
                {'scope':'manual','gear':{},'extra':{'琥珀':-2}},{'scope':'manual','gear':{},'extra':{'未知测试':1}}):
        try:
            app.command('/workplan',obj)
            raise AssertionError('Invalid plan accepted')
        except ValueError:pass
    print("PASS typed bag slots, duplicate items, highest armor level, missing count table, plan validation.")


def check_workshop(app,win,js,wait,click,capture,simulate,original):
    wait("atlasWorld.loaded && forge.scope && forge.bag && !sync.error")
    js("window.workIssues=[];window.addEventListener('error',e=>workIssues.push(e.message))")
    assert js("forge.bag.rupees") == parse_save(original,app.assets.lookup)['inventory']['rupees']
    click('#handbookOpen')
    wait("$('hbDetail')?.innerText.includes('旅人之剑')")
    assert js("Object.keys(forge.bag.album).length===452 && $('hbCount').innerText.includes('登记')")
    click('[data-bv=monsters]')
    assert js("$('hbDetail').innerText.includes('波克布林的犄角')")
    click('[data-bv=suggest]')
    js("$('hbGoal').value='heal';$('hbGoal').dispatchEvent(new Event('change',{bubbles:true}))")
    assert js("all('.hbRecipe').length>0")
    click('#cancel')
    click('#forgeView')
    click('[data-work=bag]')
    capture('workshop-bag')
    click('#wardrobeView')
    js("openItem(byId.get('Armor_020_Upper'))")
    click('#record .forgeEdit')
    wait("$('equipPicker') && $('pickSet')")
    click('#pickSet')
    click('[data-goal="3"]')
    capture('workshop-picker')
    click('#applyGoal')
    wait("forge.open && calculateForge().parts.length===3 && $('forgeBody').querySelector('.stockName')")
    capture('workshop-plan')
    click('#clearWork')
    click('#clearWork')
    stamp=int(time.time())-10000
    click('#handbookOpen')
    click('[data-bv=monsters]')
    click('[data-b=jump][data-bv=Item_Enemy_77]')
    simulate(edited_gear(original,85,3),stamp)
    wait("ownedMaterial('波克布林的犄角')===5 && $('hbDetail') && all('#hbDetail .hbStats b').some(n=>n.innerText==='5')")
    click('#cancel')
    print('PASS inventory-driven suggestions and open field guide refresh.')
    wait("forge.bag.rupees===85 && currentRank('Armor_001_Head')===1")
    click('#addEquipment')
    js("$('equipStyle').value='base';$('equipStyle').dispatchEvent(new Event('change'))")
    click('#equipList [data-equip=Armor_001_Head]')
    click('#pickSet')
    click('[data-goal="2"]')
    click('#applyGoal')
    wait("calculateForge().parts.length===3")
    assert js("calculateForge().cost===170 && $('forgeBody').innerText.includes('缺 85')")
    assert js("calculateForge().rows.find(r=>r.name==='波克布林的犄角').missing===5")
    click('#forgeBody [data-equip=Armor_001_Head]')
    click('#applyGoal')
    assert js("calculateForge().cost===170 && calculateForge().rows.length===3")
    click('#forgeTabs [data-work=bag]')
    assert js("all('#bagResults .forgeLine').length===2")
    js("$('matQuery').value='琥珀';$('matQuery').dispatchEvent(new Event('input'))")
    click('#bagResults [data-amount]')
    js("$('extraInput').value='12';$('extraForm').requestSubmit()")
    wait("forge.plan.extra['琥珀']===12 && forge.tab==='plan'")
    assert js("calculateForge().rows.find(r=>r.name==='琥珀').missing===7")
    simulate(edited_gear(original,1234,12,'Armor_003_Head'),stamp+25)
    wait("forge.bag.rupees===1234 && currentRank('Armor_001_Head')===2 && calculateForge().cost===120")
    assert js("calculateForge().rows.find(r=>r.name==='波克布林的犄角').missing===0 && $('forgeBody').innerText.includes('已达标')")
    print("PASS H1/H2/H3/H4/H7/H8 notifications on inventory-only update, per-piece levels, exact shopping list and rupees.")
    js("location.reload()")
    wait("typeof forge!=='undefined' && forge.plan.extra['琥珀']===12 && atlasWorld.loaded && !sync.error")
    click('#forgeView')
    assert js("calculateForge().cost===120")
    js("window.workIssues=[];window.addEventListener('error',e=>workIssues.push(e.message))")
    select="document.querySelector('[data-findmat=\"'+forgeData.materials.indexOf('琥珀')+'\"]').click()"
    js(select)
    wait("forgeMapActive() && forge.map.pins.length>5 && !flight && document.querySelector('.mk')")
    click('[data-sitekind=矿床]')
    click('[data-terrain=ground]')
    wait("forge.hotspots.length && !flight")
    assert js("forge.map.pins.every(p=>p.l==='ground'&&p.t.label==='矿床')")
    click('[data-zone="0"]')
    wait("forge.route.length===8 && !flight")
    assert js("new Set(forge.route).size===8 && forge.route.every(p=>forge.map.pins.includes(p))")
    wait("all('.gatherNumber').length===8")
    assert js("""(()=>{const rect=all('.gatherNumber').map(b=>b.getBoundingClientRect());return rect.every((p,i)=>rect.every((q,j)=>j===i||Math.hypot(p.x-q.x,p.y-q.y)>=29))})()""")
    capture('workshop-sites')
    click('#guideGather')
    wait("guideRun.target?.context?.gather && guideRun.target.p===forge.route[0]")
    click('[data-step="1"]')
    wait("guideRun.target.p===forge.route[1]")
    click('[data-aim=stop]')
    click('#navClose')
    click('#dropGather')
    click('.fieldStop')
    wait("!$('pop').hidden && popAnchor.forage")
    click('#pop [data-aim=world]')
    wait("guideRun.target?.p.forage")
    click('[data-aim=stop]')
    click('#navClose')
    js("openForge('sites','白龙的鳞片')")
    wait("forge.sites.length>1 && forge.sites.every(p=>p.t.label==='飞行路线参考')")
    js("openForge('sites','兵队魔像的角（特等）')")
    wait("forge.sites.length>0 && forge.sites.every(p=>p.t.label==='等级变化参考')")
    js("openForge('plan')")
    click('#syncBar')
    click('#disconnect')
    wait("!isLinked() && forge.scope==='manual' && !forge.bag && !calculateForge().parts.length")
    click('#cancel')
    assert js("!workIssues.length"),js("workIssues")
    win.resize(738,610)
    wait("mobile()")
    js("openForge('bag')")
    assert js("$('forgeBody').scrollWidth<=$('forgeBody').clientWidth+1")
    js("openForge('sites','琥珀')")
    wait("forge.map.pins.length>5 && !flight")
    assert js("$('forgeBody').scrollWidth<=$('forgeBody').clientWidth+1")
    print("PASS H5/H6/H9/H10 player isolation, restored plan, filters, hotspots, route guidance, conditional sources.")
