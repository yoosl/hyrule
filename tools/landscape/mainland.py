"""Build local surface architecture. The running map loads only in-view cells."""
import argparse
from collections import Counter,defaultdict
from functools import lru_cache
import json
from pathlib import Path
import re
import struct
import sys
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parent))

import numpy as np
from scipy.spatial.transform import Rotation
from preview import Game,ROOT,OUTPUT,local_folders
from placements import placements
import scenery
from canopy import foliage

WORK=ROOT/'.build/mainland'
GRID=400
# Stationary exterior objects only. Do not reconstruct quest-dependent interiors.
FIELD=re.compile(r'Bridge|HighwayHylia|Tower|AkkareFort|AncientLake|AncientPillarStage|BuildingZora|Ruin|Gate|WoodWell|Ranch|LogHouse|Hut|House|Chapel|EnemyBase(?:Fortress|Banana|Riverside|Saihate|WoodParts)|EnemyLookout|SnowEnemyLookout|Zora_(?:Dam|Park)|AkkareCitadel|ZoraPillar|ZoraStatue|Windmill|HugeMaze|TabantaMaze|StoneRoom|DeathMtArtifact|PirateShip|GerudoBase|EnokidaWorkshop|GerdoStage|GerudoStonepit|SkullRock|BokoFortress|ZonauCircle|MountainFutago(?:LumpRock|Scaffold)|SpiderMountain|FirstShrine|BaseCamp|Circuit(?:Start|Curve)|HyruleCity|SnowDome|Cannon(?:_|Bellows|Door|Launcher|Cover|Spotlight)|Castle|ScaffoldWood|OblivionValley(?:Floor|Pillar|Wall)|LookOutForlorn')
OMIT=re.compile(r'WaterFall|Inside|UnderGround|Underground|Underpass|Interior|Indoor|Trap|RoomSet|GroundBroken|Phantom|Graffiti|AirWall|Ruins?Furniture|Chair|Bed[A-Z_]|Dish|Pot[A-Z_]|_Book|Funiture|Furniture|Table|Chest|Torches|Torch|Straw|Bucket|Hair|Decal|Particle|Sound|PointLight|Scarecrow|Poster|Smoke|Barrier|LightBean|Mannequin|CurtainInside|_Tar_|_Ice_|_Snow_|SandHill|Doll|Insect|Picture|Rubble|Burn|FlagOld|SaihateTree|ScaffoldWoodBreak|SnowCover|DungeonCheck|ResearchObject|StatueKnightSword|Debris|CaveRoom|MeatRock|Sand_|ShopArticle|HyruleCastleObject|Baggage|RopewayRail|FlagTorn|TornFlag|Broken_L|FairySpringClose|HyruleCastleThorn|Pumpkin|WallPlant')
PROPS=re.compile(r'Light|Lamp|Plate|Door|Flower|Ladder|Radder|Banner|Flag|Fence|Sign|Bell_|Post_|Guid[eE]|Stopper|LaboParts|Decoration|Duckboard|GroundParts|Bucket|Wheel|WallConnect|WoodParts_|Basket')
DROP=re.compile(r'decal|shadow|interior|insidemat|leak|grass(?!field)|weed|ivy|bush|waterfall|aura|warp|silhouette|collision|cutout|debris|crack|effect|invisible|waterdirty|miasma|broken_seal|_alpha|tar_layer|particle|wetmask|_alp_|_add_',re.I)
SHRINE='DgnObj_ZonauShrineEntrance_A_01'
FORMAT=np.dtype([('xyz','<i2',3),('datum','<i2'),('rgb','u1',3),('kind','u1'),('norm','i1',3),('light','u1')])

