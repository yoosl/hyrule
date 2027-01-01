"""Stream rock faces with the local terrain. All coordinates are metres.

Rebuild after ground.py. Cave entrances share the name Group00 in the source
archive. Resolve them by project as well as mesh id or whole summits disappear.
"""
import argparse
from collections import Counter, defaultdict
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

WORK=ROOT/'.build/cliff-study'
ACTORS=re.compile(r'Obj_IcicleMountain(?:_A_L_0[23]|Cover_A_0[12])$|'
                  r'FldObj_(?:Cliff|Mountain|RockZora(?:Cliff|Set|Lump|_A_L)|SoilRockZora_A_L|'
                  r'RockBeachWall|RockAkkare|GerudoHighland(?:Cliff|Rock)|GerudoCave|RockGerudoHighland|'
                  r'FissureValley(?:_|Pillar|Wall|Rock)|BankingFlatCliff|RockOrange(?:Pillar|_[A-Z]_L)|'
                  r'RockYellowOcher_[A-Z]_L|RockDislocation|RockSheiker_[A-Z]_L|GerudoDesertRock_[A-Z]_L)')
OMIT=re.compile(r'Futago(?:Scaffold|LumpRock)|Bridge|Broken|_break|FloorCover|Stairs|Tar_|IceCover|Vent|Shaved')
OVERLAY=re.compile('shadow|decal|particle|waterfall|ripple|_alp_|ivy|weed|leak|miasma|collision|_seal|_add_|invisible|billboard|effect|_water|cutout',re.I)
SECTOR=re.compile(r'Banc/MainField/[A-J]-[1-8]_(?:Static|Dynamic)\.bcett\.byml\.zs')
LIMIT=750000

def entrances(game):
    # These meshes are in world sectors with a full placement transform,
    # even when their geometry is described by a separate cave group.
    for key in game.index:
        if not SECTOR.fullmatch(key):continue
        for a in game.actors(key):
            name=a['Gyaml']
            if not re.fullmatch('CaveEntrance_[0-9a-fA-F]+',name):continue
            path=f'Model/{name}.Group00.bfres.mc'
            if path in game.index:
                game.models[name]=path
                yield name,a['Translate'],a.get('Rotate'),a.get('Scale'),0

def inventory(game,rows):
    seen=set()
    for n,point,rot,scale,_ in rows:
        if n not in game.models:continue
        if not n.startswith('CaveEntrance_') and (not ACTORS.match(n) or OMIT.search(n)):continue
        x,h,z=point
        if not (-5950<x<5950 and -4950<z<4950 and -130<h<1030):continue
        rot=rot or [0,0,0]
        scale=scale or [1,1,1]
        key=(n,*(round(q,3) for q in point+rot+scale))
        if key in seen:continue
        seen.add(key)
        yield n,point,rot,scale

