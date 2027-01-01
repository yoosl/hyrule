"""本机地图服务。游戏存档由 saves.py 只读打开，进度文件独立保存。"""
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import hashlib, json, os, re, secrets, sys, tempfile, threading, time, zipfile

from saves import Monitor,automatic
from map_icons import local_icons
from building_tiles import DISTRICTS
from landscape_job import LandscapeJob, load_snapshot
from depths import Depths
from underworld import UnderworldJob
from model_library import ModelLibrary
import quests
import companion
import world_level
from realtime import LiveTracker, Unavailable
from voice_memories import VoiceLibrary, INDEX as VOICES, IDS as VOICE_IDS
from environment import Environment
from marker import MarkerFeed
from first_run import FirstRun
from phone import BrowserServer,PhoneMap,public_point
from trails import Trails
from navigation import Navigation
from updates import Updates
from atlas_data import data_folder, document, inventory, map_landmarks, resolve_files

ROOT=Path(sys._MEIPASS) if getattr(sys,'frozen',False) else Path(__file__).resolve().parent.parent
HOME=Path(sys.executable).parent if getattr(sys,'frozen',False) else ROOT
VERSION=(ROOT/'VERSION').read_text('utf8').strip()
DISPLAY_NAMES={'zh-CN':'海拉鲁大陆','en':'hyrule','ja':'ハイラル大陸'}

def window_title(language):
    return DISPLAY_NAMES[language]+' '+VERSION

TITLE=window_title('zh-CN')
DATA=data_folder(HOME)
WEB=ROOT/'src/web'

def compact(obj):
    return json.dumps(obj,ensure_ascii=False,separators=(',',':')).replace('<',r'\u003c')

def language_assets(full=True):
    tables={'englishUI':'en.json','englishNames':'names.en.json','englishHistory':'history.en.json',
            'japaneseUI':'ja.json','japaneseNames':'names.ja.json','japaneseHistory':'history.ja.json'}
    data=''.join('<script type="application/json" id="'+key+'">'+
                 compact(json.loads((WEB/file).read_text('utf8')) if full or key in ('englishUI','japaneseUI') else {})+'</script>'
                 for key,file in tables.items())
    return data+'<script type="application/json" id="appNames">'+compact(DISPLAY_NAMES)+'</script><script>'+(WEB/'i18n.js').read_text('utf8')+'</script>'

def language_at(home):
    try:
        data=json.loads((home/'language.json').read_text('utf8'))
        if type(data)==dict and set(data)=={'language'} and data['language'] in tuple(DISPLAY_NAMES):
            return data['language']
    except (OSError,ValueError):pass
    return 'zh-CN'

def release_notes():
    history=[]
    for line in document(ROOT,'更新日志.md').read_text('utf8').splitlines():
        line=line.strip()
        if line.startswith('## '):
            history.append(dict(version=line[3:].strip(),intro='',items=[]))
        elif history and line.startswith('- '):
            history[-1]['items'].append(line[2:])
        elif history and line:
            history[-1]['intro']+=line
    if not history or history[0]['version']!=VERSION or any(not r['items'] for r in history):
        raise ValueError('请核对更新日志中的版本和条目。')
    return history

THEMES={'forest':'海拉鲁绿','ocean':'深海蓝','dusk':'暮光紫','ember':'赤陶红','parchment':'古卷米白','snow':'雪原白'}