def accepted(n):
    if OMIT.search(n):return False
    if n.startswith('TwnObj'):
        if 'ShrineHatenoObj' in n or 'HatenoObj_' in n:return False
        if 'Korok' in n and 'DekuTree' not in n and 'KorokTree' not in n:return False
        if 'Set_' in n and 'Sheiker' not in n and not re.search('Hyrule|Bridge|Building|SchoolPlay',n):return False
        return True
    if n.startswith('FldObj_'):return n.startswith('FldObj_DeathMountain_Base') or bool(FIELD.search(n[7:]))
    return n in (SHRINE,'DgnObj_ZonauShrineEntranceGround_A_01') or n.startswith(('DgnObj_LargeDungeonGerudo','Obj_Village_'))

def selected(game,rows):
    seen=set()
    for name,point,rot,scale,_ in rows:
        if not accepted(name):continue
        if not (-6000<=point[0]<6000 and -5000<=point[2]<5000 and -80<point[1]<1040):continue
        # Kakariko's placements reference furnishing sets. Their matching shells
        # use exactly the same origins and rotations as those sets.
        if name.startswith('TwnObj_Village_Sheiker') and 'Set_' in name:
            shell=name.replace('Set_','_')
            if shell not in game.models:continue
            name=shell
        if 'WindmillWing' in name and name not in game.models:continue
        rot=rot or [0,0,0]
        scale=scale or [1,1,1]
        # Puzzle gates are movable. A static duplicate of every horizontal
        # barrier would permanently seal even the open labyrinth shafts.
        if name=='FldObj_HugeMazeFence_A_01' and (abs(abs(rot[0])-np.pi/2)<.01 or abs(abs(rot[2])-np.pi/2)<.01):
            if any(abs(point[0]-x)<18 and abs(point[2]-z)<18 for x,z in ((4655,-3697),(-1795,3463),(-815,-3535))):continue
        stamp=(name,*(round(x,2) for x in point+rot+scale))
        if stamp in seen:continue
        seen.add(stamp)
        yield name,point,rot,scale

