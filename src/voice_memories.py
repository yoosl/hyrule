"""Local Voice Memories library. Fixed, verified speech downloads and local imports.

Only data is read from the optional external sources. Never execute the source
JavaScript, unpack untrusted paths or include voice packs in a release.
"""
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import threading
import time
from urllib.request import Request, urlopen
import zipfile

# PyInstaller places modules at the archive root and static files under src/web.
WEB = (Path(sys._MEIPASS) / 'src' if getattr(sys,'frozen',False) else Path(__file__).resolve().parent) / 'web'
INDEX = json.loads((WEB/'voice-index.json').read_bytes())
RELEASE = json.loads((WEB/'voice-files.json').read_bytes())
IDS = frozenset(p['id'] for p in INDEX)
BASE = ('https://raw.githubusercontent.com/yalincc/totkmap/' +
        RELEASE['commit'] + '/app/voice-memories/')
VOICE = ('ja','zh','en')
SUBS = ('text-zh','text-en','text-ja')
PACKS = VOICE + SUBS
TYPES = {'webm':'audio/webm','mp3':'audio/mpeg','wav':'audio/wav','ogg':'audio/ogg','m4a':'audio/mp4'}
MAX_CLIP = 8 * 1024 * 1024
DEFAULTS = dict(enabled=True, pins=False, once=True, overlay=True, sensor=True, volume=70, radius=0,
                voice='ja', text='text-zh', rhythm='echo')


def options(obj):
    if not isinstance(obj,dict) or obj.keys()!=DEFAULTS.keys():
        raise ValueError()
    if (any(type(obj[k]) is not type(v) for k,v in DEFAULTS.items()) or
        not 0<=obj['volume']<=100 or obj['radius'] not in (0,10,20,35,50,80) or
        obj['rhythm'] not in ('echo','ramp') or obj['voice'] not in VOICE or obj['text'] not in (*SUBS,'off')):
        raise ValueError()
    return obj.copy()


def read_url(url, limit):
    with urlopen(Request(url,headers={'User-Agent':'hyrule/VoiceMemories'}),timeout=16) as stream:
        data=stream.read(limit+1)
    if not data or len(data)>limit:
        raise ValueError()
    return data


def match(raw,digest):
    if hashlib.sha256(raw).hexdigest()!=digest:
        raise ValueError('wrong digest')
    return raw


def transcripts(raw,lang):
    # The upstream file is a single JSON array in a JS assignment.
    data=raw.decode('utf-8-sig').split('window.TOTK_VM_DATA = ',1)
    if len(data)!=2:
        raise ValueError()
    value=json.loads(data[1].rstrip().removesuffix(';'))
    lines={row['id']:row['transcript_'+lang] for row in value}
    if lines.keys()!=IDS or len(value)!=len(IDS):
        raise ValueError()
    return lines


def validate_text(data):
    if not isinstance(data,dict) or not data or not data.keys()<=IDS:
        raise ValueError()
    for v in data.values():
        if type(v) is not str or not v.strip() or len(v)>1800 or '\0' in v:
            raise ValueError()
    return data


def clip_ok(data,ext):
    return (0<len(data)<=MAX_CLIP and
            (ext=='webm' and data.startswith(b'\x1aE\xdf\xa3') and b'OpusHead' in data[:4096] or
             ext=='ogg' and data.startswith(b'OggS') or
             ext=='m4a' and data[4:8]==b'ftyp' or
             ext=='wav' and data.startswith(b'RIFF') and data[8:12]==b'WAVE' or
             ext=='mp3' and (data.startswith(b'ID3') or data[0]==255 and (data[1:2] or b'\0')[0]>=224)))


def canonical(name):
    return name if name.startswith('vm_') else 'vm_'+name


def local_pack(path,key):
    """Read only named speech entries, without extracting the archive."""
    with zipfile.ZipFile(path) as source:
        files=source.infolist()
        if len(files)>12000:
            raise ValueError()
        if key in SUBS:
            for filename in ('captions-'+key[5:]+'.json','captions.json','vm-data.js'):
                for f in files:
                    if PurePosixPath(f.filename).name!=filename:
                        continue
                    if not 0<f.file_size<=2_000_000:
                        raise ValueError()
                    raw=source.read(f)
                    if filename=='vm-data.js':
                        data=transcripts(raw,key[5:])
                    else:
                        data=json.loads(raw)
                        if not isinstance(data,dict):raise ValueError()
                        data={canonical(k):v for k,v in data.items()}
                    yield 'captions.json',json.dumps(validate_text(data),ensure_ascii=False).encode()
                    return
            raise ValueError()
        seen=set()
        total=0
        for f in files:
            p=PurePosixPath(f.filename)
            code=canonical(p.stem)
            ext=p.suffix.lower().lstrip('.')
            if code not in IDS or ext not in TYPES:continue
            # The original directory export can contain more than one language.
            directory={'audio':'zh','audio-ja':'ja','audio-en':'en'}.get(p.parent.name)
            if directory and directory!=key:continue
            total+=f.file_size
            if code in seen or not 0<f.file_size<=MAX_CLIP or total>512*1024*1024:
                raise ValueError()
            seen.add(code)
            data=source.read(f)
            if not clip_ok(data,ext):raise ValueError()
            yield code+'.'+ext,data
        if not seen:raise ValueError()


