"""Build the offline v0.6 clothing profiles using the game, ZGW and the v0.5 scene scan.
Run from the repository root with the same game argument as scan_world.py.
"""
from pathlib import Path
import json,math,sys,zipfile
sys.path.insert(0,str(Path(__file__).resolve().parent))
sys.path.insert(0,str(Path('../CoopNew/dependencies/python312').resolve()))
from scan_world import read,raw,dec,parse_byml,WORK,load

gear=load(Path('data/items.json'))
cn=load(WORK/'cn.json')
aliases=load(WORK/'aliases.json')
names={k[:-5]:name for table,rows in cn.items() if table.startswith('ActorMsg/')
       for k,name in rows.items() if k.endswith('_Name')}
gameMap=load(WORK/'MainField.json')
loc=cn['LocationMsg/Location.msbt']
archive=zipfile.ZipFile('../ZGW-Tears-Recomp.zip')
prefix='ZGW-Tears-Recomp/ZGW - Tears of Ecstasy/romfs/'
def key(value):
    return value.split('/')[-1].split('.')[0]
def table(name,mod):
    filename='RSDB/'+name+'.Product.143.rstbl.byml.zs'
    rows=parse_byml(dec(archive.read(prefix+filename)))[2] if mod else read(filename)
    return {key(row['__RowId']):row for row in rows}
def source(mod):
    return table('PouchActorInfo',mod),table('EnhancementMaterialInfo',mod)
vanilla=source(False)
zgw=source(True)

def profile(id,source):
    actors,recipes=source
    item=actors[id]
    result=dict(dye=item.get('ColorVariationType')=='ArmorDye',
                defense=item.get('EquipmentPerformance',0),levels=[])
    while item.get('ArmorNextRankActor'):
        recipe=recipes[id]
        id=key(item['ArmorNextRankActor'])
        item=actors[id]
        materials=[]
        for m in recipe['Items']:
            label=key(m['Actor'])
            title=names.get(label) or names[aliases[label]]
            assert title and m['Number']>0
            materials.append([title,m['Number']])
        assert item['ArmorRank']==len(result['levels'])+2 and materials
        result['levels'].append(dict(price=recipe['Price'],defense=item['EquipmentPerformance'],items=materials))
    assert len(result['levels']) in (0,4)
    return result

def features(kind):
    return {loc[key(r['LocationName'])]:[dict(x=round(x,2),y=round(-z,2),h=round(y-106),l='ground')
           for x,y,z in r['Trans']] for r in gameMap[kind]}

caves=features('CaveEntranceNormal')
wells=features('CaveEntranceWell')
chasms=features('CaveEntranceSpecial')
assert len(caves)==147 and len(chasms)==36
# Geography only. Labyrinths and enclosed shafts must not be general approaches.
special={'孤岛竞技场':'塞哈特诺岛的深穴','北洛美地下层':'北洛美的深穴',
         '南洛美地下层':'南洛美的深穴','洛美岛地下层':'洛美岛的深穴'}
excluded=set(special.values())|{'德库树长老的深穴','海拉鲁城堡的深穴','海利亚湖的深穴',
    '利特村的深穴','奇克伦岛的深穴','海拉鲁城堡护城河东边深穴','海拉鲁城堡护城河西边深穴',
    '骷髅池塘的深穴','格鲁德山顶的深穴'}
# These mod placements are not keyed to a cave by the game. Show nearby landmarks as references only.
references={'Armor_HawaiiFlowers_Head':'沃托里村的井','Armor_Default01_Lower':'塞尔达的家的井',
            'Armor_HotSprings_Upper':'库姆的源头洞窟','Armor_183_Lower':'蜥蜴地洞',
            'Armor_027_Lower':'克拉尔湖附近的洞窟'}
def guide(a):
    if not a['points']:return
    p=a['points'][0]
    distance=lambda pt:math.hypot(p['x']-pt['x'],p['y']-pt['y'])
    if p['l']=='depths' and '宝箱' in p['k']:
        if p['t'] in special:
            candidates=[special[p['t']]]
        else:
            candidates=sorted((s for s in chasms if s not in excluded),key=lambda s:distance(chasms[s][0]))[:3]
        return dict(kind='深穴',reference=True,entries=[dict(**chasms[s][0],name=s) for s in candidates])
    if a['scene']!='洞窟' and a['id'] not in references:return
    ref=a['id'] in references
    s=references.get(a['id'],p['t'].split(' · ')[-1])
    points=(caves if s in caves else wells)[s]
    kind='洞口' if s in caves else '井口'
    return dict(kind=kind,reference=ref,entries=sorted(
        [dict(**pt,name=s+((' · '+kind+str(i+1)) if len(points)>1 else '')) for i,pt in enumerate(points)],key=distance))

data={}
for a in gear:
    if a['status'] not in ('base','zgw'):continue
    id=a['id']
    row=dict(zgw=profile(id,zgw))
    if a['status']=='base':
        # Count replacements by changed game icons, not by translated names.
        icon='UI/Tex/Icon/'+id+'.bntx.zs'
        assert dec(raw(icon))!=dec(archive.read(prefix+icon))
        row['base']=profile(id,vanilla)
    entry=guide(a)
    if entry:row['guide']=entry
    data[id]=row
for version in ('zgw','base'):
    rows=[v[version] for v in data.values() if version in v]
    print(version,len(rows),'upgradable',sum(bool(x['levels']) for x in rows),'dyeable',sum(x['dye'] for x in rows))
print('guides',sum('guide' in v for v in data.values()))
assert len(data)==312 and sum('guide' in v for v in data.values())==102
Path('data/wardrobe.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n',encoding='utf8',newline='\r\n')
