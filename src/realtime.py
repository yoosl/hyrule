"""Read-only TotK Recomp player telemetry for the local map.

Player actor layout and game version guard adapted from Purah Pad for TotK
Recomp (MIT, see LICENSE_PURAH_PAD.txt). No target writes or process control.
"""
import ctypes as ct
from ctypes import wintypes as wt
import hashlib
import math
import os
from pathlib import Path
import re
import struct
import threading
import time
import companion

SUPPORTED_RECOMP=('0.5.4','0.6.0')
SUPPORTED_GAME='1.4.3'
MAIN=0x7000000000
SCENE_SLOT=0x3ADD238
GDM_SLOT=0x3AD66B0
SCREEN_MGR_SLOT=0x3ACF960
# 1.4.3 ScreenMgr layouts that can coexist with exploration. AppMap is also
# the small HUD map. Full-screen maps open additional app layouts.
PLAYER_HUD={b'PlayerStatus_00',b'PlayerStatus3D_00'}
FIELD_HUD=PLAYER_HUD | {
    b'AppMap_00',b'BalloonMessage_00',b'EnemyInfo_00',b'EnvironmentInfo_00',
    b'AttentionBalloon_00',b'AttentionLockOn_00',b'ModorecoGauge_00',
    b'HorseGauge_00',b'PickUpWin_00',b'Location_00',b'SaveLoadIcon_00',
    b'InstantTipsWithPict_00',b'InstantTips_00',b'Challenge_00',b'BossLife_00',
    b'CtrlGuide_00',b'DoCommand_00',b'MiniGameTimer_00',b'ReadyGo_00',
    b'NumDisplay_00',b'NumDisplaySecond_00',
    # Transient field notifications and the aiming reticle coexist with both
    # player HUDs. Full item dialogs (GetWindow) and menus still block drawing.
    b'SimpleInfo_00',b'Pointer_00',
}
GUARD=(0x787554,0x7875A4,0x61FDE4,0x61FE90,0x282964,0x282970,0x2097688,0x209768C)
V143='0a2d05de9f11934c5e775c1d61b344fe609fdb9336a8e64ebd38fd706ec6b8cb'

class Unavailable(Exception):
    pass

class Shrine(Unavailable):
    """Keep the room ID for the atlas, but never expose a shrine as MainField."""
    def __init__(self,room):
        super().__init__('shrine')
        self.room=room

class ProcessEntry(ct.Structure):
    _fields_=[('size',wt.DWORD),('use',wt.DWORD),('pid',wt.DWORD),
              ('heap',ct.c_size_t),('module',wt.DWORD),('threads',wt.DWORD),
              ('parent',wt.DWORD),('priority',wt.LONG),('flags',wt.DWORD),
              ('name',wt.WCHAR*260)]

if os.name=='nt':
    win=ct.WinDLL('kernel32',use_last_error=True)
    def bind(name,result,*args):
        fn=getattr(win,name)
        fn.argtypes=args
        fn.restype=result
        return fn
    handle=wt.HANDLE
    snap=bind('CreateToolhelp32Snapshot',handle,wt.DWORD,wt.DWORD)
    first=bind('Process32FirstW',wt.BOOL,handle,ct.POINTER(ProcessEntry))
    next_proc=bind('Process32NextW',wt.BOOL,handle,ct.POINTER(ProcessEntry))
    close_handle=bind('CloseHandle',wt.BOOL,handle)
    open_proc=bind('OpenProcess',handle,wt.DWORD,wt.BOOL,wt.DWORD)
    image_path=bind('QueryFullProcessImageNameW',wt.BOOL,handle,wt.DWORD,wt.LPWSTR,ct.POINTER(wt.DWORD))
    exit_code=bind('GetExitCodeProcess',wt.BOOL,handle,ct.POINTER(wt.DWORD))
    read_memory=bind('ReadProcessMemory',wt.BOOL,handle,ct.c_void_p,ct.c_void_p,ct.c_size_t,ct.POINTER(ct.c_size_t))

def game_processes():
    if os.name!='nt' or ct.sizeof(ct.c_void_p)!=8:
        return []
    snapshot=snap(2,0)
    if not snapshot or snapshot==ct.c_void_p(-1).value:
        raise Unavailable('offline')
    result=[]
    try:
        pe=ProcessEntry()
        pe.size=ct.sizeof(pe)
        ok=first(snapshot,ct.byref(pe))
        while ok:
            if pe.name.casefold()=='totk.exe':
                result.append(pe.pid)
            ok=next_proc(snapshot,ct.byref(pe))
    finally:
        close_handle(snapshot)
    return result