class VoiceLibrary:
    def __init__(self,home,folder,atomic):
        self.home=home/'voice-memories.json'
        self.folder=folder/'.voices'
        self.atomic=atomic
        self.lock=threading.RLock()
        self.options=DEFAULTS.copy()
        self.history={}
        self.installed={}
        self.partial={}
        self.job=None
        self.cancel=threading.Event()
        self.worker=None
        self.checked_at=0
        self.pid=None
        self.front=False
        try:
            state=json.loads(self.home.read_bytes())
            self.options=options({'sensor':DEFAULTS['sensor'],'rhythm':DEFAULTS['rhythm'],**state['options']})
            if type(state.get('sensor')) is bool:self.options['sensor']=state['sensor']
            if state.get('rhythm') in ('echo','ramp'):self.options['rhythm']=state['rhythm']
            for key,ids in state['heard'].items():
                if (key=='manual' or re.fullmatch('[0-9a-f]{24}',key)) and isinstance(ids,list):
                    self.history[key]=sorted(IDS.intersection(ids))
        except (OSError,ValueError,TypeError,AttributeError,KeyError):
            pass
        for key in PACKS:
            self.inspect(key)
            self.count_parts(key)

    def file(self,key):
        if key not in PACKS:raise ValueError()
        return self.folder/(key+'.zip')

    def inspect(self,key):
        file=self.file(key)
        self.installed.pop(key,None)
        if not file.is_file():return
        try:
            with zipfile.ZipFile(file) as z:
                size=file.stat().st_size
                local=z.comment==b'hyrule.local'
                if key in SUBS:
                    if z.getinfo('captions.json').file_size>2_000_000:raise ValueError()
                    lines=validate_text(json.loads(z.read('captions.json')))
                    items=list(lines)
                else:
                    items={}
                    for f in z.infolist():
                        code,ext=f.filename.rsplit('.',1)
                        if code not in IDS or ext not in TYPES or code in items or not 0<f.file_size<=MAX_CLIP:
                            raise ValueError()
                        items[code]=ext
                    if not items or not local and items.keys()!=IDS:raise ValueError()
                self.installed[key]=dict(size=size,local=local,items=items)
        except (OSError,ValueError,TypeError,zipfile.BadZipFile,KeyError,RuntimeError):
            try:size=file.stat().st_size
            except OSError:size=0
            self.installed[key]=dict(size=size,damaged=True,items={})

    def status(self,scope):
        with self.lock:
            packs={k:dict(size=v['size'],local=v.get('local',False),
                          broken=v.get('damaged',False),ids=list(v['items'])) for k,v in self.installed.items()}
            return dict(options=self.options,partial=self.partial.copy(),heard=self.history.get(scope,[]),scope=scope,
                        manualHeard=self.history.get('manual',[]),packs=packs,job=self.job,active=self.enabled)

    @property
    def enabled(self):
        return self.options['enabled'] and bool(self.installed.get(self.options['voice'],{}).get('items'))

    def read(self,key,code):
        if key not in PACKS or code not in IDS:raise ValueError()
        with self.lock:
            pack=self.installed.get(key)
            if not pack or code not in pack['items']:return None
            try:
                with zipfile.ZipFile(self.file(key)) as z:
                    if key in SUBS:
                        if z.getinfo('captions.json').file_size>2_000_000:return None
                        return validate_text(json.loads(z.read('captions.json')))[code]
                    ext=pack['items'][code]
                    target=z.getinfo(code+'.'+ext)
                    if target.file_size>MAX_CLIP:return None
                    b=z.read(target)
                    if not clip_ok(b,ext):return None
                    if not pack['local']:match(b,RELEASE['files'][key][code][1])
                    return b,TYPES[ext]
            except (OSError,ValueError,KeyError,TypeError,zipfile.BadZipFile,RuntimeError):
                return None

    def _download(self,key):
        if key in SUBS:
            raw=match(read_url(BASE+'vm-data.js',1_000_000),RELEASE['text'])
            text=validate_text(transcripts(raw,key[5:]))
            yield 'captions.json',json.dumps(text,ensure_ascii=False).encode()
            return
        folder=self.folder/('partial-'+key)
        folder.mkdir(exist_ok=True)
        def one(code):
            if self.cancel.is_set():raise InterruptedError()
            length,digest=RELEASE['files'][key][code]
            name=code+'.webm'
            dest=folder/name
            try:
                if dest.stat().st_size==length:
                    return name,match(dest.read_bytes(),digest)
            except (OSError,ValueError):
                pass
            url=BASE+('audio-ja/' if key=='ja' else 'audio/')+name
            for attempt in range(3):
                try:
                    b=match(read_url(url,length),digest)
                    if not clip_ok(b,'webm'):raise ValueError()
                    if not self.cancel.is_set():dest.write_bytes(b)
                    return name,b
                except (OSError,ValueError):
                    if attempt==2:raise
                    if self.cancel.wait(attempt+1):raise InterruptedError()
        with ThreadPoolExecutor(max_workers=5) as pool:
            jobs=[pool.submit(one,code) for code in sorted(IDS)]
            try:
                for f in as_completed(jobs):
                    if self.cancel.is_set():raise InterruptedError()
                    yield f.result()
            finally:
                for f in jobs:f.cancel()

    def count_parts(self,key):
        self.partial.pop(key,None)
        folder=self.folder/('partial-'+key)
        if key not in VOICE or not folder.is_dir():return
        try:
            size=sum(p.stat().st_size for p in folder.glob('*.webm') if p.stem in IDS)
            if size:self.partial[key]=size
        except OSError:
            pass

    def clear_parts(self,key):
        folder=self.folder/('partial-'+key)
        if key in VOICE and folder.is_dir():
            for code in IDS:(folder/(code+'.webm')).unlink(missing_ok=True)
            try:folder.rmdir()
            except OSError:pass
        self.partial.pop(key,None)

    def build(self,key,source=None):
        """Commit only after the entire requested pack has been validated."""
        self.folder.mkdir(parents=True,exist_ok=True)
        file=self.file(key)
        with tempfile.NamedTemporaryFile(dir=self.folder,suffix='.tmp',delete=False) as f:
            temp=Path(f.name)
        try:
            with zipfile.ZipFile(temp,'w') as z:
                z.comment=b'hyrule.local' if source else b'hyrule.remote'
                i=0
                for i,(name,data) in enumerate(local_pack(source,key) if source else self._download(key),1):
                    if self.cancel.is_set():raise InterruptedError()
                    z.writestr(name,data)
                    with self.lock:
                        if self.job:self.job=dict(self.job,done=i)
                if not i or not source and key in VOICE and i!=len(IDS):raise ValueError()
            with self.lock:
                if self.cancel.is_set():raise InterruptedError()
                os.replace(temp,file)
                self.inspect(key)
                try:self.clear_parts(key)
                except OSError:pass
        finally:
            temp.unlink(missing_ok=True)

    def run_job(self,key,path):
        result='ready'
        try:
            self.build(key,path)
        except InterruptedError:
            result='cancelled'
        except Exception:
            result='badfile' if path else 'failed'
        finally:
            with self.lock:
                self.count_parts(key)
                if result!='ready' and self.cancel.is_set():result='cancelled'
                self.job=dict(self.job,state=result,cancelling=False)

    def command(self,payload,scope,choose):
        if payload is None:return self.status(scope)
        if type(payload) is not dict:raise ValueError()
        action=payload.get('action')
        key=payload.get('key')
        if action=='import' and key in PACKS:
            path=choose('voices',self.folder)
            if not path:return dict(self.status(scope),dismissed=True)
        else:path=None
        with self.lock:
            if action in ('config','complete','mark','reset'):
                opts,heard=self.options,self.history.copy()
                if action=='config':
                    opts=options(payload.get('options'))
                else:
                    # Manual-mode marks are private to this PC. A stale card must
                    # never change the history of a newly selected game profile.
                    bucket=scope or 'manual'
                    if bucket!=payload.get('scope') or action=='complete' and not scope:raise ValueError()
                    if action=='reset':
                        heard.pop(bucket,None)
                    else:
                        if key not in IDS:raise ValueError()
                        value=True if action=='complete' else payload.get('heard')
                        if type(value) is not bool:raise ValueError()
                        entries=set(heard.get(bucket,[]))
                        if value:entries.add(key)
                        else:entries.discard(key)
                        if entries:heard[bucket]=sorted(entries)
                        else:heard.pop(bucket,None)
                # v1.8.6 rejects any extra key inside options, including on
                # rollback. Keep sensor preferences alongside the legacy fields.
                stored=opts.copy()
                sensor=stored.pop('sensor')
                rhythm=stored.pop('rhythm')
                self.atomic(self.home,dict(options=stored,heard=heard,sensor=sensor,rhythm=rhythm))
                self.options,self.history=opts,heard
            elif action=='cancel':
                if self.job and self.job['state']=='running':
                    self.cancel.set()
                    self.job=dict(self.job,cancelling=True)
            elif action=='clear':
                if self.job and self.job['state']=='running':raise ValueError()
                for item in VOICE:self.clear_parts(item)
                self.job=None
            elif action=='status':
                pass
            elif key in PACKS:
                if self.job and self.job['state']=='running':
                    return self.status(scope)
                self.job=None
                if action=='remove':
                    self.file(key).unlink(missing_ok=True)
                    self.installed.pop(key,None)
                    self.clear_parts(key)
                elif action=='import' or (action=='download' and key in ('ja','zh','text-zh','text-en')):
                    self.cancel.clear()
                    self.job=dict(key=key,done=0,total=len(IDS) if key in VOICE else 1,
                                  importing=bool(path),cancelling=False,state='running')
                    self.worker=threading.Thread(target=self.run_job,args=(key,path),daemon=True,name='Voice pack')
                    self.worker.start()
                else:raise ValueError()
            else:raise ValueError()
            return self.status(scope)
