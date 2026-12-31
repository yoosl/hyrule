"""Voice Memories. Unit tests use temporary data; --ui tests installed packs offline."""
from pathlib import Path
import json,shutil,sys,tempfile,time,traceback,unittest,zipfile,subprocess
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'.build/deps')]
import voice_memories as vm


class VoiceTests(unittest.TestCase):
    def setUp(self):
        from service import atomic_json
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)
        self.lib=vm.VoiceLibrary(self.path,self.path,atomic_json)
        self.a='a'*24
        self.b='b'*24
        self.code=vm.INDEX[0]['id']

    def test_index(self):
        self.assertEqual(240,len(vm.IDS))
        for plane,n in [('ground',150),('sky',35),('depths',55)]:
            self.assertEqual(n,sum(m['l']==plane for m in vm.INDEX))
        self.assertEqual(9,sum(isinstance(m['area'],list) for m in vm.INDEX))
        for key in ['ja','zh']:
            self.assertEqual(vm.IDS,vm.RELEASE['files'][key].keys())
        for m in vm.INDEX:
            self.assertTrue(all(m['titles']) and len(m['titles'])==3)
            self.assertTrue(all(m['places']))
            self.assertTrue(-6000<m['x']<6000 and -5000<m['y']<5000 and -2000<m['h']<3000)
        self.assertFalse(self.lib.enabled)

    def test_scope_and_persistence(self):
        options=dict(vm.DEFAULTS,radius=35,voice='en',text='text-ja',pins=True)
        self.lib.command(dict(action='config',options=options),None,None)
        for bad in [dict(volume=101),dict(radius=-1),dict(voice='../'),dict(overlay=1),dict(text='ja')]:
            with self.assertRaises(ValueError):
                self.lib.command(dict(action='config',options=dict(options,**bad)),None,None)
        payload=dict(action='complete',key=self.code,scope=self.a)
        for scope in [None,self.b]:
            with self.assertRaises(ValueError):self.lib.command(payload,scope,None)
        for _ in range(2):self.lib.command(payload,self.a,None)
        other=vm.VoiceLibrary(self.path,self.path,self.lib.atomic)
        self.assertEqual(other.status(self.a)['heard'],[self.code])
        self.assertEqual(other.status(self.b)['heard'],[])
        self.assertEqual(other.options,options)
        other.command(dict(action='reset',scope=self.a),self.a,None)
        self.assertFalse(other.status(self.a)['heard'])

    def test_sensor_upgrade_and_rollback(self):
        legacy=dict(vm.DEFAULTS,volume=0,text='text-en',radius=50,voice='zh')
        del legacy['sensor'],legacy['rhythm']
        history={self.a:[self.code]}
        self.lib.atomic(self.lib.home,dict(options=legacy,heard=history))
        app=vm.VoiceLibrary(self.path,self.path,self.lib.atomic)
        self.assertEqual(app.options,dict(legacy,sensor=True,rhythm='echo'))
        self.assertEqual(app.history,history)
        with self.assertRaises(ValueError):
            app.command(dict(action='config',options=dict(legacy,sensor=1,rhythm='echo')),None,None)
        with self.assertRaises(ValueError):
            app.command(dict(action='config',options=dict(legacy,sensor=True,rhythm='x')),None,None)
        app.command(dict(action='config',options=dict(legacy,sensor=False,rhythm='ramp')),None,None)
        stored=json.loads(app.home.read_bytes())
        self.assertEqual(stored['options'],legacy)
        self.assertEqual(stored['rhythm'],'ramp')
        self.assertEqual(stored['heard'],history)
        reopened=vm.VoiceLibrary(self.path,self.path,self.lib.atomic)
        self.assertEqual(reopened.options,dict(legacy,sensor=False,rhythm='ramp'))
        self.assertEqual(reopened.history,history)

    def test_map_marks(self):
        lib=self.lib
        for who in [self.a,None]:
            key=who or 'manual'
            payload=dict(action='mark',scope=key,key=self.code,heard=True)
            lib.command(payload,who,None)
            lib.command(payload,who,None)
            self.assertEqual([self.code],lib.history[key])
            self.assertEqual([],lib.status(self.b)['heard'])
            for wrong in [dict(heard='false'),dict(key='unknown'),dict(scope=self.b)]:
                with self.assertRaises(ValueError):lib.command(dict(payload,**wrong),who,None)
            with self.assertRaises(ValueError):lib.command(payload,self.b,None)
        self.assertEqual(lib.history,vm.VoiceLibrary(self.path,self.path,lib.atomic).history)
        self.assertEqual([self.code],lib.status(None)['manualHeard'])
        lib.command(dict(action='mark',scope=self.a,key=self.code,heard=False),self.a,None)
        self.assertEqual(lib.history,{'manual':[self.code]})
        with self.assertRaises(ValueError):
            lib.command(dict(action='complete',scope='manual',key=self.code),None,None)
        lib.command(dict(action='reset',scope='manual'),None,None)
        self.assertFalse(lib.history)

    def test_pack_transactions(self):
        file=self.path/'local.zip'
        def run(key,filename,data,state='ready'):
            with zipfile.ZipFile(file,'w') as out:out.writestr(filename,data)
            self.lib.command(dict(action='import',key=key),None,lambda a,b:file)
            self.lib.worker.join(5)
            self.assertEqual(state,self.lib.job['state'])
        run('text-ja','folder/captions.json',json.dumps({self.code:'sample'}))
        run('text-ja','captions.json','{"unknown":"x"}','badfile')
        self.assertEqual('sample',self.lib.read('text-ja',self.code))
        audio=b'RIFF1234WAVE'+bytes(40)
        run('en','dir/'+self.code+'.wav',audio)
        self.assertEqual((audio,'audio/wav'),self.lib.read('en',self.code))
        prior=self.lib.job
        dismissed=self.lib.command(dict(action='import',key='en'),None,lambda *args:None)
        self.assertTrue(dismissed['dismissed'])
        self.assertIs(self.lib.job,prior)
        run('en','../'+self.code+'.mp3',b'invalid','badfile')
        self.assertEqual((audio,'audio/wav'),self.lib.read('en',self.code))
        self.assertFalse((self.path/(self.code+'.mp3')).exists())
        for key in ['../x','en','text-ja']:
            with self.assertRaises(ValueError):self.lib.command(dict(action='download',key=key),None,None)
        self.lib.command(dict(action='remove',key='en'),None,None)
        self.assertFalse(self.lib.file('en').exists())
        self.assertTrue(self.lib.file('text-ja').exists())

    def test_verified_download_and_retry(self):
        from hashlib import sha256
        import threading
        lib=self.lib
        base=b'\x1aE\xdf\xa3OpusHead'
        catalog={k:[len(base+k.encode()),sha256(base+k.encode()).hexdigest()] for k in vm.IDS}
        entries=[dict(id=k,transcript_en='words',transcript_zh='测试') for k in vm.IDS]
        raw=b'window.TOTK_VM_DATA = '+json.dumps(entries).encode()+b';'
        release=dict(text=sha256(raw).hexdigest(),files={'ja':catalog})
        with patch.object(vm,'RELEASE',release):
            with patch.object(vm,'read_url',return_value=raw):lib.build('text-en')
            with patch.object(vm,'read_url',return_value=raw+b' '):
                with self.assertRaises(ValueError):lib.build('text-en')
            self.assertEqual('words',lib.read('text-en',self.code))
            saved=lib.folder/'partial-ja'
            saved.mkdir()
            (saved/(self.code+'.webm')).write_bytes(base+self.code.encode())
            def fetch(url,limit):
                key=Path(url).stem
                self.assertNotEqual(self.code,key)
                self.assertTrue(url.startswith(vm.BASE+'audio-ja/'))
                return base+key.encode()
            with patch.object(vm,'read_url',fetch):lib.build('ja')
            self.assertTrue(lib.enabled)
            self.assertEqual(base+self.code.encode(),lib.read('ja',self.code)[0])
            started=threading.Event()
            def stalled(url,limit):
                started.set()
                lib.cancel.wait(2)
                return base+Path(url).stem.encode()
            with patch.object(vm,'read_url',stalled):
                lib.command(dict(action='download',key='ja'),None,None)
                self.assertTrue(started.wait(3))
                lib.command(dict(action='cancel'),None,None)
                lib.worker.join(5)
            self.assertEqual('cancelled',lib.job['state'])
            self.assertTrue(lib.enabled)
            self.assertFalse(list(lib.folder.glob('*.tmp')))
            self.assertEqual(240,len(lib.installed['ja']['items']))
            saved.mkdir(exist_ok=True)
            (saved/(self.code+'.webm')).write_bytes(base+self.code.encode())
            lib.count_parts('ja')
            self.assertGreater(lib.status(None)['partial']['ja'],0)
            lib.command(dict(action='clear'),None,None)
            self.assertEqual({},lib.partial)
            self.assertTrue(lib.enabled)

    def test_game_gate(self):
        from service import Atlas,Unavailable
        from types import SimpleNamespace
        from threading import RLock
        from unittest.mock import Mock
        lib=self.lib
        lib.installed['ja']=dict(items={self.code:'webm'},size=42)
        live=SimpleNamespace(lock=RLock(),game=SimpleNamespace(pid=34,require_gameplay=Mock()))
        host=SimpleNamespace(VoiceForeground=Mock(return_value=True),SetVoiceCaption=Mock(),SetVoiceSensor=Mock())
        atlas=SimpleNamespace(voices=lib,live=live,desktop=host,lock=RLock(),current=True,tracking=SimpleNamespace(baseline=[self.a]))
        now=time.monotonic()
        self.assertTrue(Atlas.voice_live(atlas,'live',now))
        cap=dict(action='caption',scope=self.a,code=self.code,person='劳鲁',place='初始空岛',line='你好。')
        for person,role in [('塞尔达公主','zelda'),('劳鲁','rauru'),('可盖大人','kohga')]:
            Atlas.memories(atlas,dict(cap,person=person,code='vm_'+role+'_001'))
            host.SetVoiceCaption.assert_called_with(34,role,'初始空岛',person,'你好。')
        Atlas.memories(atlas,dict(cap,scope=self.b))
        host.SetVoiceCaption.assert_called_with(0,self.code.split('_')[1],'初始空岛','劳鲁','你好。')
        for bad in [dict(place='a\nb'),dict(person='a'*49),dict(code='../zelda'),dict(line=7)]:
            with self.assertRaises(ValueError):Atlas.memories(atlas,dict(cap,**bad))
        Atlas.memories(atlas,dict(action='caption',scope=self.a,line=''))
        host.SetVoiceCaption.assert_called_with(0,'','','','')
        sensor=dict(action='sensor',scope=self.a,level=4,age=120,found=False,reduced=False)
        lib.options['overlay']=False  # Subtitle settings do not gate discovery.
        Atlas.memories(atlas,sensor)
        host.SetVoiceSensor.assert_called_with(34,4,120,False,False,0)
        for spacing in (0,275,300,879):
            Atlas.memories(atlas,dict(sensor,spacing=spacing))
            host.SetVoiceSensor.assert_called_with(34,4,120,False,False,spacing)
        for spacing in (-1,1,274,880,True,False,300.0,'300',None):
            with self.assertRaises(ValueError):
                Atlas.memories(atlas,dict(sensor,spacing=spacing))
        for invalid in [dict(age=-1),dict(age=1001),dict(level=6),dict(level=True),dict(found=1),dict(reduced='no')]:
            with self.assertRaises(ValueError):
                Atlas.memories(atlas,{**sensor,**invalid})
        for data in [dict(sensor,scope=self.b,pid=34),dict(sensor,level=0)]:
            Atlas.memories(atlas,data)
            self.assertEqual(host.SetVoiceSensor.call_args.args[0],0)
        lib.options['sensor']=False
        Atlas.memories(atlas,sensor)
        host.SetVoiceSensor.assert_called_with(0,4,120,False,False,0)
        lib.options['sensor']=True
        lib.checked_at=now-1
        Atlas.memories(atlas,sensor)
        host.SetVoiceSensor.assert_called_with(0,4,120,False,False,0)
        live.game.require_gameplay.side_effect=Unavailable('loading')
        self.assertFalse(Atlas.voice_live(atlas,'live',now+.2))
        Atlas.memories(atlas,sensor)
        host.SetVoiceSensor.assert_called_with(0,4,120,False,False,0)
        live.game.require_gameplay.side_effect=None
        host.VoiceForeground.return_value=False
        self.assertFalse(Atlas.voice_live(atlas,'live',now+.4))
        host.VoiceForeground.return_value=True
        for state in ['shrine','loading','off','profile']:
            self.assertFalse(Atlas.voice_live(atlas,state,now+.6))

    @unittest.skipUnless(shutil.which('node'),'Needs Node.js for sensor tests')
    def test_sensor(self):
        subprocess.run(['node','-e',r"""
const fs=require('fs'),assert=require('assert')
const {voiceDistance,memorySensor}=Function(fs.readFileSync('voices.js','utf8').split('window.voiceUI=')[0]+';return {voiceDistance,memorySensor}')()
const rows=JSON.parse(fs.readFileSync('voice-index.json','utf8'))
for(const m of rows){
 assert(Number.isFinite(voiceDistance(m,m,0)),m.id)
 assert.equal(voiceDistance({...m,h:m.h+90},m,80),Infinity)
 assert.equal(voiceDistance({...m,l:'other'},m,80),Infinity)
 if(m.stand)assert(Number.isFinite(voiceDistance({l:m.l,x:m.stand[0],y:m.stand[1],h:m.stand[2]},m,0)))
 if(Array.isArray(m.area))assert.equal(voiceDistance({...m,x:m.x+60},m,80),Infinity)
}
const m=rows[0],p={...m,x:m.x+28},sensor=memorySensor(),heard=new Set(),opts={once:true,radius:0}
const available=new Set([m.id])
const step=(now,pt=m,busy=false)=>sensor.next([m],pt,now,opts,heard,available,busy)
assert.equal(voiceDistance(p,m,0),Infinity)
assert(voiceDistance(p,m,35)<35)
for(const t of [100,750,1450,1650,2050])assert(!step(t))
assert.equal(step(2450),m)
for(let t=2500;t<=5000;t+=100)assert(!step(t))
step(5100,{...m,x:m.x+120});sensor.finish(5100)
for(let t=5300;t<=13000;t+=250)assert(!step(t))
heard.add(m.id)
for(let t=13200;t<=15500;t+=250)assert(!step(t))
opts.once=false
for(const t of [15600,16000,16500])assert(!step(t,m,true))
for(const t of [17000,17500])assert(!step(t))
assert.equal(step(18000),m)
"""],cwd=ROOT/'src/web',check=True)


    @unittest.skipUnless(shutil.which('node'),'Needs Node.js for sensor tests')
    def test_proximity(self):
        subprocess.run(['node','-e',r"""
const fs=require('fs'),assert=require('assert')
const {voiceZone,memorySensor,memoryPeriod,memoryChirp,memoryLevel,memoryRegion}=Function(fs.readFileSync('voices.js','utf8').split('window.voiceUI=')[0]+';return {voiceZone,memorySensor,memoryPeriod,memoryChirp,memoryLevel,memoryRegion}')()
const m={l:'ground',id:'one',x:0,y:0,h:40,area:15}
const at=(x,h=40)=>({...m,x,h})
const opts={once:true,sensor:true,radius:0,rhythm:'ramp'}
const zone=(p,t=m,r=0)=>voiceZone(p,t,r)
assert.equal(zone(at(35.55)).gap.toFixed(2),'20.00')
assert.equal(zone(at(35.55),m,35).gap,0)
assert.equal(zone(at(20,67),m,50).gap,5)
assert(!zone(at(1,88)))
assert(!zone({...m,l:'depths'})&&!zone({...m,h:NaN}))
const room={...m,area:[[39,43],[-6,-4],[6,-4],[6,4],[-6,4]]}
assert.equal(zone(at(35),room,80).gap,29)
assert.equal(zone({...m,x:9,y:8},room).gap,5)
assert(!zone(at(0,45),room))
const stand={...m,area:7,stand:[25,0,40]}
assert.equal(zone(at(40),stand).gap,12)
assert.equal(zone(at(26),stand).gap,0)
for(const row of JSON.parse(fs.readFileSync('voice-index.json','utf8'))){
 const where=memoryRegion(row,'zh-CN',row.places[0])
 assert(where&&memoryRegion(row,'en',row.places[1])&&memoryRegion(row,'ja',row.places[0]))
 if(row.id==='vm_zelda_008')assert.equal(where,'海拉鲁城堡')
 if(row.id==='vm_zelda_014')assert.equal(where,'中央海拉鲁')
 if(row.id==='vm_rauru_013')assert.equal(where,'初始空岛')
 if(row.id==='vm_rauru_014')assert.equal(where,'哈特尔空域')
 if(row.l==='depths')assert.equal(where,row.places[0])
 assert.equal(zone(row,row).gap,0,row.id)
 assert(!zone({...row,h:row.h+90},row,80),row.id)
 const edge=zone({...row,x:row.x+65},row)
 assert(edge&&edge.gap>0&&edge.gap<120,row.id)
 if(row.stand){
  const [x,y,h]=row.stand
  assert.equal(zone({...row,x,y,h},row).gap,0,row.id)
 }
}
for(let i=1;i<=120;i++)assert(memoryPeriod(i)>memoryPeriod(i-1))
assert.deepEqual([120,81,80,50,30,10,0].map(g=>memoryLevel(g)),[1,1,2,3,4,5,5])
assert.equal(memoryLevel(30.5,4),4)
assert.equal(memoryLevel(31.1,4),3)
assert.equal(memoryPeriod(0),400)
assert.equal(memoryPeriod(120),2500)
for(const rate of [44100,48000,96000]){
 const clip=memoryChirp(rate)
 assert.equal(clip[0],0);assert.equal(clip.at(-1),0)
 assert(clip.every(v=>Number.isFinite(v)&&Math.abs(v)<1)&&clip.some(v=>v>.25))
}
const watch=memorySensor(),ids=new Set([m.id]),heard=new Set()
const step=(now,x,opt=opts,busy=false)=>watch.next([m],at(x),now,opt,heard,ids,busy)
// A second tap does not shift the main beat, even when stationary.
const classic={...opts,rhythm:'echo'}
function sequence(where,record=m,options=classic){
 const sensor=memorySensor(),pulses=[]
 for(let now=0;now<=5500;now+=100){
  sensor.next([record],at(where(now)),now,options,heard,ids,false)
  if(sensor.signal?.pulse)pulses.push(now)
 }
 return pulses
}
assert.deepEqual(sequence(()=>48),[200,2700,5200])
assert.deepEqual(sequence(()=>39),[200,500,2700,3000,5200,5500])
assert.deepEqual(sequence(t=>t<1700?84:35),[200,2700,3000,5200,5500])
assert.deepEqual(sequence(t=>t<300?38:41),[200,500,2700,3000,5200,5500])
assert.deepEqual(sequence(t=>t<300?38:44),[200,2700,5200])
assert.deepEqual(sequence(()=>45,room),[200,500,2700,3000,5200,5500])
assert.deepEqual(sequence(()=>52,stand),[200,500,2700,3000,5200,5500])
assert.deepEqual(sequence(()=>90,m,{...classic,radius:80}),[200,500,2700,3000,5200,5500])
for(const stop of [()=>watch.clear(),()=>step(310,29,classic,true),()=>step(310,29,{...classic,sensor:false}),
                   ()=>step(310,10,classic),()=>step(310,49,classic),()=>step(650,29,classic)]){
 watch.reset()
 step(0,29,classic);step(200,29,classic);assert(watch.signal.pulse)
 stop();step(680,29,classic);assert(!watch.signal?.pulse)
}
watch.reset()
step(0,136);assert(!watch.signal)
step(100,135);assert(!watch.signal.pulse)
step(300,134);assert(watch.signal.pulse)
assert.equal(watch.signal.beat,300)
const far=watch.signal.period
step(620,91);assert(!watch.signal.pulse&&watch.signal.period<far)
assert.equal(watch.signal.beat,300)
step(900,19);assert(watch.signal.pulse&&watch.signal.period<500)
for(let t=1000;t<6000;t+=100)step(t,19)
assert(watch.signal.period>=3000)
step(6000,21);assert(watch.signal.period<500)
step(6100,22,opts,true);assert(!watch.signal)
step(6200,22,{...opts,sensor:false});assert(!watch.signal)
step(6300,22);assert(watch.signal)
watch.clear();assert(!watch.signal)
step(7050,22);assert(!watch.signal.pulse)
step(7300,22);assert(watch.signal.pulse)
step(7400,-110);assert(!watch.signal.pulse)
step(7500,-200);assert(!watch.signal)
heard.add(m.id);step(7600,30);assert(!watch.signal)
heard.clear();ids.clear();step(7800,30);assert(!watch.signal)
ids.add(m.id)
for(let t=7900;t<8800;t+=100){assert(!step(t,5));assert(!watch.signal)}
assert.equal(step(8800,5),m)
watch.finish(8800);step(9100,70);assert(!watch.signal)
watch.reset()
for(let t=0;t<900;t+=100)assert(!step(t,5,{...opts,sensor:false}))
assert.equal(step(900,5,{...opts,sensor:false}),m)
const older=Function(fs.readFileSync('voices.js','utf8').split('window.voiceUI=')[0]+';return previousWaveAge')()
assert.equal(older(200,400),600)
assert.equal(older(500,300),800)
assert(older(400,400)>=880)
// Only a confirmed earlier pulse of this same target can leave a visible wave.
watch.reset()
step(0,27,classic);step(200,27,classic)
assert.equal(watch.signal.spacing,0)
step(500,27,classic);assert.equal(watch.signal.spacing,300)
step(700,27,classic);assert.equal(watch.signal.spacing,300)
for(let t=800;t<=2700;t+=100)step(t,27,classic)
assert.equal(watch.signal.beat,2700);assert.equal(watch.signal.spacing,0)
watch.clear()
step(2800,27,classic);step(3110,27,classic)
assert.equal(watch.signal.spacing,0)
const other={...m,id:'two',x:100}
const lock=memorySensor(),all=new Set([m.id,other.id])
const move=(t,x)=>lock.next([m,other],at(x),t,opts,heard,all,false)
for(const [t,x] of [[0,48],[200,51],[450,49],[600,52],[750,62],[900,65]]){
 move(t,x);assert.equal(lock.signal.row.id,m.id)
}
move(1100,68);assert.equal(lock.signal.row.id,other.id)
move(1200,10);assert(!lock.signal&&!lock.arrival)
move(1700,10);assert.equal(move(2150,9),m)
watch.reset()
step(0,28);step(300,25);step(500,15)
assert(!watch.signal&&watch.arrival.row===m&&watch.arrival.from===500)
step(800,14);assert.equal(watch.arrival.from,500)
step(1000,25);assert(watch.signal&&!watch.arrival)
step(2000,12);assert(!watch.signal&&!watch.arrival) // stale approach
step(2200,121);step(2350,10);assert(!watch.arrival) // teleported
"""],cwd=ROOT/'src/web',check=True)

