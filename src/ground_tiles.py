"""Bounded access to optional local terrain samples and surveyed chasm mouths."""
import json
import re
import struct
import zlib
from array import array

TILE_BYTES=641*641*2
CLIFF_LIMIT=750000
MAX_CLIFF_BYTES=12+CLIFF_LIMIT*20


def join_cliffs(base, extra):
    """Append the missing rock runs without changing the existing page's indices."""
    nv,nt=struct.unpack_from('<II',base,4)
    if len(extra)<12 or extra[:4]!=b'HCR1':return base
    v,t=struct.unpack_from('<II',extra,4)
    if not (3<=v<=CLIFF_LIMIT-nv and 1<=t<=CLIFF_LIMIT-nt and len(extra)==12+8*v+12*t):
        return base
    indices=array('I',extra[12+8*v:])
    if max(indices)>=v:return base
    shifted=array('I',(i+nv for i in indices))
    return b''.join((struct.pack('<4sII',b'HCR1',nv+v,nt+t),
                     base[12:12+8*nv],extra[12:12+8*v],base[12+8*nv:],shifted))


def manifest(path,limit):
    if path.is_symlink() or path.stat().st_size>limit:return None
    return json.loads(path.read_bytes())


class GroundTiles:
    def __init__(self,data):
        self.folder=data/'.landscape'/'ground'
        self.cells=[]
        self.mouths=[]
        self.cliffs=set()
        self.stonegrove=False
        self.supplement=None
        try:
            if self.folder.parent.is_symlink() or self.folder.is_symlink():return
            index=manifest(self.folder/'index.json',8192)
            if not isinstance(index,dict) or index.get('format')!='HGT1':return
            ids=index.get('cells')
            if (isinstance(ids,list) and len(ids)<=750 and
                all(type(i)==int and 0<=i<750 for i in ids)):
                self.cells=sorted(set(ids))
        except (ValueError,RecursionError,OSError):
            pass
        try:
            cliffs=self.folder.parent/'cliffs'
            index=None if cliffs.is_symlink() else manifest(cliffs/'index.json',8192)
            if isinstance(index,dict) and index.get('format')=='HCR1':
                ids=index.get('cells')
                if (isinstance(ids,list) and len(ids)<=750 and
                    all(type(i)==int and 0<=i<750 for i in ids)):
                    self.cliffs=set(ids).intersection(self.cells)
                    stats=index.get('stats')
                    self.stonegrove=isinstance(stats,dict) and bool(stats.get('stonegrove'))
        except (ValueError,RecursionError,OSError):
            pass
        try:
            entries=manifest(self.folder.parent/'shafts.json',96000)
            if not isinstance(entries,list) or len(entries)>64:return
            for row in entries:
                if not isinstance(row,list) or len(row)!=5:continue
                name,x,z,y,radii=row
                if not isinstance(name,str) or not re.fullmatch(r'[A-Za-z0-9_]{1,48}',name):continue
                if not all(type(v) in (int,float) and abs(v)<6000 for v in (x,z,y)):continue
                if not -150<y<960 or abs(z)>4900:continue
                if not isinstance(radii,list) or len(radii)!=128:continue
                if not all(type(r) in (int,float) and 1<=r<=160 for r in radii):continue
                self.mouths.append(row)
        except (ValueError,RecursionError,OSError):
            pass

    def surface(self,key):
        """An optional aligned mesh follows the unmodified height page."""
        ground=self.get(key)
        if not ground or int(key) not in self.cliffs:return ground
        page=self.folder.parent/'cliffs'/(key+'.bin')
        try:
            if page.parent.is_symlink() or page.is_symlink() or not page.is_file():return ground
            decoder=zlib.decompressobj()
            with page.open('rb') as stream:
                packed=stream.read(MAX_CLIFF_BYTES+2049)
            if len(packed)>MAX_CLIFF_BYTES+2048:return ground
            raw=decoder.decompress(packed,MAX_CLIFF_BYTES+1)
            if (len(raw)<12 or not decoder.eof or decoder.unused_data or
                raw[:4]!=b'HCR1'):return ground
            nv,nt=struct.unpack_from('<II',raw,4)
            if (3<=nv<=CLIFF_LIMIT and 1<=nt<=CLIFF_LIMIT and
                len(raw)==12+8*nv+12*nt):
                if self.supplement:
                    extra=self.supplement(int(key))
                    if extra:raw=join_cliffs(raw,extra)
                return ground+b'\0\0'+raw
        except (OSError,zlib.error):
            pass
        return ground

    def get(self,key):
        if not re.fullmatch(r'0|[1-9][0-9]{0,2}',key) or int(key) not in self.cells:return
        path=self.folder/(key+'.bin')
        try:
            if path.is_symlink() or not path.is_file():return
            decoder=zlib.decompressobj()
            with path.open('rb') as f:
                payload=f.read(TILE_BYTES+2049)
            if len(payload)>TILE_BYTES+2048:return
            raw=decoder.decompress(payload,TILE_BYTES+1)
            if len(raw)==TILE_BYTES and decoder.eof and not decoder.unused_data:return raw
        except (OSError,zlib.error):
            pass