class Resources:
    def set_landscape(self, snapshot):
        self.landscape = snapshot
        self.surface, self.regions = snapshot.surface, snapshot.regions
        self.ground, self.buildings = snapshot.ground, snapshot.buildings
        state = ('const previewAreas='+compact(list(self.regions))+
                 '\nconst cityCells='+compact(self.buildings.cells)+',districts='+compact(DISTRICTS)+
                 '\nconst groundCells='+compact(self.ground.cells)+',openings='+compact(self.ground.mouths))
        if hasattr(self, 'page'):
            self.page = self.page.replace(self.landstate.encode(), state.encode(), 1)
        self.landstate = state

    def __init__(self):
        if getattr(sys,'frozen',False):
            expected=json.loads((ROOT/'resources.json').read_text('utf8'))
            files=resolve_files(DATA,expected)
        else:
            expected=inventory(DATA)
            files={k:DATA/k for k in expected}
        self.shared=dict(files=len(files),bytes=sum(p.stat().st_size for p in files.values()),
                         updated=sum(p!=DATA/k for k,p in files.items()))
        self.manifest=expected
        self.fonts={'/fonts/'+name:((WEB/name).read_bytes(),mime) for name,mime in (
            ('font.css','text/css; charset=utf-8'),('hyrule.ttf','font/ttf'),
            ('hyrule-bold.woff','font/woff'),('heading.woff','font/woff'),('OFL.txt','text/plain; charset=utf-8'))}
        self.images={}
        tiles={}
        with zipfile.ZipFile(files['images.zip']) as archive:
            for key in archive.namelist():
                uri='/image/'+key
                if key.startswith('tiles/'):
                    tiles[key[6:].rsplit('.',1)[0]]=uri
                self.images[uri]=(archive.read(key),'image/webp' if key.endswith('.webp') else 'image/png')
        # Index only the expected map tiles. ZipFile.read locks shared file access.
        self.hd={}
        for layer in ('ground','sky','depths'):
            for stripe in range(5):
                pack=zipfile.ZipFile(files[f'hd/{layer}-{stripe}.zip'])
                for y in range(stripe*10,stripe*10+10):
                    for x in range(60):
                        name=f'{x}_{y}.webp'
                        self.hd[f'/hd/{layer}/{name}']=(pack,pack.getinfo(name))
        self.lookup=json.loads(files['lookup.json'].read_text('utf8'))
        shop=json.loads(files['workshop.json'].read_text('utf8'))
        self.lookup.update(ranks=shop['ranks'],materials=shop['materials'])
        self.materials=set(shop['materials'].values())
        self.items=json.loads(files['items.json'].read_text('utf8'))
        self.valid={a['id'] for a in self.items if a['status']!='addon'}
        self.wardrobe=json.loads(files['wardrobe.json'].read_text('utf8'))
        if self.wardrobe.keys()!={a['id'] for a in self.items if a['status'] in ('zgw','base')}:
            raise RuntimeError('服装强化索引与图鉴不一致。')
        for item in self.items:
            if item['image'] not in self.images or ('base' in item and item['base']['image'] not in self.images):
                raise RuntimeError('服装图标缺失。')
        web_files={'font':'font.css','license':'OFL.txt','css':'ui.css','livecss':'live.css',
               'themesjs':'themes.js','themescss':'themes.css',
               'settingsjs':'settings.js','settingscss':'settings.css',
               'guidancejs':'guidance.js','guidancecss':'guidance.css',
               'desktopjs':'desktop.js','desktopcss':'desktop.css',
               'wardrobejs':'wardrobe.js','wardrobecss':'wardrobe.css',
               'navcss':'navigation.css','navjs':'navigation.js','camerajs':'camera.js',
               'worldjs':'world.js','worldcss':'world.css',
               'trailjs':'trails.js','trailcss':'trails.css',
               'catalogcss':'catalog.css','code':'atlas.js','live':'live.js','movement':'movement.js',
               'playerarrow':'player-arrow.js'}
        web_files.update(voicejs='voices.js',voicecss='voices.css')
        web_files.update(questjs='quests.js',questcss='quests.css',controlcss='controls.css')
        self.stripes = [files[f'hd/ground-{i}.zip'] for i in range(5)]
        self.set_landscape(load_snapshot(HOME, DATA))
        web_files.update(depthbuilder='depth-builder.js',depthjob='depth-job.js',depthstream='depth-stream.js',deepmodels='depth-models.js',depthsjs='depths.js',landjob='landscape-job.js',envjs='environment.js',windowdrag='window-drag.js',
                         envicons='weather.js',envcss='environment.css')
        web_files.update(groundbuilder='ground-builder.js',cliffs='cliffs.js',groundstream='ground.js',shafts='shafts.js')
        web_files.update(daylightjs='daylight.js',landscape='landscape.js',architecture='architecture.js',buildings='buildings.js')
        web_files.update(skyjs='sky.js', skyair='sky-air.js', skybuilder='sky-builder.js')
        web_files.update(reliefsurface='relief-surface.js',reliefjs='relief.js',reliefgl='relief-gl.js',reliefcss='relief.css')
        web_files.update(symbols='symbols.js',symbolcss='symbols.css')
        web_files.update(leveljs='world-level.js',levelcss='world-level.css')
        web_files.update(sidebarjs='sidebar.js',sidebarcss='sidebar.css')
        web_files.update(connectjs='connect.js',connectcss='connect.css')
        web_files.update(updatejs='updates.js',updatecss='updates.css',forgejs='workshop.js',forgecss='workshop.css')
        parts={k:(WEB/v).read_text('utf8') for k,v in web_files.items()}
        self.terrain_builder=parts['groundbuilder'].encode('utf8')
        self.sky_builder=parts['skybuilder'].encode('utf8')
        self.depth_builder=parts['depthbuilder'].encode('utf8')
        adventure,self.lookup['quests']=quests.catalog(WEB)
        self.local_logs={}
        parts.update(voiceindex=compact(VOICES))
        parts.update(adventure=compact(adventure),nativeicons=compact(local_icons(HOME)),landstate=self.landstate)
        parts.update(shared=compact(self.shared),forge=compact(dict(materials=sorted(self.materials),sources=shop['sources'])),wardrobe=compact(self.wardrobe),themes=compact(THEMES),lookup=compact(self.lookup),items=compact(self.items),tiles=compact(tiles),changes=compact(release_notes()),
                     land=compact(map_landmarks(json.loads(files['land.json'].read_text('utf8')))),version=VERSION)
        parts.update(brand=DISPLAY_NAMES['zh-CN'],languages=language_assets(),
                     localecss=(WEB/'language.css').read_text('utf8'),
                     helpenglish=(WEB/'help.en.html').read_text('utf8'),
                     helpjapanese=(WEB/'help.ja.html').read_text('utf8'))
        book=json.loads((WEB/'handbook.json').read_bytes())
        jp=json.loads((WEB/'handbook.ja.json').read_bytes())
        for group in ('weapons','monsters','materials','devices'):
            for item in book[group]:
                item['ja'],desc=jp[item['id']]
                item['desc'].append(desc)
        for key,field in [('photos','photo'),('breaks','unlock')]:
            self.lookup[key]={}
            for group in ('weapons','monsters','materials'):
                for item in book[group]:
                    if item.get(field):
                        self.lookup[key][item[field]]=item['id']
                        item[field]=True
        self.guide=zipfile.ZipFile(WEB/'guide-icons.zip')
        self.guide_icons={'/guide/'+name:name for name in self.guide.namelist()}
        parts.update(bookdata=compact(book),bookjs=(WEB/'handbook.js').read_text('utf8'),
                     kitchenjs=(WEB/'kitchen.js').read_text('utf8'),bookcss=(WEB/'handbook.css').read_text('utf8'))
        page=(WEB/'page.html').read_text('utf8')
        self.page=re.sub(r'@@([a-z]+)@@',lambda m:parts[m[1]],page).encode('utf8')
        self.world=files['world.json'].read_bytes()
        world=json.loads(self.world)
        rows=world['rows']
        self.shrines={}
        for plane,x,y,h,name,description,_ in rows['shrine']:
            room=world['strings'][description].split(' · ',1)[0]
            if re.fullmatch(r'Dungeon[0-9]{3}',room):
                self.shrines[room]=dict(x=x,y=y,h=h,l=('ground','sky','depths')[plane],
                                        name=world['strings'][name])
        self.categories=set(rows)|{'base','zgw'}
        checks={0:{},6:{},32:{}}
        rules=json.loads(files['world_state.json'].read_text('utf8'))
        for i,(kind,key,value) in enumerate(rules,1):
            assert int(key) not in checks[kind]
            checks[kind][int(key)]=(i,value)
        self.lookup['world']=checks
        travel={}
        for category in ('shrine','root','tower'):
            for *_,rule in rows[category]:
                value=rules[rule-1][2]
                # Enum values from the 1.4.3 GameDataList for Open, Enter, Clear.
                travel[rule]=(404286466,2121473774,value) if category=='shrine' else (value,)
        self.lookup['travel']=travel

