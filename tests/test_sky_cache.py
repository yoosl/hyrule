"""Opt-in local QA. Run after generating a Sky model from the player's game."""
from pathlib import Path
import collections
import json
import math
import struct
import sys

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'src'),str(BASE/'.build/deps')]
from sky import SkyJob


def check():
    job=SkyJob(BASE,BASE/'data')
    assert job.status()['ready'], 'Generate the local Sky model first'
    def read(key):
        return job.read(job.directory.revision,key)

    models,zones,frames,pages,grouping=json.loads(read('catalog'))
    ranges={row[0] for row in grouping['bounds']}
    assert len(ranges)>=60 and len(set(grouping['terrain']))==2
    assert set(grouping['terrain'])<=ranges
    assert len(frames)==2 and len(pages)==len(set(pages))
    samples=memoryview(read('h0')).cast('h')
    remaining={i for i,v in enumerate(samples) if v}
    measured=len(remaining)
    names=collections.Counter()
    shrines=[]
    seen=set()
    for cell,count,*limits in zones:
        owners=grouping['cells'][str(cell)]
        assert len(owners)==count and set(owners)<=ranges
        records=read('s'+str(cell))
        assert len(records)==count*52
        for item in struct.iter_unpack('<I12f',records):
            assert item not in seen
            seen.add(item)
            index,*t=item
            name,_,_,*box=models[index]
            names[name]+=1
            if name=='DgnObj_ZonauShrineEntrance_A_01':
                shrines.append((t[0],-t[2],t[1]+box[4]))
            # Broad-phase coverage test only. The UI test also casts rays
            # against visible triangles at each actual shrine marker.
            rect=[]
            for j in range(3):
                origin=t[j]
                span=[(t[3+3*i+j]*box[i],t[3+3*i+j]*box[i+3]) for i in range(3)]
                lo=origin+sum(min(r) for r in span)
                hi=origin+sum(max(r) for r in span)
                assert limits[j]-.01<=lo<=hi<=limits[j+3]+.01
                rect.extend((lo,hi))
            x,X,y,Y,z,Z=rect
            for j in range(max(0,math.floor((z+4990)/10)),min(1000,math.floor((Z+5010)/10)+1)):
                for i in range(max(0,math.floor((x+5990)/10)),min(1200,math.floor((X+6010)/10)+1)):
                    point=j*1200+i
                    if point in remaining and y-20<=samples[point]/4<=Y+20:
                        remaining.remove(point)
    assert not remaining, (len(remaining),sorted(remaining)[:10])
    assert len(seen)==job.directory.counts['objects']
    assert names['SkyObj_AncientMemoryIsland_A_01']==13
    assert names['SkyObj_SphereIsland_A_02']==3
    for temple in ('Wind','Water'):
        assert names['DgnObj_LargeDungeon'+temple+'_A_01']==1
        assert not names['SkyObj_LargeDungeon'+temple+'_A_01']
    assert names['SkyObj_WaterFallStone_A_01']>0
    world=json.loads((BASE/'data/world.json').read_bytes())
    targets=[p[1:4] for p in world['rows']['shrine'] if p[0]==1]
    assert len(targets)==len(shrines)==32
    for p in targets:
        nearest=min(shrines,key=lambda q:math.dist(p,q))
        assert math.dist(p,nearest)<2, (p,nearest)
        shrines.remove(nearest)
    print('PASS',len(seen),'unique instances,',len(names),'models,',measured,
          'survey samples within bounds, 32 aligned shrine entrances and both temples.')


if __name__=='__main__':
    check()
