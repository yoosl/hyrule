"""Read-only parsing of TOTK progress and opened chests."""
from pathlib import Path
import os, json, re, struct, time, threading, hashlib, math
import world_level
from datetime import datetime

U32=struct.Struct('<I')
U64=struct.Struct('<Q')
ENTRY=struct.Struct('<II')
ARMOR=0x754E8549
MATERIAL_NAME=0xD96EBF12    # Pouch.Material.Content.Name
MATERIAL_STOCK=0xDE2D8500   # Pouch.Material.Content.StockNum
RUPEE=0xA77921D7            # PlayerStatus.CurrentRupee
CHESTS=0xA3DB7114
SAVE_POS=0xC884818D  # PlayerStatus.SavePos, Vector3f in world space
SCENE=0x1D6189DA
CAP_POS=0x8B26618E
CAP_TILES=0x47C0901E
CAP_DATE=(0x9811A3F7,0xDFD840D3,0xBD46F485,0x23F3D75E,0x27853BF7,0x5EE50BED)
VECTOR=struct.Struct('<fff')
SIZES=(2346840,2491020)

def need(test):
    if not test:
        raise ValueError('Unexpected progress.sav layout')

def caption_info(c,raw,pos,scene):
    """Use the game's local calendar and map preview only when they match this save."""
    if not c or c[:8]!=raw[:8] or len(c)<64:
        return None,None,None
    end=U32.unpack_from(c,8)[0]
    if not 32<end<=len(c)-12 or end%8:
        return None,None,None
    kind=-1
    values={}
    for addr in range(32,end,8):
        key,v=ENTRY.unpack_from(c,addr)
        if not key:
            kind=v
        else:
            values[kind,key]=v
    off=values.get((10,CAP_POS),0)
    if not end<=off<=len(c)-12:
        return None,None,None
    shown=VECTOR.unpack_from(c,off)
    entrance=None
    if re.fullmatch(rb'Dungeon\d{3}',scene or b''):
        # Shrine room coordinates are local. Its caption locates the matching entrance outdoors.
        area=values.get((16,0xF74E0E8E),0)
        if not end<=area<=len(c)-64 or c[area:area+64].split(b'\0')[0]!=scene:
            return None,None,None
        if shown!=pos:
            entrance=shown
    elif shown!=pos:
        return None,None,None
    stamp=None
    try:
        dt=datetime(*(values[2,k] for k in CAP_DATE))
        if 2000<=dt.year<=2100:
            stamp=int(dt.timestamp())*1000
    except (KeyError,ValueError,OverflowError,OSError):
        pass
    start=values.get((17,CAP_TILES),0)
    layer=None
    if end<=start<=len(c)-4:
        n=U32.unpack_from(c,start)[0]
        if 0<n<=16 and start+4+n*64<=len(c):
            tags=set()
            for i in range(start+4,start+4+64*n,64):
                if re.match(rb'[GSU]_\d\d-\d\d_',c[i:i+24]):
                    tags.add(bytes(c[i:i+1]))
            if len(tags)==1:
                layer={b'G':'ground',b'S':'sky',b'U':'depths'}[tags.pop()]
    return stamp,layer,entrance

def locate(pos,scene,layer):
    if not pos or scene!=b'MainField' or not all(map(math.isfinite,pos)):
        return None
    x,alt,z=pos
    if abs(x)>6000 or abs(z)>5000 or not -4000<alt<8000 or pos==(0,0,0):
        return None
    # The map menu can remember a layer unrelated to the player. Prefer the paired preview.
    guess='depths' if alt<-100 else 'sky' if alt>=950 else 'ground'
    return dict(x=round(x,2),y=round(-z,2),h=round(alt-106),l=layer or guess,estimated=not layer)