def atomic_json(target,data):
    target.parent.mkdir(parents=True,exist_ok=True)
    raw=json.dumps(data,ensure_ascii=False,indent=2).encode('utf8')
    temp=None
    try:
        with tempfile.NamedTemporaryFile(dir=target.parent,delete=False,suffix='.tmp') as f:
            temp=Path(f.name)
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp,target)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)

class Tracking:
    """Keep preferences and observed gains away from manual export and game files."""
    defaults=dict(follow=False,autoLayer=True,popup=True,realtime=True,record=True)

    def __init__(self,home,items):
        self.path=home/'存档联动.json'
        self.options=self.defaults.copy()
        self.connection=companion.DEFAULTS.copy()
        self.log=[]
        self.baseline=None
        self.warn=False
        self.ids={a['id'] for a in items if a['status'] in ('base','zgw')}
        try:
            if self.path.is_file():
                raw=json.loads(self.path.read_text('utf-8-sig'))
                config=raw.get('options',{})
                if companion.valid_options(raw.get('connection')):
                    self.connection=raw['connection']
                self.options.update({k:config[k] for k in self.defaults if type(config.get(k)) is bool})
                self.log=[v for v in raw.get('entries',[]) if isinstance(v,dict) and v.get('id') in self.ids
                          and type(v.get('ms')) is int and 0<v['ms']<8640000000000000
                          and isinstance(v.get('scope'),str) and isinstance(v.get('slot'),str)][:500]
        except (OSError,ValueError,TypeError,AttributeError):
            self.warn=True

    def persist(self):
        try:
            atomic_json(self.path,dict(options=self.options,connection=self.connection,entries=self.log))
            self.warn=False
        except OSError:
            self.warn=True

    def preferences(self,options=None):
        if type(options) is dict and set(options)=={'connection'}:
            if not companion.valid_options(options['connection']):
                raise ValueError('联动设置无效。')
            self.connection=options['connection'].copy()
            self.persist()
        elif options is not None:
            if not isinstance(options,dict) or set(options)!=set(self.defaults) or any(type(v) is not bool for v in options.values()):
                raise ValueError('联动设置无效。')
            self.options=options.copy()
            self.persist()
        return dict(options=self.options,connection=self.connection.copy(),warn=self.warn)

    def observe(self,result,monitor,choice):
        if 'error' in result:
            return result
        active=result['active']
        source=monitor.custom if active['group'].startswith('p0u') and monitor.custom else monitor.root
        scope=hashlib.sha256((os.path.normcase(str(source))+'|'+active['group']).encode('utf8')).hexdigest()[:24]
        ms=active['ms']
        found={name.removesuffix('_B') for name in result['owned']+result['opened']}
        if 'Armor_1152_Head' in found:
            found.add('Armor_001_Head')
        found &= self.ids
        previous=self.baseline
        self.baseline=(scope,choice,ms,found)
        additions=[]
        if previous and previous[:2]==(scope,choice) and ms>previous[2]:
            seen={(v['id'],v['ms']) for v in self.log if v['scope']==scope}
            additions=[i for i in sorted(found-previous[3]) if (i,ms) not in seen]
            if additions:
                self.log=[dict(id=i,ms=ms,slot=active['slot'],scope=scope) for i in additions]+self.log
                del self.log[500:]
                self.persist()
        result['recent']=[dict(id=v['id'],ms=v['ms'],slot=v['slot']) for v in self.log if v['scope']==scope]
        result['gained']=additions
        result['historyWarning']=self.warn
        return result

