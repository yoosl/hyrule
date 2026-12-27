"""Generate the local 1.4.3 inventory index and candidate resource sites.
Run from the project root after scan_world.py with the installed game as argv[1].
Only explicit normal drop tables and static map placements are used.
"""
import collections, json, re, sys, zipfile
from pathlib import Path

sys.path[:0]=[str(Path('../CoopNew/dependencies/python312').resolve()),str(Path('src').resolve())]
from saves import automatic
if len(sys.argv)==1:
    sys.argv.append(str(automatic(Path.cwd())[0].parent))
from scan_world import WORK,load,arc,raw,dec,parse_byml,idx

def key(s):
    return s.split('/')[-1].split('.')[0]

def path(ref):
    return ref.removeprefix('Work/').replace('.gyml','.bgyml')

cn=load(WORK/'cn.json')
names={k[:-5]:name for table,rs in cn.items() if table.startswith('ActorMsg/')
       for k,name in rs.items() if k.endswith('_Name')}
aliases=load(WORK/'aliases.json')
with zipfile.ZipFile('../ZGW-Tears-Recomp.zip') as archive:
    prefix='ZGW-Tears-Recomp/ZGW - Tears of Ecstasy/romfs/'
    actors=parse_byml(dec(archive.read(prefix+'RSDB/PouchActorInfo.Product.143.rstbl.byml.zs')))[2]
lookup=load(Path('data/lookup.json'))['armor']
book=load(Path('data/wardrobe.json'))
world=load(Path('data/world.json'))
ranks={}
materials={}
for r in actors:
    ident=r['__RowId']
    if ident in lookup:
        ranks[ident]=max(0,r['ArmorRank']-1)
    if r.get('PouchCategory')=='Material':
        title=names.get(ident) or names.get(aliases.get(ident))
        if title and not re.search(r'_(Bundle|TemporaryOwned|OwnedBy|forDisplay)',ident):
            materials[ident]=title
assert set(lookup)==set(ranks) and all(0<=n<=4 for n in ranks.values())
recipes={name for v in book.values() for style in ('base','zgw')
         for level in v.get(style,{}).get('levels',[]) for name,n in level['items']}
assert recipes<=set(materials.values()),recipes-set(materials.values())

def normal_loot(actor):
    filename='Pack/Actor/'+actor+'.pack.zs'
    if filename not in idx:return set()
    parts={k:parse_byml(v)[2] for k,v in arc(dec(raw(filename)))
           if k.startswith(('Drop/DropTable','Component/DropParam/')) and v[:2]==b'YB'}
    def resolve(ref,depth=0):
        node=parts.get(path(ref),{})
        if depth<8 and '$parent' in node:
            return {**resolve(node['$parent'],depth+1),**node}
        return node
    drops=set()
    for k,params in parts.items():
        if not k.startswith('Component/DropParam/'):continue
        for ref in params.get('DropTableResourceList',[]):
            table=resolve(ref)
            if table.get('DropTableName','Normal') not in ('','Normal'):continue
            for group in table.get('DropTableElementResourceList',[]):
                elements=resolve(group)
                if elements.get('MaxNumberOfDropChance')==0:continue
                for row in elements.get('DropTableElement',[]):
                    item=key(row.get('DropActorName',''))
                    name=materials.get(item)
                    if name and row.get('DropProbability',100)>0 and not row.get('IsProxySetting'):
                        if actor.startswith('Enemy_') and not item.startswith(('Item_Enemy_','Item_Ore_')):continue
                        if actor.startswith('Animal_') and not item.startswith(('Item_Meat','Item_Material')):continue
                        drops.add(name)
    return drops

def plane(area):
    if area.startswith('MinusField/'):return 2
    return int('/Sky/' in area or '/LargeDungeon/LargeDungeonWind' in area or '/LargeDungeon/LargeDungeonWater' in area)

placements=collections.defaultdict(set)
scalable=collections.defaultdict(set)
with (WORK/'actors.txt').open(encoding='utf8') as source:
    for line in source:
        area,k,i,coords,extra=json.loads(line)
        if not area.startswith(('MainField/','MinusField/')):continue
        if not k.startswith(('Enemy_','Obj_Mineral','Animal_','Item_Material_','Item_Ore_','Item_Enemy_','Obj_Tree','Obj_Plant_','FldObj_Pinecone_')):continue
        if k.endswith(('_Uncleared','_OwnedByNpc','_TemporaryOwnedByNpc')) or not coords:continue
        if extra.get('Drop__DropTable') in ('None','Empty','NoDrop'):continue
        x,y,z=coords
        if abs(x)>6000 or abs(z)>5000:continue
        point=(plane(area),round(x,1),round(-z,1),round(y-106))
        placements[k].add(point)
        if k.startswith(('Enemy_Zonau_Robot_','Enemy_Zonau_Golem_')) and extra.get('IsLevelSensorTarget'):
            scalable[k.split('_')[2]].add(point)
