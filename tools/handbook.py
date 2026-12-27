"""Build the offline reference from the local 1.4.3 scan. No access to player saves.
Run from the project root after scan_world.py, passing the game directory.
"""
import io,json,re,struct,sys,zipfile
from collections import defaultdict
from pathlib import Path
sys.path.insert(0,str(Path('.build/formats').resolve()))
import numpy as np
import texture2ddecoder as decoder
from PIL import Image
from scan_world import WORK,load,idx,raw,arc,read,dec,parse_byml,paths
from msbt_io import parse_msbt
from xlink_io import murmur3_32

WEB=Path('src/web')
def H(s):return murmur3_32(s.encode())
def db(k):return {r['__RowId']:r for r in read(paths('RSDB/'+k+'.')[0])}
def bare(s):return s.split('/')[-1].split('.')[0]
def clean(text):
    # MSBT commands have a byte count, not a fixed number of characters.
    i=0;out=''
    while i<len(text):
        if text[i]=='\x0e' and i+3<len(text):
            i+=4+ord(text[i+3])//2
        elif text[i]=='\x0f':i+=3
        else:out+=text[i];i+=1
    return ' '.join(out.replace('\0','').split()).strip()

def messages(locale):
    tables={}
    for f,b in arc(dec(raw(paths('Mals/'+locale)[0]))):
        if f in ('ActorMsg/PictureBook.msbt','ActorMsg/PouchContent.msbt','LocationMsg/Location.msbt'):
            table=parse_msbt(b)
            tables[bare(f)]={name:table['texts_raw'][i].decode('utf-16-le','ignore') for i,name in table['labels'].items()}
    return tables['PictureBook'],{**tables['PictureBook'],**tables['PouchContent']},tables['Location']

