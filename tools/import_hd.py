"""Read native level 00 resources from an installed game's indexed romfs.
Build-only dependency. Nothing in the game folder is opened for writing.
"""
from pathlib import Path
import argparse, collections, concurrent.futures, io, json, os, re, struct, sys, zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.build/formats'))
import numpy as np
from PIL import Image
import texture2ddecoder as decoder
import zstandard

LAYERS={'ground':'G','sky':'S','depths':'U'}
SOURCE=3000
EDGE=600
PIECES=SOURCE//EDGE

# 3000 x 3000, ASTC 12x12, one 16-byte block per cell, 16 GOB block height.
_y,_x=np.indices((250,250))
ADDRESS=((_y//128)*63*8192+(_x//4)*8192+((_y%128)//8)*512+
         (_x%4//2)*256+(_y%8//2)*64+_x%2*32+_y%2*16)//16

def read_texture(file,record):
    file.seek(record['offset'])
    raw=file.read(record['size'])
    data=zstandard.ZstdDecompressor().decompress(raw,max_output_size=4*1024*1024)
    h=data.index(b'BRTI')
    dim=struct.unpack_from('<II',data,h+0x24)
    if (data[:4]!=b'BNTX' or dim!=(SOURCE,SOURCE) or data[h+0x1d]!=0x3a or
            data[h+0x34]&7!=4 or struct.unpack_from('<I',data,h+0x50)[0]!=1032192):
        raise ValueError('Unexpected 00 texture: '+record['path'])
    cells=np.frombuffer(data,'V16',64512,data.index(b'BRTD')+16)
    bgra=decoder.decode_astc(cells[ADDRESS].tobytes(),SOURCE,SOURCE,12,12)
    return Image.frombytes('RGBA',dim,bgra,'raw','BGRA')

def reference(images,layer,ix,iy):
    """Match only the story-state variant of the same map cell against the existing atlas."""
    z=5 if layer=='sky' else 6
    side=500 if z==5 else 1000
    bx,by=ix*side,iy*side
    ref=np.zeros((side,side,3),dtype='uint8')
    for x in range(bx//256,(bx+side-1)//256+1):
        for y in range(by//256,(by+side-1)//256+1):
            left,top=x*256-bx,y*256-by
            x0,x1=max(left,0),min(left+256,side)
            y0,y1=max(top,0),min(top+256,side)
            path=f'tiles/{layer}/{z}/{x}_{y}.webp'
            tile=np.asarray(Image.open(io.BytesIO(images.read(path))).convert('RGB'))
            ref[y0:y1,x0:x1]=tile[y0-top:y1-top,x0-left:x1-left]
    return ref[::4,::4].astype('float32')

def convert(args):
    layer,ix,iy,candidates,rom=args
    best=1e6
    with zipfile.ZipFile(ROOT/'data/images.zip') as old, (rom/'romfs.bin').open('rb') as src:
        ref=reference(old,layer,ix,iy)
        for meta in candidates:
            frame=read_texture(src,meta)
            pixels=np.asarray(frame)
            stride=SOURCE//len(ref)
            center=2 if layer=='sky' else 1
            sample=pixels[center::stride,center::stride,:3]
            error=float(np.abs(sample-ref).mean())
            if error<best:
                best=error
                picked=frame
                which=meta['path'].split('/')[-1]
    if best>16:
        raise ValueError((layer,ix,iy,which,best))
    output=[]
    for x in range(PIECES):
        for y in range(PIECES):
            raw=io.BytesIO()
            block=picked.crop((x*EDGE,y*EDGE,(x+1)*EDGE,(y+1)*EDGE))
            block.save(raw,format='WEBP',quality=96,method=3)
            name=f'{ix*PIECES+x}_{iy*PIECES+y}.webp'
            output.append((name,raw.getvalue()))
    return which,round(best,3),output

def build(rom,workers):
    groups=collections.defaultdict(list)
    records=json.loads((rom/'index.json').read_text('utf-8-sig'))['files']
    for item in records:
        m=re.fullmatch(r'UI/Map/MainField/([GSU])_(\d\d)-(\d\d)_00((?:_[TAB]+)*)\.bntx\.zs',item['path'])
        if m:groups[m[1],int(m[2]),int(m[3])].append(item)
    dest=ROOT/'data/hd'
    dest.mkdir(exist_ok=True)
    manifest=[]
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers) as exe:
        for layer,token in LAYERS.items():
            for stripe in range(5):
                jobs=[]
                for ix in range(12):
                    for iy in (stripe*2,stripe*2+1):
                        candidates=groups[token,ix,iy]
                        if not candidates:raise ValueError(('not found',layer,ix,iy))
                        jobs.append((layer,ix,iy,candidates,rom))
                path=dest/f'{layer}-{stripe}.zip'
                part=path.with_suffix('.partial')
                with zipfile.ZipFile(part,'w',compression=zipfile.ZIP_STORED) as archive:
                    for name,error,blocks in exe.map(convert,jobs):
                        manifest.append({'name':name,'deviation':error})
                        for key,payload in blocks:
                            archive.writestr(zipfile.ZipInfo(key),payload)
                    assert len(archive.namelist())==24*PIECES**2
                part.replace(path)
                print(path.name,round(path.stat().st_size/1048576,2),'MiB, source cells',len(manifest),flush=True)
    assert len(manifest)==360
    (dest/'sources.json').write_text(json.dumps(dict(sourceEdge=SOURCE,tileEdge=EDGE,metersPerTile=200,
        files=manifest),indent=2)+'\n',encoding='utf8',newline='\n')
    print('Max absolute mean pixel error vs registered overview:',max(r['deviation'] for r in manifest))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('romfs',type=Path)
    p.add_argument('--workers',type=int,default=min(os.cpu_count() or 1,6))
    opts=p.parse_args()
    build(opts.romfs,opts.workers)