def check_ui():
    from client import launch,wait_js
    from service import Resources,Atlas,atomic_json
    with tempfile.TemporaryDirectory(dir=ROOT/'.build',prefix='voice-test-') as temp:
        home=Path(temp)
        lib=vm.VoiceLibrary(home,home,atomic_json)
        for key in ('ja','zh','text-zh','text-en'):
            path=ROOT/'data/.voices'/(key+'.zip')
            if not path.exists():raise RuntimeError('Install the four optional packs locally before --ui')
            lib.folder.mkdir(exist_ok=True)
            shutil.copyfile(path,lib.file(key))
            lib.inspect(key)
            assert set(lib.installed[key]['items'])==vm.IDS
        lib.command(dict(action='config',options=dict(vm.DEFAULTS,volume=0)),None,None)
        app=Atlas(Resources(),home,lambda:(home/'empty',None,''))
        app.voices=lib
        app.assets.page=app.assets.page.replace(b'<head>',b'<head><script>window.faults=[];window.onerror=(s,url,l,c)=>faults.push([s,l,c]);window.onunhandledrejection=e=>faults.push(String(e.reason))</script>')
        # Use a synthetic profile instead of attaching to a process or a save.
        scope='7'*24
        lines=[];packets=[];captions=[]
        def command(data):
            if data and data['action']=='sensor':
                packets.append(data)
                return {}
            if data and data['action']=='caption':
                lines.append(bool(data.get('line')))
                if data.get('line'):captions.append(data)
                return {}
            return lib.command(data,scope,lambda *args:None)
        app.memories=command
        results=[]
        def run(win):
            js=win.run_js
            def wait(expr,timeout=14):wait_js(win,expr,timeout)
            def click(cmd):js("document.querySelector('#vmView [data-vcmd=\""+cmd+"\"]').click()")
            def capture(name,delay=.3):
                if '--screens' not in sys.argv:return
                from System import Action
                from System.IO import FileStream,FileMode
                from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
                time.sleep(delay)
                folder=ROOT/'.build/screens'
                folder.mkdir(parents=True,exist_ok=True)
                stream=FileStream(str(folder/('vm-'+name+'.png')),FileMode.Create)
                jobs=[]
                def take():jobs.append(win.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,stream))
                win.native.Invoke(Action(take))
                assert jobs[0].Wait(7000)
                stream.Dispose()
            try:
                wait("typeof voiceUI!=='undefined'&&desk.ready&&viewReady&&atlasWorld.loaded",22)
                js("showSettings('voices')")
                assert js("$('vmView')&&!$('vmView').querySelector('.warn')&&$('vmVolume').value==='0'")
                capture('options')
                click('tab:packs')
                assert js("all('.vmRow').length===6&&all('[data-vcmd^=\"remove:\"]').length===4")
                capture('packs')
                click('tab:book')
                assert js("all('.vmName').length===6")
                js("$('vmQuery').value='rauru_001';$('vmQuery').dispatchEvent(new Event('input',{bubbles:true}))")
                assert js("all('.vmName').length===1")
                click('details:vm_rauru_001')
                wait("$('vmTranscript')?.textContent.length>0")
                capture('book')
                # Decode in three workers, without connecting to an audio device.
                js(r"""window.scan={count:0,errors:[],shortest:30,seconds:[0,0]};
                (async()=>{
                 const ids=prefs(null,'/voices').packs.ja.ids
                 const queue=['ja','zh'].flatMap(key=>ids.map(id=>[key,id]))
                 const ctx=new OfflineAudioContext(1,1,48000)
                 await Promise.all([0,1,2].map(async()=>{
                  while(queue.length){
                   const [key,id]=queue.shift(),mode=key==='ja'?'text-zh':'text-en',i=key==='ja'?0:1
                   try{
                    const [body,subtitle]=await Promise.all([fetch('/voices/'+key+'/'+id,{headers:auth}),fetch('/voices/'+mode+'/'+id,{headers:auth})])
                    const buffer=await ctx.decodeAudioData(await body.arrayBuffer()),text=(await subtitle.json()).text
                    const list=voiceCues(text,buffer,mode)
                    if(!list.length||list[0].start!==0||list.at(-1).start>=buffer.duration||
                     list.some((c,i)=>!c.text||i&&list[i-1].start>=c.start)||
                     list.map(c=>c.text).join('').replace(/\s/g,'')!==text.replace(/\s/g,''))throw Error('cue')
                    scan.seconds[i]+=buffer.duration
                    if(!i&&scan.shortest>buffer.duration){scan.shortest=buffer.duration;scan.id=id}
                   }catch(e){scan.errors.push([key,id,String(e)])}
                   scan.count++
                  }
                 }))
                })()""")
                wait('scan.count===480',150)
                print('WebView2',js('JSON.stringify({...scan,errors:scan.errors.slice(0,4)})'),flush=True)
                assert js('!scan.errors.length')
                pick=js('scan.id')
                mem=next(m for m in vm.INDEX if m['id']==pick)
                if isinstance(mem['area'],list):mem=vm.INDEX[0]
                js("$('modal').close();readPlayer=()=>{};poll=()=>{};sync.version++;sync.busy=true;sync.mode='service';sync.error='';sync.selecting=false;tracking.realtime=true;voiceUI.profile('"+scope+"')")
                # Exercise the real Web Audio nodes in a muted test graph. Do
                # not change the system volume or connect to a game process.
                js("""window.pings=[]
                 window.AudioContext=class extends AudioContext{
                  constructor(){
                   super()
                   this.sink=this.createGain();this.sink.gain.value=0
                   this.sink.connect(super.destination)
                  }
                  get destination(){return this.sink}
                  createBufferSource(){
                   const n=super.createBufferSource(),start=n.start.bind(n)
                   n.start=(...args)=>{
                    if(n.buffer?.duration<.3){
                     const samples=n.buffer.getChannelData(0)
                     pings.push([performance.now(),samples.some(v=>v>.25),!$('voiceSensor').hidden])
                    }
                    return start(...args)
                   }
                   return n
                  }
                 }
                 showSettings('voices')""")
                click('tab:listen')
                assert lib.options['sensor'] is True
                click('opt:sensor')
                assert lib.options['sensor'] is False
                for mode in ['ramp','echo']:
                    js("(()=>{const field=document.querySelector('[data-vfield=rhythm]');field.value='"+mode+"';field.dispatchEvent(new Event('change',{bubbles:true}))})()")
                    assert lib.options['rhythm']==mode
                point=next(row for row in vm.INDEX if row['id']=='vm_zelda_055')
                js("window.probeRow="+json.dumps(point))
                js("""window.setTestVolume=value=>{
                   $('vmVolume').value=value
                   $('vmVolume').dispatchEvent(new Event('change',{bubbles:true}))
                  }
                  $('modal').close()
                  window.dial=$('voiceSensor')
                  window.dialOK=()=>{
                   const b=dial.getBoundingClientRect(),m=$('map').getBoundingClientRect()
                   return !dial.hidden&&getComputedStyle(dial).visibility==='visible'&&
                    getComputedStyle(dial).pointerEvents==='none'&&b.width>40&&b.left>=m.left&&b.left<=m.left+22&&
                    b.bottom<=m.bottom&&b.top>=m.top&&['legend','miniWrap'].every(id=>{
                     const q=$(id).getBoundingClientRect()
                     return !q.height||b.bottom<=q.top||b.left>=q.right
                    })
                  }
                  window.nearby={status:'live',point:{...probeRow,x:probeRow.x+21},voiceLive:true}
                  window.probe=setInterval(()=>voiceUI.sample(nearby,true,performance.now()),70)""")
                time.sleep(.85)
                assert js("!pings.length && $('voiceNow').hidden && dial.hidden") and not packets
                js("showSettings('voices')")
                click('opt:sensor')
                js("$('modal').close()")
                wait("dialOK()")
                time.sleep(.48)
                assert any(p['level']==5 and p['age']<120 and not p['found'] for p in packets),packets[:3]
                assert js("!pings.length && dial.getContext('2d').getImageData(100,100,1,1).data[3]>200")
                if '--screens' in sys.argv:
                    print('Sensor viewport',js("JSON.stringify([devicePixelRatio,dial.getBoundingClientRect(),$('map').getBoundingClientRect()])"),flush=True)
                # Render on a second canvas at known ages, independently of
                # WebView frame scheduling. At 90 ms after the echo, both the
                # inner and outer moving fronts must be present.
                comparison=js('''(()=>{
                  const c=document.createElement('canvas')
                  c.width=c.height=224
                  c.getContext('2d',{willReadFrequently:true})
                  function snapshot(age,spacing=0,reduced=false){
                   drawMemoryDial(c,4,age,false,reduced,spacing)
                   return c.getContext('2d').getImageData(112,112,112,1).data
                  }
                  const one=snapshot(90),both=snapshot(90,300),quiet=snapshot(880),still=snapshot(90,300,true)
                  const diff=(a,b,lo,hi)=>Math.max(...a.slice(4*lo,4*hi).map((v,i)=>Math.abs(v-b[4*lo+i])))
                  // Compare each frame's excess opacity over the stationary dial.
                  const strength=age=>snapshot(age).reduce((n,v,i)=>i%4===3?n+Math.max(0,v-quiet[i]):n,0)
                  const levels=[0,32,96,704,808,880].map(strength)
                  return [diff(quiet,still,0,112),diff(quiet,both,0,60),diff(one,quiet,72,90),
                   diff(one,both,96,110),diff(snapshot(640,300),snapshot(640),0,112),...levels]
                 })()''')
                if '--screens' in sys.argv:print('Dial pixel differences',comparison,flush=True)
                assert comparison and max(comparison[0],comparison[1],comparison[4])<=2,comparison
                assert min(comparison[2:4])>=100,comparison
                start,rise,peak,late,tail,end=comparison[5:]
                assert start<rise<peak and late>tail>end==0,comparison
                capture('sensor',.15)
                js("window.overviewHidden=$('miniWrap').hidden;$('miniWrap').hidden=false")
                wait("dialOK()")
                capture('sensor-overview',.16)
                js("window.mapStyle=$('map').style.cssText;$('map').style.width='365px'")
                wait("$('map').clientWidth===365 && dialOK()")
                js("""window.compactHidden=$('compactCompass').hidden
                   document.body.classList.add('miniMode');$('compactCompass').hidden=false
                   $('map').style.height='270px'
                   Object.defineProperty(reducedMotion,'matches',{configurable:true,value:true})""")
                wait("dialOK() && dial.getBoundingClientRect().bottom<=$('compactCompass').getBoundingClientRect().top")
                time.sleep(.38)
                assert packets[-1]['reduced'] and packets[-1]['level']==5
                js("""delete reducedMotion.matches
                   $('compactCompass').hidden=compactHidden;document.body.classList.remove('miniMode')
                   $('miniWrap').hidden=overviewHidden;$('map').style.cssText=mapStyle""")
                wait("$('map').clientWidth>365 && dialOK()")
                js("showSettings('voices')")
                click('opt:sensor')
                assert js('dial.hidden')
                js("setTestVolume(70)")
                click('opt:sensor')
                js("$('modal').close()")
                wait("pings.length>=3 && dialOK()",6)
                js("nearby.voiceLive=false;voiceUI.sample(nearby,true,performance.now());window.pingCount=pings.length")
                assert js("pings.every(p=>p[1])")
                intervals=json.loads(js("JSON.stringify(pings.slice(1,3).map(p=>Math.round(p[0]-pings[0][0])))"))
                if '--screens' in sys.argv:print("Tap offsets (ms)",intervals,flush=True)
                assert 230<=intervals[0]<=440 and 2220<=intervals[1]<=2860,intervals
                assert js("pings.every(p=>p[2])")  # dial is painted at each ping
                assert any(275<=p['spacing']<=400 and p['age']<100 for p in packets)
                time.sleep(.9)
                assert js("pings.length===pingCount && $('voiceNow').hidden && dial.hidden")
                assert packets[-1]['level']==0 and all(p['scope']==scope for p in packets)
                js("nearby.voiceLive=true;nearby.status='shrine'")
                time.sleep(.65)
                assert js("pings.length===pingCount && dial.hidden")
                js("nearby.status='live'")
                wait("pings.length>pingCount && dialOK()")
                js("clearInterval(probe)")
                wait("dial.hidden",3)  # stale fix, no more samples
                js("voiceUI.sample(nearby,true,performance.now())")
                wait("dialOK()")
                index=len(packets)
                js("nearby.point=probeRow;voiceUI.sample(nearby,true,performance.now());window.beforeStory=pings.length")
                assert js("dialOK()&&pings.length===beforeStory")
                capture('sensor-found',.1)
                wait("dial.hidden",3)
                assert any(p['found'] and p['level']==5 for p in packets[index:]),packets[index-2:]
                js("voiceUI.reset()")
                assert not lib.history and not lines
                js("window.fix={status:'live',point:"+json.dumps(mem)+",voiceLive:false};window.stream=setInterval(()=>voiceUI.sample(fix,true,performance.now()),95)")
                time.sleep(1.3)
                assert js("$('voiceNow').hidden")
                js('fix.voiceLive=true')
                wait("!$('voiceNow').hidden&&$('voiceNow').querySelector('p')&&$('voiceNow').querySelector('progress').value>0",9)
                time.sleep(.2)
                assert any(lines) and js('pings.length===beforeStory && dial.hidden')
                assert captions[-1]['code']==mem['id'] and captions[-1]['place'] and captions[-1]['person']
                assert 'title' not in captions[-1]
                assert packets[-1]['level']==0
                js('fix.voiceLive=false')
                wait("$('voiceNow').innerText.includes('等待返回游戏')")
                time.sleep(.35)
                assert not lines[-1] and not lib.history
                js('fix.voiceLive=true')
                wait("$('voiceNow').hidden",50)
                assert lib.history=={scope:[mem['id']]}
                js("clearInterval(stream);showSettings('voices')")
                click('tab:listen')
                js("setTestVolume(0)")
                js("let pickVo=document.querySelector('[data-vfield=voice]');pickVo.value='zh';pickVo.dispatchEvent(new Event('change',{bubbles:true}))")
                assert lib.options['voice']=='zh'
                js("document.querySelector('#vmView [data-vcmd^=\"preview:\"]').click()")
                wait("$('vmListening')?.querySelector('progress')?.value>0 && $('vmListening')?.querySelector('p')?.textContent")
                click('toggle')
                assert js("$('vmListening').innerText.includes('已暂停')")
                capture('preview')
                js('''window.cursor=$('vmListening').querySelector('progress').value
                    window.chooseText=key=>{
                      const field=document.querySelector('[data-vfield=text]')
                      field.value=key;field.dispatchEvent(new Event('change',{bubbles:true}))
                    }
                    chooseText('text-en')''')
                wait(r"/[a-zA-Z]/.test($('vmListening')?.querySelector('p')?.textContent||'')")
                js("chooseText('text-zh');chooseText('off')")
                time.sleep(.25)
                assert js("$('vmListening').querySelector('p').hidden && $('vmListening').innerText.includes('已暂停')")
                js("chooseText('text-zh')")
                wait(r"/[一-鿿]/.test($('vmListening')?.querySelector('p')?.textContent||'')")
                assert js("Math.abs($('vmListening').querySelector('progress').value-cursor)<.001")
                click('tab:packs')
                click('import:zh');click('yes')
                wait('!document.querySelector(\'[data-vcmd="import:zh"]\').disabled')
                assert js("$('vmListening')?.innerText.includes('已暂停')") and lib.job is None
                click('tab:listen')
                click('stop')
                assert lib.history=={scope:[mem['id']]}
                click('opt:pins')
                wait("$('voiceMarks').children.length>0")
                click('tab:book')
                click('locate:vm_rauru_001')
                wait("!$('modal').open&&layer==='sky'&&$('voiceMarks').querySelector('.active')")
                js("$('voiceMarks').querySelector('.active').click()")
                def card(cmd):
                    js("document.querySelector('#voiceCard [data-vcmd=\""+cmd+"\"]').click()")
                wait("!flight && !dirty && !$('voiceCard').hidden && $('vmHeading')?.innerText")
                assert js("!$('modal').open && !$('settingsCenter') && $('vmHeading').innerText==='左纳乌神木'")
                bounds="""(()=>{const r=$('voiceCard').getBoundingClientRect(),m=$('map').getBoundingClientRect()
                    return Math.abs(r.left+r.right-m.left-m.right)<2 && r.bottom<m.bottom && r.top>m.top &&
                    r.bottom>m.top+m.height*.66 && $('voiceCard').scrollWidth<=$('voiceCard').clientWidth+1})()"""
                assert js(bounds)
                capture('card')
                # The bottom card should use the actual map as its reference,
                # even when resizing the side panel leaves little room.
                js("window.vmStyle=$('map').style.cssText;$('map').style.width='365px'")
                wait("$('map').clientWidth===365 && !dirty")
                capture('card-narrow')
                assert js(bounds),js("JSON.stringify([$('voiceCard').hidden,$('voiceCard').getBoundingClientRect(),$('map').getBoundingClientRect()])")
                assert js("all('#voiceCard .vmActions button').every(b=>b.scrollWidth<=b.clientWidth+1)")
                js("$('map').style.cssText=vmStyle")
                wait("$('map').clientWidth>365 && !dirty")
                assert js(bounds)
                card('words')
                wait("$('vmFull')?.innerText.length>10")
                card('words')
                card('play')
                wait("!$('vmTransport').hidden && $('vmTransport').querySelector('progress').value>0 && $('vmLine').innerText.length>0")
                assert js("$('voiceNow').hidden && !$('modal').open")
                assert lib.history=={scope:[mem['id']]}
                assert js("$('vmMark').getAttribute('aria-pressed')==='false'")
                card('play')
                wait("$('vmPlay').dataset.mode==='resume'")
                card('mark')
                assert set(lib.history[scope])=={mem['id'],'vm_rauru_001'}
                wait("$('vmMark').getAttribute('aria-pressed')==='true'&&$('voiceMarks').querySelector('.active.heard')")
                capture('card-active')
                card('mark')
                assert lib.history=={scope:[mem['id']]}
                card('play')
                wait("$('vmPlay').dataset.mode==='pause'")
                card('close')
                assert js("$('voiceCard').hidden && !$('voiceNow').hidden && !$('modal').open")
                js("$('voiceNow').querySelector('span').click()")
                wait("!$('voiceCard').hidden && $('voiceNow').hidden && !$('modal').open")
                card('stop')
                assert js("$('vmPlay').dataset.mode==='play' && $('vmTransport').hidden")
                js("document.dispatchEvent(new KeyboardEvent('keydown',{key:'Escape',bubbles:true}))")
                assert js("$('voiceCard').hidden && $('voiceNow').hidden")
                js("document.querySelector('[data-memory=vm_rauru_001]').click()")
                wait("!$('voiceCard').hidden")
                js("document.documentElement.dataset.theme='parchment'")
                capture('card-light')
                js("document.documentElement.dataset.theme='forest'")
                card('guide')
                wait("guideRun.target?.p?.l==='sky' && $('voiceCard').hidden && !$('modal').open")
                assert js("guideRun.target.p.x===380 && guideRun.target.p.y===-1690.5 && guideRun.target.p.h===2333.1")
                js("showSettings('voices')")
                click('tab:packs')
                click('remove:zh');click('no')
                assert lib.file('zh').exists()
                click('remove:zh');click('yes')
                wait("!document.querySelector('[data-vcmd=\"remove:zh\"]')&&document.querySelector('[data-vcmd=all]')")
                assert not lib.file('zh').exists() and lib.options['voice']=='ja'
                assert lib.history=={scope:[mem['id']]}
                # Reinstall the removed speech pack via the actual manager, offline.
                from threading import Event
                release=Event()
                def cached(url,limit):
                    if not url.endswith('_001.webm'):assert release.wait(18)
                    self_path=url.removeprefix(vm.BASE+'audio/')
                    assert '/' not in self_path and self_path.endswith('.webm')
                    with zipfile.ZipFile(ROOT/'data/.voices/zh.zip') as z:
                        return z.read(self_path)
                with patch.object(vm,'read_url',cached):
                    click('all')
                    try:
                        wait("document.querySelector('.vmRow progress')")
                        js('''window.sourceHelp=document.querySelector('#vmView details')
                            window.sourceToggle=sourceHelp.querySelector('summary')
                            sourceToggle.click();sourceToggle.focus()
                            $('settingsPage').scrollTop=$('settingsPage').scrollHeight
                            window.helpOffset=$('settingsPage').scrollTop''')
                        time.sleep(1.1)
                        assert js("sourceHelp.isConnected && sourceHelp.open && sourceToggle===document.activeElement"),'progress replaced the open disclosure'
                        assert js("Math.abs($('settingsPage').scrollTop-helpOffset)<=1")
                        js("sourceToggle.click()")
                        assert js('!sourceHelp.open')
                        js("sourceToggle.click()")
                        wait("document.querySelector('.vmRow progress')?.value>0")
                        capture('download-help')
                        click('tab:book')
                        js('''window.voiceFilter=$('vmQuery');voiceFilter.focus()
                            voiceFilter.setSelectionRange(1,4)''')
                        time.sleep(.9)
                        assert js("voiceFilter===document.activeElement && voiceFilter.selectionStart===1 && voiceFilter.selectionEnd===4")
                        click('tab:packs')
                        assert js("sourceHelp.open && sourceHelp.isConnected")
                        click('cancel')
                        wait("$('vmDone')?.textContent.includes('正在取消') && document.querySelector('[data-vcmd=cancel]').disabled")
                    finally:
                        release.set()
                        lib.worker.join(5)
                    wait("!$('vmJob') && $('vmView').innerText.includes('已取消')")
                    assert not lib.file('zh').exists() and js("sourceHelp.open")
                    assert lib.partial['zh']>0 and js("$('vmView').innerText.includes('继续下载')")
                    click('all')
                    wait("document.querySelector('[data-vcmd=\"remove:zh\"]') && !document.querySelector('.vmRow progress')",20)
                    assert lib.file('zh').exists()
                    assert js("sourceHelp.isConnected && sourceHelp.open")
                    assert 'zh' not in lib.partial
                click('tab:book');click('reset');click('yes')
                wait("$('vmTotal').textContent.includes(' 0 / 240')")
                assert not lib.history
                for lang in ['en','ja','zh-CN']:
                    js("$('language').value='"+lang+"';$('language').onchange()")
                    for tab in ['listen','book','packs']:
                        click('tab:'+tab)
                        assert js("$('vmView').scrollWidth<=$('vmView').clientWidth+1")
                        assert js("!$('vmView').textContent.includes('undefined')")
                        if tab=='packs' and lang=='en':capture('english')
                from System import Array,Object,Int32
                from System.Drawing import FontFamily
                from System.Reflection import BindingFlags
                overlay=app.desktop.GetType().Assembly.GetType('AtlasDesktop.GameMarker')
                from System import Boolean,Double
                from System.Drawing import Rectangle
                flags=BindingFlags.NonPublic|BindingFlags.Static
                viewport=overlay.GetMethod('Viewport',flags)
                bounds=overlay.GetMethod('SensorBounds',flags)
                draw=overlay.GetMethod('DrawSensor',flags)
                wave_type=draw.GetParameters()[6].ParameterType
                make_cache=wave_type.GetConstructors(BindingFlags.NonPublic|BindingFlags.Instance)[0]
                phase=overlay.GetMethod('SensorPhase',flags)
                def tick(age,last):
                    return phase.Invoke(None,Array[Object]([Int32(age),Int32(last),Boolean(False),Boolean(False)]))
                assert tick(242,272)==272 and tick(12,272)==0
                assert tick(900,864)==880
                for w,h in [(640,360),(1280,720),(1920,1080),(3440,1440),(3840,2160),(1400,1000)]:
                    area=viewport.Invoke(None,Array[Object]([Rectangle(-400,25,w,h),Double(16/9)]))
                    b=bounds.Invoke(None,Array[Object]([area]))
                    assert area.Contains(b) and b.Width==b.Height and b.Left<area.Left+area.Width*.06 and b.Bottom>area.Bottom-area.Height*.08
                    waves=make_cache.Invoke(Array[Object]([Int32(b.Width)]))
                    def frame(age,found=False,reduced=False,spacing=0,level=4):
                        return draw.Invoke(None,Array[Object]([Int32(b.Width),Int32(level),Int32(age),Boolean(found),Boolean(reduced),Int32(spacing),waves]))
                    frames=[frame(90),frame(880),frame(260,True),frame(90,reduced=True,spacing=300),
                            frame(90,spacing=300),frame(390),frame(640,spacing=300),frame(640),frame(880,level=1)]
                    try:
                        for image in frames:
                            assert image.GetPixel(0,0).A==0 and image.GetPixel(b.Width//2,b.Height//2).A>200
                        x=b.Width//2
                        def line(img):return [img.GetPixel(j,x).ToArgb() for j in range(x)]
                        first,idle,found,still,pair,old,late,solo,far=map(line,frames)
                        assert first!=idle==still and idle!=found
                        # The second wave coexists with the first one at the rim.
                        # Neither moves the three inner rings. A spent wave disappears.
                        assert pair!=first and pair!=old and late==solo!=idle
                        assert first[x//2:]==idle[x//2:]==pair[x//2:]
                        assert frames[1].GetPixel(x,x).G>210 and frames[8].GetPixel(x,x).G<140
                        assert far!=idle
                    finally:
                        waves.Dispose()
                        for image in frames:image.Dispose()
                draw=overlay.GetMethod('DrawCaption',flags)
                fields=BindingFlags.NonPublic|BindingFlags.Instance
                panel=app.desktop.GetType().GetField('captions',fields).GetValue(app.desktop)
                art=overlay.GetField('portraits',fields).GetValue(panel)
                from map_icons import local_portraits
                assert set(art.Keys)==set(local_portraits(ROOT))
                print('Portrait keys',list(art.Keys))
                for w,h,key in [(320,88,''),(710,125,'rauru'),(1065,187,'zelda'),(2131,375,'kohga')]:
                    portrait=art[key] if key in art.Keys else None
                    args=[FontFamily.GenericSansSerif,portrait,'Hyrule Castle','Princess Zelda','Caption test. '*5,Int32(w),Int32(h)]
                    image=draw.Invoke(None,Array[Object](args))
                    try:
                        assert image.Width==w and image.Height==h
                        assert image.GetPixel(1,1).A==0 and image.GetPixel(w-2,h-2).A==0
                        assert image.GetPixel(w//2,h//2).A>160
                        assert any(image.GetPixel(x,y).R>220 for y in range(h//2,h,2) for x in range(w//4,3*w//4,4))
                        if '--screens' in sys.argv and w==1065:
                            from System.Drawing.Imaging import ImageFormat
                            image.Save(str(ROOT/'.build/screens/vm-overlay.png'),ImageFormat.Png)
                    finally:image.Dispose()
                assert js('faults.length===0'),js('JSON.stringify(faults.slice(0,4))')
                results.append(True)
            except Exception:
                results.append(traceback.format_exc())
                print('diagnostics',js("JSON.stringify([window.faults?.slice(0,3),document.getElementById('vmView')?.innerText.slice(0,115),document.getElementById('voiceNow')?.innerText.slice(0,24)])"))
            finally:win.destroy()
        launch(app,run,True)
        assert results==[True],results
        print('PASS voice packs, full decode and subtitles, map + HUD sensor, mute, arrival, menu pause, progress, preview, pins, navigation and three locales')

if __name__=='__main__':
    if '--ui' in sys.argv:check_ui()
    else:unittest.main()