def stock_values(b,end,names,amounts,labels):
    """Parallel arrays with separate typed offsets. An unknown table is never an empty bag."""
    if not labels or any(p%4 or not end<=p<=len(b)-4 for p in (names,amounts)):
        return None
    n=U32.unpack_from(b,names)[0]
    if not 1<=n<=8192 or n!=U32.unpack_from(b,amounts)[0]:
        return None
    a=names+4+64*n
    c=amounts+4+4*n
    if max(a,c)>len(b) or not (a<=amounts or c<=names):
        return None
    result={}
    for i in range(n):
        pos=names+4+64*i
        num=U32.unpack_from(b,amounts+4+i*4)[0]
        if not b[pos]:
            if num not in (0,0xffffffff):return None
            continue
        ident=b[pos:pos+64].split(b'\0',1)[0]
        if not re.fullmatch(rb'[a-zA-Z0-9_]{1,63}',ident) or num>999999:
            return None
        key=ident.decode('ascii')
        name=labels.get(key,'ID · '+key)
        if num:
            result[name]=result.get(name,0)+num
    return result

ARROW_NAME,ARROW_STOCK=618476130,1404206484
POUCHES={1710215358:'melee',657559796:'shield',2031897099:'bow'}
PHOTO_STATES={2375459525:0,2585752812:1,3202296373:2}

def gear_counts(b,end,offset):
    """Missing or malformed optional pouches are unknown, never an empty bag."""
    if not end<=offset<=len(b)-4 or offset%4:return None
    size=U32.unpack_from(b,offset)[0]
    if not 1<=size<=256 or offset+4+size*64>len(b):return None
    rows={}
    for start in range(offset+4,offset+4+size*64,64):
        value=b[start:start+64].split(b'\0',1)[0]
        if not value:continue
        if not re.fullmatch(rb'[a-zA-Z0-9_]{1,63}',value):return None
        item=value.decode('ascii')
        rows[item]=rows.get(item,0)+1
    return rows

def parse_save(b,index,caption=None):
    """Parse player, inventory and chest flags by field type and key, never fixed offsets."""
    need(0x28<=len(b)<=16*1024*1024 and b[:4]==b'\x04\x03\x02\x01')
    end=U32.unpack_from(b,8)[0]
    need(32<end<len(b) and end%8==0)
    kind=bag=tail=materials=stock=arrows=quiver=0
    money=None
    quest_fields=index.get('quests',{})
    quests={}
    photos=index.get('photos',{})
    breaks=index.get('breaks',{})
    level_fields={}
    album,broken,pouches={},{},{}
    checks=index.get('world',{})
    completed=[]
    # DungeonState.Open and Enter enable travel before the Clear objective.
    travel=index.get('travel',{})
    unlocked=[]
    missing=set(checks.get(0,{}))|set(checks.get(6,{}))
    pos=scene=None
    for addr in range(32,end,8):
        key,v=ENTRY.unpack_from(b,addr)
        if key==0:
            kind=v
        elif kind in (0,6) and key in missing and key in checks[kind]:
            missing.remove(key)
            rule,value=checks[kind][key]
            if rule in travel and v in travel[rule]:
                unlocked.append(rule)
            if v==value:
                completed.append(rule)
        elif kind==6 and key in quest_fields:
            task,states=quest_fields[key]
            if v in states:
                quests[task]=states[v]
        elif kind==6 and key in photos and v in PHOTO_STATES:
            album[photos[key]]=PHOTO_STATES[v]
        elif kind==2 and key in world_level.COUNTERS:
            level_fields[key]=v if key not in level_fields else None
        elif kind==2 and key in breaks and v<2**31:
            broken[breaks[key]]=v
        elif kind==17 and key in POUCHES:
            pouches[POUCHES[key]]=gear_counts(b,end,v)
        elif key==ARROW_NAME and kind==17:
            arrows=v
        elif key==ARROW_STOCK and kind==3:
            quiver=v
        elif key==MATERIAL_NAME and kind==17:
            materials=v
        elif key==MATERIAL_STOCK and kind==3:
            stock=v
        elif key==RUPEE and kind==2 and v<=999999999:
            money=v
        elif key==ARMOR and kind==17:
            bag=v
        elif key==CHESTS and kind==32:
            tail=v
        elif key==SAVE_POS and kind==10 and end<=v<=len(b)-12:
            pos=VECTOR.unpack_from(b,v)
        elif key==SCENE and kind==16 and end<=v<=len(b)-64:
            scene=b[v:v+64].split(b'\0')[0]
    need(end<=bag<tail-4 and tail<=len(b)-8 and not (bag%4 or tail%4))
    n=U32.unpack_from(b,bag)[0]
    need(1<=n<=8192 and bag+4+64*n<=tail)
    own=set()
    opened=set()
    ranks={}
    wardrobe=index.get('ranks',{})
    for start in range(bag+4,bag+4+64*n,64):
        item=b[start:start+64].split(b'\0',1)[0].decode('ascii')
        if item in index['armor']:
            ident=index['armor'][item]
            own.add(ident)
            if item in wardrobe:
                canonical=ident.removesuffix('_B')
                if canonical=='Armor_1152_Head':canonical='Armor_001_Head'
                ranks[canonical]=max(ranks.get(canonical,0),wardrobe[item])
    for addr in range(tail,len(b)-7,8):
        key=U64.unpack_from(b,addr)[0]
        if key==0:
            stamp,layer,entrance=caption_info(caption,b,pos,scene)
            position=locate(entrance,b'MainField',layer) if entrance else locate(pos,scene,layer)
            if entrance and position:
                position['entrance']=True
            bagdata=dict(stock=stock_values(b,end,materials,stock,index.get('materials')),rupees=money,ranks=ranks)
            if photos:
                pouches['arrow']=stock_values(b,end,arrows,quiver,{'NormalArrow':'NormalArrow'})
                bagdata.update(album=album,broken=broken,equipment=pouches)
            return dict(owned=sorted(own),opened=sorted(opened),position=position,inventory=bagdata,
                        level=world_level.calculate(level_fields),
                        saved=stamp,quests=quests,world=sorted(completed),warps=sorted(unlocked),
                        unknown=[checks[k][key][0] for k in (0,6) for key in checks.get(k,{}) if key in missing] if missing else [])
        if key in checks.get(32,{}):
            completed.append(checks[32][key][0])
        if str(key) in index['chests']:
            opened.add(index['chests'][str(key)])
    raise ValueError('Missing flag table terminator')

