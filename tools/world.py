"""Build the offline exploration index from the local scan. Run from the map root."""
import json,sys,re,math
from pathlib import Path
from collections import defaultdict
sys.path.insert(0,str(Path('../Master Cycle Zero/tools').resolve()))
from xlink_io import murmur3_32
H=lambda s:murmur3_32(s.encode())
w=Path('.build/scene')
load=lambda k:json.loads((w/(k+'.json')).read_text('utf8'))
def read(k):
    with (w/(k+'.txt')).open(encoding='utf8') as stream:
        for line in stream:
            yield json.loads(line)
def dump(k,data):
    Path('data/'+k+'.json').write_text(json.dumps(data,ensure_ascii=False,separators=(',',':'))+'\n','utf8',newline='\r\n')
def name(a):return a['LocationName'].split('/')[-1].split('.')[0]
main=load('MainField')
minus=load('MinusField')
cn=load('cn')
L=cn['LocationMsg/Location.msbt']
names={k[:-5]:v for t in ('Attachment','PictureBook','Npc','PouchContent') for k,v in cn['ActorMsg/'+t+'.msbt'].items() if k.endswith('_Name')}
lookup=json.loads(Path('data/lookup.json').read_text('utf8'))
data=load('gamedata')['Data']
fields={r['Hash']:{a['Hash']:a['Value'] for a in r['DefaultValue']} for r in data['Struct']}
keys={r['Hash']:k for k,A in data.items() for r in A}
del data
def flag(group,member,value=1):
    h=fields[group][H(str(member))]
    assert keys[h] in ('Bool','Enum')
    return (0 if keys[h]=='Bool' else 6,h,value)
visit=lambda n:flag(H('IsVisitLocation'),n)
def layer(p):
    if p.startswith('MinusField'):return 2
    if '/Sky/' in p or '/LargeDungeon/LargeDungeonWind' in p or '/LargeDungeon/LargeDungeonWater' in p:return 1
    return 0
def coord(t):
    x,y,z=t
    return round(x,1),round(-z,1),round(y-106)
def short(t):
    return '，'.join(str(round(x)) for x in coord(t))
def clean(s):
    return re.sub(r'[\x00-\x1f]','',s).strip()
strings={'':0}
def word(s):
    s=clean(s)
    return strings.setdefault(s,len(strings))
rules={}
rows=defaultdict(list)
def add(cat,n,t,l,info='',state=None):
    assert n and 0<=l<3
    x,y,h=coord(t)
    assert abs(x)<6100 and abs(y)<5100,(cat,n,t)
    idx=rules.setdefault(state,len(rules)+1) if state else 0
    row=[l,x,y,h,word(n),word(info),idx]
    rows[cat].append(row)
    return row
actors={}
for a in read('actors'):
    p,k,i,t,d,*_=a
    if not p.startswith(('MainField/','MinusField/','SmallDungeon/')):continue
    if k.startswith(('TBox_','Enemy_','MiasmaSwarm','Item_','Animal_','Obj_Mineral','Npc_','KorokCarry','LocationMarker','Obj_Zonau_RockRelief')) or k in (
        'BombFruit','SmokeFuit_Static','SmokeFruit','ConfusionFruit_Static','ConfusionFruit','WaterFruit','FireFruit','IceFruit',
        'LightFruit','ElectricalFruit','LightBall_Large','LightBall_Small','LightBall_Large_NoReaction','LightBall_Small_NoReaction',
        'HorseGod001','BeeHome','Obj_FireWoodBundle'):
        actors[i]=a
def plane(a,i=0):
    ref=actors.get(int(a['InstanceID'][i]))
    return layer(ref[0]) if ref else int(a['Trans'][i][1]>=950)