class Game:
    """One named game process. Handles never request write, operation or debug rights."""
    def __init__(self,pid):
        self.pid=pid
        self.h=open_proc(0x1000|0x0010,False,pid)
        if not self.h:
            raise Unavailable('denied' if ct.get_last_error()==5 else 'offline')
        try:
            path=ct.create_unicode_buffer(32768)
            n=wt.DWORD(len(path))
            if not image_path(self.h,0,path,ct.byref(n)) or Path(path.value).name.casefold()!='totk.exe':
                raise Unavailable('offline')
            self.folder=Path(path.value).parent
            self.base=MAIN
        except Exception:
            self.close()
            raise

    def close(self):
        if self.h:
            close_handle(self.h)
            self.h=None

    def alive(self):
        code=wt.DWORD()
        return self.h and exit_code(self.h,ct.byref(code)) and code.value==259

    def read(self,addr,n):
        if not (0x10000<=addr<2**47-n and 0<n<=1024):
            raise Unavailable('loading')
        data=ct.create_string_buffer(n)
        got=ct.c_size_t()
        if not read_memory(self.h,addr,data,n,ct.byref(got)) or got.value!=n:
            raise Unavailable('loading')
        return data.raw

    def ptr(self,addr):
        return struct.unpack('<Q',self.read(addr,8))[0]

    def guard(self):
        code=b''.join(self.read(self.base+off,4) for off in GUARD)
        return hashlib.sha256(code).hexdigest()==V143

    def scene(self):
        return self.ptr(self.ptr(self.base+SCENE_SLOT)+0x1E8)

    def residents(self,scene):
        size,components=struct.unpack('<i4xQ',self.read(scene+0x50,16))
        if not 14<=size<=256:
            raise Unavailable('loading')
        resident=self.ptr(components+13*8)
        count,links=struct.unpack('<i4xQ',self.read(resident+0x20,16))
        if not 1<=count<=64:
            raise Unavailable('loading')
        for i in range(count):
            try:
                desc=self.ptr(links+i*0x70+8)
                actor=self.ptr(desc+0x40)
                yield actor
            except Unavailable:
                continue

    def actor(self,scene):
        for actor in self.residents(scene):
            try:
                if self.read(self.ptr(actor+0x218),7)==b'Player\0':
                    return actor
            except Unavailable:
                continue
        raise Unavailable('loading')

    def transform(self):
        scene=self.scene()
        actor=self.actor(scene)
        data=self.read(actor+0x2B4,48)
        if self.scene()!=scene:
            raise Unavailable('loading')
        return struct.unpack('<12f',data)

    def camera(self,actor):
        # TotK 1.4.3 camera component layout, also documented in the local
        # Recomp runtime/freecam.c and recomp/patches-v143.txt.
        component=self.ptr(self.ptr(actor+0x228)+0x270)
        pose=struct.unpack('<3d16x3d7f',self.read(component+0xe8,92))
        eye,look,up=pose[:3],pose[3:6],pose[6:9]
        near,far,fov,aspect=pose[9:]
        if (not all(map(math.isfinite,pose)) or not 0<near<far or
                not .1<math.hypot(*up)<2 or not .001<math.dist(eye,look)<10000 or
                max(map(abs,pose[:6]))>30000 or (eye==(0.,0.,10.) and look==(0.,0.,0.))):
            raise Unavailable('camera')
        if self.projection_page:
            override,zoom=struct.unpack('<ff',self.read(self.projection_page+56,8))
            if .4<=override<=5:aspect=override
            if .25<=zoom<=3:fov*=zoom
        if not (.015<fov<3.13 and .4<=aspect<=5):
            raise Unavailable('camera')
        return eye,look,up,fov,aspect

    def view(self):
        scene=self.scene()
        player=camera=None
        for actor in self.residents(scene):
            try:
                name=self.read(self.ptr(actor+0x218),32).split(b'\0',1)[0]
                if name==b'Player':
                    player=struct.unpack('<12f',self.read(actor+0x2B4,48))
                elif name==b'PlayerCamera':
                    camera=self.camera(actor)
                if player and camera:break
            except Unavailable:
                continue
        if not player or self.scene()!=scene:
            raise Unavailable('loading')
        if not camera:
            raise Unavailable('camera')
        return player,camera

    def identify(self,player,account):
        # Recomp logs the actual mount and layout on startup. Do not infer the profile from file dates.
        with (self.folder/'logs/totk.log').open('rb') as stream:
            log=stream.read(512*1024).decode('utf8','replace')
        ver=re.search(r'version: TotK Recomp ([^,]+), game ([\d.]+)',log)
        base=re.search(r'loaded main\s+at (0x[0-9a-fA-F]+) size',log)
        mount=re.search(r'host save storage:\s*([^\r\n]+)',log)
        if not (ver and base and mount):
            raise Unavailable('loading')
        self.build=ver[1]
        self.recomp=self.build.split('+',1)[0]
        self.version=ver[2]
        if self.recomp not in SUPPORTED_RECOMP or self.version!=SUPPORTED_GAME:
            raise Unavailable('version')
        folder=Path(mount[1].strip())
        if folder.parent!=player/'save' or (account and folder!=account):
            raise Unavailable('profile')
        self.projection_page=MAIN+0x3ADF000 if '(page 0x7003adf000)' in log else None
        self.base=int(base[1],16)
        if self.base!=MAIN or not self.guard():
            raise Unavailable('version')

    def require_gameplay(self):
        # MainField is still loaded behind inventory, dialogue and map screens.
        # The atlas only needs this extra guard across scene changes or jumps.
        manager=self.ptr(self.base+SCREEN_MGR_SLOT)
        count,entries=struct.unpack('<i4xQ',self.read(manager+8,16))
        if not 0<count<=1024:
            raise Unavailable('loading')
        players=set()
        for start in range(0,count,128):
            block=self.read(entries+8*start,8*min(count-start,128))
            for screen, in struct.iter_unpack('<Q',block):
                if not screen:
                    continue
                state=self.read(screen+0x16e,1)[0]
                if not state:
                    continue
                layout=self.ptr(screen+0x28)
                name=self.read(self.ptr(layout+0x30),48).split(b'\0',1)[0]
                # Include opening/closing menus. Require the player HUD fully
                # open before showing a marker again after a transition.
                if state>3 or name not in FIELD_HUD:
                    raise Unavailable('interface')
                if state==2 and name in PLAYER_HUD:
                    players.add(name)
        if players!=PLAYER_HUD:
            raise Unavailable('interface')

    def field(self):
        # Typed GameData String64 table, same scene key as progress.sav. The game keeps
        # both active and committed copies. An unresolved transition must never show room coordinates.
        gdm=self.ptr(self.base+GDM_SLOT)
        header=self.read(gdm+0x610,32)
        count,entries,index,_,capacity=struct.unpack('<i4xQQII',header)
        if not (0<count<=4096 and 0<capacity<=16384):
            raise Unavailable('loading')
        key=0x1D6189DA
        for i in range(min(capacity,64)):
            h,n=struct.unpack('<II',self.read(index+8*((key+i)%capacity),8))
            if not h:break
            if h==key and n<count:
                data=self.read(entries+n*0x108+0x74,0x50+64)
                names=[data[p:p+64].split(b'\0',1)[0] for p in (0,0x50)]
                if names[0]!=names[1]:
                    raise Unavailable('loading')
                if names[0]==b'MainField':
                    return
                if re.fullmatch(rb'Dungeon\d{3}',names[0]):
                    raise Shrine(names[0].decode('ascii'))
                raise Unavailable('interior' if names[0] else 'loading')
        raise Unavailable('loading')

