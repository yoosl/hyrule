"""Data bounds, corrupt level recovery and high-resolution tile seams."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import struct
import sys
import zlib

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'src'))
from ground_tiles import GroundTiles,TILE_BYTES,join_cliffs


def test_loader():
    with TemporaryDirectory(dir=BASE/'.build') as root:
        home=Path(root)
        assert GroundTiles(home).cells==[]
        folder=home/'.landscape'/'ground'
        folder.mkdir(parents=True)
        index=folder/'index.json'
        payload=folder/'0.bin'
        shafts=folder.parent/'shafts.json'
        for buf in (b'{',b'{}',b'{"format":"HGT1","cells":[750]}',b'{"format":"HGT1","cells":[true]}'):
            index.write_bytes(buf)
            assert not GroundTiles(home).cells
        index.write_bytes(b'{"format":"HGT1","cells":[0]}')
        good=['Well_0004',100,200,15,[1.32]*128]
        shafts.write_text(json.dumps([good,['broken',2,3,5,[0]*128],['bad',3,9,7,[2]*19],None]))
        local=GroundTiles(home)
        assert local.mouths==[good]
        for key in ('0','../0','-1','00','1','10.bin'):
            assert local.get(key) is None
        raw=bytes(TILE_BYTES)
        ok=zlib.compress(raw)
        for part in (b'?',ok[:-1],ok+b'X',zlib.compress(raw+b'X'),zlib.compress(raw[:-1])):
            payload.write_bytes(part)
            assert local.get('0') is None
        payload.write_bytes(ok)
        assert local.get('0')==raw and not local.get('00')
        cliffs=folder.parent/'cliffs'
        cliffs.mkdir()
        info=cliffs/'index.json'
        info.write_text('{"format":"HCR1","cells":[0,1]}')
        local=GroundTiles(home)
        assert local.cliffs=={0} and local.surface('0')==raw and local.surface('01') is None
        face=cliffs/'0.bin'
        mesh=struct.pack('<4sII12hIII',b'HCR1',3,1,0,0,1,0,0,20,1,0,20,0,1,0,0,1,2)
        for data in (b'',mesh[:-1],mesh+b'X',b'xxxx'+mesh[4:],mesh[:4]+b'\xff'*4+mesh[8:]):
            face.write_bytes(zlib.compress(data))
            assert local.surface('0')==raw
        face.write_bytes(zlib.compress(mesh)+b'x')
        assert local.surface('0')==raw
        face.write_bytes(zlib.compress(mesh))
        assert local.surface('0')==raw+b'\0\0'+mesh and local.get('0')==raw
        local.supplement = {0:mesh}.get
        combined = local.surface('0')[TILE_BYTES+2:]
        assert combined == (struct.pack('<4sII',b'HCR1',6,2)+mesh[12:36]*2+
                            struct.pack('<6I',0,1,2,3,4,5))
        for damaged in (mesh[:-1],mesh+b'X',mesh[:-4]+struct.pack('<I',3),b'xxxx'+mesh[4:]):
            assert join_cliffs(mesh,damaged)==mesh
        info.write_text('{"format":"HCR1","cells":[0],"stats":{"stonegrove":85}}')
        assert GroundTiles(home).stonegrove
        info.write_text('{"format":"HCR1","cells":[false]}')
        assert GroundTiles(home).surface('0')==raw
    print('PASS absent cache, path bounds, invalid profiles, truncation and overlong tiles')


def check_installed():
    import numpy as np
    local=GroundTiles(BASE/'data')
    assert local.cells==list(range(750))
    assert len(local.mouths)==len(set(entry[0] for entry in local.mouths))==32
    lower={}
    seams=nonzero=0
    for idx in local.cells:
        buf=local.get(str(idx))
        assert buf and len(buf)==TILE_BYTES
        data=np.frombuffer(buf,'<u2').reshape(641,641)
        a=data.cumsum(axis=0,dtype='u2').cumsum(axis=1,dtype='u2')
        assert (a&32767).max()<27000
        nonzero+=int(np.count_nonzero(a&32767))
        if idx%30:
            assert np.array_equal(last,a[:,0]),idx
            seams+=1
        if idx>=30:
            assert np.array_equal(lower[idx%30],a[0,:]),idx
            seams+=1
        last=a[:,-1].copy()
        lower[idx%30]=a[-1,:].copy()
    if local.cliffs:
        total=peak=0
        for idx in sorted(local.cliffs):
            page=local.surface(str(idx))
            start=TILE_BYTES+2
            assert page and page[start:start+4]==b'HCR1',idx
            vertices,faces=struct.unpack_from('<II',page,start+4)
            pts=np.frombuffer(page,'<i2',vertices*4,start+12).reshape(-1,4)
            ids=np.frombuffer(page,'<u4',offset=start+12+vertices*8)
            assert len(ids)==faces*3 and ids.max()<vertices
            assert np.all(pts[:,3]>=0) and np.all(pts[:,2]<960*32)
            total+=faces
            peak=max(peak,faces)
        stats=json.loads((local.folder.parent/'cliffs'/'index.json').read_bytes())['stats']
        assert stats['triangles']==total and stats['peak']==peak and stats['cells']==len(local.cliffs)
        print('PASS',len(local.cliffs),'indexed rock pages,',total,'triangles, peak',peak)
    assert nonzero>200000000
    print('PASS',len(local.cells),'cells,',seams,'matching edges,',nonzero,'valid samples,',len(local.mouths),'shafts')


if __name__=='__main__':
    test_loader()
    if '--local' in sys.argv:check_installed()