# Cartographic finishes: plaster, dressed stone, glass, rock, wood, metals,
# tiles, canvas, luminous inlays, thatch, foliage, glazed masonry and weathered rock.
def finish(name,material):
    s=material.lower()
    key=name.lower()
    if name==SHRINE:
        return {'pillar':('757970',3),'glass':('14483f',2),'gold':('ffdc80',5),'glow':('78ffdc',8)}[s]
    if 'dgnobj_zonaushrine' in key:return ('afad8f',1)
    if 'zonaurock' in key:return ('625054',12)
    if 'deathmountain_base' in key:return ('784634',15)
    if 'grassfield' in s:return ('858046',10)
    if 'ichikarabase' in key and 'wood' in s:
        return ('ba8954' if s.endswith('_c') else '8d603b' if s.endswith('_d') else 'd2ab70',4)
    if 'ichikara' in key and 'wood_ichikarahouse' in s:
        if 'roof' in s:
            return ('39787e' if name.endswith(('03','05','06')) else 'b65239',6)
        if s.endswith(('_b','_e','_h')):return ('e5c999',0)
        if s.endswith(('_d','_f','_i')):return ('4b7774',4)
        if s.endswith(('_c','_j')):return ('ad6944',4)
        return ('81573c',4)
    if re.search('castleground_(area|cliff|culling)|mountainfutago|ritobase|ritorock|goronrock|rockzora|skullrock|cliff|rockorange',key):
        if 'wood' not in s and 'metal' not in s and 'board' not in s:return ('897850',3)
    if re.search('window|glass|stained',s):
        return ('ffc263',8) if 'light' in s else ('345975' if 'castle' in key else '3e6971',2)
    if re.search('lamp|glow|lighting|luminous|emissive|lightstone',s):return ('ffce77',8)
    if re.search('cannon|skyviewtower',key):
        if 'cloth' in s:return ('df7954',7)
        if 'wood' in s:return ('986141',4)
        if 'light' in s:return ('81f1df',8)
        return ('3b626f',5)
    if 'treeleaf' in s:return ('628b43',13)
    if 'dekutree' in key:
        if 'eye' in s:return ('31221c',0)
        if 'moss' in s or 'bark' in s or 'tunk' in s:return ('86603e',14)
    if 'korok' in key:return ('567843',10) if re.search('lea[fv]|plant|green',s) else ('84633f',4)
    if re.search('gold|bronze|ornament|accessory|brass',s):return ('ddaf60',5)
    if re.search('flag|cloth|banner|sail|canvas|textile|rope_red|carpet',s) or 'tent' in key:
        if 'wing' in key or 'white' in s:return ('f4ddb0',7)
        if 'rito' in key:return ('338c9a' if s.endswith(('_a','_d')) else 'cc6341',7)
        if 'gerudo' in key:return ('ae5365' if s.endswith(('_b','_d')) else '2e9e9c',7)
        if 'stablehostel' in key:return ('ba5039' if s.endswith(('_a','_e')) else 'eac68b',7)
        return ('ad3940' if 'castle' in key or 'flag' in key else 'd4a56c',7)
    if 'zora' in key:
        if 'metal' in s or 'rail' in s:return ('a1c4c6',5)
        if 'roof' in s or 'top' in s:return ('247694',11)
        if 'rock' in s:return ('688a93',1)
        if 'wood' not in s:return ('609ead' if 'floor' not in s else '487a97',11)
    if 'metal' in s or 'iron' in s:return ('806453' if 'goron' in key else '757a82',5)
    if 'roof' in s or 'rooftile' in s:
        if 'sheiker' in key or 'fishing' in key:return ('b5955a',9)
        if 'castle' in key or 'temple' in key:return ('304d68',6)
        if 'windmill' in key:return ('307981',6)
        return ('b54c33',6)
    if re.search('wood|trunk|board|plank|lumber|rope|log_',s) or ('far' in s and re.search('wood|fence|lookout|enemy|pirate|scaffold',key)):
        if 'paint' in s or 'emblem' in s:return ('4f9696',7)
        if 'pillar' in s or 'hari' in s or 'beam' in s:return ('75482f',4)
        return ('a37246' if 'rito' in key else '915f3e',4)
    if 'gerudo' in key or 'gerdo' in key or 'desert' in key or 'oasis' in key:
        if 'rock' in s or 'sand' in s:return ('b5814d',12)
        if 'waterway' in s or 'river' in s:return ('5f9897',11)
        if 'wall' in s and ('gerudogate' in s or 'citygerudo' in s):
            return ({'b':'dbb47b','c':'b57248','d':'d7a46d','e':'906241'}.get(s[-1],'d0995e'),1)
        return ('ce935c' if 'tile' not in s else 'e8b774',1)
    if 'goron' in key or 'deathmt' in key:return ('9b6550',1)
    if 'castle' in key or 'hcc_' in s or 'templeoftime' in key:
        if 'buil' in s:return ('b49c7c',1)
        return ('a89f8b' if 'rock' in s else 'c2b59f',1)
    if ('stone' in s or 'rock' in s or 'ruin' in key or 'maze' in key or 'stonebridge' in key):
        return ('a59981',1)
    if 'rito' in key:return ('ba905b',4)
    if 'sheiker' in key:return ('d2b58a',0)
    if 'stablehostel' in key:return ('c78953',7)
    if 'enemy' in key or 'fortress' in key:return ('8a6446',4)
    if 'ichikara' in key and 'wall' in s:return ('e5c999',0)
    return ('ead7b6',0)

