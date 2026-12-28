"""Match surface chasm mouths to the local scene and map, in east/south units."""
import json
import math
from pathlib import Path
from functools import lru_cache
import sys
import io
import zipfile

sys.path.insert(0,str(Path(__file__).resolve().parent))
from preview import Game,ROOT,OUTPUT,local_folders
from PIL import Image
import numpy as np
from scipy.ndimage import gaussian_filter1d

# These shafts begin below intact land, water or a cave ceiling. Do not
# project underground entrances through the surface or cut the tree in half.
COVERED={'CentralHyrule_0028','CentralHyrule_0029','Firone_0018','Hebra_0043',
         'HyruleForest_0004','Lanayru_0062','Lanayru_0063'}


@lru_cache(maxsize=16)
def readtile(col,row):
    with zipfile.ZipFile(ROOT/f'data/hd/ground-{row//10}.zip') as f:
        return np.asarray(Image.open(io.BytesIO(f.read(f'{col}_{row}.webp'))))[:,:,:3]


def samples(x,z):
    u=np.floor((x+6000)*3).astype(int)
    v=np.floor((z+5000)*3).astype(int)
    bins=(u//600)+(v//600)*60
    result=np.empty((*u.shape,3),'i2')
    for code in np.unique(bins):
        cut=bins==code
        result[cut]=readtile(code%60,code//60)[v[cut]%600,u[cut]%600]
    return result


def profile(x,z):
    r=np.arange(0,70,.25)[None,:]
    a=np.arange(128)[:,None]*(2*np.pi/128)
    p=samples(x+r*np.cos(a),z+r*np.sin(a))
    outside=(p[:,:,0]>59)|(p[:,:,1]>39)|(p[:,:,2]>11)
    first=np.argmax(np.c_[outside,np.ones(128)],1)*.25
    median=np.median(first)
    if not 2.5<median<68:raise ValueError((x,z,median))
    return gaussian_filter1d(np.clip(first,median*.55,median*1.55),1.35,mode='wrap')


def generate(game):
    result=[]
    for path in sorted(game.index):
        if not (path.startswith('Banc/MainField/DeepHole/') and path.endswith('_Static.bcett.byml.zs')):continue
        actors=game.actors(path)
        ref=next((a for a in actors if a['Gyaml'].startswith(('Cave_','Well_'))),None)
        if not ref:continue
        key=ref['Gyaml'].removeprefix('Cave_')
        if key in COVERED:continue
        x,y,z=ref['Translate']
        base=y-106
        # For the floating castle, the Area is the shaft and the Cave origin
        # is at the entrance to a passage. The atlas paints the castle above.
        if key=='CentralHyrule_0004':
            x,_,z=next(a['Translate'] for a in actors if a['Gyaml']=='Area')
            radius=103
            base=29
        elif key=='Eldin_0019':
            radius=36
            base=688
        elif key.startswith('Well_'):
            radius=1.32
        else:
            if key=='Firone_0031':
                x+=10
                base=-37
            base=dict(Akkala_0006=89,GerudoDesert_0048=67,GerudoHighlands_0013=-97,
                      HateruWest_0010=6,FirstPlateau_0005=164).get(key,base)
            radius=None
        if radius is None:
            shape=profile(x,z)
        else:
            t=np.arange(128)*math.pi/64
            shape=radius*(1+(.033*np.cos(5*t)+.025*np.sin(8*t) if radius>3 else t*0))
        result.append([key,round(x,2),round(z,2),round(base,2),np.round(shape,2).tolist()])
    dst=OUTPUT/'shafts.json'
    tmp=dst.with_suffix('.partial')
    tmp.write_text(json.dumps(result,separators=(',',':')),encoding='utf8')
    tmp.replace(dst)
    print(len(result),'surface mouths',len(COVERED),'covered entrances left intact')


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument('--romfs',type=Path)
    opt=parser.parse_args()
    game=Game(opt.romfs or next(p for p in local_folders(ROOT) if (p/'index.json').exists()))
    try:generate(game)
    finally:game.close()
