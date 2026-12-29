"""Integration checks with local TOTK saves. Only write inside a disposable fixture."""
import hashlib
import http.client
import json
import os
from pathlib import Path
import shutil
import struct
import sys
import tempfile
import threading
import time
import traceback

BASE=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(BASE/'src'))
sys.path.insert(0,str(BASE/'tests'))
from test_navigation import check_navigation, check_travel
from test_desktop import check_desktop
from service import Atlas,Resources,Server,VERSION,TITLE
from saves import saves,automatic,parse_save,SAVE_POS,SCENE,ARMOR,ENTRY,U32
from client import wait_js,launch
from realtime import LiveTracker,project,Unavailable,player_scope

def real_stamps(paths):
    return {p:(p.stat().st_mtime_ns,hashlib.sha256(p.read_bytes()).hexdigest()) for p in paths}

def test_http(app,expected):
    with Server(app) as service:
        worker=threading.Thread(target=service.serve_forever,daemon=True)
        worker.start()
        try:
            token={'X-Atlas-Session':service.secret}
            def call(url,headers=None,body=None):
                c=http.client.HTTPConnection('127.0.0.1',service.server_port,timeout=6)
                try:
                    c.request('GET' if body is None else 'POST',url,body=body,headers=headers or {})
                    res=c.getresponse()
                    return res.status,res.read()
                finally:
                    c.close()
            assert call('/state')[0]==403
            assert call('/state',{**token,'Origin':'http://example.org'})[0]==403
            assert call('/state',{**token,'Host':'example.org'})[0]==403
            assert call('/prefs')[0]==403
            assert call('/tracking')[0]==403
            assert call('/player')[0]==403
            assert call('/player?address=1',token)[0]==404
            assert call('/player',{**token,'Origin':'http://example.org'})[0]==403
            assert json.loads(call('/tracking',token)[1])['options']==dict(follow=False,autoLayer=True,popup=True,realtime=True,record=True)
            assert call('/trail?mode=game')[0]==403
            assert call('/world')[0]==403 and call('/layers')[0]==403
            assert call('/theme')[0]==403 and call('/theme',{},'{}')[0]==403
            headers={**token,'Origin':service.origin,'Content-Type':'application/json'}
            for endpoint in ('/view','/navigation','/guidance'):
                assert call(endpoint)[0]==403 and call(endpoint,{},'{}')[0]==403
                assert call(endpoint,headers,'{"invalid":true}')[0]==400
                assert call(endpoint+'?file=1',token)[0]==404
            assert call('/desktop')[0]==403 and call('/desktop',{},'{}')[0]==403
            assert call('/desktop?op=hide',token)[0]==404
            for bad in [('opacity',0),('top','false'),('arbitrary',True),('screen',123),('pass',1),('beaconData',['','','',360]),('beaconData',['','','',False]),('beacon','yes')]:
                assert call('/desktop',headers,json.dumps(dict(key=bad[0],value=bad[1])))[0]==400
            assert call('/navigation',headers,'{"pins":[],"stops":[{"id":"Armor_001_Head","pt":99}],"warp":true,"show":true}')[0]==400
            assert json.loads(call('/theme',token)[1])=={'theme':'forest'} and not app.theme.exists()
            assert call('/theme',headers,'{"theme":"ocean"}')[0]==200
            for invalid in ('{}','{"theme":"other"}','{"theme":[]}','{"theme":"snow","extra":1}'):
                assert call('/theme',headers,invalid)[0]==400
            assert json.loads(call('/theme',token)[1])=={'theme':'ocean'}
            for malformed in ('{','{"theme":[]}','{"theme":"missing"}'):
                app.theme.write_text(malformed,encoding='utf8')
                assert json.loads(call('/theme',token)[1])=={'theme':'forest'}
            assert call('/theme',headers,'{"theme":"forest"}')[0]==200
            assert call('/world?file=1',token)[0]==404
            assert call('/layers',{**token,'Origin':service.origin,'Content-Type':'application/json'},
                        '{"show":["bogus"],"hide":true}')[0]==400
            assert call('/clear-trail',{},'{}')[0]==403
            assert call('/trail?mode=game&path=../',token)[0]==400
            assert call('/trail?mode=live&since=-1',token)[0]==400
            assert call('/progress.sav',token)[0]==404
            assert call('/image/../src/client.py',token)[0]==404
            assert call('/hd/ground/60_0.webp',token)[0]==404
            assert call('/hd/../src/client.py',token)[0]==404
            for layer in ('sky','ground','depths'):
                for key in ('0_0','29_24','59_49'):
                    code,blob=call('/hd/'+layer+'/'+key+'.webp')
                    assert code==200 and blob[:4]==b'RIFF' and blob[8:12]==b'WEBP'
            assert call('/state?slot=../',token)[0]==400
            assert call('/prefs',token,'{}')[0]==403
            assert call('/select',{**token,'Origin':service.origin,'Content-Type':'application/json'},
                        '{"mode":"file","path":"C:/game/progress.sav"}')[0]==400
            state=call('/state',token)
            assert state[0]==200 and json.loads(state[1])['owned']==expected['owned']
            assert json.loads(state[1])['warps']==expected['warps']
            assert b'progress.sav' not in state[1]
            assert call('/')[0]==200
        finally:
            service.shutdown()
            worker.join(2)
    print('PASS host, session, response allowlist, read-only monitor and no raw save exposure.')

def relocated(data,xyz,extra=None):
    """Edit a byte array in the disposable fixture, never a game file."""
    raw=bytearray(data)
    offsets=dict(ENTRY.unpack_from(raw,i) for i in range(32,U32.unpack_from(raw,8)[0],8))
    struct.pack_into('<fff',raw,offsets[SAVE_POS],*xyz)
    struct.pack_into('<64s',raw,offsets[SCENE],b'MainField')
    if extra:
        bag=offsets[ARMOR]
        slot=next(i for i in range(bag+4,bag+4+64*U32.unpack_from(raw,bag)[0],64) if raw[i]==0)
        struct.pack_into('<64s',raw,slot,extra.encode('ascii'))
    return bytes(raw)