def safe_dir(p):
    return not p.is_symlink() and not getattr(p,'is_junction',lambda:False)() and p.is_dir()

def dirs(root,pattern):
    if safe_dir(root):
        for child in sorted(root.iterdir()):
            if re.fullmatch(pattern,child.name) and safe_dir(child):
                yield child

def default_game():
    return Path.home()/'Documents/Games/RecompLaucher Library/The Legend of Zelda Tears of Kindom/TOTK'

def game_roots(home,library=None):
    roots=[]
    if library is None:
        library=Path(os.environ.get('APPDATA',Path.home()/'AppData/Roaming'))/'com.recomplauncher.app/library.json'
    try:
        if library.is_file() and library.stat().st_size<=32*1024*1024:
            db=json.loads(library.read_text('utf-8-sig'))
            app=db.get('installed',{}).get('totk-pc-recomp',{})
            if app.get('exe'):
                roots.append((Path(app['exe']).parent,'RecompLauncher'))
            if app.get('path'):
                roots.append((Path(app['path'])/'TOTK','RecompLauncher'))
                roots.append((Path(app['path']),'RecompLauncher'))
    except (OSError,ValueError,TypeError,AttributeError):
        pass
    roots.extend(((default_game(),'默认安装目录'),(home/'TOTK','应用附近'),(home,'应用附近'),(home.parent/'TOTK','应用附近')))
    return roots

def automatic(home,library=None):
    """Prefer explicit configuration, then the launcher. No whole-disk scan."""
    config=home/'存档目录.txt'
    if config.is_file():
        try:
            p=Path(config.read_text('utf-8-sig').strip().strip('"')).expanduser()
            if p.is_absolute() and not str(p).startswith('\\\\'):
                return normalize(p),None,'目录配置'
        except (OSError,ValueError,RuntimeError):
            pass
    for game,origin in game_roots(home,library):
        try:
            if not game.is_absolute() or str(game).startswith('\\\\') or not game.is_dir():
                continue
            profile=game/'profile'
            custom=None
            ini=game/'totk.ini'
            if ini.is_file():
                lines=ini.read_text('utf-8-sig').splitlines()
                for line in lines:
                    name,_,value=line.partition('=')
                    if name.strip().casefold()=='profile_dir' and value.strip():
                        candidate=game/value.strip().strip('"')
                        if not str(candidate).startswith('\\\\') and safe_dir(candidate):
                            if candidate!=profile and not (candidate.parent==profile and re.fullmatch(r'player-[1-9]\d?',candidate.name)):
                                custom=candidate
            if safe_dir(profile) or custom:
                return profile,custom,origin
        except (OSError,ValueError):
            continue
    return default_game()/'profile',None,'默认安装目录'