def build(game,rows,folder):
    folder.mkdir(parents=True,exist_ok=True)
    queue=defaultdict(list)
    stats=Counter()
    names=Counter()
    @lru_cache(maxsize=64)
    def mesh(name):
        pieces=[v for m,v in game.mesh(name,128) if len(v) and not OVERLAY.search(m)
                and not (name.startswith('Obj_IcicleMountain') and 'seal' in m.lower())]
        if not pieces:return
        return np.concatenate(pieces)
    for name,at,rot,scale in inventory(game,rows):
        data=mesh(name)
        if data is None:continue
        mat=Rotation.from_euler('xyz',rot).as_matrix().T
        xyz=(data['xyz']*scale)@mat+(at[0]+5995,at[1]-106,at[2]+4995)
        # The cap, pick surface and rendered sides all share identical
        # quantized coordinates, including at the seams between pages.
        xyz=np.rint(xyz*32).astype('i4')
        lo,hi=xyz.min(axis=1),xyz.max(axis=1)
        span=hi-lo
        keep=((hi[:,1]>-110*32)&(lo[:,1]>-512*32)&(hi[:,1]<960*32)&
              (span.max(axis=1)<550*32)&(span.max(axis=1)>=4))
        if not keep.any():continue
        xyz=xyz[keep]
        normal=(data['norm'][keep]/np.maximum(np.abs(scale),.001))@mat
        # Match the map's NW key light, preserving the source's smooth normals.
        length=np.maximum(np.linalg.norm(normal,axis=-1),.01)
        diffuse=normal@np.array([-.615,.648,-.45])/length
        light=(.82+.45*diffuse)*(.71+.29*data['light'][keep]/255)
        block=np.empty((*xyz.shape[:2],4),'i4')
        block[:,:,:3]=xyz[:,:,[0,2,1]]
        # Store inclination independently of tint. Blending this across
        # faces avoids bright triangles at the boundary between soil and stone.
        slope=np.clip(np.rint(127*np.abs(normal[:,:,1])/length),0,127)
        block[:,:,3]=slope*256+np.rint(128*light)
        mid=xyz.sum(axis=1)//(400*32*3)
        ids=mid[:,0]+30*mid[:,2]
        for idx in np.unique(ids):
            if not 0<=idx<750:continue
            sub=block[ids==idx]
            sub[:,:,0]-=(idx%30)*400*32
            sub[:,:,1]-=(idx//30)*400*32
            if np.max(np.abs(sub))>32767:raise ValueError((name,idx))
            queue[int(idx)].append(sub.astype('<i2'))
        names[name]+=1
    print('placements',sum(names.values()),'models',len(names),'cells',len(queue),flush=True)
    cells=[]
    for idx in sorted(queue):
        tris=np.concatenate(queue.pop(idx)).reshape(-1,4)
        # Spatial runs let a close camera skip out-of-view faces on the GPU.
        center=tris.reshape(-1,3,4)[:,:,:2].sum(axis=1)//(32*3*80)
        ids=np.argsort(center[:,0]+16*center[:,1],kind='stable')
        tris=tris.reshape(-1,3,4)[ids].reshape(-1,4)
        _,ref,order=np.unique(tris.view('V8'),return_index=True,return_inverse=True)
        vertices=tris[ref]
        ids=order.astype('<u4').reshape(-1,3)
        if max(len(ids),len(vertices))>LIMIT:raise ValueError(('Oversize',idx,len(ids)))
        header=struct.pack('<4sII',b'HCR1',len(vertices),len(ids))
        buf=zlib.compress(header+vertices.tobytes()+ids.tobytes(),3)
        dest=folder/f'{idx}.bin'
        tmp=dest.with_suffix('.partial')
        tmp.write_bytes(buf)
        tmp.replace(dest)
        cells.append(idx)
        stats.update(triangles=len(ids),vertices=len(vertices),compressed=len(buf))
        stats['peak']=max(stats['peak'],len(ids))
    stats.update(cells=len(cells),models=len(names),parts=sum(names.values()),
                 stonegrove=sum(v for n,v in names.items() if n.startswith('Obj_IcicleMountain')),
                 groups=sum(n.startswith('CaveEntrance_') for n in names))
    tmp=folder/'index.partial'
    tmp.write_text(json.dumps(dict(format='HCR1',cells=cells,stats=stats),separators=(',',':')),encoding='utf8')
    tmp.replace(folder/'index.json')
    (WORK/'actors.json').write_text(json.dumps(names,indent=1),encoding='utf8')
    print(dict(stats),flush=True)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--romfs',type=Path)
    cli.add_argument('--reuse-survey',action='store_true')
    args=cli.parse_args()
    WORK.mkdir(exist_ok=True,parents=True)
    game=Game(args.romfs or next(p for p in local_folders(ROOT) if (p/'index.json').exists()))
    try:
        survey=ROOT/'.build/mainland/survey.json'
        rows=json.loads(survey.read_bytes()) if args.reuse_survey else placements(game,WORK/'survey.json')
        rows.extend(entrances(game))
        build(game,sorted((r for r in rows if ACTORS.match(r[0]) or r[0].startswith('CaveEntrance_')),key=lambda r:r[0]),OUTPUT/'cliffs')
    finally:
        game.close()