class Atlas:
    def __init__(self,resources,home,discover=None,*,update_source=''):
        self.assets=resources
        self.landscape_job=LandscapeJob(resources, HOME, DATA)
        self.depths=Depths(HOME, DATA)
        self.underworld=UnderworldJob(HOME,DATA,self.depths)
        self.model_library=ModelLibrary(self,HOME,DATA)
        self.home=home
        self.marks=home/'手动进度.json'
        self.layers=home/'地图分类.json'
        self.theme=home/'界面主题.json'
        self.sidebar=home/'sidebar.json'
        self.level_options=home/'world-level.json'
        self.window_file=home/'桌面窗口.json'
        self.workplans=home/'强化清单'
        self.desktop=None
        self.desktop_error=None
        self.navigation=Navigation(home,resources)
        self.monitor=Monitor(resources.lookup,discover or (lambda:automatic(HOME)))
        self.intro=FirstRun(home,self.monitor)
        self.tracking=Tracking(home,resources.items)
        self.live=LiveTracker(resources.shrines, self.model_library.sky.near,self.tracking.connection)
        self.environment=Environment(home)
        self.marker=MarkerFeed(self)
        self.voices=VoiceLibrary(home,DATA,atomic_json)
        self.trail=Trails(home)
        self.next_sample=0
        self.current=None
        self.lock=threading.Lock()
        self.choose=None
        self.phone=PhoneMap(resources,WEB,self.phone_location)
        self.last_fix=None
        self.updates=Updates(HOME,home,ROOT,VERSION,default_source=update_source)

    def checked(self,payload):
        if type(payload) is not dict or payload.get('atlas')!='ZGW-1.1.0' or type(payload.get('labels')) is not bool:
            raise ValueError('备份格式不受支持。')
        out=dict(atlas=payload['atlas'],labels=payload['labels'])
        for field in ('found','stars'):
            ids=payload.get(field)
            if not isinstance(ids,list) or len(ids)>5000 or not all(isinstance(i,str) and i in self.assets.valid for i in ids):
                raise ValueError('备份中有无法识别的服装。')
            out[field]=list(dict.fromkeys(ids))
        return out

    def preferences(self,update=None):
        with self.lock:
            if update is not None:
                atomic_json(self.marks,self.checked(update))
                return {'ok':True}
            if not self.marks.is_file():
                return {}
            return self.checked(json.loads(self.marks.read_text('utf-8-sig')))

    def state(self,choice):
        with self.lock:
            result=self.monitor.get(choice)
            self.tracking.observe(result,self.monitor,choice)
            if 'active' in result:
                group=self.monitor.last[2]['group']
                if self.current is None or self.current[0][2]['group']!=group or self.current[0][0]!=choice:
                    self.environment.reset(scope=group)
                    self.last_fix=None
                self.current=self.monitor.last,self.monitor.origin,result.get('position')
                result['workScope']=self.tracking.baseline[0]
                result['trail']=self.trail.bind(self.tracking.baseline[0],self.monitor.last)
            elif self.current and self.current[0][0]!=choice:
                self.environment.reset()
                self.current=None
                self.trail.detach()
                self.live.close()
            return result

    def phone_location(self):
        # Phone polls never select a profile, read saves or trigger game sampling.
        with self.lock:
            scope=self.current[0][2]['group'] if self.current and self.tracking.options['realtime'] else None
            extra=self.environment.public(scope)
            if self.current:
                if self.tracking.options['realtime'] and self.last_fix:
                    when,choice,fix=self.last_fix
                    if fix and time.monotonic()-when<2:
                        # A new autosave for the same player must not move a
                        # phone's entrance marker between desktop samples.
                        if fix.get('entrance') and choice[0]==self.current[0][0] and choice[2]['group']==scope:
                            return dict(source='shrine',point=public_point(fix),**extra)
                        if choice==self.current[0]:
                            return dict(source='live',point=public_point(fix),**extra)
                fallback=public_point(self.current[2])
                if fallback:return dict(source='save',point=fallback,**extra)
            return dict(source='wait',point=None,**extra)

    def player(self,background=False):
        with self.lock:
            if not self.tracking.options['realtime']:
                return {'status':'off'}
            if not self.current:
                return {'status':'waiting'}
            now=time.monotonic()
            recording=self.tracking.options['record']
            if background and (now<self.next_sample or not recording and not self.phone.server):
                return
            sample=self.live.sample(*self.current)
            status=sample['status']
            if status in ('live','shrine') and (sample.get('group')!=self.current[0][2]['group'] or
                                                 status=='live' and not sample.get('point')):
                status='profile'
                sample=dict(status=status)
            point=sample.get('point') if status=='live' else sample.get('entrance') if status=='shrine' else None
            self.environment.observe(self.live,self.current[0][2]['group'],status,now)
            self.last_fix=(now,self.current[0],point)
            self.next_sample=now+(.24 if status in ('live','shrine') else 1.2)
            if recording:
                self.trail.observe(sample,now)
            return dict(sample,trailCursor=self.trail.cursor,environment=self.environment.snapshot(now),
                        markerLive=self.marker.has_live_frame(),
                        voiceLive=not background and self.voice_live(status,now))

    def voice_live(self,status,now):
        # A live coordinate alone is also available behind paused game menus.
        # Check the foreground and HUD independently of the navigation overlay.
        v=self.voices
        if not v.enabled or status!='live' or not hasattr(self.desktop,'VoiceForeground') or not hasattr(self.live,'lock'):
            v.front=False
            v.pid=None
            return False
        with self.live.lock:
            game=self.live.game
            if not game or not self.desktop.VoiceForeground(game.pid):
                v.front=False
                return False
            if v.pid!=game.pid or now-v.checked_at>=.14:
                v.checked_at=now
                v.pid=game.pid
                try:
                    game.require_gameplay()
                    v.front=True
                except (OSError,Unavailable,ValueError):
                    v.front=False
            return v.front

    def memories(self,payload):
        v=self.voices
        with self.lock:
            scope=self.tracking.baseline[0] if self.current and self.tracking.baseline else None
        action=payload.get('action') if type(payload) is dict else None
        if action in ('caption','sensor'):
            # Only the live reader can supply a game process and a fresh HUD check.
            pid=v.pid if (v.enabled and v.front and time.monotonic()-v.checked_at<.65 and
                          scope and scope==payload.get('scope')) else None
            if action=='sensor':
                level,age=payload.get('level'),payload.get('age')
                found,reduced=payload.get('found'),payload.get('reduced')
                spacing=payload.get('spacing',0)
                if (type(level) is not int or not 0<=level<=5 or type(age) is not int or not 0<=age<=1000
                        or type(spacing) is not int or (spacing!=0 and not 275<=spacing<=879)
                        or type(found) is not bool or type(reduced) is not bool):
                    raise ValueError()
                if self.desktop:
                    self.desktop.SetVoiceSensor(pid if pid and v.options['sensor'] and level else 0,level,age,found,reduced,spacing)
            else:
                code,place,person,line=(payload.get(k,'') for k in ('code','place','person','line'))
                if (any(type(s) is not str or '\n' in s or '\r' in s for s in (code,place,person,line))
                        or len(line)>180 or len(person)>48 or len(place)>100 or line and code not in VOICE_IDS):
                    raise ValueError()
                if self.desktop:
                    speaker=code.split('_')[1] if line else ''
                    self.desktop.SetVoiceCaption(pid if pid and line and v.options['overlay'] else 0,speaker,place,person,line)
            return {}
        result=v.command(payload,scope,self.choose)
        if self.desktop:self.desktop.SetVoiceEnabled(bool(result['active']))
        return result

    def workplan(self,obj):
        if type(obj) is not dict or set(obj) not in ({'scope'},{'scope','gear','extra'}):
            raise ValueError('无效强化清单')
        scope=obj['scope']
        if not isinstance(scope,str) or scope!='manual' and (
            not re.fullmatch(r'[0-9a-f]{24}',scope) or not self.tracking.baseline or self.tracking.baseline[0]!=scope):
            raise ValueError('玩家已切换')
        dest=self.workplans/(scope+'.json')
        saving='gear' in obj
        if not saving:
            if not dest.exists():return dict(scope=scope,gear={},extra={})
            obj=json.loads(dest.read_text('utf8'))
        if not isinstance(obj,dict) or set(obj)!={'scope','gear','extra'} or obj['scope']!=scope:
            raise ValueError('清单不匹配')
        gear=obj['gear']
        extra=obj['extra']
        if not isinstance(gear,dict) or not isinstance(extra,dict):
            raise ValueError('无效目标')
        for ident,v in gear.items():
            if (type(v) is not list or len(v)!=2 or v[0] not in ('base','zgw') or type(v[1]) is not int or
                    not 1<=v[1]<=len(self.assets.wardrobe.get(ident,{}).get(v[0],{}).get('levels',[]))):
                raise ValueError('无效强化等级')
        if any(k not in self.assets.materials or type(n) is not int or not 1<=n<=99999 for k,n in extra.items()):
            raise ValueError('无效数量')
        if saving:
            atomic_json(dest,obj)
        return obj

    def command(self,path,payload):
        if path=='/voices':return self.memories(payload)
        if path=='/environment':
            with self.lock:
                if payload is not None:
                    self.environment.configure(payload,atomic_json)
                if not self.tracking.options['realtime']:
                    self.environment.reset('off')
                return self.environment.report()
        if path=='/intro':return self.intro.handle(self,payload,atomic_json)
        if path=='/phone':return self.phone.command(payload)
        if path=='/map-models':return self.model_library.command(payload, self.choose)
        if path=='/depth-detail':return self.model_library.legacy('depths',payload,self.choose)
        if path=='/depths':return self.model_library.legacy('base',payload,self.choose)
        if path=='/landscape-job':return self.model_library.legacy('ground',payload,self.choose)
        if path=='/updates':
            return self.updates.command(payload)
        if path=='/workplan':
            with self.lock:
                return self.workplan(payload)
        if path=='/desktop':
            if payload is None:
                key,value='read',''
            else:
                if type(payload) is not dict or set(payload)!={'key','value'}:
                    raise ValueError('窗口设置有误')
                key,value=payload['key'],payload['value']
                if type(key) is not str:
                    raise ValueError('窗口设置有误')
                if key in ('top','mini','pass','remember','tray','flight','wheel','inertia','smooth','beacon','marker'):
                    valid=type(value) is bool
                elif key in ('speed','opacity'):
                    valid=type(value) is int and (50<=value<=200 if key=='speed' else 20<=value<=100)
                elif key in ('center','recover','resetMotion','drag','resize'):
                    valid=value is True
                elif key in ('key0','key1','key2','key3','key4','screen'):
                    valid=type(value) is str and len(value)<=64
                elif key=='markerGoal':
                    return self.marker.set_goal(value)
                elif key=='beaconData':
                    valid=(type(value) is list and len(value)==4 and
                           all(type(s) is str and len(s)<=120 and not any(ord(c)<32 for c in s)
                               for s in value[:3]) and type(value[3]) is int and -1<=value[3]<=359)
                    if valid:
                        value=compact(value)
                else:
                    valid=False
                if not valid:
                    raise ValueError('无效窗口设置')
            if self.desktop is None:
                return {'unavailable':True}
            # Invoke on WinForms without holding the save monitor lock.
            result=json.loads(self.desktop.Command(key,str(value)))
            if key=='marker' and not value:
                self.marker.set_goal(None)
            return result
        if path in self.navigation.files:
            with self.lock:
                return self.navigation.handle(path,payload,atomic_json)
        if path=='/language':
            if payload is None:return dict(language=language_at(self.home))
            if type(payload)!=dict or set(payload)!={'language'} or payload['language'] not in tuple(DISPLAY_NAMES):
                raise ValueError('Unsupported language')
            with self.lock:atomic_json(self.home/'language.json',payload)
            if self.desktop is not None:
                lang=payload['language']
                self.desktop.SetLanguage(lang,DISPLAY_NAMES[lang],VERSION)
            return payload
        if path=='/world-level':
            with self.lock:
                if payload is None:
                    try:
                        value=json.loads(self.level_options.read_text('utf-8-sig'))
                        if world_level.valid_options(value):
                            return value
                    except (OSError,ValueError):
                        pass
                    return dict(show=True,position=None)
                if not world_level.valid_options(payload):
                    raise ValueError('Invalid world level preferences')
                atomic_json(self.level_options,payload)
                return payload
        if path=='/sidebar':
            def valid_layout(value):
                return (type(value) is dict and set(value)=={'width','hidden'}
                        and type(value['hidden']) is bool
                        and (value['width'] is None or type(value['width']) is int and 330<=value['width']<=660))
            with self.lock:
                if payload is None:
                    try:
                        value=json.loads(self.sidebar.read_text('utf-8-sig'))
                        if valid_layout(value):
                            return value
                    except (OSError,ValueError):
                        pass
                    return dict(width=None,hidden=False)
                if not valid_layout(payload):
                    raise ValueError('Invalid sidebar layout')
                atomic_json(self.sidebar,payload)
                return payload
        if path=='/theme':
            with self.lock:
                if payload is None:
                    try:
                        value=json.loads(self.theme.read_text('utf-8-sig'))
                        if isinstance(value,dict) and isinstance(value.get('theme'),str) and value['theme'] in THEMES:
                            return {'theme':value['theme']}
                    except (OSError,ValueError,TypeError):
                        pass
                    return {'theme':'forest'}
                if (not isinstance(payload,dict) or set(payload)!={'theme'}
                        or not isinstance(payload['theme'],str) or payload['theme'] not in THEMES):
                    raise ValueError('配色主题无效')
                atomic_json(self.theme,payload)
                return {'ok':True}
        if path=='/layers':
            with self.lock:
                if payload is None:
                    return json.loads(self.layers.read_text('utf8')) if self.layers.is_file() else {}
                if (not isinstance(payload,dict) or set(payload)!={'show','hide'} or type(payload['hide'])!=bool
                        or not isinstance(payload['show'],list) or len(payload['show'])>len(self.assets.categories)
                        or any(k not in self.assets.categories for k in payload['show'])):
                    raise ValueError('地图分类无效')
                atomic_json(self.layers,payload)
                return {'ok':True}
        if path=='/clear-trail':
            with self.lock:
                return self.trail.clear(payload)
        if path=='/release-player':
            with self.lock:
                self.current=None
                self.environment.reset()
                self.trail.detach()
                self.live.close()
                return {'ok':True}
        if path=='/tracking':
            with self.lock:
                result=self.tracking.preferences(payload)
                if payload and 'connection' in payload:
                    self.live.configure(result['connection'])
                if not (result['options']['record'] and result['options']['realtime']):
                    self.trail.interrupt()
                if not result['options']['realtime']:
                    self.last_fix=None
                    self.environment.reset('off')
                    self.live.close()
                return result
        if path=='/connection':
            with self.lock:
                if not self.tracking.options['realtime'] or not self.current:
                    return dict(method='none',link='idle',scene='waiting',camera='waiting',environment='waiting')
                return dict(self.live.diagnostics(),environment=self.environment.snapshot()['status'])
        if path=='/prefs':
            return self.preferences(payload)
        if path=='/select':
            if not isinstance(payload,dict) or set(payload)!={'mode'} or payload['mode'] not in ('auto','folder','file'):
                raise ValueError('请选择存档来源。')
            mode=payload['mode']
            selection=None if mode=='auto' else self.choose(mode,self.monitor.root)
            with self.lock:
                result=self.monitor.select(mode,selection)
                if result.get('ok'):
                    self.current=None
                    self.environment.reset()
                    self.trail.detach()
                    self.live.close()
                    self.tracking.baseline=None
                return result
        if path=='/export':
            backup=self.checked(payload)
            location=self.choose('export',Path.home()/'Documents')
            if not location:
                return {'cancelled':True}
            protected=(self.intro.path,self.updates.pref,HOME/'atlas-release.json',self.marks,self.tracking.path,self.environment.path,self.layers,self.theme,self.sidebar,self.level_options,self.home/'language.json',self.window_file,*self.navigation.files.values())
            if (location.suffix.casefold()!='.json' or location.is_symlink() or
                    location.resolve().is_relative_to(DATA.resolve()) or
                    any(location.resolve().is_relative_to((HOME/sub).resolve()) for sub in ('Update','Backup','UpdateFeed')) or
                    location.resolve().is_relative_to(self.workplans.resolve()) or
                    location.resolve() in {p.resolve() for p in protected}):
                raise ValueError('请另选一个 .json 备份文件。')
            atomic_json(location,backup)
            return {'ok':True}
        raise ValueError('操作不受支持。')