shrines={name(a):(a['Trans'][0],plane(a))for a in main['Shrine']}
for n,(t,l) in shrines.items():
    seq=int(n[-3:])
    clue=cn['LocationMsg/Dungeon.msbt'].get(str(2000+seq),'')
    add('shrine',L[n],t,l,n+(' · '+clue if clue else ''),flag(H('DungeonState'),n,H('Clear')))
for a in minus['CheckPoint']:
    n=name(a)
    add('root',L[n],a['Trans'][0],2,'对应地表的'+L['Dungeon'+n[-3:]],flag(594732980,n,H('Open')))
for a in main['Tower']:
    n=name(a)
    add('tower',L[n],a['Trans'][0],0,'鸟望台 · '+n,flag(H('IsOpenCannon'),n))
for a in main['CaveEntranceWell']:
    n=name(a)
    add('well',L[n],a['Trans'][0],0,'水井 · '+n,visit(n))
masters={a[4]['LocationName']:a[3] for a in actors.values() if a[1].startswith('Enemy_CaveMaster')}
for a in main['CaveEntranceNormal']:
    n=name(a)
    for i,t in enumerate(a['Trans']):
        desc='洞口 %d / %d'%(i+1,len(a['Trans']))
        if n in masters:desc+=' · 魔犹伊 '+short(masters[n])
        add('cave',L[n],t,plane(a,i),desc,visit(n))
    add('frog',L[n]+' · 魔犹伊',masters[n],plane(a),'洞口 '+short(a['Trans'][0])+' · 共 %d 处入口'%len(a['Trans']),flag(H('IsGetCaveMasterMedal'),n))
for k in ('City','Stable','ShopArmor','ShopGeneral','ShopDye','ShopInn','ShopJewelry'):
    for a in main[k]:
        n=name(a)
        t=a['Trans'][0]
        if k.startswith('Shop'):
            town=min(main['City']+main['Stable'],key=lambda q:math.dist(t,q['Trans'][0]))
            for pos in a['Trans']:
                add('shop',L[name(town)]+' · '+L[n],pos,0,'商店与服务 · '+n)
        else:add('town' if k=='City' else 'stable',L[n],t,0,n)
for group in ('SpotSmallArtifact','SpotMiddleArtifact'):
    for a in main[group]:
        if name(a).startswith('HorseStableBranchOffice'):
            town='监视堡垒' if name(a).endswith('BaseCamp') else '格鲁德峡谷'
            add('stable',town+' · 驿站分站',a['Trans'][0],0,name(a))
hidden=load('hidden')
puzzles={}
for p,a in read('ai'):
    if not p.startswith('MainField'):continue
    references=a.get('References',[])
    A={r['Id'][:-5]:r.get('Reference') for r in references if 'Id'in r}
    if 'KorokCarryProgressKeeper' in A:
        keeper=A['KorokCarryProgressKeeper']
        start=actors[A['KorokCarryPassenger_Pair']][3]
        dest=actors[A['KorokCarry_Destination']][3]
        assert str(keeper) in hidden['CarryKorok']
        done=flag(H('KorokCarryProgress'),keeper,H('Clear'))
        add('carry','克洛格 · 护送起点',start,layer(p),'送往朋友处 '+short(dest)+' · 克洛格的果实 ×2',done)
        add('friend','克洛格 · 朋友营地',dest,layer(p),'护送起点 '+short(start)+' · 与起点共享进度',done)
    logic=a.get('Logic','')
    for ref in references:
        if str(ref.get('Reference')) in hidden['HiddenKorok']:
            key=ref.get('Path','').split('/')[0]
            links=[r.get('Logic','')for r in references if r.get('Path','').startswith(key+'/')]
            puzzles[ref['Reference']]=' '.join([logic]+links)