def project(values,saved=None,previous=None):
    """Convert the actor's local +Z facing into degrees clockwise from map north."""
    x,alt,z,*rotation=values
    if not all(map(math.isfinite,values)):
        raise Unavailable('loading')
    for i in (0,3,6):
        if abs(sum(v*v for v in rotation[i:i+3])-1)>.08:
            raise Unavailable('loading')
    dx,dz=rotation[2],rotation[8]
    yaw=round(math.degrees(math.atan2(dx,-dz))%360,1)%360 if math.hypot(dx,dz)>.05 else None
    return project_location(x,alt,z,yaw,saved,previous)

def project_location(x,alt,z,yaw,saved=None,previous=None):
    if (not all(map(math.isfinite,(x,alt,z))) or abs(x)>6000 or abs(z)>5000 or
            not -4000<alt<8000 or (x==0 and alt==0 and z==0)):
        raise Unavailable('loading')
    # The preview disambiguates high mountains and low sky islands near the last save.
    # Otherwise use world height with a dead band at both boundaries.
    layer='depths' if alt<-100 else 'sky' if alt>=950 else 'ground'
    if previous=='depths' and alt<-70:
        layer='depths'
    elif previous=='sky' and alt>915:
        layer='sky'
    elif previous=='ground' and -130<=alt<=985:
        layer='ground'
    anchor=(saved and not saved.get('estimated') and
            abs(saved['h']+106-alt)<90 and math.hypot(saved['x']-x,saved['y']+z)<200)
    if anchor:
        layer=saved['l']
    return dict(x=round(x,2),y=round(-z,2),h=round(alt-106),yaw=yaw,l=layer,estimated=not bool(anchor))