sources=[]
direct={world['strings'][v[4]] for t in 'rare bomb smoke confuse light herb fruit mushroom animal fish bug'.split()
        for v in world['rows'][t]}
for k,places in sorted(placements.items()):
    ref=re.sub(r'_(AllDay|Wander|KeyCrystal|Beginning|Underground)$','',k).replace('Lynel_Boss_','Lynel_')
    title=names.get(k) or names.get(aliases.get(k)) or names.get(ref)
    if k.startswith(('Item_','FldObj_Pinecone_')):
        if title in direct or title not in materials.values():continue
        loot={title}
        kind='采集'
    else:
        if k.startswith('Obj_Tree'):continue
        loot=normal_loot(k)
        # Horn parts are separate from normal drop tables. Match the exact named enemy tier.
        family=re.match(r'^(Enemy_(?:Bokoblin|Moriblin|Lizalfos|Horablin|Zonau_Robot))_(?:Guard_|NoSleep_)?(Junior|Middle|Senior|Dark)(?:_|$)',k)
        if family:
            title=title or names.get(family[1]+'_'+family[2])
            if title:
                horn=title+'的犄角' if not title.startswith('兵队魔像') else title.replace('兵队魔像','兵队魔像的角')
                if horn in recipes:loot.add(horn)
        if not title:
            title=next((names.get('_'.join(k.split('_')[:i])) for i in range(len(k.split('_'))-1,1,-1) if '_'.join(k.split('_')[:i]) in names),None)
        if not loot:continue
        kind='矿床' if k.startswith('Obj_Mineral') else '狩猎' if k.startswith('Animal_') else '怪物' if k.startswith('Enemy_') else '植物'
        if not title:title=kind
    sources.append(dict(actor=k,title=title,kind=kind,items=sorted(loot),points=sorted(places)))
# The initial placements are lower tiers. Only level-sensor sites are useful as conditional leads.
for family,points in scalable.items():
    label=names['Enemy_Zonau_'+family+'_Dark']
    sources.append(dict(actor='LevelSensor_'+family,title=label,kind='等级变化参考',
               items=[label.replace('魔像','魔像的角')],points=sorted(points)))
# These are fixed control points of the flight paths. Never present them as live dragons.
railfile='Banc/MainField/DeepHole/Set_DragonRail_Static.bcett.byml.zs'
rails=parse_byml(dec(raw(railfile)))[2]
for actor in rails['Actors']:
    dragon=names.get(actor['Gyaml'])
    if dragon not in ('奥尔龙','聂尔龙','费罗龙','白龙'):continue
    for rail in rails['Rails']:
        if not any(link['Dst']==rail['Hash'] for link in actor.get('Rails',[])):continue
        ident=rail['Dynamic']['UniqueName']
        if ident.endswith('_Inter') or ident.startswith('First_'):continue
        label=dragon+(' · 高空' if ident.startswith('High_') else ' · 低空' if ident.startswith('Low_') else '')
        samples=[]
        for pt in rail['Points']:
            x,y,z=pt['Translate']
            samples.append((2 if y<-100 else 1 if y>=950 else 0,round(x,1),round(-z,1),round(y-106)))
        sources.append(dict(actor=ident,title=label,kind='飞行路线参考',items=sorted(n for n in recipes if n.startswith(dragon+'的')),points=samples))
# Known exchange locations from the existing bargain statue table.
statues={p['t']:p for a in load(Path('data/items.json')) for p in a['points'] if p['k']=='魔人像兑换'}
for title,p in statues.items():
    sources.append(dict(actor='Bargainer',title=title,kind='兑换参考',items=['暗之块'],
                        points=[(('ground','sky','depths').index(p['l']),p['x'],p['y'],p['h'])]))
direct.update(world['strings'][v[4]] for t in ('chest','inside') for v in world['rows'][t])
supported=direct|{m for r in sources for m in r['items']}
print('Ranks',len(ranks),'materials',len(materials),'sources',len(sources),'sites',sum(len(s['points']) for s in sources))
print('Recipes',len(recipes),'coverage',len(supported&recipes),'exceptions',sorted(recipes-supported))
for label in ['琥珀','钻石','波克布林的犄角','海拉鲁球果','兽肉','队长魔像的角']:
    print(label,[(s['title'],len(s['points'])) for s in sources if label in s['items']][:10])
Path('data/workshop.json').write_text(json.dumps(dict(ranks=ranks,materials=materials,sources=sources),
    ensure_ascii=False,separators=(',',':'))+'\n','utf8',newline='\n')
