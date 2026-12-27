"""Read the selected slot's Hero's Path and keep live samples outside the game."""
import math
import sqlite3
import struct
import time

PLANES=('sky','ground','depths')
LIMIT=100_000
MAX_BYTES=1024*1024


def decode_footprint(data):
    """Decode the packed point array in chronological order. See README for format notes."""
    if not 40<=len(data)<=MAX_BYTES or data[:4]!=b'\x04\x03\x02\x01':
        raise ValueError('header')
    end=struct.unpack_from('<I',data,8)[0]
    if not 32<end<len(data) or end%8:
        raise ValueError('table')
    kind=last=offset=None
    for key,val in struct.iter_unpack('<II',memoryview(data)[32:end]):
        if not key:
            kind=val
        elif (kind,key)==(2,0x08e8c243):
            last=val
        elif (kind,key)==(21,0x25ecbbfc):
            offset=val
    if last is None or offset is None or offset<end or offset%4 or offset+4>len(data):
        raise ValueError('fields')
    capacity=struct.unpack_from('<I',data,offset)[0]
    start=offset+4
    if not 0<=last<capacity<=153600 or start+4*capacity>len(data):
        raise ValueError('bounds')

    def word(i):
        return struct.unpack_from('<I',data,start+4*i)[0]
    # The cursor is inclusive. When the array wraps the oldest sample follows it.
    wrapped=last+1<capacity and word(capacity-1)!=0
    count=capacity if wrapped else last+1
    first=last+1 if wrapped else 0
    rows=[]
    cut=True
    for i in range(count):
        v=word((first+i)%capacity)
        plane=(v>>3)&3
        if not v or plane==3:
            cut=True
            continue
        x=((v>>6)&8191)*(-1 if v&32 else 1)
        y=(v>>20)*(1 if v&0x80000 else -1)
        if rows:
            a,b,l,_=rows[-1]
            cut=cut or plane!=l or (x-a)**2+(y-b)**2>350**2
            if not cut and (a,b)==(x,y):
                cut=bool(v&6)
                continue
        rows.append([x,y,plane,int(cut)])
        cut=bool(v&6)  # Warp/death marks the end, not the beginning, of a segment.
    return rows


def native_token(path,meta):
    try:
        if not path.is_symlink() and path.is_file():
            stat=path.stat()
            return f"{meta['id']}-{meta['ms']}-{stat.st_mtime_ns}-{stat.st_size}"
    except OSError:
        pass
    return ''


