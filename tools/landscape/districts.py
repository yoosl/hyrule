"""Generate optional street-level terrain and 2D outlines in main settlements."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from mainland import Game,ROOT,OUTPUT,WORK,selected,local_folders,placements,accepted
from preview import batch
from building_tiles import DISTRICTS
from scenery import plan_sections
from scipy.spatial.transform import Rotation
import json
import argparse
import re
import numpy as np

def plans(game,items,x,z,r):
    for name,point,rot,scale in items:
        if not re.search('House|Mayor|Hotel|Labo_|Barn|Chapel|Gate_|Bridge|StoneTower|Hall|Mill_|Church|TempleOfTime|Shed|Pharmacy|Tailor|StableHostel_A|StableHostelSnow|BaseCamp(?:Observatory|Tower|Shop|Wall_)|Cannon_A|Fort_|Workshop|SunShade|Tent_',name):continue
        if re.search('Door|Fence|GateBridge|Parts|Ladder|Board|Pillar|Shutter|Well|Flag|Roof|Chair|Post|Pole|Curtain|Quarry|Lamp|Sign|Scaffold|Broken|StoneTower_A_02',name):continue
        if abs(point[0]-x)>r or abs(point[2]-z)>r:continue
        key=next((k for k in ('Far_'+name,name) if k in game.models),None)
        if key is None:continue
        rows=game.mesh(key,2)
        if not rows:continue
        p=np.concatenate([t for _,t in rows]).reshape(-1,3)
        if len(p)<30:continue
        p=(p*scale)@Rotation.from_euler('xyz',rot).as_matrix().T+point
        size=np.ptp(p,axis=0)[[0,2]]
        if size.max()>175 or size.min()<3:continue
        yield from plan_sections(p,point[1],'Bridge' in name)

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--romfs',type=Path)
    cli.add_argument('areas',nargs='*')
    args=cli.parse_args()
    game=Game(args.romfs or next(d for d in local_folders(ROOT) if (d/'index.json').exists()))
    WORK.mkdir(exist_ok=True,parents=True)
    OUTPUT.mkdir(exist_ok=True,parents=True)
    try:
        src=WORK/'survey.json'
        records=json.loads(src.read_bytes()) if src.exists() else placements(game,src,accepted)
        items=list(selected(game,records))
        for key in args.areas or DISTRICTS:
            zone=DISTRICTS[key]
            batch(game,key,zone,plans(game,items,*zone))
    finally:
        game.close()