hints={'LiftUpRockUnderIvy':'烧掉藤蔓后举石','LiftUpRockInIce':'融冰后举石','LiftUpRockUnderThorns':'清除荆棘后举石',
       'LiftUpRock':'举起石头','LeafEffect_Arrow':'在箭头交会处调查','LeafEffect':'调查叶片','MissingRock':'补全石阵',
       'TrackingFlower':'追逐黄花','TimeLimitRing':'限时抵达光圈','CeilingClipper':'使用通天术','PetitKorokCatch':'在落地前接住绒毛',
       'KorokTarget':'射中目标','AirlyJump':'不落地到达终点','ReturnPushRock':'把石头放回树杈','PullOutPlug':'拔出木塞',
       'Diving':'跳入水中花环','QuietlyTarget':'射中隐藏目标','InvisibleRailMoveKorok':'追逐光点','HangingPot':'打碎悬挂陶罐',
       'QuietlyPot':'打碎陶罐','KorokCatch':'接住落下的果实','Offerring':'献上供品','StickWall':'拔出物件',
       'RepairAbandonedBuilding':'修复屋顶','JizoUnderTheRoof':'给石像遮雨','Silhouette':'拼合方块'}
for s,t in hidden['HiddenKorok'].items():
    p=actors[int(s)][0]
    hint=next((v for key,v in hints.items() if key in puzzles.get(int(s),'')),'寻找隐藏机关')
    add('korok','克洛格 · '+hint,t,layer(p),'解谜 · 克洛格的果实 ×1',flag(3983235165,s))
for field,l in [('MainField',0),('MinusField',2)]:
    for _,box in load(field+'Box').items():
        items='、'.join(names[k] for k in box['Contents'])
        add('device','左纳乌装置制造机',box['Trans'],l or int(box['Trans'][1]>480),'产出 · '+items)

# Link the twelve fixed tear positions and keep narrative-only memories separate.
memory=cn['StaticMsg/DragonMemory.msbt']
titles={int(v.split('其')[-1]):memory[k.replace('SubTitle','Title')] for k,v in memory.items() if k.endswith('SubTitle') and '其'in v}
for a,num in zip(main['DragonTears'],[3,4,5,6,7,8,9,10,12,13,15,17]):
    n=name(a)
    i=int(n[-2:])
    add('tear',f'龙之泪 {i:02} · {titles[i]}',a['Trans'][0],0,f'回忆 {num:02} · '+('收集前十一滴后出现' if i==12 else '调查地画中填实的泪滴'))
for i,title,t,l,info in [
    (1,'大师之剑的力量',[419,106,-2140],0,'在克洛格森林帮助德库树长老后，与他交谈'),
    (2,'苏醒',[-254,106,-1062],0,'开场剧情自动解锁，地点为海拉鲁城堡下方'),
    (11,'魔王的军团',[-254,106,-1062],0,'推进海拉鲁城堡主线，完成本丸的战斗'),
    (14,'封印战争',[1419,106,3170],2,'完成魂之神殿的战斗'),
    (16,'各自的决心',[1419,106,3170],2,'战斗后调查魂之神殿的秘石'),
    (18,'塞尔达的夙愿',[419,106,-2140],0,'取得大师之剑。白龙会移动，可在德库树长老处开启追踪')]:
    row=add('memory',f'回忆 {i:02} · {title}',t,l,'剧情指引 · '+info+'。所标为任务地标')
    row[3]=None
# NPC appearances depend on the time and quest state.
names.update(Npc_Tulin_Sage='丘栗',Npc_Gerudo_Queen_Young='露珠',Npc_Goron_Yunbo='阿沅',
    Npc_Goron_Yunbo_AfterSage='阿沅',Npc_Kakariko002_01='帕雅',Npc_Goron_Yunbo_Sage_Puppet='阿沅',
    Obj_SpikeBall_B='铁刺球',BarrelBomb='炸药桶',DgnObj_SpikeBallWood_A='木刺球',AsbObj_SharpRock_A_S_01='尖石',
    AsbObj_RockParts_C_L_01='岩石',Obj_MineralBury_A_01='埋藏矿床',Obj_Mineral_B_02='稀有矿床',
    SmokeFuit_Static='烟雾蘑菇',ConfusionFruit_Static='混乱花',Enemy_Lynel_Boss='莱尼尔',
    Animal_Horse_A='野马',Animal_Horse_B='野马',Animal_Gull_Swarm='海鸥群')
