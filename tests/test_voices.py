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
        host=SimpleNamespace(VoiceForeground=Mock(return_value=True),SetVoiceCaption=Mock())
        atlas=SimpleNamespace(voices=lib,live=live,desktop=host,lock=RLock(),current=True,tracking=SimpleNamespace(baseline=[self.a]))
        now=time.monotonic()
        self.assertTrue(Atlas.voice_live(atlas,'live',now))
        Atlas.memories(atlas,dict(action='caption',scope=self.a,title='a',line='b'))
        host.SetVoiceCaption.assert_called_with(34,'a','b')
        Atlas.memories(atlas,dict(action='caption',scope=self.b,title='a',line='b'))
        host.SetVoiceCaption.assert_called_with(0,'a','b')
        live.game.require_gameplay.side_effect=Unavailable('loading')
        self.assertFalse(Atlas.voice_live(atlas,'live',now+.2))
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
        lines=[]
        def command(data):
            if data and data['action']=='caption':
                lines.append(bool(data.get('line')))
                return {}
            return lib.command(data,scope,lambda *args:None)
        app.memories=command
        results=[]
        def run(win):
            js=win.run_js
            def wait(expr,timeout=14):wait_js(win,expr,timeout)
            def click(cmd):js("document.querySelector('#vmView [data-vcmd=\""+cmd+"\"]').click()")
            def capture(name):
                if '--screens' not in sys.argv:return
                from System import Action
                from System.IO import FileStream,FileMode
                from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
                time.sleep(.3)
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
                js("window.fix={status:'live',point:"+json.dumps(mem)+",voiceLive:false};window.stream=setInterval(()=>voiceUI.sample(fix,true,performance.now()),95)")
                time.sleep(1.3)
                assert js("$('voiceNow').hidden")
                js('fix.voiceLive=true')
                wait("!$('voiceNow').hidden&&$('voiceNow').querySelector('p')&&$('voiceNow').querySelector('progress').value>0",9)
                time.sleep(.2)
                assert any(lines)
                js('fix.voiceLive=false')
                wait("$('voiceNow').innerText.includes('等待返回游戏')")
                time.sleep(.35)
                assert not lines[-1] and not lib.history
                js('fix.voiceLive=true')
                wait("$('voiceNow').hidden",50)
                assert lib.history=={scope:[mem['id']]}
                js("clearInterval(stream);showSettings('voices')")
                click('tab:listen')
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
                draw=overlay.GetMethod('DrawCaption',BindingFlags.NonPublic|BindingFlags.Static)
                for w,h in [(300,72),(1363,151),(2000,290)]:
                    image=draw.Invoke(None,Array[Object]([FontFamily.GenericSansSerif,'声之记忆\n'+('Caption test. '*5),Int32(w),Int32(h)]))
                    try:
                        assert image.Width==w and image.Height==h
                        assert image.GetPixel(1,1).A==0 and image.GetPixel(w-2,h-2).A==0
                        assert image.GetPixel(w//2,h//2).A>160
                        assert any(image.GetPixel(x,y).R>220 for y in range(h//2,h,2) for x in range(w//4,3*w//4,4))
                        if '--screens' in sys.argv and w==1363:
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
        print('PASS voice packs, full decode and subtitles, arrival, menu pause, progress, preview, pins, navigation and three locales')

if __name__=='__main__':
    if '--ui' in sys.argv:check_ui()
    else:unittest.main()