def normalize(folder):
    if (folder/'TOTK/profile').is_dir():
        return folder/'TOTK/profile'
    if (folder/'profile').is_dir():
        return folder/'profile'
    return folder

TX=r'(?:work|ready-[\w.-]{1,100})'
ACCOUNT=r'[a-fA-F0-9]{16,64}'

def signature(path):
    st=path.stat()
    return st.st_mtime_ns,st.st_size,st.st_ino

def single(path,player=1,user=1,label=None,source='文件'):
    if not path.is_file() or path.is_symlink() or not safe_dir(path.parent):
        return
    try:
        sig=signature(path)
    except OSError:
        return
    group='p%du%d'%(player,user)
    folder=path.parent.name
    name=folder if re.fullmatch(r'slot_\d\d',folder) else ''
    meta=dict(id=group+'s'+(name[-2:] or '00'),group=group,label=label or '玩家 %d'%player,
              slot=name,ms=sig[0]//1000000,source=source)
    yield meta,path,sig

def account_rows(account,player,user,label,source='save'):
    for slot in dirs(account,r'slot_\d{2}'):
        yield from single(slot/'progress.sav',player,user,label,source)

def player_rows(root,number,label=None):
    accounts=list(dirs(root/'save',ACCOUNT))
    base=label or '玩家 %d'%number
    for i,account in enumerate(accounts,1):
        name=base+(' · 账号 %d'%i if len(accounts)>1 else '')
        yield from account_rows(account,number,i,name)
    # Transactions are scoped to a player, not a numbered account. Never guess among several.
    for tx in dirs(root/'save-tx',TX):
        user=0 if len(accounts)>1 else 1
        name=base+(' · 暂存' if not user else '')
        yield from account_rows(tx,number,user,name,'save-tx/'+tx.name)

def saves(root,custom=None):
    if root.name.casefold()=='progress.sav' or (root/'progress.sav').is_file():
        path=root if root.name.casefold()=='progress.sav' else root/'progress.sav'
        yield from single(path,label='指定存档')
        return
    if root.name.casefold() in ('save','save-tx'):
        p=root.parent
        m=re.fullmatch(r'player-([1-9]\d?)',p.name)
        yield from player_rows(p,int(m[1]) if m else 1)
        return
    if re.fullmatch(ACCOUNT,root.name) or next(dirs(root,r'slot_\d{2}'),None):
        source='save-tx/'+root.name if root.parent.name=='save-tx' else 'save'
        yield from account_rows(root,1,1,'指定账号',source)
        return
    if safe_dir(root):
        m=re.fullmatch(r'player-([1-9]\d?)',root.name)
        yield from player_rows(root,int(m[1]) if m else 1)
        for p in dirs(root,r'player-[1-9]\d?'):
            yield from player_rows(p,int(p.name[7:]))
    if custom and safe_dir(custom):
        yield from player_rows(custom,0,'自定义玩家')

def caption_signature(path):
    if not path.is_file() or path.is_symlink():
        return None
    sig=signature(path)
    return sig if sig[1]<=262144 else None

def preference(meta):
    src=meta['source']
    return (meta['ms'],2 if src=='save' else 0 if src=='save-tx/work' else 1)

class Monitor:
    def __init__(self,index,discover):
        self.index=index
        self.discover=discover
        self.root,self.custom,self.origin=discover()
        self.cache={}
        self.last=None
        self.retry_since=None
        self.lock=threading.RLock()

    def select(self,mode,selection=None):
        with self.lock:
            if mode=='auto':
                location=self.discover()
            else:
                if selection is None:
                    return {'cancelled':True}
                if mode=='file' and selection.name.casefold()!='progress.sav':
                    return {'error':'请选择名为 progress.sav 的存档。'}
                chosen=normalize(selection) if mode=='folder' else selection
                location=(chosen,None,'手动文件' if mode=='file' else '手动目录')
            root,custom,origin=location
            rows=list(saves(root,custom))
            if not rows:
                return {'error':'没有找到 progress.sav，请选择游戏的 profile 或存档槽目录。'}
            if mode=='file':
                value=self.read(rows[0])
                if value.get('error'):
                    return {'error':'存档无法解析或正在写入。请稍后重试。'}
            self.root,self.custom,self.origin=location
            self.cache.clear()
            self.last=None
            self.retry_since=None
            return {'ok':True}

    def read(self,row):
        meta,path,sig=row
        if sig[1] not in SIZES:
            return {'error':'format'}
        caption=path.with_name('caption.sav')
        try:
            csig=caption_signature(caption)
            check=sig,csig
            entry=self.cache.get(path)
            if not entry or entry[0]!=check:
                wait=1_200_000_000 if meta['source']=='save-tx/work' else 420_000_000
                now=time.time_ns()
                if any(0<=now-s[0]<wait for s in check if s):
                    return {'error':'busy'}
                with path.open('rb') as f:
                    data=f.read(sig[1]+1)
                c=None
                if csig:
                    with caption.open('rb') as f:
                        c=f.read(csig[1]+1)
                if (signature(path),caption_signature(caption))!=check or len(data)!=sig[1] or (csig and len(c)!=csig[1]):
                    return {'error':'busy'}
                parsed=parse_save(data,self.index,c)
                if meta['source'].startswith('save-tx/') and csig and parsed['saved'] is None:
                    return {'error':'busy'}
                entry=(check,parsed,hashlib.sha256(data).digest())
                self.cache[path]=entry
            parsed=entry[1]
            current=dict(meta)
            if parsed['saved'] is not None:
                current['ms']=parsed['saved']
            current['clock']='game' if parsed['saved'] is not None else 'file'
            return dict(active=current,position=parsed['position'],owned=parsed['owned'],opened=parsed['opened'],
                        quests=parsed['quests'],world=parsed['world'],unknown=parsed['unknown'],warps=parsed['warps'],inventory=parsed['inventory'],
                        level=parsed['level'])
        except OSError:
            return {'error':'busy'}
        except (ValueError,struct.error):
            return {'error':'format'}

    def get(self,choice='auto'):
        with self.lock:
            try:
                rows=list(saves(self.root,self.custom))
                paths={row[1] for row in rows}
                self.cache={p:v for p,v in self.cache.items() if p in paths}
                # Resolve identical content first: a staged copy may have a newer filesystem time.
                copies={}
                failed={}
                pending={}
                for row in rows:
                    meta,path,_=row
                    value=self.read(row)
                    if 'error' in value:
                        failed[path]=value['error']
                        pending.setdefault(meta['id'],meta)
                        continue
                    key=(meta['id'],self.cache[path][2])
                    old=copies.get(key)
                    if not old or preference(meta)[1]>preference(old[0]['active'])[1]:
                        copies[key]=value,path
                slots={}
                for value,path in copies.values():
                    meta=value['active']
                    old=slots.get(meta['id'])
                    if not old or preference(meta)>preference(old[0]['active']):
                        slots[meta['id']]=value,path
                valid=sorted(slots.values(),key=lambda t:preference(t[0]['active']),reverse=True)
                summaries=[v['active'] for v,_ in valid]
                summaries.extend(dict(v,pending=True) for i,v in pending.items() if i not in slots)
                result=dict(slots=summaries,origin=self.origin)
                hit=next(((v,p) for v,p in valid if choice in ('auto',v['active']['group'],v['active']['id'])),None)
                # A torn write to the currently displayed slot must not roll the user backwards.
                if self.last and self.last[0]==choice:
                    _,oldpath,prev=self.last
                    if (oldpath in failed or oldpath not in paths) and (not hit or hit[0]['active']['ms']<prev['ms']):
                        if self.retry_since is None:
                            self.retry_since=time.monotonic()
                        if time.monotonic()-self.retry_since<8:
                            return dict(result,error=failed.get(oldpath,'busy'))
                self.retry_since=None
                if not hit:
                    for meta,path,_ in rows:
                        if choice in ('auto',meta['group'],meta['id']) and path in failed:
                            return dict(result,error=failed[path])
                    return dict(result,error='missing' if rows else 'empty')
                value,path=hit
                self.last=choice,path,value['active']
                return dict(result,**value)
            except (OSError,ValueError):
                return {'error':'busy'}
