"""Build the optional 5/8 m local terrain tiles from the player's TerrainArc.

Pages share endpoints with each other and with the atlas's 10 m lattice.
The map ink is used only to mark open water. No colour texture is copied.
"""
import argparse
from functools import lru_cache
import io
import json
from pathlib import Path
import sys
import zipfile
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parent))
from preview import STRIPES, Game, ROOT, OUTPUT, local_folders, morton, unpack_height, _archive
from PIL import Image
import numpy as np
from scipy.ndimage import map_coordinates

N=641
STEP=0.625


def builder(game):
    @lru_cache(maxsize=104)
    def heights(path):
        if path not in game.index:return {}
        return {name.decode()[:10]:unpack_height(data) for name,data in _archive(game.read(path))}

    @lru_cache(maxsize=2)
    def tileset(row):
        return zipfile.ZipFile(STRIPES[row])

    @lru_cache(maxsize=16)
    def water(col,row):
        with Image.open(io.BytesIO(tileset(row//10).read(f'{col}_{row}.webp'))) as src:
            r,g,b=np.asarray(src).astype('i2').transpose(2,0,1)[:3]
            return (b>r+8)&(g>=r+5)&(b>50)

    def tile(col,row):
        xs=col*400+5+np.arange(N)*STEP
        zs=row*400+5+np.arange(N)*STEP
        values=np.full((N,N),np.nan,'f')
        # Start with native close-up data. Only visit parent pages where needed.
        for level in (8,7,6,5,4,3,2):
            edge=16000/(1<<level)
            u=(xs+2000)/edge
            v=(zs+3000)/edge
            for i in range(int(u[0]),int(u[-1])+1):
                x=np.flatnonzero((u>=i)&(u<i+1))
                for j in range(int(v[0]),int(v[-1])+1):
                    z=np.flatnonzero((v>=j)&(v<j+1))
                    patch=values[z[0]:z[-1]+1,x[0]:x[-1]+1]
                    need=np.isnan(patch)
                    if not need.any():continue
                    k=morton(i,j)
                    page=heights(f'TerrainArc/MainField/{level:X}{k&~3:08X}.hght.ta.zs').get(f'5{level}{k:08X}')
                    if page is None:continue
                    coords=np.meshgrid(2+(v[z]-j)*256,2+(u[x]-i)*256,indexing='ij')
                    np.copyto(patch,map_coordinates(page,coords,order=1,prefilter=False),where=need)
            if np.isfinite(values).all():break
        if not np.isfinite(values).any():return None
        # 0 is reserved for holes in the source dataset. Bit 15 carries water.
        words=np.where(np.isfinite(values),np.rint((values+128)*32),0).astype('<u2')
        xx=np.minimum((xs*3).astype(int),35999)
        zz=np.minimum((zs*3).astype(int),29999)
        for i in np.unique(xx//600):
            x=np.where(xx//600==i)[0]
            for j in np.unique(zz//600):
                z=np.where(zz//600==j)[0]
                wet=water(i,j)[np.ix_(zz[z]%600,xx[x]%600)]
                words[np.ix_(z,x)] |= wet.astype('u2')<<15
        # Invertible spatial differences keep smooth plains small on disk.
        words[:,1:]-=words[:,:-1]
        words[1:]-=words[:-1]
        return zlib.compress(words.tobytes(),3)
    return tile


def generate(game,folder,progress=lambda n:None):
    folder.mkdir(exist_ok=True,parents=True)
    make=builder(game)
    covered=[]
    total=0
    for row in range(25):
        for col in range(30):
            idx=30*row+col
            chunk=make(col,row)
            if chunk is None:continue
            path=folder/f'{idx}.bin'
            temp=path.with_suffix('.partial')
            temp.write_bytes(chunk)
            temp.replace(path)
            covered.append(idx)
            total+=len(chunk)
        progress(row+1)
        print('row',row+1,'cells',len(covered),'MiB',round(total/2**20,1),flush=True)
    path=folder/'index.json'
    temp=path.with_suffix('.partial')
    temp.write_text(json.dumps(dict(format='HGT1',cells=covered),separators=(',',':')),encoding='utf8')
    temp.replace(path)


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('--romfs',type=Path)
    args=cli.parse_args()
    game=Game(args.romfs or next(p for p in local_folders(ROOT) if (p/'index.json').exists()))
    try:generate(game,OUTPUT/'ground')
    finally:game.close()