picture,cn,zhland=messages('CNzh')
_,en,enland=messages('USen')
book={k[:-5] for k in picture if k.endswith('_Name')}
pouch=db('PouchActorInfo')
attach=db('AttachmentActorInfo')
life=db('GameActorInfo')
tags=read(paths('RSDB/Tag.')[0])
positions={actor:i for i,actor in enumerate(tags['PathList'][1::3])}
def cooking_tags(k):
    offset=positions[k]*len(tags['TagList'])
    return [t for j,t in enumerate(tags['TagList']) if t.startswith('Cook') and t!='Cook'
        and tags['BitTable'][(offset+j)//8]&(1<<((offset+j)%8))]

def photo_index():
    game=load(WORK/'gamedata.json')['Data']
    structs={r['Hash']:{x['Hash']:x['Value'] for x in r['DefaultValue']} for r in game['Struct']}
    statuses={r['Hash'] for r in game['Enum'] if r['RawValues']==['Unopened','TakePhoto','Buy']
              and r['Values']==[H('Unopened'),H('TakePhoto'),H('Buy')]}
    refs=structs[1595587844]
    assert len(refs)==len(book)==509
    return {k:next(iter(set(structs[refs[H(k)]].values())&statuses)) for k in book}
photos=photo_index()
shop=load(Path('data/workshop.json'))
mat=shop['materials']
items={k:v for k,v in mat.items() if 'UI/Tex/Icon/'+k+'.bntx.zs' in idx}
assert len(items)==len(set(mat.values()))==251
weapons={k for k in book if k.startswith('Weapon_')}|{'NormalArrow'}
enemies={k for k in book if k.startswith('Enemy_')}
devices={k for k,r in pouch.items() if r.get('PouchCategory')=='SpecialParts' and k+'_Name' in cn and k in attach and 'UI/Tex/Icon/'+k+'.bntx.zs' in idx}
aliases=load(WORK/'aliases.json')
def packed(name):
    return {n:parse_byml(b)[2] for n,b in arc(dec(raw(paths('Pack/'+name)[0]))) if
            n.startswith(('Game/PictureBookInfo/','Ecosystem/MinusField.ecocat','Ecosystem/Gyml/DecayedWeaponMappingTable/'))}
records={r['ActorNameShort']:r for f in packed('ResidentCommon').values() for r in f['PictureBookParamArray']}
boot=packed('Bootup.')
regions={r['AreaNumber']:r for r in boot['Ecosystem/MinusField.ecocat.byml']}
locked={r['NotDecayedWeaponName']:r['EquipmentDeathCountGmdHash'] for v in boot.values() if isinstance(v,dict) for r in v['Table']}
field=dec(raw(paths('Ecosystem/FieldMapArea/MinusField')[0]))
def potential(x,z,kind):
    # Game's run length encoded field rows use offsets in half words.
    row=max(0,min(7999,int(z+4000)))
    start=struct.unpack_from('<I',field,16+row*4)[0]
    end=struct.unpack_from('<I',field,20+row*4)[0] if row<7999 else (len(field)-32016)//2
    offset=x+5000
    for area,span in struct.iter_unpack('<HH',field[32016+2*start:32016+2*end]):
        offset-=span
        if offset<0:
            group={1:'SmallSword',2:'LargeSword',3:'Spear'}[kind]
            base={1:'Weapon_Sword_001',2:'Weapon_Lsword_001',3:'Weapon_Spear_001'}[kind]
            return {base}|{v['name'] for v in regions[area].get('NotDecayed'+group+'List',[])}
    raise ValueError((x,z))
def description(k):
    options=[k]+[i for i,t in mat.items() if t==mat.get(k) and i!=k]
    def pick(source,suffix):
        return next((clean(source[x+suffix]) for x in options if x+suffix in source),'')
    rec=dict(id=k,zh=items.get(k) or pick(cn,'_Name'),en=pick(en,'_Name'),
             desc=[pick(m,'_Caption') for m in (cn,en)])
    key=next((x for x in options if x in photos),None)
    if key:
        rec['photo']=photos[key]
        rec['zones']=[[clean(zhland[z]),clean(enland[z])] for z in records[key].get('LocationShort',[]) if z!='Unknown']
    return rec
def attachment(k):
    a=attach.get(k,{})
    if 'AttachmentAdditionalDamage' not in a:return {}
    return dict(fuse=a['AttachmentAdditionalDamage'],arrow=a.get('AttachmentMulValueArrow',1),
                bash=a.get('AttachmentShieldBashDamage'),traits=a.get('AttachmentAdditionalSubType','').split(','))
def weapon(k):
    r=pouch[k]
    return dict(**description(k),**attachment(k),kind=r.get('WeaponType',r['PouchCategory']),unlock=locked.get(k),
        attack=r.get('EquipmentPerformance'),life=life[k].get('MaxLife') if k!='NormalArrow' else None,shots=r.get('BowShotNum',1),
        boosts=r.get('WeaponSubType','').split(','),extra=r.get('AttachAddAttackValueWithZonau',0),
        mul=r.get('AttachMulAttackValue',1),pristine='\x0e' in picture[k+'_Name'])
def material(k):
    r=pouch[k]
    return dict(**description(k),**attachment(k),price=r.get('SellingPrice'),dye=r.get('DyeColor'),
                tags=cooking_tags(k),effect=r.get('CureEffectType','None'),potency=r.get('CureEffectLevel',0),
                hp=r.get('HitPointRecover',0),seconds=r.get('SpiceBoostEffectiveTime',0),
                boost=r.get('SpiceBoostHitPointRecover',0),crit=r.get('SpiceBoostSuccessRate',0))

def monster(k):
    # The compendium names the intended tier. Packs include lower-rank
    # parents too, so taking every object from the actor pack overcounts loot.
    drops=set(records[k].get('DropMaterialsShort',[]))
    title=clean(picture[k+'_Name'])
    if k.startswith('Enemy_Dragon_'):
        drops.update(i for i,v in items.items() if v.startswith(title+'的'))
    links=drops & (weapons|set(items)|devices)
    extras=[[clean(t[i+'_Name']) for t in (cn,en)] for i in sorted(drops-links)]
    return dict(**description(k),life=life.get(k,{}).get('MaxLife'),loot=sorted(links),other=extras)

def enemy_key(k):
    if k in enemies:return k
    k=aliases.get(k,k).replace('Lynel_Boss_','Lynel_')
    k=re.sub('_(Guard|Armor|NoSleep|Shooter)_','_',k)
    if k.startswith('Enemy_Chuchu_'):k=re.sub('_(Senior|Middle)','_Junior',k)
    if k.startswith('Enemy_CaveMaster'):return 'Enemy_CaveMaster_000'
    if k.startswith('Enemy_Treant'):return 'Enemy_Treant_Broadleaf'
    if k.startswith('Enemy_Golem_Fort'):return 'Enemy_Golem_Fort_A'
    while k not in enemies and '_' in k:k=k.rsplit('_',1)[0]
    return k if k in enemies else None

def locations():
    world=load(Path('data/world.json'))
    rules=load(Path('data/world_state.json'))
    chests={int(n):i for i,(kind,n,v) in enumerate(rules,1) if kind==32}
    game=load(WORK/'gamedata.json')['Data']
    persistent=next(r for r in game['Struct'] if r['Hash']==3456912894)
    status={int(n):i for i,(kind,n,v) in enumerate(rules,1) if kind==0}
    saved={x['Hash']:status.get(x['Value']) for x in persistent['DefaultValue']}
    boxes={row[-1]:row[:4] for key in ('inside','chest') for row in world['rows'][key]}
    loc=defaultdict(set);ranks=defaultdict(set);carried=defaultdict(set)
    shrines={bare(r['LocationName']):r['Trans'][0] for r in load(WORK/'MainField.json')['Shrine']}
    with (WORK/'actors.txt').open(encoding='utf8') as stream:
        for line in stream:
            if not any(s in line for s in ('Enemy_','Weapon_','Npc_MinusFieldGhost','TBox_','MiasmaSwarm')):continue
            area,k,i,t,d=json.loads(line)
            if not area.startswith(('MainField/','MinusField/','SmallDungeon/')):continue
            if k.startswith('TBox_'):
                rule=chests.get(i) or saved.get(H(str(i)))
                target=d.get('Drop__DropActor')
                if target in ('Obj_ArrowBundle_A_01','Obj_ArrowBundle_A_02'):target='NormalArrow'
                if rule in boxes and target in weapons:
                    loc[target].add((*boxes[rule],'shrine' if area.startswith('SmallDungeon/') else 'chest',rule))
                continue
            if area.startswith('SmallDungeon/') and k=='Enemy_CDungeon_Practice':
                t=shrines.get(area.split('/')[1].split('_')[0])
                if t:loc[k].add((int(t[1]>=950),round(t[0],1),round(-t[2],1),round(t[1]-106),'training',0))
            if not t or area.startswith('SmallDungeon/'):continue
            x,y,z=t
            if abs(x)>6000 or abs(z)>5000:continue
            plane=2 if area.startswith('MinusField/') else int('/Sky/' in area or '/LargeDungeon/LargeDungeonWind' in area or '/LargeDungeon/LargeDungeonWater' in area)
            point=(plane,round(x,1),round(-z,1),round(y-106))
            if k in weapons:loc[k].add((*point,'field',0))
            if k=='Npc_MinusFieldGhost_000':
                for weapon_id in potential(x,z,d.get('HoldingWeaponType',1)):
                    loc[weapon_id].add((*point,'ghost',0))
            if k.startswith('MiasmaSwarm'):loc['Enemy_PhantomGanon'].add((*point,'gloom',0))
            if not k.startswith('Enemy_'):continue
            enemy=enemy_key(k)
            if enemy:
                loc[enemy].add((*point,'wild',0))
                if d.get('IsLevelSensorTarget'):
                    ranks[enemy.rsplit('_',1)[0]+'_Dark'].add((*point,'scale',0))
            for name,weapon_id in d.items():
                if not name.startswith('EquipmentUser_') or not isinstance(weapon_id,str):continue
                if enemy and (weapon_id in weapons or weapon_id in items):
                    carried[enemy].add(weapon_id)
                if weapon_id in weapons:
                    loc[weapon_id].add((*point,'wield',0))
    for k in enemies:
        if k.endswith('_Dark') and k in ranks and not loc[k]:loc[k].update(ranks[k])
        if k.startswith('Enemy_Dragon_'):
            for s in shop['sources']:
                if s['kind']=='飞行路线参考' and s['title'].startswith(clean(picture[k+'_Name'])):
                    for point in s['points']:loc[k].add((*point,'rail',0))
    # Special or random acquisitions are tagged as clues, never guaranteed drops.
    for actor,ids in {
        'Enemy_PhantomGanon':['Weapon_Sword_166','Weapon_Lsword_166','Weapon_Spear_166','Weapon_Bow_166'],
        'Enemy_Bokoblin_Bone_Junior':['Weapon_Sword_019'],
        'Enemy_Moriblin_Bone_Junior':['Weapon_Lsword_019'],
        'Enemy_Lizalfos_Bone_Junior':['Weapon_Sword_020'],
        'Enemy_Dragon_Light_001':['Weapon_Sword_070']}.items():
        for target in ids:
            for pt in loc[actor]:
                if target=='Weapon_Sword_070' and pt[4]!='rail':continue
                loc[target].add((*pt[:4],'rail' if pt[4]=='rail' else 'hunt',0))
    land=load(Path('data/land.json'))
    for place,ids in {'格鲁德小镇':['Weapon_Sword_052','Weapon_Shield_037'],
        '卓拉领地':['Weapon_Spear_050'],'利特村':['Weapon_Bow_028'],'鼓隆城':['Weapon_Lsword_036'],
        '忘却神殿':['Weapon_Sword_057'],'拉聂尔湿地':['Enemy_Lizalfos_Bone_Junior','Weapon_Sword_020'],
        '拉聂尔大水源':['Enemy_Lizalfos_Bone_Junior','Weapon_Sword_020']}.items():
        x,y,l,*_=next(row for row in land if row[3]==place and row[2]=='ground')
        for target in ids:loc[target].add((0,x,y,None,'region',0))
    for target in ('Weapon_Spear_161','Weapon_Lsword_161','Weapon_Sword_161'):
        for s in shop['sources']:
            if s['actor']=='Bargainer':
                for pt in s['points']:loc[target].add((*pt,'exchange',0))
    for row in world['rows']['shop']:
        if 'ShopGeneral_' in world['strings'][row[5]]:loc['NormalArrow'].add((*row[:4],'shop',0))
    return {k:sorted(v) for k,v in sorted(loc.items())},carried

def kitchen():
    source=parse_byml(raw(paths('Cooking/CookingTable')[0]))[2]
    def rule(r):
        return [r['ResultActorName'],[[i['Name'] for i in slot['TargetList']] for slot in r['MaterialList']],r.get('Bonus',{}).get('Heart',0)]
    single=list(map(rule,source['SingleRecipeList']))
    recipes=list(map(rule,source['RecipeList']))
    keys={r[0] for r in single+recipes}
    names={i:[clean(text[i+'_Name']) for text in (cn,en)] for i in sorted(keys)}
    effects={r['Name']:[round(r['Rate'],3),r['BaseTime'],r['MaxLv']] for r in source['SystemData']['EffectList']}
    return dict(single=single,recipes=recipes,dishes=names,effects=effects)

def icon(k):
    path='UI/Tex/'+('PictureBook/'+k+'_Icon' if k in enemies else 'Icon/'+k)+'.bntx.zs'
    b=dec(raw(path))
    h=b.index(b'BRTI')
    w,y=struct.unpack_from('<II',b,h+0x24)
    assert b[h+0x1d]==0x2d,(k,b[h+0x1d])
    height=1<<(b[h+0x34]&7)
    ptr=struct.unpack_from('<Q',b,h+0x70)[0]
    offset=struct.unpack_from('<Q',b,ptr)[0]
    ny,nx=np.indices(((y+3)//4,(w+3)//4))
    row=8*height
    address=(ny//row*((w+15)//16)*512*height+nx//4*512*height+ny%row//8*512+
             nx%4//2*256+ny%8//2*64+nx%2*32+ny%2*16)//16
    cells=np.frombuffer(b,'V16',int(address.max()+1),offset)
    bitmap=decoder.decode_astc(cells[address].tobytes(),w,y,4,4)
    image=Image.frombytes('RGBA',(w,y),bitmap,'raw','BGRA')
    f=io.BytesIO()
    image.save(f,'WEBP',quality=88)
    return f.getvalue()

def build():
    food=kitchen()
    sites,carried=locations()
    data=dict(weapons=[weapon(k) for k in sorted(weapons)],
        monsters=[dict(**monster(k),carried=sorted(carried[k])) for k in sorted(enemies)],
        materials=[material(k) for k in sorted(items,key=lambda i:pouch[i].get('PouchSortKey',0))],
        devices=[dict(**description(k),**attachment(k)) for k in sorted(devices)],
        sites=sites,**food)
    for name in ['weapons','monsters','materials','devices']:
        rows=data[name]
        print(name,len(rows),'no names',[v['id'] for v in rows if not v['zh'] or not v['en']])
        if name in ('weapons','monsters'):print('No positions',[(v['id'],v['zh']) for v in rows if not sites.get(v['id']) and not v.get('pristine')])
    assert (weapons|enemies)<=sites.keys() and all(sites[k] for k in weapons|enemies)
    print('Sites',sum(map(len,sites.values())))
    print('No loot',[v['zh'] for v in data['monsters'] if not v['loot']])
    (WEB/'handbook.json').write_text(json.dumps(data,ensure_ascii=False,indent=None,separators=(',',':'))+'\n','utf8',newline='\n')
    if '--skip-icons' in sys.argv:return
    keys=weapons|enemies|set(items)|devices|set(food['dishes'])
    keys.discard('Item_Cook_C_17')  # Elixirs have effect-specific icons only.
    keys.update(re.search('/(Item_Cook_C_17_\\w+)\\.',k)[1] for k in paths('UI/Tex/Icon/Item_Cook_C_17_'))
    with zipfile.ZipFile(WORK/'guide-icons.zip','w') as out:
        for k in sorted(keys):
            if k not in enemies and 'UI/Tex/Icon/'+k+'.bntx.zs' not in idx:
                print('No icon',k);continue
            info=zipfile.ZipInfo(k+'.webp')
            out.writestr(info,icon(k))
    (WORK/'guide-icons.zip').replace(WEB/'guide-icons.zip')
if __name__=='__main__':build()
