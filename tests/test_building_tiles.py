"""Local building directory reader and both levels of the optional installed map."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import struct
import sys
import zlib

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'src'))
from building_tiles import BuildingTiles, MAX


def basic():
    with TemporaryDirectory(dir=BASE/'.build') as root:
        data=Path(root)
        assert not BuildingTiles(data).cells
        folder=data/'.landscape'/'mainland'
        folder.mkdir(parents=True)
        index=folder/'index.json'
        path=folder/'0-1.bin'
        header=b'[[0,3,0,0,0,1,1,1,0]]'
        header+=b' '*(-len(header)%4)
        raw=struct.pack('<4sIII',b'HYC2',len(header),3,3)+header+bytes(48)+struct.pack('<3I',2,1,0)
        info=[len(raw),1,1,0,0,0,1,1,1]
        for payload in [b'[]',b'{',b'a'*160001,b'{"format":"other","cells":[]}']:
            index.write_bytes(payload)
            assert not BuildingTiles(data).cells
        index.write_text(json.dumps(dict(format='HYC2',cells=[
            ['../outside',info,None],[-1,info,None],[True,info,None],[750,info,None],
            [1,[MAX+1,*info[1:]],None],[2,[*info[:3],2,*info[4:]],None],
            [0,info,None],[0,None,info]])),encoding='utf8')
        loader=BuildingTiles(data)
        assert loader.cells==[[0,info,None]]
        assert loader.get('0-1') is None
        packed=zlib.compress(raw)
        for content in (packed[:-1],packed+b'X',zlib.compress(b'x'*50000),zlib.compress(b'BAD!'+raw[4:]),b''):
            path.write_bytes(content)
            assert loader.get('0-1') is None
        path.write_bytes(packed)
        assert loader.get('0-1')==raw
        assert all(loader.get(name) is None for name in ('0-0','00-1','0-1.bin','../0-1','0-1/'))
    print('PASS absent, malformed, compressed and valid building data')


def installed():
    import numpy as np
    data=BASE/'data'
    loader=BuildingTiles(data)
    meta=json.loads((data/'.landscape'/'mainland'/'index.json').read_bytes())
    assert loader.cells==meta['cells'] and len(loader.cells)==meta['stats']['cells']
    for level,name in [(1,'hi'),(0,'lo')]:
        parts=tris=0
        for cell,hi,lo in loader.cells:
            info=hi if level else lo
            if not info:continue
            key=f'{cell}-{level}'
            raw=loader.get(key)
            assert raw and len(raw)==info[0],key
            _,length,n,count=struct.unpack_from('<4sIII',raw)
            groups=json.loads(raw[16:16+length])
            assert len(groups)==info[2] and count==info[1]*3
            end=0
            for start,size,x,y,z,a,b,c,h in groups:
                assert start==end and size>0 and size%3==0 and x<=a and y<=b and z<=c
                assert all(abs(v)<8000 for v in (x,y,z,a,b,c,h))
                end+=size
            assert end==count
            idx=np.frombuffer(raw,dtype='<u4',offset=16+length+n*16)
            assert len(idx)==count and idx.max()<n,key
            parts+=len(groups)
            tris+=count//3
        assert tris==meta['stats'][name]
        if level:assert parts==meta['stats']['parts']
        print('PASS',name,parts,'parts',tris,'triangles')
    print('PASS',len(loader.paths),'files across',len(loader.cells),'cells')


if __name__=='__main__':
    basic()
    if '--local' in sys.argv:installed()