def test_transactions(res,tmp,sample):
    now=int(time.time())-80000
    root=tmp/'tx-test'/'player-2'
    official=root/'save'/'1234567890abcdef'/'slot_03/progress.sav'
    ready=root/'save-tx/ready-001/slot_03/progress.sav'
    work=root/'save-tx/work/slot_03/progress.sav'
    def put(path,data,dt):
        assert path.is_relative_to(tmp)
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_bytes(data)
        os.utime(path,(now+dt,now+dt))
    data=sample.read_bytes()
    underground=relocated(data,(500,-315,810))
    sky=relocated(data,(-415,2212,-995))
    put(official,data,0)
    put(work,data,60)
    put(ready,sky,15)
    put(root/'save-tx/stale/slot_02/progress.sav',data,1000)
    put(root/'save-backup/date/slot_03/progress.sav',data,1000)
    app=Atlas(res,tmp/'tx-user',lambda:(root,None,'测试'))
    r=app.state('auto')
    assert len(r['slots'])==1 and r['active']['source']=='save-tx/ready-001'
    assert r['position']==dict(x=-415,y=995,h=2106,l='sky',estimated=True)
    assert not r['gained'] and not r['recent']
    put(work,underground,65)
    r=app.state('auto')
    assert r['active']['source']=='save-tx/work' and r['position']['l']=='depths'
    put(official,underground,70)
    assert app.state('auto')['active']['source']=='save'
    put(work,sky[:900],105)
    put(ready,b'\x00'*len(sky),99)
    assert app.state('auto')['active']['source']=='save'
    assert app.monitor.select('folder',root/'save-tx')['ok']
    assert app.state('p2u1s03')['active']['source']=='save'
    put(ready,sky,110)
    assert app.state('p2u1s03')['active']['source'].startswith('save-tx/ready-')
    assert app.monitor.select('file',official)['ok']
    assert app.state('auto')['position']['l']=='depths'
    assert app.monitor.select('folder',root)['ok']
    assert app.state('auto')['position']['l']=='sky'
    put(ready,sky[:400],111)
    assert app.state('auto')['error']=='format'
    app.monitor.retry_since-=9
    assert app.state('auto')['active']['source']=='save'
    assert parse_save(relocated(data,(float('nan'),350,100)),res.lookup)['position'] is None
    # The paired caption is authoritative for layer and date. A mismatched pair is not.
    cap=bytearray(21620)
    cap[:8]=data[:8]
    entries=[(0,2),(0x9811a3f7,2026),(0xdfd840d3,12),(0xbd46f485,19),(0x23f3d75e,9),
             (0x27853bf7,50),(0x5ee50bed,44),(0,10),(0x8b26618e,480),(0,17),(0x47c0901e,556)]
    U32.pack_into(cap,8,32+len(entries)*8)
    for i,entry in enumerate(entries):
        ENTRY.pack_into(cap,32+i*8,*entry)
    struct.pack_into('<fff',cap,480,-415,2212,-995)
    struct.pack_into('<I64s',cap,556,1,b'G_03-02_01_TTT')
    paired=parse_save(sky,res.lookup,cap)
    assert paired['saved'] and paired['position']['l']=='ground' and not paired['position']['estimated']
    assert not parse_save(underground,res.lookup,cap)['saved']
    shrine=bytearray(underground)
    offsets=dict(ENTRY.unpack_from(shrine,i) for i in range(32,U32.unpack_from(shrine,8)[0],8))
    struct.pack_into('<64s',shrine,offsets[SCENE],b'Dungeon012')
    end=U32.unpack_from(cap,8)[0]
    U32.pack_into(cap,8,end+16)
    ENTRY.pack_into(cap,end,0,16)
    ENTRY.pack_into(cap,end+8,0xf74e0e8e,492)
    struct.pack_into('<64s',cap,492,b'Dungeon012')
    outdoor=parse_save(shrine,res.lookup,cap)['position']
    assert outdoor['entrance'] and outdoor['x']==-415 and outdoor['l']=='ground'
    struct.pack_into('<64s',cap,492,b'Dungeon013')
    assert parse_save(shrine,res.lookup,cap)['position'] is None
    print('PASS duplicate work, ready promotion, invalid copies, explicit selection, coordinates and caption pairing.')

class DemoStream(LiveTracker):
    point=None
    def sample(self,last,origin,saved):
        try:
            player_scope(last,origin)
        except Unavailable as exc:
            return dict(status=str(exc))
        if not self.point:
            return dict(status='offline')
        return dict(status='live',point=self.point,group=last[2]['group'])
    def close(self):
        pass

def test_projection():
    for dx,dz,yaw in ((0,-1,0),(1,0,90),(0,1,180),(-1,0,270)):
        pose=project((123,333,-456,dz,0,dx,0,1,0,-dx,0,dz))
        assert pose==dict(x=123,y=456,h=227,l='ground',yaw=yaw,estimated=True)
    assert project((3,-400,8,1,0,0,0,1,0,0,0,1))['l']=='depths'
    assert project((3,1400,8,1,0,0,0,1,0,0,0,1))['l']=='sky'
    assert project((3,962,8,1,0,0,0,1,0,0,0,1),previous='ground')['l']=='ground'
    for x in (float('nan'),10000):
        try:
            project((x,0,1,1,0,0,0,1,0,0,0,1))
            raise AssertionError('invalid transform accepted')
        except Unavailable:
            pass
    print('PASS coordinate and heading conventions, layer hysteresis and invalid samples.')