class Server(BrowserServer):
    request_queue_size=64
    def __init__(self,atlas):
        self.atlas=atlas
        self.secret=secrets.token_urlsafe(32)
        super().__init__('127.0.0.1',Handler)
        self.host='127.0.0.1:'+str(self.server_port)
        self.origin='http://'+self.host
        self.url=self.origin+'/#'+self.secret

    def service_actions(self):
        # The browser suspends its location polling while the window is minimized.
        if self.atlas.current and time.monotonic()>=self.atlas.next_sample:
            self.atlas.player(background=True)

    def server_close(self):
        super().server_close()
        self.atlas.model_library.sky.close()
        self.atlas.underworld.close()
        self.atlas.landscape_job.close()
        self.atlas.model_library.tools.close()
        self.atlas.voices.cancel.set()
        self.atlas.live.close()
        self.atlas.phone.close()
        with self.atlas.lock:
            self.atlas.current=None
            self.atlas.trail.close()

class Handler(BaseHTTPRequestHandler):
    protocol_version='HTTP/1.1'
    # Send small loopback responses immediately, even when the header is unacknowledged.
    disable_nagle_algorithm=True
    def handle(self):
        # WebView2 can cancel a keep-alive connection when hiding or resizing the form.
        try:
            super().handle()
        except (ConnectionError,TimeoutError):
            pass

    def setup(self):
        super().setup()
        self.connection.settimeout(12)

    def log_message(self,*a):
        pass

    def send(self,body=b'',mime='application/json; charset=utf-8',status=200):
        if not isinstance(body,bytes):
            body=compact(body).encode('utf8')
        self.send_response(status)
        self.send_header('Content-Type',mime)
        self.send_header('Content-Length',str(len(body)))
        self.send_header('Cache-Control','private, max-age=3600' if mime.startswith('image/') else 'no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('X-Frame-Options','DENY')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Cross-Origin-Resource-Policy','same-origin')
        self.end_headers()
        self.wfile.write(body)

    def route(self,post):
        srv=self.server
        url=urlsplit(self.path)
        if self.headers.get('Host')!=srv.host or self.headers.get('Origin',srv.origin)!=srv.origin:
            return self.send(status=403)
        app=srv.atlas
        if not post and url.path=='/':
            return self.send(app.assets.page,'text/html; charset=utf-8')
        if not post and self.path=='/sky-builder.js':
            return self.send(app.assets.sky_builder,'text/javascript; charset=utf-8')
        if not post and self.path=='/depth-builder.js':
            return self.send(app.assets.depth_builder,'text/javascript; charset=utf-8')
        if not post and self.path=='/terrain-builder.js':
            return self.send(app.assets.terrain_builder,'text/javascript; charset=utf-8')
        if not post and url.path in app.assets.fonts:
            return self.send(*app.assets.fonts[url.path])
        if not post and url.path in app.assets.guide_icons:
            return self.send(app.assets.guide.read(app.assets.guide_icons[url.path]),'image/webp')
        if not post and url.path in app.assets.images:
            return self.send(*app.assets.images[url.path])
        if not post and url.path in app.assets.hd:
            pack,entry=app.assets.hd[url.path]
            return self.send(pack.read(entry),'image/webp')
        if not secrets.compare_digest(self.headers.get('X-Atlas-Session','').encode(),srv.secret.encode()):
            return self.send(status=403)
        if not post and url.path.startswith('/voices/') and not url.query:
            key=re.fullmatch(r'/voices/((?:text-)?(?:zh|en|ja))/(vm_(?:zelda|rauru|kohga)_[0-9]{3})',url.path)
            item=app.voices.read(*key.groups()) if key else None
            if not item:return self.send(status=404)
            return self.send(dict(text=item)) if isinstance(item,str) else self.send(*item)
        if not post and url.path.startswith('/terrain/sky/') and not url.query:
            key=re.fullmatch(r'/terrain/sky/([a-f0-9]{20})/(catalog|c0|[hms][0-9]{1,5})',url.path)
            data=app.model_library.sky.read(*key.groups()) if key else None
            if data is None:return self.send(status=404)
            return self.send(data,'application/octet-stream')
        if not post and url.path.startswith('/terrain/under/') and not url.query:
            key=re.fullmatch(r'/terrain/under/([a-f0-9]{20})/(catalog|[hms][0-9]{1,5})',url.path)
            data=app.underworld.read(*key.groups()) if key else None
            if data is None:return self.send(status=404)
            return self.send(data,'application/octet-stream')
        if not post and url.path.startswith('/terrain/ground/') and not url.query:
            tile=app.assets.ground.surface(url.path.removeprefix('/terrain/ground/'))
            if tile is not None:return self.send(tile,'application/octet-stream')
            return self.send(status=404)
        if not post and url.path.startswith('/terrain/cell/') and not url.query:
            tile=app.assets.buildings.get(url.path.removeprefix('/terrain/cell/'))
            if tile is not None:return self.send(tile,'application/octet-stream')
            return self.send(status=404)
        if not post and url.path.startswith('/terrain/region/') and not url.query:
            file=app.assets.regions.get(url.path.removeprefix('/terrain/region/'))
            if file:
                try:
                    with file.open('rb') as f:
                        raw=f.read((24<<20)+1)
                    if raw[:4]==b'HYL1' and len(raw)<=24<<20:
                        return self.send(raw,'application/octet-stream')
                except OSError:
                    pass
            return self.send(status=404)
        if not post and url.path=='/terrain/depths' and not url.query:
            grid=app.depths.get()
            if grid is None:return self.send(status=404)
            return self.send(grid,'application/octet-stream')
        if not post and url.path=='/terrain/surface' and not url.query:
            grid=app.assets.surface.get()
            if grid is None:
                return self.send(status=404)
            return self.send(grid,'application/octet-stream')
        if not post and url.path=='/state':
            choice=parse_qs(url.query).get('slot',['auto'])[0]
            if not re.fullmatch(r'auto|p\d{1,2}u\d{1,3}(s\d{2})?',choice):
                return self.send(status=400)
            return self.send(app.state(choice))
        if not post and url.path in ('/tracking','/connection') and not url.query:
            return self.send(app.command(url.path,None))
        if not post and url.path.startswith('/quest-log/') and not url.query:
            lang=url.path.removeprefix('/quest-log/')
            if lang in quests.BANKS:
                if lang not in app.assets.local_logs:
                    app.assets.local_logs[lang]=compact(quests.local_log(HOME,lang)).encode('utf8')
                return self.send(app.assets.local_logs[lang])
        if not post and url.path=='/world' and not url.query:
            return self.send(app.assets.world)
        if not post and url.path in ('/voices','/world-level','/intro','/layers','/theme','/sidebar','/language','/navigation','/view','/guidance','/desktop','/relief','/environment') and not url.query:
            return self.send(app.command(url.path,None))
        if not post and url.path=='/prefs':
            return self.send(app.preferences())
        if not post and url.path=='/player' and not url.query:
            return self.send(app.player())
        if not post and url.path=='/trail':
            query=parse_qs(url.query,keep_blank_values=True)
            mode=query.get('mode',[''])[0]
            since=query.get('since',['0'])[0]
            if (set(query)-{'mode','since'} or mode not in ('game','live') or
                    not re.fullmatch(r'[0-9]{1,18}',since)):
                return self.send(status=400)
            with app.lock:
                result=app.trail.read(mode,int(since))
            return self.send(result)
        if post and url.path in ('/voices','/world-level','/intro','/phone','/map-models','/depths','/depth-detail','/landscape-job','/updates','/workplan','/prefs','/select','/export','/tracking','/release-player','/clear-trail','/layers','/theme','/sidebar','/language','/navigation','/view','/guidance','/desktop','/relief','/environment') and not url.query:
            size=int(self.headers.get('Content-Length','0'))
            if not (0<size<200000 and self.headers.get('Origin')==srv.origin and
                    self.headers.get('Content-Type')=='application/json'):
                return self.send(status=403)
            return self.send(app.command(url.path,json.loads(self.rfile.read(size).decode('utf8'))))
        return self.send(status=404)

    def dispatch(self,post):
        try:
            self.route(post)
        except (ConnectionError,TimeoutError):
            pass
        except (ValueError,UnicodeError,TypeError):
            self.send({'error':'请检查 JSON 文件格式或存档来源。'},status=400)
        except OSError:
            self.send({'error':'文件暂不可用，请检查位置和目录权限。'},status=500)
        except Exception:
            self.send({'error':'操作失败，请稍后重试。'},status=500)

    def do_GET(self):
        self.dispatch(False)

    def do_POST(self):
        self.dispatch(True)
