"""Private, local-only surface map cells. Never part of the update inventory."""
import json
import struct
import zlib

MAX=48<<20

# Centre east, centre south, half-width in metres. Match the base 10m grid.
DISTRICTS={
    'rito':(-3575,-1805,370),'goron':(1645,-2435,370),
    'kakariko':(1825,1005,330),'gerudo':(-3855,2945,330),
    'zora':(3315,-535,370),'tarrey':(3955,-1615,330),
    'lurelin':(2945,3415,410),'camp':(-235,-105,310),
    'temple':(-805,1985,370),'bridge':(-35,2425,390),
    'forest':(435,-2115,340),'akkala':(3295,-1515,310),
    'oasis':(-3265,2565,250),'lab':(4515,-3165,250)
}

class BuildingTiles:
    def __init__(self,data):
        self.cells=[]
        self.paths={}
        base=data/'.landscape'/'mainland'
        try:
            index=base/'index.json'
            if base.is_symlink() or index.is_symlink() or index.stat().st_size>160000:
                return
            meta=json.loads(index.read_bytes())
            if not isinstance(meta,dict) or meta.get('format')!='HYC2':
                return
            cells=meta['cells']
            if not isinstance(cells,list) or not 0<len(cells)<=750:return
            seen=set()
            for cell,hi,lo in cells:
                if type(cell)!=int or cell in seen or not 0<=cell<750:continue
                seen.add(cell)
                entry=[cell,None,None]
                for level,info in enumerate((lo,hi)):
                    if not isinstance(info,list) or len(info)!=9:continue
                    size,tri,count,*bounds=info
                    if any(type(v)!=int for v in (size,tri,count)):continue
                    if not 0<size<=MAX or not 0<tri<=MAX//12 or not 0<count<=4096:continue
                    if not all(type(v) in (float,int) and abs(v)<8000 for v in bounds):continue
                    if any(bounds[j]>bounds[j+3] for j in range(3)):continue
                    key=f'{cell}-{level}'
                    self.paths[key]=(base/(key+'.bin'),size,tri,count)
                    entry[2-level]=info
                if entry[1] or entry[2]:self.cells.append(entry)
        except (OSError,ValueError,KeyError,TypeError,RecursionError):
            self.cells.clear()
            self.paths.clear()

    def get(self,key):
        if key not in self.paths:return None
        file,size,tri,count=self.paths[key]
        try:
            if file.is_symlink() or not file.is_file() or file.stat().st_size>MAX:return None
            decoder=zlib.decompressobj()
            with file.open('rb') as f:
                raw=decoder.decompress(f.read(MAX+1),size+1)
            if len(raw)!=size or not decoder.eof or decoder.unused_data:return None
            magic,h,n,m=struct.unpack_from('<4sIII',raw)
            if (magic==b'HYC2' and h<=1<<20 and h%4==0 and n>0 and
                m==3*tri and size==16+h+n*16+m*4):return raw
        except (OSError,struct.error,zlib.error):
            pass
        return None