def exercise_window(app,target,alternative,scratch,old_id,active_id,parsed):
    app.live=DemoStream()
    errors=[]
    def run(win):
        def js(code):
            return win.run_js(code)
        def wait(expr):
            wait_js(win,expr)
        def click(sel):
            expr='document.querySelector('+json.dumps(sel)+')'
            wait(expr+' && !'+expr+'.disabled')
            js(expr+'.click()')
            time.sleep(.12)
        def capture(name):
            from System import Action
            from System.IO import FileStream,FileMode
            from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
            time.sleep(.6)
            output=BASE/'.build'/'screens'
            output.mkdir(parents=True,exist_ok=True)
            stream=FileStream(str(output/(name+'.png')),FileMode.Create)
            jobs=[]
            def take():
                jobs.append(win.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,stream))
            win.native.Invoke(Action(take))
            assert jobs[0].Wait(7000)
            stream.Dispose()
        def choose(key):
            js("$('saveChoice').value="+json.dumps(key)+";$('saveChoice').dispatchEvent(new Event('change'))")
            wait('sync.error==="" && !sync.busy')
        def check_toolbar():
            assert js("""(()=>{
             const box=id=>$(id).getBoundingClientRect(),a=box('mapActions')
             return a.width>0 && ['layers','playerDock','north','tools','locationStrip'].every(id=>{
              const b=box(id)
              return !b.width||b.right<=a.left||b.left>=a.right||b.top>=a.bottom||b.bottom<=a.top
             })
            })()"""),js("['mapActions','layers','playerDock','north','tools','locationStrip'].map(id=>$(id).getBoundingClientRect().toJSON())")
        def simulate(data,stamp):
            assert target.is_relative_to(scratch)
            target.write_bytes(data)
            os.utime(target,(stamp,stamp))
        try:
            wait("sync.last?.id==="+json.dumps(active_id)+" && document.querySelector('.mk')")
            wait("[...tileCache.values()].length>0 && [...tileCache.values()].every(im=>im.naturalWidth)")
            assert js('document.title')==TITLE
            assert js('[wearable.length,baseItems.length,zgwItems.length]')==[312,135,177]
            assert js('[...sync.owned].sort()')==parsed[active_id]['owned']
            assert js('[...sync.opened].sort()')==parsed[active_id]['opened']
            assert js("sync.recent.length===0 && $('gainCard').hidden && !tracking.follow && tracking.autoLayer")
            click('[data-layer=ground]')
            if '--updates' in sys.argv:
                from test_updates import exercise
                exercise(app,win,js,wait,click,capture,scratch)
                return
            if '--workshop' in sys.argv:
                from test_workshop import check_workshop
                check_workshop(app,win,js,wait,click,capture,simulate,target.read_bytes())
                return
            if '--guide' in sys.argv:
                from test_guidance import check_guide
                check_guide(app,win,js,wait,click,capture,simulate,target.read_bytes(),relocated)
                return
            check_desktop(app,win,js,wait,click,capture)
            if '--desktop' in sys.argv:
                return
            check_navigation(js,wait,click,capture,win)
            if '--nav' in sys.argv:
                return
            capture('map')
            check_toolbar()
            click('[data-mode=grid]')
            wait("all('#list .gearCard').length===312 && all('#list img').slice(0,6).every(n=>n.naturalWidth>0)")
            assert js("all('#list .thumb')[0].getBoundingClientRect().width>94")
            capture('catalog-grid')
            click('[data-mode=sets]')
            assert js("all('#list .gearCard').length===312 && new Set(all('#list [data-go]').map(n=>n.dataset.go)).size===312")
            assert js("membersOf(byId.get('Armor_Jogging_Head')).length===4 && membersOf(byId.get('Armor_1043_Upper')).length===2")
            assert js("membersOf(byId.get('Armor_1044_Lower')).length===3 && membersOf(byId.get('Armor_1044_Lower'),'base').length===0")
            assert js("all('#list .outfit').length===103")
            assert js("all('#list .outfit').every(el=>el.querySelectorAll('.acquired').length===Number(el.querySelector('.spread b').textContent.split('/')[0]))")
            capture('catalog-sets')
            js("$('state').value='missing';$('state').dispatchEvent(new Event('change'))")
            assert js("visible.every(a=>!hasMark(a)) && all('#list .outfit').every(n=>!n.classList.contains('complete'))")
            capture('catalog-missing')
            js("$('state').value='all';$('state').dispatchEvent(new Event('change'))")
            click('[data-lib=base]')
            assert js("all('#list .outfit').length===35 && all('#list .gearCard').length===135")
            js("$('search').value='金苹果';updateList()")
            assert js("!visible.some(i=>i.id==='Armor_176_Head')")
            click('[data-lib=all]')
            assert js("visible.some(i=>i.id==='Armor_176_Head')")
            js("$('search').value='';updateList()")
            click('[data-lib=zgw]')
            for group,n in [('modbox',159),('draw',18),('swap',135),('addon',6)]:
                click('[data-special='+group+']')
                assert js("visible.length")==n,group
                if group=='draw':
                    assert js("!pins.length && visible.every(i=>i.method==='gacha')")
                if group=='addon':
                    assert js("!pins.length && visible.every(a=>a.status==='addon') && !$('list').querySelector('[data-star]')")
            click('[data-mode=grid]')
            click('[data-special=swap]')
            click('#list [data-go=Armor_001_Head]')
            assert js("detailStyle==='zgw' && !!$('profileSwitch')")
            click('[data-profile=base]')
            click('#upgrades')
            wait("$('modal').open && all('#upgradeSheet .level:not(.levelTotal)').length===4")
            assert js("$('upgradeSheet').innerText.includes('760 卢比')")
            capture('catalog-materials')
            click('#cancel')
            click('[data-profile=zgw]')
            click('#back')
            click('#reset')
            click('#list [data-go=Armor_020_Upper]')
            wait("!flight && activeGuide()?.entries.length===3 && !$('entrancePin').hidden && !$('guidePins').hidden")
            js("$('gateChoice').value='1';$('gateChoice').dispatchEvent(new Event('change',{bubbles:true}))")
            wait("!flight && entryIndex===1 && !!document.querySelector('.mk.target')")
            assert js("activeGuide().entries[entryIndex].name.endsWith($('entrancePin').title)")
            capture('catalog-cave')
            click('[data-guide=entry]')
            wait("!flight && Math.abs(cx-activeGuide().entries[1].x)<1")
            click('#back')
            click('#list [data-go=Armor_1151_Head]')
            click('[data-profile=base]')
            assert js("activeGuide()?.kind==='井口' && $('upgrades').disabled && all('.statline').some(e=>e.textContent==='基础防御0')")
            click('#back')
            click('#list [data-go=Armor_176_Head]')
            wait("!flight && layer==='depths' && $('entrancePin').classList.contains('projected')")
            click('.gateActions [data-guide=entry]')
            wait("!flight && layer==='ground' && selected.l==='depths' && !!chosen")
            click('.gateActions [data-guide=both]')
            wait("!flight && layer==='depths' && !$('entrancePin').hidden && !!document.querySelector('.mk.target')")
            capture('catalog-depths')
            click('.gateActions [data-guide=target]')
            wait("!flight && Math.abs(cx-selected.x)<1")
            click('#back')
            click('[data-mode=list]')
            click('#reset')
            wait("!flight && layer==='ground' && $('guidePins').hidden && !chosen")
            print('PASS C1-C7, groups, alternate outfits, recipes, mod scopes and cave/depth navigation.')
            assert js("document.documentElement.dataset.theme==='forest'")
            js("$('search').dispatchEvent(new KeyboardEvent('keydown',{key:'t',bubbles:true}))")
            assert js("!$('modal').open")
            click('#settingsButton')
            wait("settingsOpen() && $('saveChoice') && all('[data-settings]').length===12")
            assert js("$('dialogTitle').textContent==='设置中心' && $('settingsPage').dataset.page==='save'")
            capture('settings-save')
            click('[data-settings=tracking]')
            wait("all('[data-track]').length===5 && !!$('signalStatus').textContent")
            click('[data-track=record]')
            assert js("!tracking.record") and not app.tracking.options['record']
            click('[data-track=record]')
            assert js("tracking.record") and app.tracking.options['record']
            capture('settings-tracking')
            click('[data-settings=backup]')
            assert js("!!$('export') && !$('import') && !!$('backupFacts')")
            assert js("$('backupOrigin').textContent===slotName(sync.last)")
            assert js("$('sharedFiles').textContent.includes(sharedInfo.files+' 个文件已校验') && sharedInfo.bytes>0")
            capture('settings-backup')
            click('[data-settings=appearance]')
            wait("settingsOpen() && !!$('themePanel') && all('.themeChoice').length===6")
            click('#settingsLabels')
            assert js("!labels && $('names').getAttribute('aria-pressed')==='false'") and not app.preferences()['labels']
            click('#settingsLabels')
            assert js("labels && $('names').getAttribute('aria-pressed')==='true'") and app.preferences()['labels']
            print('PASS settings navigation, live record toggle, progress export mode and linked labels.')
            colors=set()
            for theme in ('forest','ocean','dusk','ember','parchment','snow'):
                click('[data-choice='+theme+']')
                assert js("document.documentElement.dataset.theme") == theme
                assert js("all('.themeChoice[aria-pressed=true]').map(c=>c.dataset.choice)")==[theme]
                assert js("getComputedStyle(document.documentElement).colorScheme")==('light' if theme in ('parchment','snow') else 'dark')
                assert json.loads(app.theme.read_text('utf8'))=={'theme':theme}
                colors.add(js("getComputedStyle($('side')).backgroundColor"))
                if theme in ('parchment','snow'):
                    assert js("getComputedStyle(document.documentElement).getPropertyValue('--accentInk').trim()==='white'")
                    assert js("getComputedStyle($('search')).color===getComputedStyle($('side')).color")
                if theme in ('ocean','snow'):
                    capture('theme-'+theme)
            assert len(colors)==6
            click('#cancel')
            assert js("!$('modal').open")
            click('#worldView')
            wait("atlasWorld.loaded && kinds.shrine.known && groups.some(g=>g.world)")
            assert js("atlasWorld.done.size") == len(parsed[active_id]['world'])
            assert js("kinds.cave.total===147 && kinds.cave.rows.length===197 && atlasWorld.pins.length===135")
            capture('theme-world-light')
            js("document.body.dispatchEvent(new KeyboardEvent('keydown',{key:'t',bubbles:true}))")
            wait("settingsOpen() && !!$('themePanel')")
            click('#themeReset')
            assert js("document.documentElement.dataset.theme==='forest' && exploring && atlasWorld.pins.length===135")
            click('#cancel')
            capture('world-v05')
            click('#hideDone')
            assert js("atlasWorld.pins.every(p=>pointStatus(p)!==true)")
            click('#hideDone')
            click('#offWorld')
            wait('!atlasWorld.pins.length && !groups.length')
            click('[data-kind=shrine]')
            click('[data-kind=tower]')
            click('[data-kind=root]')
            click('[data-layer=depths]')
            wait('atlasWorld.pins.length===120')
            click('[data-layer=sky]')
            wait('atlasWorld.pins.length===32')
            click('[data-layer=ground]')
            click('[data-browse=carry]')
            click('#worldList .worldRow')
            wait("!flight && !$('pop').hidden && !!$('pairJump')")
            click('#pairJump')
            wait("!flight && atlasWorld.focus.t.id==='friend'")
            click('#worldBack')
            def find_world(term):
                js("$('worldSearch').value="+json.dumps(term)+";$('worldSearch').dispatchEvent(new Event('input'))")
            find_world('制造机 火箭')
            wait("atlasWorld.matches.length>0 && atlasWorld.matches.every(p=>p.t.id==='device'&&p.info.includes('火箭'))")
            click('#worldList .worldRow')
            wait("!flight && $('pop').innerText.includes('产出')")
            capture('world-device')
            find_world('神庙内部宝箱')
            assert js('atlasWorld.matches.length===166')
            find_world('原版宝箱 Armor_020_Upper')
            wait("atlasWorld.matches.length===1")
            click('#worldList .worldRow')
            wait("!flight && $('pop').innerText.includes('入口指引')")
            click('#pop [data-go=Armor_020_Upper]')
            wait("!flight && !exploring && activeGuide()?.entries.length===3 && !$('guidePins').hidden")
            click('#back')
            click('#worldView')
            find_world('炸弹花')
            assert js('atlasWorld.matches.length>=6700')
            click('#worldErase')
            click('[data-layer=ground]')
            click('#fit')
            js("atlasWorld.enabled=new Set(Object.keys(kinds));worldRefresh()")
            wait("groups.length && groups.length<1500 && atlasWorld.matches.length>59000")
            js("atlasWorld.enabled=new Set(['shrine','root','tower']);worldRefresh()")
            click('#wardrobeView')
            wait("!exploring && !dirty && document.querySelector('.mk:not(.worldMark)')")
            print('PASS B1–B12, grouping, completion, Korok pairs, filters, search, dispensers and catalog return.')
            click('#release')
            assert js("$('dialogTitle').textContent")=='更新日志'
            assert js("changelog.map(r=>r.version)")[0]==VERSION
            assert js("all('.releaseNote').length===changelog.length && $('dialogBody').innerText.includes('v0.1') && $('dialogBody').innerText.includes('当前版本')")
            assert js("$('release').getBoundingClientRect().right <= $('help').getBoundingClientRect().left")
            capture('changelog')
            click('#cancel')
            # Activate real clustered and single markers. Check interpolated frames and the exact end.
            wait("groups.some(g=>entries(g).length>1) && groups.some(g=>entries(g).length===1)")
            js("$('markers').children[groups.findIndex(g=>entries(g).length>1)].click()")
            wait("!flight && !$('pop').hidden && popAnchor && k>minK()")
            click('#settingsButton')
            click('[data-settings=appearance]')
            click('[data-choice=parchment]')
            click('#cancel')
            assert js("!$('pop').hidden && !!popAnchor")
            click('#settingsButton')
            click('[data-settings=appearance]')
            click('#themeReset')
            click('#cancel')
            click('#closer')
            wait("!flight && $('pop').hidden && k>2*minK()")
            click('#fit')
            wait('forceFit && !dirty')
            anim=js("""(()=>{
              const i=groups.findIndex(g=>entries(g).length===1 && Math.hypot(g.wx,g.wy)>500)
              window.pathTest=[]
              $('markers').children[i].click()
              function sample(){pathTest.push([cx,cy,k]);if(flight)requestAnimationFrame(sample)}
              sample()
              return [reducedMotion.matches,!!flight,cx,cy]
            })()""")
            if not anim[0]:
                assert anim[1:]==[True,0,0],anim
            wait('!flight && selected && cx===selected.x && cy===selected.y')
            if not anim[0]:
                assert js('pathTest.some(([x,y,s])=>s>minK() && s<k && Math.hypot(x,y)>0 && Math.hypot(x-cx,y-cy)>0)')
            print('PASS release notes, group zoom and marker focus. Frames:',js('pathTest.length'),'reduced motion:',anim[0])
            click('#back')
            wait('!flight && forceFit && cx===0 && cy===0')
            js("flyTo(100,300,1.5);flyTo(-150,240,1.7)")
            wait("!flight && cx===-150 && cy===240 && k===1.7")
            js("""flyTo(800,-250,3);window.anchorTest=world(w*.63,h*.45);
                $('map').dispatchEvent(new WheelEvent('wheel',{deltaY:20,clientX:cv.getBoundingClientRect().left+w*.63,clientY:cv.getBoundingClientRect().top+h*.45}))""")
            wait('!flight && !glide && !dirty')
            assert js("Math.abs(k-1.7*Math.exp(-.046))<.00001 && lengthOf(anchorTest,world(w*.63,h*.45))<.1")
            print('PASS interrupting a flight with cursor-anchored wheel easing.')
            click('#fit')
            click('[data-lib=base]')
            click('[data-route=other]')
            assert js('visible.length')==53
            click('[data-route=box]')
            assert js('visible.length')==82
            click('[data-lib=zgw]')
            click('[data-route=other]')
            assert js('visible.length')==18
            click('#reset')
            js("$('search').value='Armor_KHC_Lower';$('search').dispatchEvent(new Event('input'))")
            wait("document.querySelector('#list').innerText.includes('侍女') || document.querySelector('#list').innerText.includes('未安装')")
            click('#reset')
            for key in ('sky','depths','ground'):
                click('[data-layer='+key+']')
                wait("layer==='"+key+"' && [...tileCache].some(([k,img])=>k.startsWith('"+key+"/')&&img.naturalWidth)")
                js("flyTo(-226,148,3)")
                wait("!flight && !$('hdBadge').hidden && hdCache.get('/hd/'+layer+'/28_24.webp')?.naturalWidth===600")
                wait("[...hdCache.values()].every(im=>im.naturalWidth===600 && im.naturalHeight===600)")
                if key=='ground':
                    capture('hd-ground')
            print('PASS interruptible movement and three HD layers. Cached HD tiles:',js('hdCache.size'))
            assert js('failedTiles')==0
            click('#locate')
            js("$('xy').value='-0226, 0148, 0032';$('jump').requestSubmit()")
            wait("custom?.x===-226 && custom.y===148 && custom.h===32")
            click('#reset')
            click('#syncBar')
            wait("document.querySelector('#syncSummary .saveFacts')")
            capture('sources')
            choose(old_id)
            assert js('[...sync.owned].sort()')==parsed[old_id]['owned']
            choose(active_id.split('s')[0])
            assert js('sync.last.group')==active_id.split('s')[0]
            choose('auto')
            click('#cancel')
            assert js("sync.recent.length===0 && $('gainCard').hidden")
            original=target.read_bytes()
            stamp=int(time.time())-12000
            candidate=js("wearable.find(a=>!hasMark(a,found) && a.status==='zgw')?.id || wearable.find(a=>!hasMark(a,found))?.id")
            name=next(a for a,v in app.assets.lookup['armor'].items() if v==candidate)
            click('#followPlayer')
            simulate(relocated(original,(812,-416,1560),name),stamp-6)
            wait("sync.position?.x===812 && !flight && cx===812 && cy===-1560 && layer==='depths' && !$('playerDot').hidden")
            wait("!$('gainCard').hidden && $('gainOpen').querySelector('img')?.naturalWidth>0")
            assert js("sync.recent.length===1 && sync.recent[0].id==="+json.dumps(candidate))
            capture('player-v03')
            click('#gainOpen')
            wait("document.querySelector('.gainRow') && $('dialogTitle').textContent==='收集动态'")
            click('#cancel')
            click('#syncBar')
            click('[data-settings=tracking]')
            click('[data-track=autoLayer]')
            click('[data-track=popup]')
            click('#cancel')
            simulate(relocated(original,(-511,2220,605),name),stamp-5)
            wait("sync.position?.x===-511 && $('playerDot').hidden")
            assert js("layer==='depths' && sync.recent.length===1")
            click('#playerLocate')
            wait("!flight && layer==='sky' && cx===-511 && cy===-605 && !$('playerDot').hidden")
            click('#followPlayer')
            click('#syncBar')
            click('[data-settings=tracking]')
            click('[data-track=autoLayer]')
            click('#cancel')
            simulate(relocated(original,(110,324,1050),name),stamp-4)
            wait("layer==='ground' && sync.position?.x===110")
            assert js("cx===-511 && cy===-605 && !tracking.follow && sync.recent.length===1")
            assert len(Atlas(app.assets,app.home).tracking.log)==1
            print('PASS player dot, saved camera follow, independent layer switch, position jump, one gain with icon and persisted journal.')
            # Continuous position must never update the saved inventory or its timestamp.
            app.live.point=dict(x=521,y=1472,h=129,l='ground',yaw=352,estimated=False)
            wait("motion.point?.x===521 && !$('locationStrip').hidden")
            click('#followPlayer')
            wait("!flight && cx===521 && cy===1472 && !$('playerDot').hidden && $('playerDot').classList.contains('live')")
            app.live.point=dict(x=544,y=1466,h=134,l='ground',yaw=12,estimated=False)
            wait("cx===544 && cy===1466 && motion.view.yaw===12")
            assert js("sync.position.x===110 && sync.recent.length===1 && !flight")
            assert js("$('playerDock').getBoundingClientRect().right<$('layers').getBoundingClientRect().left")
            capture('realtime-v04')
            click('#fit')
            app.live.point=dict(x=573,y=1491,h=153,l='ground',yaw=90,estimated=False)
            wait("motion.view?.x===573 && motion.paused && forceFit && cx===0")
            click('#followPlayer')
            wait("!motion.paused && !flight && cx===573")
            app.live.point=dict(x=587,y=1423,h=1611,l='sky',yaw=216,estimated=True)
            wait("!flight && cx===587 && layer==='sky'")
            app.live.point=None
            wait("!motion.point && !flight && cx===110 && layer==='ground' && !$('playerDot').classList.contains('live')")
            app.live.point=dict(x=596,y=1478,h=145,l='ground',yaw=180,estimated=False)
            wait("!flight && cx===596 && motion.point?.yaw===180")
            click('#locationStrip')
            wait("settingsOpen() && $('settingsPage').dataset.page==='tracking' && $('liveLocation').textContent.includes('180°')")
            capture('settings-live')
            click('[data-track=realtime]')
            wait("!motion.point && motion.status==='off' && !flight && cx===110")
            app.live.point=None
            click('[data-track=realtime]')
            click('#cancel')
            click('#followPlayer')
            print('PASS live poses, heading, manual pause, resume, auto-layer, disconnect, reconnect, opt-out and unchanged save overlay.')
            click('#trailToggle')
            wait("trail.loaded && trail.rows.length>100 && !flight && buildTrail().count>0")
            assert js("trail.paths.filter(p=>p.count>0).length===3 && $('map').classList.contains('hidePins')")
            assert js("trail.rows.filter(p=>trailLayers[p[2]]===layer).every(([x,y])=>screen({x,y})[1]<$('trailPanel').offsetTop)")
            capture('trail-a7')
            click('#trailPins')
            assert js("!$('map').classList.contains('hidePins')")
            click('#trailSpeed')
            click('#trailPlay')
            wait('trail.playing && trail.index>=2')
            click('#trailPlay')
            assert js('!trail.playing && trail.speed===2 && trail.index<trail.rows.length-1')
            js("$('trailSeek').value=trail.rows.findIndex(p=>p[2]===2);$('trailSeek').dispatchEvent(new Event('input'))")
            wait("layer==='depths' && trail.index>0 && buildTrail().count===1")
            click('#trailEnd')
            wait('trail.index===trail.rows.length-1 && !trail.pending')
            click('#liveTrail')
            wait("trail.loaded && trail.rows.length>=3 && !flight")
            click('#trailRecord')
            before=js('trail.rows.length')
            app.live.point=dict(x=3,y=202,h=140,l='ground',yaw=55,estimated=False)
            wait('!tracking.record && motion.point?.x===3')
            assert js('trail.rows.length')==before
            click('#trailRecord')
            wait('trail.rows.length>'+str(before)+' && trail.rows.at(-1)[3]===1')
            click('#trailRecord')
            click('#trailClear')
            click('#trailCancel')
            assert js('trail.rows.length')>before
            click('#trailClear')
            click('#trailDelete')
            wait("trail.loaded && !trail.rows.length")
            app.live.point=None
            click('#gameTrail')
            wait('trail.rows.length>100 && !flight')
            click('#trailClose')
            wait("!trail.open && !$('map').classList.contains('tracing')")
            print('PASS A7 history, three layers, scrub, playback, end, pause, resume, clear and unchanged native history.')
            simulate(alternative.read_bytes(),stamp)
            wait('sync.last?.ms==='+str(stamp*1000))
            prior=js('[...sync.owned].sort()')
            assert prior==parse_save(alternative.read_bytes(),app.assets.lookup)['owned']
            simulate(original[:800],stamp+1)
            wait("sync.error==='format'")
            assert js('[...sync.owned].sort()')==prior
            simulate(original,stamp+2)
            wait('sync.error==="" && sync.last.ms==='+str((stamp+2)*1000))
            assert js('[...sync.owned].sort()')==parsed[active_id]['owned']
            print('PASS WebView2 layer rendering, clothing filters, ID search, coordinates, slot following, live refresh and recovery.')
            backup=scratch/'manual-export.json'
            picks={'file':alternative,'folder':target.parents[3],'export':backup}
            app.choose=lambda mode,unused:picks[mode]
            click('#syncBar')
            click('[data-source=file]')
            wait("sync.origin==='手动文件'&&sync.slots.length===1")
            wait("motion.status==='pinned' && !motion.point")
            click('[data-source=folder]')
            wait("sync.origin==='手动目录'&&sync.slots.length>=1")
            click('[data-source=auto]')
            wait("sync.origin==='测试目录'&&sync.last?.id==="+json.dumps(active_id))
            click('#disconnect')
            wait("settingsOpen() && !isLinked() && $('autoConnect') && !$('saveChoice')")
            click('[data-settings=backup]')
            assert js("!!$('import') && !!$('export')")
            click('#cancel')
            assert js('found.size')==0
            click('[data-mode=sets]')
            click('#list [data-go=Armor_SexyGown_Head]')
            assert js("all('#record .pieces .acquired').length===0")
            click('[data-action=found]')
            assert js("all('#record .pieces .acquired').length===1 && document.querySelector('#record .missing').textContent.includes('上衣、下装')")
            click('[data-action=found]')
            click('#back')
            click('[data-mode=list]')
            click('.open')
            click('[data-action=found]')
            click('#back')
            click('[data-star]')
            assert js('found.size===1 && stars.size===1 && canSave')
            click('#backup')
            click('#export')
            wait("$('export').textContent.includes('已导出')")
            assert json.loads(backup.read_text('utf8'))==app.preferences()
            def import_progress(content):
                js("""(data=>{
                 const transfer=new DataTransfer()
                 transfer.items.add(new File([data],'progress.json',{type:'application/json'}))
                 $('loadFile').files=transfer.files
                 $('loadFile').dispatchEvent(new Event('change'))
                })("""+json.dumps(content)+")")
            import_progress('{"atlas":"wrong"}')
            wait("!$('settingsNotice').hidden && $('settingsNotice').textContent.includes('导入失败')")
            assert js('found.size===1 && stars.size===1')
            import_progress(backup.read_text('utf8'))
            wait("!$('modal').open && found.size===1 && stars.size===1")
            assert json.loads(backup.read_text('utf8'))==app.preferences()
            print('PASS manual JSON round trip, deduplication and invalid file rejection.')
            click('#syncBar')
            click('#autoConnect')
            wait('!!sync.last')
            click('#cancel')
            click('#names')
            assert len(app.preferences()['found'])==1
            js("document.body.dispatchEvent(new KeyboardEvent('keydown',{key:',',code:'Comma',ctrlKey:true,bubbles:true}))")
            wait("settingsOpen() && $('settingsPage').dataset.page==='save'")
            click('[data-settings=appearance]')
            assert js("$('settingsLabels').getAttribute('aria-pressed')==='false'")
            click('#cancel')
            click('#help')
            click('#helpSettings')
            wait("settingsOpen() && $('settingsPage').dataset.page==='save'")
            click('#cancel')
            click('#settingsButton')
            click('[data-settings=appearance]')
            click('[data-choice=dusk]')
            click('#cancel')
            js('location.reload()')
            time.sleep(.8)
            wait("sync.last && stars.size===1 && !labels && !tracking.popup && tracking.autoLayer && !tracking.follow")
            assert js("document.documentElement.dataset.theme==='dusk'")
            print('PASS six palettes, theme shortcut, reset, preservation of categories and reload.')
            for width,height in [(1330,760),(1240,660),(1130,590),(1050,550),(960,650),(830,550),(750,670)]:
                win.resize(width,height)
                time.sleep(.35)
                check_toolbar()
            win.resize(1150,745)
            time.sleep(.35)
            click('#settingsButton')
            click('[data-settings=appearance]')
            click('[data-choice=parchment]')
            capture('theme-parchment')
            click('[data-choice=dusk]')
            click('#cancel')
            click('#syncBar')
            click('#disconnect')
            click('#cancel')
            assert js('found.size===1 && stars.size===1')
            print('PASS manual file and folder inputs, per-user JSON export, persisted manual marks, labels and favorites across reload.')
            win.resize(750,550)
            wait("innerWidth<=780")
            click('#navBar [data-nav=route]')
            click('#pickRoute')
            wait("$('stopPicking').offsetWidth>0 && navState.pick")
            click('#stopPicking')
            wait("!navState.pick && $('navPanel').offsetHeight>0")
            capture('nav-compact')
            click('#navClose')
            click('#showList')
            click('#worldView')
            wait("atlasWorld.loaded && $('worldList').clientHeight>=50")
            capture('world-compact')
            check_toolbar()
            click('#settingsButton')
            click('[data-settings=appearance]')
            wait("settingsOpen() && !!$('themePanel')")
            assert js("$('themePanel').getBoundingClientRect().right<=innerWidth && $('themePanel').getBoundingClientRect().bottom<=innerHeight")
            for page in ('save','tracking','backup','window','motion','keys','appearance'):
                click('[data-settings='+page+']')
                assert js("['settingsPage','settingsNav','settingsCenter'].every(id=>$(id).scrollWidth<=$(id).clientWidth+1)")
            capture('theme-compact')
            click('#themeReset')
            click('#cancel')
            assert js("$('worldBar').getBoundingClientRect().bottom<=innerHeight+1 && $('worldList').scrollWidth<=$('worldList').clientWidth+1")
            click('[data-browse=shrine]')
            click('#worldList .worldRow')
            wait("!flight && $('side').classList.contains('fold') && !$('pop').hidden")
            assert js("$('pop').getBoundingClientRect().right<=innerWidth")
            click('#showList')
            click('#worldBack')
            click('#wardrobeView')
            capture('clothes-compact')
            click('[data-mode=sets]')
            click('[data-lib=zgw]')
            click('[data-special=draw]')
            assert js("visible.length===18 && $('list').scrollWidth<=$('list').clientWidth+1")
            capture('sets-compact')
            print('PASS narrow panel, results, map details and return to clothing catalog.')
        except Exception:
            errors.append(traceback.format_exc())
        finally:
            if app.desktop is not None and app.command('/desktop',None).get('tray'):
                app.command('/desktop',dict(key='tray',value=False))
            win.destroy()
    launch(app,run,True)
    assert not errors,'\n'.join(errors)