for actor,alias in load('aliases').items():
    if alias in names and 'OwnedByNpc' not in actor and not actor.startswith('Npc_HiddenKorok'):
        names[actor]=names[alias]
important=('普尔亚','洛贝利','英帕','丘栗','露珠','阿沅','希多','帕雅','松达','樱达','萨格诺','大妖精','马泷','沛恩',
           '柯尔天','吉尔顿','伯库林','特里','乔舒亚','里德乌','波库林','波克林','舒玛','米涅鲁')
ice={'MaxLife':'生命药','ResistElectric':'电麻药','ResistSlip':'防滑药','ResistCold':'暖暖药','Stamina':'精力药','Silent':'潜行药'}
def item(k):
    if k.startswith('Obj_TreasureMap_'):return '残旧的地图 '+k[-2:]
    if k.startswith('Obj_AutoBuilderDraftAssassin_'):return '依盖队设计图 · '+cn['ActorMsg/AutoBuilderDraft.msbt'][k+'_Name']
    if k=='Item_Cook_C_16_ReadyMade':return '妖精回力水'
    if k in names:return names[k]
    if k.startswith('Item_Cook_C_17_'):
        if k.endswith('ResistBurn'):return '防火药'
        return (ice|{'Guts':'毅力药','Light':'发光药','SpeedUp':'速速药'})[k.split('_')[-2]]+' Lv.'+k[-1]
    if '_Bundle_' in k:return names[k.split('_Bundle_')[0]]+'（组合装）'
    if '_Pile_' in k:return names[k.split('_Pile_')[0]]+'（组合装）'
    raise ValueError(k)