def player_scope(last,origin):
    if not last:
        raise Unavailable('waiting')
    choice,path,meta=last
    folder=path.parent.parent
    if 's' in choice or origin=='手动文件' or meta['source']=='文件':
        raise Unavailable('pinned')
    if folder.parent.name=='save':
        return folder.parent.parent,folder
    if folder.parent.name=='save-tx' and not meta['group'].endswith('u0'):
        return folder.parent.parent,None
    raise Unavailable('profile')

class LiveTracker:
    """Read one bounded snapshot for the map. Trails handles local recording separately."""
    def __init__(self,shrines=None,sky_near=None,connection=None):
        self.sky_near=sky_near
        self.connection=dict(connection or companion.DEFAULTS)
        self.channel=None
        self.method='none'
        self.versions={}
        self.hud_at=self.playing=None
        self.lock=threading.RLock()
        self.shrines=shrines or {}
        self.session=self.outdoor=self.visit=None
        self.game=None
        self.scope=None
        self.retry=0
        self.reason='offline'
        self.previous=None
        self.since=None

    def close(self):
        with self.lock:
            self._disconnect()
            self.session=self.outdoor=self.visit=None

    def _disconnect(self):
        self._stop_channel()
        self.versions={}
        self.hud_at=self.playing=None
        if self.game:
            self.game.close()
        self.game=None
        self.previous=self.since=self.scope=None
        self.retry=0

    def _stop_channel(self):
        if self.channel:
            self.channel.close()
            self.channel=None
        self.method='none'

    def configure(self,options):
        with self.lock:
            if self.connection!=options:
                self._stop_channel()
                self.connection=dict(options)

    def _position(self,saved):
        # Both paths require the same process, player, verified game layout and
        # MainField checks. The socket alone cannot disambiguate shrine rooms.
        if getattr(self.game,'recomp',None)=='0.6.0' and self.connection['mode']!='memory':
            if not self.channel:
                self.channel=companion.Companion(self.game,self.connection)
            raw=self.channel.read(time.monotonic())
            if raw:
                return 'official',project_location(*raw,saved,self.previous)
        return 'memory',project(self.game.transform(),saved,self.previous)

    def diagnostics(self):
        # Called only while the tracking page is visible. Do not perform a
        # camera read on every map frame or while the HUD is hidden.
        with self.lock:
            channel=self.channel
            port=channel.port if channel else 0
            link=channel.status if channel else 'idle'
            if self.connection['mode']=='memory':link='disabled'
            elif self.versions.get('recomp')=='0.5.4':link='legacy'
            if link=='connected' and self.method!='official':
                link='delayed' if self.method=='memory' else 'idle'
            info=dict(self.versions,method=self.method,link=link,port=port,
                      camera='waiting',scene='waiting')
            game=self.game
            if not game or not game.alive():
                info['method']='none'
                return info
            try:
                game.field()
                game.require_gameplay()
                info['scene']='field'
                game.view()
                info['camera']='live'
            except Unavailable as exc:
                if info['scene']=='field':info['camera']='unavailable'
                else:info['scene']=str(exc)
            except (OSError,ValueError,struct.error):
                info['camera']='unavailable'
            return info

    def connect(self,scope,now):
        if self.scope!=scope:
            # Switching between save and save-tx requires rechecking the mount.
            # The visit survives only if the process and player still match.
            self._disconnect()
            self.scope=scope
        if self.game:
            if self.game.alive():
                return
            self.close()
            self.scope=scope
        if now<self.retry:
            raise Unavailable(self.reason)
        self.retry=now+2
        self.reason='offline'
        self.versions={}
        for pid in game_processes():
            candidate=None
            try:
                candidate=Game(pid)
                candidate.identify(*scope)
                self.versions=dict(recomp=candidate.recomp,game=candidate.version)
                self.game=candidate
                return
            except (OSError,Unavailable) as exc:
                if candidate:
                    if hasattr(candidate,'recomp'):
                        self.versions=dict(recomp=candidate.recomp,game=candidate.version)
                    candidate.close()
                self.reason=str(exc) if isinstance(exc,Unavailable) else 'loading'
        raise Unavailable(self.reason)

    def _enter(self,room,group,saved,now):
        self.since=self.previous=None
        if self.visit and self.visit['room']==room:
            return self.visit
        entry=self.shrines.get(room)
        anchor=None
        if entry:
            anchor=entry
            # Warping or loading another save can skip the outdoor approach.
            # Accept only a recent fix near this door, then a matching preview.
            outside=self.outdoor[1] if self.outdoor and now-self.outdoor[0]<45 else None
            for p in (outside,saved if saved and saved.get('entrance') else None):
                if (p and (p['l']==entry['l'] or p.get('estimated')) and
                        abs(p['h']-entry['h'])<=45 and math.hypot(p['x']-entry['x'],p['y']-entry['y'])<=60):
                    anchor=p
                    break
            anchor=dict(x=anchor['x'],y=anchor['y'],h=anchor['h'],l=entry['l'],estimated=False,entrance=True)
        self.outdoor=None
        # Deliberately separate from a live point. Recording, arrival checks
        # and game overlays must not treat the entrance as a moving player.
        self.visit=dict(status='shrine',group=group,room=room,entrance=anchor,
                        shrineName=entry['name'] if entry else '')
        return self.visit

    def _playing(self,now):
        # Recomp's in_world stays true behind inventory and full-screen maps.
        # Keep the map at the player, but suppress proximity actions there.
        if self.hud_at is None or now-self.hud_at>=.1:
            try:
                self.game.require_gameplay()
                self.playing=True
            except Unavailable:
                self.playing=False
            self.hud_at=now
        return self.playing

    def sample(self,last,origin,saved):
        with self.lock:
            now=time.monotonic()
            self.method='none'
            try:
                scope=player_scope(last,origin)
                self.connect(scope,now)
                group=last[2]['group']
                session=(scope[0],self.game.pid,group)
                if self.session!=session:
                    self.session=session
                    self.previous=self.outdoor=self.visit=None
                    if self.channel:self.channel.invalidate()
                self.game.field()
                # MainField can be committed several seconds before the old
                # shrine actor disappears. Never use a timeout to release it.
                if self.visit:
                    self.game.require_gameplay()
                    # A reply issued between the last room sample and this
                    # first playable frame could still contain the room actor.
                    if self.channel:self.channel.invalidate()
                method,point=self._position(saved)
                if (point['l']=='ground' and point['estimated'] and self.sky_near
                        and self.sky_near(point['x'],point['y'],point['h'],self.previous)):
                    point['l']='sky'
                if self.outdoor:
                    prev=self.outdoor[1]
                    if math.hypot(point['x']-prev['x'],point['y']-prev['y'],point['h']-prev['h'])>100:
                        self.game.require_gameplay()
                playing=self._playing(now)
                self.game.field()
                self.method=method
                self.visit=None
                self.outdoor=(now,point)
                self.previous=point['l']
                self.since=None
                return dict(status='live',point=point,group=group,playing=playing)
            except Shrine as exc:
                self.hud_at=None
                if self.channel:self.channel.invalidate()
                return self._enter(exc.room,group,saved,now)
            except Unavailable as exc:
                self.hud_at=None
                if self.channel:self.channel.invalidate()
                reason=str(exc)
                self.previous=None
                if reason=='interface':reason='loading'
                if reason in ('pinned','waiting','profile'):
                    self.close()
                elif reason!='loading':
                    self.outdoor=self.visit=None
                if self.game and reason=='loading':
                    if self.visit:return self.visit
                    if self.since is None:self.since=now
                    if now-self.since>4:self._disconnect()
                return dict(status=reason)
            except (OSError,struct.error,ValueError,OverflowError):
                self.close()
                return dict(status='loading')