def test(ui):
    test_projection()
    res=Resources()
    assert len(res.images)==6118 and len(res.items)==333 and len(res.valid)==327
    assert len(res.hd)==9000 and len({pack for pack,entry in res.hd.values()})==15
    assert all(not pack.testzip() for pack in {pack for pack,entry in res.hd.values()})
    assert sum(uri.startswith('/image/tiles/') for uri in res.images)==5650
    assert res.lookup['armor']['Armor_003_Upper']=='Armor_001_Upper'
    assert b'@@' not in res.page
    root,custom,_=automatic(BASE)
    source=[row for row in saves(root,custom) if row[0]['source']=='save' and row[2][1] in (2346840,2491020)]
    if len(source)<2:
        raise RuntimeError('联动回归测试需要本机至少两个存档槽。')
    initial=real_stamps([p for _,p,_ in source])
    try:
        with tempfile.TemporaryDirectory(prefix='totk-atlas-v04-') as temp:
            tmp=Path(temp).resolve()
            legacy=tmp/'previous'
            legacy.mkdir()
            (legacy/'存档联动.json').write_text(json.dumps(dict(options=dict(follow=True,autoLayer=False,popup=False),entries=[])),encoding='utf8')
            assert Atlas(res,legacy).tracking.options==dict(follow=True,autoLayer=False,popup=False,realtime=True,record=True)
            game=tmp/'TOTK'
            clone=game/'profile'
            parsed={}
            for i,(meta,path,_) in enumerate(sorted(source,key=lambda row:row[2][0])):
                if not path.is_relative_to(root):
                    continue
                dest=clone/path.relative_to(root)
                dest.parent.mkdir(parents=True,exist_ok=True)
                assert dest.is_relative_to(tmp)
                shutil.copy2(path,dest)
                stamp=int(time.time())-36000+i
                os.utime(dest,(stamp,stamp))
                parsed[meta['id']]=parse_save(dest.read_bytes(),res.lookup)
            rows=sorted(saves(clone),key=lambda t:t[2][0])
            assert len(rows)>=2
            fresh,target,_=rows[-1]
            check_travel(res,target.read_bytes())
            if ui:
                native=next(p.with_name('footprint.sav') for _,p,_ in source if p.with_name('footprint.sav').is_file())
                shutil.copyfile(native,target.with_name('footprint.sav'))
            old,alternative,_=rows[0]
            test_transactions(res,tmp,target)
            # Stage a selection from a disposable save. Only Finish may make
            # it the active and remembered source.
            setup_home=tmp/'onboarding'
            def setup_app():
                return Atlas(res,setup_home,lambda:(clone,None,'测试目录'))
            trial=setup_app()
            trial.choose=lambda mode,folder:target
            data=trial.command('/intro',{'preview':'file'})
            assert data['slots'] and trial.monitor.root==clone and not trial.intro.path.exists()
            trial.command('/intro',dict(cancel=True))
            assert not trial.intro.path.exists()
            data=trial.command('/intro',{'preview':'file'})
            saved=dict(slot=data['slots'][0]['id'],mode='file',edition='base',layer='ground')
            trial.command('/intro',saved)
            restored=setup_app()
            assert restored.monitor.root==target and restored.intro.status()==dict(saved,first=False)
            assert restored.monitor.get(saved['slot'])['active']['id']==saved['slot']
            print('PASS staged picker, cancel and persisted file selection with a disposable save.')
            backup=clone/'save-backup/abcdefabcdefabcdef/slot_00/progress.sav'
            backup.parent.mkdir(parents=True)
            backup.write_bytes(b'bad')
            assert len(list(saves(clone)))==len(rows)
            assert not list(saves(tmp/'absent'))
            app=Atlas(res,tmp/'userdata',lambda:(clone,None,'测试目录'))
            for meta,_,_ in rows:
                s=app.monitor.get(meta['id'])
                expected=parsed[meta['id']]
                assert s['owned']==expected['owned'] and s['opened']==expected['opened']
            cur=app.monitor.get()
            assert cur['active']['id']==fresh['id']
            library=tmp/'library.json'
            library.write_text(json.dumps({'installed':{'totk-pc-recomp':{'exe':str(game/'totk.exe')}}}))
            assert automatic(tmp,library)[0]==clone
            assert 'error' in app.monitor.select('file',backup)
            assert app.monitor.select('folder',None)['cancelled']
            assert app.monitor.get()==cur
            print('PASS assets, launcher discovery, alternate armor,',len(rows),'save slots and ignoring backups.')
            from test_workshop import check_stock
            check_stock(app,target.read_bytes())
            test_http(app,cur)
            if ui:
                exercise_window(app,target,alternative,tmp,old['id'],fresh['id'],parsed)
                assert Atlas(res,app.home).preferences()==app.preferences()
    finally:
        assert real_stamps(initial)==initial
        print('No content or mtime changes to any real progress.sav.')
if __name__=='__main__':
    test('--updates' in sys.argv or '--ui' in sys.argv or '--nav' in sys.argv or '--desktop' in sys.argv or '--guide' in sys.argv or '--workshop' in sys.argv)