special=set()
for p,k,u,t,d,*_ in actors.values():
    l=layer(p)
    if k.startswith('TBox_') and 'Drop__DropActor' in d:
        box=item(d['Drop__DropActor'])
        if d.get('Drop__DropActor_Attachment'):box+=' ＋ '+item(d['Drop__DropActor_Attachment'])
        note='原版宝箱 · '+d['Drop__DropActor']
        cat='chest'
        if p.startswith('SmallDungeon'):
            shrine=p.split('/')[1].split('_')[0]
            note=L[shrine]+'内 · 地图标示入口，室内坐标（东、北、高） '+short(t)
            t,l=shrines[shrine]
            cat='inside'
        st=flag(3456912894,u) if H(str(u)) in fields[3456912894] else (32,u,1)
        add(cat,box,t,l,note,st)
    if p.startswith('SmallDungeon'):continue
    if k.startswith('Obj_Zonau_RockRelief_A_'):
        num=int(k[-2:])
        if num==2 and l==1:continue
        info='初始石碑 · 在监视堡垒接取任务' if num==2 else ('空岛原址 · 部分石碑会坠落' if l==1 else '坠落位置 · 触发后在此拍摄')
        add('tablet','古代文献 · '+('监视堡垒' if num==2 else f'石碑 {num-2:02}'),t,l,info+' · 刻着旧海拉鲁文字的石碑')
    if (k.startswith('Npc_') or k=='HorseGod001') and not k.startswith('Npc_HiddenKorok'):
        if k not in names:continue
        n=names[k]
        if n.startswith(important):special.add(n)
        cat='important' if n.startswith(important) else 'sign' if '卡邦达' in n else 'npc'
        add(cat,n,t,l,'角色可能随时间或剧情移动 · '+k)
    if k.startswith('MiasmaSwarm'):
        add('gloom','瘴气之手',t,l,'瘴气魔 · '+k)
    if k.startswith('Enemy_'):
        if re.match(r'Enemy_(Golem_Little|Mogurudo_Baby)',k):continue
        boss=next((v for suffix,v in [('Lynel','lynel'),('Drake','gleeok'),('Giant','hinox'),('Golem','talus'),
                 ('Sandworm','molduga'),('Mogurudo','frox'),('Zonau_BlockMaster','flux'),('DungeonBoss','boss'),('Wizzrobe','wizard')]
                 if k.startswith('Enemy_'+suffix)),None)
        if not boss or k.endswith('_Uncleared'):continue
        key=re.sub(r'_(AllDay|Wander|KeyCrystal|Beginning|Underground)$','',k)
        key=key.replace('Lynel_Boss_','Lynel_')
        n=names.get(key,{'Enemy_DungeonBoss_Zonau':'被夺之魔像','Enemy_DungeonBoss_Rito':'急冻盖拉','Enemy_DungeonBoss_Goron':'巨砾哥马',
           'Enemy_DungeonBoss_Zora':'章鱼怪','Enemy_DungeonBoss_Gerudo':'吉波得女王'}.get(key))
        if not n:raise ValueError(k)
        add(boss,n,t,l,('人马 · ' if boss=='lynel' else '')+'场景初始配置，可能随进度变化 · '+k)
    if k.startswith('Obj_Mineral') and k in names:
        add('ore',names[k],t,l,k)
    if k.startswith('Animal_'):
        key=k.replace('Animal_Fish_','Item_FishGet_')
        n=names.get(k,names.get(key))
        if n:add('fish' if 'Fish' in k else 'bug' if 'Insect' in k else 'animal',n,t,l,k)
    if k in ('BombFruit','ConfusionFruit_Static','SmokeFuit_Static'):
        add({'BombFruit':'bomb','ConfusionFruit_Static':'confuse','SmokeFuit_Static':'smoke'}[k],names[k],t,l)
    if k.startswith('LightBall_'):
        add('light',names[k.replace('_NoReaction','')],t,l)
    if re.match(r'Item_(Fruit|Plant|PlantGet|Mushroom|MushroomGet)_',k) or k in ('WaterFruit','FireFruit','IceFruit','LightFruit','ElectricalFruit'):
        key=k.replace('Item_Plant_','Item_PlantGet_').replace('Item_Mushroom_','Item_MushroomGet_')
        n=names.get(k,names.get(key))
        if n:add('herb' if 'Plant' in k else 'mushroom' if 'Mushroom' in k else 'fruit',n,t,l,k)
    if k.startswith(('Item_Ore_','Item_Material_','Item_Enemy_','Item_FishGet_','Item_InsectGet_')) or k in ('BeeHome','Obj_FireWoodBundle','SmokeFruit','ConfusionFruit'):
        if k in names:add('rare',names[k],t,l,k)
items=json.loads(Path('data/items.json').read_text('utf8'))
for a in items:
    if a['status']!='zgw' or a['method']!='chest':continue
    pt=a['points'][0]
    u=next(int(k)for k,v in lookup['chests'].items() if v==a['id'])
    add('zgwbox',a['name'],[pt['x'],pt['h']+106,-pt['y']],['ground','sky','depths'].index(pt['l']),
        'ZGW 特制宝箱 · '+pt['t']+' · '+a['id'],(32,u,1))
for k,v in dict(shrine=152,root=120,tower=15,korok=800,carry=100,friend=100,well=58,frog=147,
                tear=12,memory=6,device=30,chest=1341,inside=166,zgwbox=159).items():
    assert len(rows[k])==v,(k,len(rows[k]))
assert len({r[-1] for r in rows['cave']})==147
assert not any(any(c in s for c in '\x00<>') for s in strings)
print(dict((k,len(v))for k,v in rows.items()),len(rules),sum(map(len,rows.values())))
print('Important:',sorted(special))
dump('world',dict(strings=list(strings),rows=rows))
dump('world_state',[[kind,str(key),value]for kind,key,value in rules])