# Store reusable local meshes for repeated houses, watchtowers and bridges.
def prototype(game,name,near):
    parts=[]
    prop=bool(PROPS.search(name))
    if name==SHRINE:
        chunks=list(scenery.shrine())
    else:
        variants=[name,'Far_'+name,name+'_Far']
        if not near:variants[:2]=variants[:2][::-1]
        chunks=[]
        for model in variants:
            if model not in game.models:continue
            tier=0 if near and not prop else 1 if near else 2
            chunks=game.mesh(model,128+tier)
            if chunks:break
    for material,data in chunks:
        if DROP.search(material) or not len(data):continue
        if 'treeleaf' in material.lower():data=foliage(data,near)
        if name==SHRINE:
            xyz=data
            normal=np.zeros_like(xyz)
            light=np.full(xyz.shape[:2],255,'u1')
        else:
            xyz=data['xyz'];normal=data['norm'].astype('f')/127;light=data['light']
        cross=np.cross(xyz[:,1]-xyz[:,0],xyz[:,2]-xyz[:,0])
        size=np.linalg.norm(cross,axis=1)
        valid=size>(.002 if near else .068)
        if not valid.any():continue
        xyz=xyz[valid];normal=normal[valid];light=light[valid]
        up=np.abs(cross[valid,1]/size[valid])
        y=xyz[:,:,1].mean(axis=1)
        tint,kind=finish(name,material)
        colors=np.empty((len(xyz),4),'u1')
        colors[:,:3]=np.frombuffer(bytes.fromhex(tint),'u1')
        colors[:,3]=kind
        mat=material.lower()
        slant=(up>.31)&(up<.975)
        if 'HyruleCastle' in name and ('hcc' in mat or 'royal' in mat or 'builparts' in mat or 'farmodel' in mat):
            colors[(up>.26)&(up<.88)&(y>24)]=[46,76,105,6]
        if 'Hateno' in name and re.search('House|Church|Windmill|Tailor|School|Pharmacy|Barn',name) and not re.search('Wing|Shaft|Door|Fence',name):
            if kind not in (2,5,7,8):
                colors[slant&(y>4)]=[44,107,120,6] if 'Windmill' in name else [182,75,47,6]
        if 'Rito' in name and 'House' in name and kind in (0,4):
            colors[slant&(y>5)]=[180,135,73,9]
        if 'Sheiker' in name and 'farmodel' in mat:
            colors[slant&(y>3)]=[180,144,83,9]
        if 'Fishing' in name and 'House' in name and kind not in (2,8):
            colors[slant&(y>3.3)]=[197,162,86,9]
        if 'IchikaraHouse' in name and 'roof' not in mat and kind in (0,4) and 'farmodel' not in mat:
            colors[(up>.84)&(y<3.2)]=[182,141,86,4]
            colors[(up>.5)&(y>7.5)&slant]=[67,112,129,6]
        if 'Gerudo' in name and kind==1 and 'tile' in mat:colors[up<.24]=[103,148,154,11]
        packed=np.empty(len(xyz)*3,dtype=[('xyz','<f4',3),('paint','u1',4),('norm','i1',3),('ao','u1')])
        packed['xyz']=xyz.reshape(-1,3)
        packed['paint']=np.repeat(colors,3,axis=0)
        packed['norm']=np.clip(np.rint(normal.reshape(-1,3)*127),-127,127)
        packed['ao']=light.ravel()
        parts.append(packed)
    if not parts:return None
    buf=np.concatenate(parts)
    _,src,ids=np.unique(buf.view('V20'),return_index=True,return_inverse=True)
    return buf[src],ids.ravel().astype('u4')

def datum(name,at):
    base=at[1]-106
    if 'HyruleCastle' in name and at[1]>300:base=323.
    if 'Windmill_Wing' in name or 'WindmillShaft' in name:base-=16.5
    return base

def transform(proto,name,at,rot,scale,x,z):
    src,idx=proto
    mat=Rotation.from_euler('xyz',rot).as_matrix().T
    xyz=(src['xyz']*scale)@mat+(at[0]-x,at[1]-106,at[2]-z)
    low=xyz.min(axis=0);high=xyz.max(axis=0)
    if np.max(np.abs(xyz))>=1023 or not np.isfinite(xyz).all():return
    if high[1]<-88 or high[1]-low[1]>970:return
    base=datum(name,at)
    out=np.zeros(len(src),dtype=FORMAT)
    out['xyz']=np.rint(xyz*32)
    out['datum']=round(base*32)
    out['rgb']=src['paint'][:,:3]
    out['kind']=src['paint'][:,3]
    n=(src['norm']/np.maximum(np.abs(scale),.001))@mat
    n*=127/np.maximum(np.linalg.norm(n,axis=1),1)[:,None]
    out['norm']=np.rint(n);out['light']=src['ao']
    return out,idx,low+[x,0,z],high+[x,0,z],base

