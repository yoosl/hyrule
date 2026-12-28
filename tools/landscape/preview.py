"""Build the three private landscape samples. No game files are written.
Build dependencies are intentionally separate from the Windows desktop client.
See README.md in this directory for the model reader and map format credits.
"""
import argparse
from functools import lru_cache
import io
import json
import math
import os
from pathlib import Path
import struct
import subprocess
import sys
import zipfile

import contourpy
import numpy as np
from PIL import Image
from scipy.ndimage import gaussian_filter, map_coordinates

ROOT=Path(__file__).resolve().parents[2]
if not getattr(sys,"frozen",False):sys.path[:0]=[str(Path(__file__).resolve().parent),str(ROOT/'src')]
import zstandard as zs
from scene_reader import scene
from map_icons import _archive,local_folders
from scenery import buildings,simplify

# East and south in metres. Bounds coincide exactly with vertices in the 10m grid.
AREAS={'castle':(-255,-995,520),'village':(3415,2155,480),'peaks':(1355,1755,600)}
STEP=1.25
STRIPES=[ROOT/f'data/hd/ground-{i}.zip' for i in range(5)]
OUTPUT=ROOT/'data/.landscape'
WORK=ROOT/'.build/landscape-study'

class Game:
    def __init__(self,folder):
        self.index={e['path']:e for e in json.loads((folder/'index.json').read_bytes())['files']}
        self.fp=(folder/'romfs.bin').open('rb')
        self.ds={0:zs.ZstdDecompressor()}
        for _,buf in _archive(self.read('Pack/ZsDic.pack.zs')):
            d=zs.ZstdCompressionDict(buf)
            self.ds[d.dict_id()]=zs.ZstdDecompressor(dict_data=d)
        self.models={k.split('.')[1]:k for k in self.index if k.startswith('Model/') and k.endswith('.bfres.mc')}
        self.proc=None

    def raw(self,k):
        e=self.index[k]
        if not 0<e['size']<=16<<20:raise ValueError(k)
        self.fp.seek(e['offset'])
        return self.fp.read(e['size'])

    def read(self,k):
        raw=self.raw(k)
        return self.ds[zs.get_frame_parameters(raw).dict_id].decompress(raw,max_output_size=32<<20)

    def actors(self,path):
        return scene(self.read(path)).get('Actors',[])

    @lru_cache(maxsize=96)
    def mesh(self,key,level):
        if self.proc is None:
            env=os.environ.copy()
            if not getattr(sys,'frozen',False):
                env['PATH']=str(Path(os.environ['ProgramFiles'])/'Git/mingw64/bin')+';'+env['PATH']
            self.proc=subprocess.Popen([WORK/'ReadMesh.exe'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                       env=env,creationflags=subprocess.CREATE_NO_WINDOW)
        p=self.proc
        b=self.raw(self.models[key])
        p.stdin.write(struct.pack('<IB',len(b),level)+b)
        p.stdin.flush()
        size,=struct.unpack('<I',p.stdout.read(4))
        if size>67108864:raise ValueError('Unexpected geometry')
        buf=io.BytesIO(p.stdout.read(size))
        chunks=[]
        while buf.tell()<size:
            name=buf.read(int.from_bytes(buf.read(4),'little')).decode()
            n,=struct.unpack('<I',buf.read(4))
            if level&128:
                layout=np.dtype([('xyz','<f4',3),('norm','i1',3),('light','u1')])
                a=np.frombuffer(buf.read(n*16),layout).reshape(-1,3)
            else:
                a=np.frombuffer(buf.read(n*12),'<f4').reshape(-1,3,3)
            chunks.append((name,a))
        return chunks

    def close(self):
        self.fp.close()
        if self.proc is not None:
            self.proc.stdin.write(bytes(4))
            self.proc.stdin.close()
            self.proc.wait(timeout=10)

def morton(x,y):
    return sum((((x>>i)&1)+2*((y>>i)&1))<<(2*i) for i in range(8))

def unpack_height(payload):
    # TerrainArc row deltas use two interleaved nibble planes and signed high bytes.
    a=np.frombuffer(payload,dtype='u1',count=135200)
    pair=np.stack((a[:67600]>>4,a[:67600]&15),axis=1).reshape(2,260,260).astype('i4')
    dz=pair[0]-8+16*(pair[1]-7)+a[67600:].reshape(260,260).astype('i4')*256
    h=np.cumsum(dz,axis=1,dtype='i4')&65535
    h[h>=64512]=0
    return h.astype('f')*(800/65536)-106

def arc(game,xs,zs,castle=False):
    # Finer levels are sparse. Overlay resident children on their coarser parents.
    field,code,size,levels=('HyruleCastlePlatform',1,1000,(1,2,3)) if castle else ('MainField',5,16000,(4,5,6,7))
    a=np.full((len(zs),len(xs)),np.nan,dtype='f')
    for level in levels:
        edge=size/(1<<level)
        ix=(xs+size/2)/edge
        iz=(zs+size/2)/edge
        pages={}
        for i in np.unique(ix.astype(int)):
            for j in np.unique(iz.astype(int)):
                n=morton(int(i),int(j))
                key=f'TerrainArc/{field}/{level:X}{n&~3:08X}.hght.ta.zs'
                if key not in game.index:continue
                if key not in pages:pages[key]={k.decode()[:10]:v for k,v in _archive(game.read(key))}
                data=pages[key].get(f'{code}{level}{n:08X}')
                if data is None:continue
                x=np.flatnonzero((ix>=i)&(ix<i+1))
                z=np.flatnonzero((iz>=j)&(iz<j+1))
                coords=np.meshgrid(2+(iz[z]-j)*256,2+(ix[x]-i)*256,indexing='ij')
                a[np.ix_(z,x)]=map_coordinates(unpack_height(data),coords,order=1)
    if not np.isfinite(a).all():raise ValueError('Incomplete region '+field)
    return a

def map_masks(xs,zs):
    # Trace the registered map ink, not navigation rails (some run through caves).
    x0,z0=int(xs[0]+6000),int(zs[0]+5000)
    width=int(xs[-1]-xs[0])
    roads=np.zeros((width*3,width*3),'u1')
    water=np.zeros_like(roads)
    for j in range(z0//200,(z0+width-1)//200+1):
        with zipfile.ZipFile(STRIPES[j//10]) as tiles:
            for i in range(x0//200,(x0+width-1)//200+1):
                with Image.open(io.BytesIO(tiles.read(f'{i}_{j}.webp'))) as img:
                    r,g,b=np.asarray(img).astype('i2').transpose(2,0,1)[:3]
                x=(i*200-x0)*3
                z=(j*200-z0)*3
                l=max(0,x);t=max(0,z)
                end=min(width*3,x+600);bottom=min(width*3,z+600)
                src=np.s_[t-z:bottom-z,l-x:end-x]
                roads[t:bottom,l:end]=((r>=144)&(g>132)&(r-g<19)&(g-b>41))[src]
                water[t:bottom,l:end]=((b>r+8)&(g>=r+5)&(b>50))[src]
    return water,roads

def paths(mask,kind):
    paths=[]
    v=gaussian_filter(mask.astype('f'),1.95)
    tracer=contourpy.contour_generator(z=v,fill_type='OuterOffset')
    for xy in tracer.lines(.49):
        if len(xy)<28:continue
        line=(xy+.5)/3
        if np.ptp(line,axis=0).max()>3:paths.append((kind,simplify(line,.08)))
    # Filled polygons include openings at the cache boundary. Keep these separate
    # from the visible outlines to avoid drawing a straight line across a river.
    shapes,cuts=tracer.filled(.49,2.)
    for shape,edges in zip(shapes,cuts):
        for i,j in zip(edges,edges[1:]):
            xy=(shape[i:j]+.5)/3
            if len(xy)>=28 and np.ptp(xy,axis=0).max()>3:
                paths.append((kind+7,simplify(xy,.08)))
    return paths

def contour_lines(grid,mask):
    result=[]
    g=gaussian_filter(grid,1.6)
    cg=contourpy.contour_generator(z=np.ma.array(g,mask=mask),chunk_size=128)
    for h in range(math.ceil(g.min()/10)*10,math.ceil(g.max()),10):
        for path in cg.lines(h):
            if len(path)<4:continue
            result.append((3 if h%50==0 else 2,path*STEP))
    return result

def batch(game,name,zone=None,plans=None):
    x,z,r=zone or AREAS[name]
    xs=x+np.arange(-r,r+.01,STEP)
    zs=z+np.arange(-r,r+.01,STEP)
    ground=arc(game,xs,zs)
    water,roads=map_masks(xs,zs)
    # Mask the river beds so the client can preserve water levels on the HD grid.
    sample=np.clip(np.rint(np.arange(len(xs))*3*STEP-.5).astype(int),0,len(water)-1)
    wet=water[np.ix_(sample,sample)]
    plateau=np.array([],'f')
    if name=='castle':
        # Registered against the overhanging castle band in the UI height grid.
        plateau=arc(game,-475+np.arange(361)*STEP+254,-1235+np.arange(345)*STEP+944,True)
    traces=paths(water,0)+paths(roads,1)
    source=ground.copy()
    source[wet>0]=np.nan
    if name=='castle':
        source[(xs[None,:]+254)**2+(zs[:,None]+1010)**2<181**2]=np.nan
    traces+=contour_lines(ground,~np.isfinite(source))
    if zone is None:
        geometry,groups,footprints=buildings(game,name,x,z,r)
    else:
        geometry,groups,footprints=b'',[],plans or []
    traces.extend((kind,p-[xs[0],zs[0]]) for kind,p in footprints)
    vectors=bytearray()
    counter=[0]*9
    for kind,path in traces:
        if len(path)>64000:raise ValueError('Oversized path')
        counter[kind]+=1
        vectors+=struct.pack('<HH',kind,len(path))+np.rint(path*16).astype('<i2').tobytes()
    meta=dict(id=name,x=x,z=z,r=r,step=STEP,n=len(xs),platform=plateau.size,
              vectors=len(vectors),groups=groups,paths=counter)
    header=json.dumps(meta,separators=(',',':')).encode()
    header+=b' '*(-len(header)%4)
    pack=OUTPUT/(name+'.bin')
    temp=pack.with_suffix('.partial')
    with temp.open('wb') as f:
        f.write(struct.pack('<4sI',b'HYL1',len(header)))
        f.write(header)
        for a in (ground,plateau):f.write(np.rint(a*32).astype('<i2').tobytes())
        f.write(wet.tobytes())
        f.write(bytes(-f.tell()%4))
        f.write(vectors)
        f.write(geometry)
    temp.replace(pack)
    print(name,len(xs),'samples/side,',len(groups),'parts,',len(geometry)//36,'triangles, paths',counter,
          'size',round(pack.stat().st_size/2**20,2),'MiB',flush=True)

if __name__=='__main__':
    cmd=argparse.ArgumentParser()
    cmd.add_argument('areas',nargs='*')
    cmd.add_argument('--romfs',type=Path)
    args=cmd.parse_args()
    game=Game(args.romfs or next(path for path in local_folders(ROOT) if (path/'index.json').exists()))
    OUTPUT.mkdir(exist_ok=True,parents=True)
    try:
        for name in args.areas or AREAS:batch(game,name)
    finally:
        game.close()