class Trails:
    """Access is serialized by Atlas.lock. Only raw, validated live samples enter SQLite."""
    def __init__(self,home):
        self.file=home/'探索轨迹.sqlite3'
        self.db=None
        self.scope=None
        self.source=None
        self.token=''
        self.warning=''
        self.cursor=0
        self.interrupt()

    def interrupt(self):
        self.prev=None
        self.seen=None

    def detach(self):
        self.interrupt()
        self.scope=self.source=None
        self.token=self.warning=''
        self.cursor=0

    def close(self):
        self.detach()
        if self.db is not None:
            self.db.close()
            self.db=None

    def bind(self,scope,last):
        choice,path,meta=last
        if scope!=self.scope:
            self.detach()
            self.scope=scope
        elif self.source and self.source[0]!=choice:
            self.interrupt()
        self.source=(choice,path.with_name('footprint.sav'),meta)
        self.token=native_token(*self.source[1:])
        return dict(scope=scope,token=self.token,cursor=self.cursor,warning=self.warning)

    def database(self):
        if self.db is None:
            self.file.parent.mkdir(parents=True,exist_ok=True)
            db=sqlite3.connect(self.file,timeout=.3,check_same_thread=False)
            try:
                db.executescript("""
                    PRAGMA journal_mode=WAL;
                    PRAGMA synchronous=NORMAL;
                    CREATE TABLE IF NOT EXISTS points (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        scope TEXT NOT NULL, ms INTEGER NOT NULL,
                        x REAL NOT NULL, y REAL NOT NULL, plane INTEGER NOT NULL, cut INTEGER NOT NULL
                    );
                    CREATE INDEX IF NOT EXISTS by_player ON points(scope,id);
                """)
            except Exception:
                db.close()
                raise
            self.db=db
        return self.db

    def observe(self,sample,now):
        p=sample.get('point')
        if (not self.source or sample.get('status')!='live' or not p or
                sample.get('group')!=self.source[2]['group'] or p.get('l') not in PLANES):
            self.interrupt()
            return
        x,y,l=p['x'],p['y'],PLANES.index(p['l'])
        if not math.isfinite(x) or not math.isfinite(y):
            self.interrupt()
            return
        cut=self.seen is None or now-self.seen>2
        self.seen=now
        if self.prev and not cut:
            a,b,plane,t=self.prev
            dist=math.hypot(x-a,y-b)
            dt=now-t
            cut=l!=plane or dist>min(100,20+100*dt)
            if not cut and (dist<1.5 or dt<.2):
                return
        try:
            db=self.database()
            with db:
                row=db.execute('INSERT INTO points(scope,ms,x,y,plane,cut) VALUES(?,?,?,?,?,?)',
                               (self.scope,time.time_ns()//1_000_000,x,y,l,int(cut)))
                if row.lastrowid%256==0 or self.prev is None:
                    db.execute('''DELETE FROM points WHERE scope=? AND id<=(
                        SELECT id FROM points WHERE scope=? ORDER BY id DESC LIMIT 1 OFFSET ?)''',
                               (self.scope,self.scope,LIMIT))
            self.cursor=row.lastrowid
            self.prev=(x,y,l,now)
            self.warning=''
        except (OSError,sqlite3.Error):
            self.interrupt()
            self.warning='轨迹写入失败，请检查可用空间和目录权限'

    def read(self,mode,since):
        if not self.source:
            return dict(error='请先连接存档')
        result=dict(scope=self.scope,rows=[],token=self.token)
        if mode=='game':
            _,path,meta=self.source
            if not self.token:
                return dict(result,error='此槽位没有足迹文件，可切换到实时轨迹')
            try:
                if self.token!=native_token(path,meta):
                    raise OSError()
                with path.open('rb') as f:
                    data=f.read(MAX_BYTES+1)
                if self.token!=native_token(path,meta):
                    raise OSError()
                result['rows']=decode_footprint(data)
            except OSError:
                result.update(error='足迹文件正在更新，稍后重试',retry=True)
            except (ValueError,struct.error):
                result.update(error='此存档的足迹格式暂不支持')
            return result
        try:
            if not self.file.exists() and self.db is None:
                return dict(result,cursor=0,first=0)
            db=self.database()
            first=db.execute('SELECT min(id) FROM points WHERE scope=?',(self.scope,)).fetchone()[0] or 0
            if since and (not first or since<first or not db.execute(
                    'SELECT 1 FROM points WHERE id=? AND scope=?',(since,self.scope)).fetchone()):
                since=0
            rows=result['rows']
            cursor=since
            for cursor,x,y,l,cut,ms in db.execute(
                    'SELECT id,x,y,plane,cut,ms FROM points WHERE scope=? AND id>? ORDER BY id',
                    (self.scope,since)):
                rows.append([x,y,l,cut,ms])
            if not since and rows:
                rows[0][3]=1
            self.cursor=cursor
            result.update(cursor=cursor,first=first,append=bool(since))
        except (OSError,sqlite3.Error):
            result.update(error='本地轨迹读取失败，请检查目录权限',retry=True)
        return result

    def clear(self,payload):
        if not self.scope or payload!={'scope':self.scope}:
            raise ValueError('scope')
        try:
            db=self.database()
            with db:
                db.execute('DELETE FROM points WHERE scope=?',(self.scope,))
            self.interrupt()
            self.cursor=0
            self.warning=''
            return dict(ok=True)
        except (OSError,sqlite3.Error):
            return dict(error='无法清除本地轨迹')