def build(game,rows,dest,progress=lambda n:None):
    dest.mkdir(exist_ok=True,parents=True)
    events=defaultdict(list)
    for obj in selected(game,rows):
        x,_,z=obj[1]
        col,row=int((x+6000)//GRID),int((z+5000)//GRID)
        events[row*30+col].append(obj)
    result=[];counts=Counter();skipped=Counter();actors=Counter()
    @lru_cache(maxsize=460)
    def proto(name,near):
        return prototype(game,name,near)
    for i,(cell,items) in enumerate(sorted(events.items())):
        x=cell%30*GRID+GRID//2-6000
        z=cell//30*GRID+GRID//2-5000
        info=[]
        for near in (True,False):
            vertices=[];indices=[];groups=[];nv=nc=0
            # Group adjacent instances spatially for batched culling.
            for name,at,rot,scale in sorted(items,key=lambda r:(int(r[1][0]//50),int(r[1][2]//50))):
                if not near and PROPS.search(name) and not re.search('Windmill|RitoBridge|WallConnect|City|TempleOfTime',name):continue
                p=proto(name,near)
                placed=transform(p,name,at,rot,scale,x,z) if p else None
                if placed is None:
                    if near:skipped[name]+=1
                    continue
                v,idx,low,high,base=placed
                if np.max(high-low)<(1.1 if near else 3.8):continue
                if near:actors[name]+=1
                groups.append([nc,len(idx),*np.round(low,2).tolist(),*np.round(high,2).tolist(),round(base,2)])
                vertices.append(v);indices.append(idx+nv)
                nv+=len(v);nc+=len(idx)
            if not groups:
                info.append(None);continue
            header=json.dumps(groups,separators=(',',':')).encode()
            header+=b' '*(-len(header)%4)
            raw=(struct.pack('<4sIII',b'HYC2',len(header),nv,nc)+header+
                 np.concatenate(vertices).tobytes()+np.concatenate(indices).astype('<u4').tobytes())
            tile=f'{cell}-'+('1' if near else '0')
            if len(raw)>48*1024*1024:raise ValueError((tile,'oversize',len(raw)))
            file=dest/(tile+'.bin')
            data=zlib.compress(raw,2)
            tmp=file.with_suffix('.partial')
            tmp.write_bytes(data);tmp.replace(file)
            counts['hi' if near else 'lo']+=nc//3
            counts['compressed']+=len(data)
            g=np.asarray(groups)
            info.append([len(raw),nc//3,len(groups),*g[:,2:5].min(axis=0).tolist(),*g[:,5:8].max(axis=0).tolist()])
        if info[0] is not None:result.append([cell,*info])
        if i%8==0:progress((i+1)/len(events))
        if i%50==0:print('cell',i+1,'/',len(events),'MiB',round(counts['compressed']/2**20,1),flush=True)
    counts.update(parts=sum(actors.values()),cells=len(result),models=len(actors))
    index={'format':'HYC2','cells':result,'stats':dict(counts)}
    temp=dest/'index.partial'
    temp.write_text(json.dumps(index,separators=(',',':')),encoding='utf8')
    temp.replace(dest/'index.json')
    (WORK/'coverage.json').write_text(json.dumps(dict(skipped=skipped,actors=actors),indent=1),encoding='utf8')
    print(dict(counts),'skipped',len(skipped),skipped.most_common(9),flush=True)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--romfs',type=Path)
    cli.add_argument('--reuse-survey',action='store_true')
    args=cli.parse_args()
    WORK.mkdir(exist_ok=True,parents=True)
    game=Game(args.romfs or next(d for d in local_folders(ROOT) if (d/'index.json').exists()))
    try:
        survey=WORK/'survey.json'
        rows=json.loads(survey.read_bytes()) if args.reuse_survey else placements(game,survey,accepted)
        build(game,rows,OUTPUT/'mainland')
    finally:
        game.close()
