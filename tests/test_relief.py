"""Local surface renderer tests. --ui uses an isolated WebView2 profile, --game uses local terrain."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
import traceback
import unittest
from unittest.mock import patch
from types import SimpleNamespace

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE/'src'), str(BASE/'.build/deps')]
from navigation import Navigation
from terrain import entries, HEADER, Surface, unpack_grid


def test_grid():
    tile = HEADER + struct.pack('<ff', 110.25, 1) * 10000
    sample = bytearray(tile)
    struct.pack_into('<ff', sample, 16, 206, 1)
    struct.pack_into('<ff', sample, 24, -3000, 1)
    struct.pack_into('<ff', sample, 32, 0, 0)
    return unpack_grid((i, j, sample if (i, j)==(7, 6) else tile)
                       for i in range(12) for j in range(10))


class SurfaceTest(unittest.TestCase):
    def test_dimensions_and_height_datum(self):
        grid = test_grid()
        self.assertEqual(len(grid), 2400000)
        self.assertEqual(struct.unpack_from('<4h', grid, 2*(600*1200+700)), (400, -32768, -32768, 17))
        self.assertEqual(struct.unpack_from('<h', grid, 0), (17,))
        with self.assertRaises(ValueError):
            unpack_grid([(0, 0, HEADER)])
        with self.assertRaises(ValueError):
            unpack_grid([(0, 0, HEADER + struct.pack('<ff', float('nan'), 1)*10000)])

    def test_index_and_optional_data(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            def write(rows):
                (path/'index.json').write_text(json.dumps({'files':rows}), 'utf8')
            table=[dict(path=f'UI/Map/HeightMap/G_{x:02}-{y:02}.bhtmp.zs',offset=10,size=1000)
                   for x in range(12) for y in range(10)]
            write(table)
            self.assertEqual(entries(path)[11, 9], (10, 1000))
            for rows in [table[:-1], table+table[:1], table[:-1]+[dict(table[-1], size=999999)]]:
                write(rows)
                with self.assertRaises(ValueError):
                    entries(path)
            with patch('terrain.local_folders',return_value=[path]):
                surface = Surface(path)
                self.assertIsNone(surface.get())
                with patch('terrain.read_surface',return_value=b'test') as reader:
                    self.assertEqual(surface.get(), b'test')
                    self.assertEqual(surface.get(), b'test')
                    reader.assert_called_once()

    def test_view_upgrade(self):
        nav = Navigation(BASE, SimpleNamespace(items=[], categories=set()))
        scene = dict(x=1, y=-200, k=1, l='ground', fit=False, mode='list', library='all',
                     route='all', source='all', slot='全部', state='all', onlyHere=False,
                     favs=False, q='', exploring=False, category='', worldQ='', here=False, expanded=[], page=0)
        payload = dict(remember=True, mini=True, scene=scene)
        nav.check_view(payload)
        scene['relief']=dict(enabled=True, yaw=-180, pitch=12)
        nav.check_view(payload)
        for values in (dict(enabled=1),dict(yaw=181),dict(pitch=0),dict(yaw=float('nan'))):
            with self.assertRaises(ValueError):
                nav.check_view(dict(payload, scene=dict(scene,relief=dict(scene['relief'],**values))))
        nav.check_relief(dict(quality='medium',gain=1))
        nav.check_relief(dict(quality='medium',gain=1,models=True,lines=False,sharp=True,detail=False))
        for key in ('models','lines','sharp','detail','other'):
            with self.assertRaises(ValueError):
                nav.check_relief(dict(quality='auto',gain=2,**{key:1}))
        for gain, quality in [(False,'low'),(4,'auto'),(1,'other')]:
            with self.assertRaises(ValueError):
                nav.check_relief(dict(gain=gain,quality=quality))


def check_panel_drag(win,wait):
    """Exercise real pointer capture in WebView2, including the shared dialog."""
    from System import Action
    js=win.run_js
    def gesture(selector,dx=0,dy=0,clicks=1):
        x,y=js(f"""(()=>{{
            const r=document.querySelector('{selector}').getBoundingClientRect()
            return [r.x+r.width/2,r.y+r.height/2]
        }})()""")
        def send(event,x,y,count):
            payload=json.dumps(dict(type=event,x=x,y=y,button='left',
                                    buttons=int(event!='mouseReleased'),clickCount=count))
            jobs=[]
            win.native.Invoke(Action(lambda:jobs.append(
                win.native.browser.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(
                    'Input.dispatchMouseEvent',payload))))
            assert jobs[0].Wait(5000)
        for i in range(1,clicks+1):
            send('mousePressed',x,y,i)
            if dx or dy:
                send('mouseMoved',x+dx,y+dy,0)
            send('mouseReleased',x+dx,y+dy,i)

    centered="""(()=>{const r=$('modal').getBoundingClientRect()
        return r.width>0 && Math.abs(r.left+r.right-innerWidth)<2 &&
               Math.abs(r.top+r.bottom-innerHeight)<2})()"""
    js("$('environmentDock').click()")
    wait("$('modal').open && $('envDetail')")
    assert js(centered)
    gesture('#dialogHead',100,55)
    assert not js(centered)
    gesture('#dialogHead',clicks=2)
    assert js(centered)
    gesture('#dialogHead',400,260)
    js("$('envPreview').click()")
    wait("""(()=>{const r=$('modal').getBoundingClientRect()
         return !$('envEditor').hidden && r.left>=0 && r.top>=0 &&
                r.right<=innerWidth && r.bottom<=innerHeight})()""")
    js("$('envResume').click();$('envSettings').click()")
    wait("settingsOpen()")
    gesture('#dialogTitle',54,48)
    assert js(centered) and not js("$('modal').style.translate")
    gesture('#cancel')
    wait("!$('modal').open")
    js("setNav('guide')")
    gesture('.navHeading',95,16)
    js("renderNav()")
    assert js("!!$('navPanel').style.translate")
    gesture('.navHeading',clicks=2)
    assert not js("$('navPanel').style.translate")
    gesture('#navClose')
    wait("$('navPanel').hidden")
    print('PASS centered weather, drag, expanded bounds, fixed settings and navigation reset.',flush=True)


def check_lighting(js,wait):
    """Read only a small sample of the actual WebGL canvas before compositing."""
    js("$('reliefTune').click();$('reliefTime').click();$('envPreview').click()")
    wait("relief.active && !relief.fading && !dirty && !$('envEditor').hidden")
    pose=js('[cx,cy,k,relief.yaw,relief.camera.pitch]')
    def capture(minute):
        js("""
          window.litPixels=null
          $('envSlider').value="""+str(minute)+"""
          $('envSlider').oninput()
          requestAnimationFrame(()=>{
            const gl=$('reliefCanvas').getContext('webgl2')
            const buf=new Uint8Array(24*24*4)
            gl.readPixels((gl.drawingBufferWidth>>1)-12,(gl.drawingBufferHeight>>1)-12,24,24,gl.RGBA,gl.UNSIGNED_BYTE,buf)
            const rgb=[0,0,0,0]
            buf.forEach((v,i)=>rgb[i%4]+=v)
            litPixels=rgb
          })
        """)
        wait('litPixels!==null && !relief.fading')
        return js('litPixels')
    night=capture(0)
    day=capture(720)
    assert night[3]==day[3] and night[3]>0 and night!=day,(night,day)
    assert night[2]-night[0]>day[2]-day[0],(night,day)
    js("$('envSlider').onchange();$('envStrength').value=45;$('envStrength').oninput();$('envStrength').onchange()")
    wait("relief.lighting==='720@45' && !relief.fading")
    assert js("prefs(null,'/environment').options.strength===45")
    js("document.querySelector('[data-env=lighting]').click()")
    wait("relief.lighting==='fixed'&&!relief.fading&&$('envPower').hidden")
    js("document.querySelector('[data-env=lighting]').click();$('envStrength').value=100;$('envStrength').onchange();$('envResume').click();$('cancel').click()")
    wait("!relief.fading&&!dirty&&relief.lighting==='fixed'")
    # Simulate the same telemetry path with a stationary camera across midnight.
    js("""window.acceptLight=(minute,source,status)=>environment.receive({
        status:'live',group:sync.last?.group,environment:{minute,source,status,weather:'clear'}
    }); acceptLight(1435,'live','live')""")
    wait("!relief.fading && relief.lighting==='1435@100'")
    js("acceptLight(1435,'held','paused')")
    assert js("!relief.fading && relief.lighting==='1435@100'")
    js("acceptLight(0,'live','live')")
    wait("!relief.fading && relief.lighting==='0@100'")
    js("acceptLight(0,'held','offline')")
    wait("!relief.fading && relief.lighting==='fixed'")
    js("environment.reset();delete window.acceptLight")
    assert js('[cx,cy,k,relief.yaw,relief.camera.pitch]')==pose
    assert js("relief.active&&$('reliefCanvas').getContext('webgl2').getError()===0")
    print('PASS stationary 3D light changes, day/night pixels, strength, opt-out, camera and restored lighting.',flush=True)


def check_ui(real):
    from client import launch, wait_js
    from service import Resources, Atlas
    with tempfile.TemporaryDirectory(dir=BASE/'.build', prefix='relief-') as tmp:
        root=Path(tmp)
        assets=Resources()
        surface=assets.surface
        if not real:
            surface.data=test_grid()
            # A machine with optional game caches must still exercise plain installs.
            areas=json.dumps(list(assets.regions),separators=(',',':')).encode()
            assets.page=assets.page.replace(b'const previewAreas='+areas,b'const previewAreas=[]')
            cells=json.dumps(assets.buildings.cells,separators=(',',':')).encode()
            assets.page=assets.page.replace(b'const cityCells='+cells,b'const cityCells=[]')
            ground=json.dumps(assets.ground.cells,separators=(',',':')).encode()
            mouths=json.dumps(assets.ground.mouths,separators=(',',':')).encode()
            assets.page=assets.page.replace(b'const groundCells='+ground+b',openings='+mouths,b'const groundCells=[],openings=[]')
            assets.ground.cells.clear()
            assets.ground.mouths.clear()
            assets.buildings.cells.clear()
            assets.buildings.paths.clear()
            assets.regions.clear()
        app=Atlas(assets,root,lambda:(root/'empty',None,''))
        results=[]
        def verify(win):
            js=win.run_js
            def wait(expr):
                wait_js(win,expr,22)
            def settle():
                wait("!flight&&!glide&&!dirty&&!relief.busy")
            def shot(name):
                if '--screens' not in sys.argv:
                    return
                from System import Action
                from System.IO import FileStream, FileMode
                from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
                folder=BASE/'.build/terrain140'
                folder.mkdir(exist_ok=True)
                time.sleep(.35)
                stream=FileStream(str(folder/(name+'.png')),FileMode.Create)
                jobs=[]
                try:
                    win.native.Invoke(Action(lambda:jobs.append(win.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,stream))))
                    assert jobs[0].Wait(7000)
                finally:
                    stream.Dispose()
            try:
                wait('viewReady && desk.ready && atlasWorld.loaded')
                js("""window.issues=[];addEventListener('error',e=>issues.push(e.message))
                    window.statusCode=0
                    fetch('/terrain/surface').then(r=>window.statusCode=r.status)
                    exploreMode(true);atlasWorld.enabled=new Set(['tower','stable','shrine'])
                    worldRefresh(true);flyTo(1300,-1810,.53)""")
                settle()
                wait("statusCode===403")
                assert not js("relief.active")
                if real:
                    assert surface.data is None
                js("$('reliefToggle').click()")
                wait("relief.active")
                settle()
                assert js("cx===1300&&cy===-1810&&k===.53&&groups.length>0")
                assert js("!$('reliefCanvas').hidden&&$('reliefCanvas').getContext('webgl2').getError()===0")
                check_panel_drag(win,wait)
                check_lighting(js,wait)
                assert js("""(()=>{
                  const data=new ArrayBuffer(48),v=new Int16Array(data,12,12)
                  new Uint32Array(data,0,3).set([0x31524348,3,1])
                  v.set([0,0,32,0,40,0,96,0,0,40,160,0])
                  const idx=new Uint32Array(data,36,3)
                  idx.set([0,1,3])
                  if(cliffPage(data,0,0))return false
                  idx[2]=2
                  const page=cliffPage(data,0,0)
                  const area={faces:[page],n:3,x0:-5995,z0:-4995}
                  cliffCover(area)
                  if(area.roof[0]!==4128||area.roof[4]!==4224||area.roof[8]!==0)return false
                  return true
                })()""")
                # Buttons share one frame in both the vertical and horizontal layouts.
                assert js("""['reliefToggle','reliefTune'].every(id=>{
                    const el=$(id),r=el.getBoundingClientRect(),style=getComputedStyle(el)
                    const fill=getComputedStyle(el,'::before')
                    return style.boxShadow==='none'&&style.borderWidth==='0px'&&
                      parseFloat(fill.borderRadius)>0&&parseFloat(fill.left)>=4&&
                      r.width===r.height&&r.width>=30&&
                      document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.closest('button')===el
                })""")
                # Several adjacent roof hits survive the isolated-spike filter.
                # The ramp must also stay open without the optional terrain pack.
                assert js("""(()=>{
                    const raw=new Int16Array(1200000).fill(64)
                    const offset=(x,z)=>(z+4995)/10*1200+(x+5995)/10
                    const set=(x,z,h)=>raw[offset(x,z)]=4*h
                    for(const z of [2425,2435,2445])for(const x of [885,895])set(x,z,49)
                    if(reliefField(raw.buffer).height(885,-2425)!==49)return false
                    set(875,2355,16.75);set(855,2465,10.75)
                    set(925,2325,116);set(935,2325,116)
                    const f=reliefField(raw.buffer),read=(x,z)=>f.height(x,-z)
                    if(read(925,2325)!==116||read(875,2355)!==16.75||read(855,2465)!==10.75)return false
                    for(const z of [2425,2435,2445])for(const x of [885,895]){
                      if(!(read(x,z)>13&&read(x,z)<16))return false
                    }
                    const n=385,values=new Float32Array(n*n).fill(34)
                    seatSpring(f.values,{n,values,x0:765,z0:2285,factor:16})
                    const fine=(x,z)=>values[(z-2285)*1.6*n+(x-765)*1.6]
                    return fine(885,2425)===read(885,2425)&&fine(895,2475)<10.6&&
                      fine(875,2345)>17&&fine(875,2345)<33&&fine(875,2355)===34&&
                      fine(805,2425)===34&&fine(965,2425)===34
                })()""")
                # No installed game is required to exercise the two elevation bands.
                assert js("""(()=>{
                    const raw=new Int16Array(1200000).fill(80),spike=1200*80+20
                    raw[spike]=raw[spike+5]=raw[spike+6]=1040
                    const plain=reliefField(raw.buffer)
                    if(plain.platform||plain.values[spike]!==20||plain.values[spike+5]!==260)return false
                    for(let y=386;y<414;y++)raw.fill(1200,y*1200+560,y*1200+590)
                    raw[396*1200+575]=-32768
                    const f=reliefField(raw.buffer),p=f.platform
                    if(!p||!p.vertices.length||p.vertices.length%12!==0)return false
                    const i=(39*120+57)*2
                    return f.height(-245,1035)===300&&f.height(-245,1035,1,0)<100&&
                      f.height(-405,1035)===20&&f.height(-400,1035)===300&&
                      f.range[i]<100&&f.range[i+1]===300&&
                      p.vertices.every((v,i)=>Number.isFinite(v)&&(i%4!==2||v>=150))
                })()""")
                if real:
                    js("flyTo(-120,1120,.94)")
                    settle()
                    assert js("""(()=>{
                        const p={x:-245,y:1035}
                        return screen({...p,h:0})[1]-screen({...p,h:330})[1]>120&&
                          $('reliefCanvas').getContext('webgl2').getError()===0
                    })()""")
                    shot('terrain-castle')
                    if assets.ground.mouths:
                        js("""window.shaftReport=null
                          fetch('/terrain/surface',{headers:auth}).then(r=>r.arrayBuffer()).then(raw=>{
                            const f=reliefField(raw)
                            shaftReport=shafts.map(({name,x,z,max})=>{
                              const middle=f.cameraHeight(x,-z)
                              let swing=0,step=0
                              for(let j=0;j<8;j++){
                                let last
                                const r=Math.ceil(max+70)
                                for(let t=-r;t<=r;t++){
                                  const h=f.cameraHeight(x+t*Math.cos(Math.PI*j/8),-z+t*Math.sin(Math.PI*j/8))
                                  if(last!=null)step=Math.max(step,Math.abs(h-last))
                                  if(Math.abs(t)<=max)swing=Math.max(swing,Math.abs(h-middle))
                                  last=h
                                }
                              }
                              return {name,swing,step}
                            })
                          })""")
                        wait("shaftReport!==null")
                        assert js("shaftReport.length===shafts.length&&shaftReport.every(t=>t.swing<.01&&t.step<6)"),js("shaftReport")
                        print('PASS camera heights on eight transects across',len(assets.ground.mouths),'shafts.',flush=True)
                    # Real terrain includes both the undercroft and floating castle.
                    # Use a control point off the platform so a layer jump cannot
                    # cancel itself out between the marker and the camera.
                    js("flyTo(-470,1012,.87)")
                    settle()
                    assert js("""(()=>{
                      const control={x:-552,y:953},[sx,sy]=screen(control)
                      const start=panAnchor(w/2,h/2)
                      for(const dx of [-40,-95,-180,-252,-305,-400,-190,-60,0]){
                        placeAt(start,w/2+dx,h/2)
                        if(!relief.render())return false
                        const [x,y]=screen(control)
                        if(Math.hypot(x-sx-dx,y-sy)>.01)return false
                      }
                      return true
                    })()""")
                    print('PASS stable horizontal pan across both edges of Hyrule Castle.',flush=True)
                    js("flyTo(1300,-1810,.53)")
                    settle()
                print('PASS cliff outliers, split elevations, mesh and inset toolbar buttons.',flush=True)
                js("""$('reliefTune').click();$('reliefYaw').value=-42;$('reliefYaw').oninput()
                    $('reliefPitch').value=38;$('reliefPitch').oninput()""")
                settle()
                shot('terrain-controls')
                assert js("relief.camera.yaw===-42&&relief.camera.pitch===38&&$('north').querySelector('svg').style.transform==='rotate(42deg)'")
                assert js("""groups.every((g,i)=>{
                    const [x,y]=screen(g.points[0]),node=$('markers').children[i]
                    return Math.hypot(parseFloat(node.style.left)-x,parseFloat(node.style.top)-y)<.05
                })""")
                js("$('north').click()")
                wait("relief.camera.yaw===0&&!dirty")
                assert js("relief.camera.pitch===38")
                js("$('reliefReset').click()")
                wait("relief.camera.pitch===42&&!dirty")
                js("""window.adjust=(name,value)=>{
                      const control=document.querySelector('#reliefPrefs .'+name)
                      control.value=value;control.oninput?.();control.onchange()
                    }""")
                for quality in ('low','medium','high','ultra','auto'):
                    js("adjust('reliefQuality','"+quality+"')")
                    settle()
                    assert js("relief.active&&prefs(null,'/relief').quality==='"+quality+"'")
                js("adjust('reliefGain',1.6);$('reliefClose').click();flyTo(1756.5,-1924.4,1.6)")
                settle()
                assert js("!$('hdBadge').hidden&&prefs(null,'/relief').gain===1.6")
                # Emulate right-drag without requiring a physical mouse capture.
                js("""window.dragMap=(button,x,y)=>{
                      const r=cv.getBoundingClientRect()
                      const ev=(dx,dy)=>({button,pointerId:9,clientX:r.left+w/2+dx,clientY:r.top+h/2+dy,timeStamp:performance.now()})
                      const capture=cv.setPointerCapture
                      cv.setPointerCapture=()=>{}
                      try{cv.onpointerdown(ev(0,0));cv.onpointermove(ev(x,y));cv.onpointerup(ev(x,y))}
                      finally{cv.setPointerCapture=capture}
                    }
                    window.menuAt=(x,y)=>{
                       const r=cv.getBoundingClientRect()
                       cv.dispatchEvent(new MouseEvent('contextmenu',{button:2,clientX:r.left+x,clientY:r.top+y,bubbles:true,cancelable:true}))
                    }
                    dragMap(2,100,50);menuAt(w/2,h/2)""")
                settle()
                assert js("relief.camera.yaw===42&&relief.camera.pitch===58&&!$('modal').open")
                js("dragMap(2,0,0);menuAt(w/2,h/2)")
                wait("$('modal').open&&$('pinName')")
                js("$('pinName').value='Test';$('savePin').click()")
                wait("navState.pins.length===1&&document.querySelector('.userPin')")
                assert js("Math.hypot(navState.pins[0].x-cx,navState.pins[0].y-cy)<2")
                assert js("""[[0,0],[51,-34],[-70,40],[120,-80]].every(([u,v])=>{
                    const p=world(w/2+u,h/2+v),[x,y]=screen(p)
                    return Math.hypot(x-w/2-u,y-h/2-v)<.2
                })""")
                js("window.oldCenter=[cx,cy];dragMap(0,45,20)")
                settle()
                assert js("Math.hypot(cx-oldCenter[0],cy-oldCenter[1])>8")
                js("""window.hoverXY=world(w/2+55,h/2-38)
                     wheelZoom({deltaY:-200,deltaMode:0,clientX:cv.getBoundingClientRect().left+w/2+55,clientY:cv.getBoundingClientRect().top+h/2-38})""")
                settle()
                assert js("k>1.6&&Math.hypot(screen(hoverXY)[0]-w/2-55,screen(hoverXY)[1]-h/2+38)<.5")
                print('PASS 3D controls, all quality tiers, pointer picking, drag, zoom and marker projection.',flush=True)
                js("flyTo(1300,-1800,.55)")
                settle()
                js("""$('reliefTune').click();$('reliefYaw').value=-36;$('reliefYaw').oninput()
                    $('reliefPitch').value=36;$('reliefPitch').oninput()
                    adjust('reliefGain',1);$('reliefClose').click();saveView()""")
                settle()
                shot('terrain-peaks')
                assert not js('issues.length')
                js("location.reload()")
                time.sleep(.9)
                wait('viewReady&&atlasWorld.loaded&&relief.active')
                settle()
                assert js("cx===1300&&cy===-1800&&k===.55&&relief.camera.yaw===-36&&relief.camera.pitch===36&&exploring")
                js("$('reliefToggle').click()")
                settle()
                assert js("!relief.active&&cx===1300&&cy===-1800&&k===.55&&$('reliefCanvas').hidden")
                js("historyMove(false)")
                settle()
                assert js("relief.active&&relief.camera.yaw===-36")
                for plane in ['sky','depths','ground']:
                    js("document.querySelector('[data-layer="+plane+"]').click()")
                    settle()
                    assert js('relief.active')==(plane=='ground')
                js("showSettings('appearance');$('reliefSettings').scrollIntoView()")
                for lang in ['en','ja','zh-CN']:
                    js("$('language').value='"+lang+"';$('language').onchange()")
                    wait("languageUI.locale==='"+lang+"'")
                    time.sleep(.2)
                    if lang=='en':
                        assert not js(r"/[\u4e00-\u9fff]/.test($('reliefPanel').textContent+$('reliefSettings').textContent)")
                    assert js("$('reliefSettings').scrollWidth<=$('reliefSettings').clientWidth+2")
                js("$('cancel').click();$('reliefToggle').click()")
                settle()
                assert not js('relief.active')
                print('PASS isolated reload, 2D/3D, history, layers and three languages.',flush=True)
                if real and {'village','castle','peaks'}.issubset(assets.regions):
                    js("$('reliefToggle').click()")
                    wait("relief.active")
                    settle()
                    js("""window.regionCodes=null
                      window.adjust=(name,value)=>{
                        const control=document.querySelector('#reliefPrefs .'+name)
                        control.value=value;control.onchange()
                      }
                      Promise.all([fetch('/terrain/region/castle'),
                        fetch('/terrain/region/unknown',{headers:auth}),
                        fetch('/terrain/region/peaks',{headers:auth}),
                        fetch('/terrain/cell/124-1'),fetch('/terrain/cell/999-0',{headers:auth}),
                        fetch('/terrain/ground/123'),fetch('/terrain/ground/750',{headers:auth})])
                        .then(arr=>{regionCodes=arr.map(r=>r.status)})
                      window.landButton=key=>document.querySelector('#reliefPrefs [data-land='+key+']')
                      window.checkGL=()=>relief.active&&$('reliefCanvas').getContext('webgl2').getError()===0
                    """)
                    wait("regionCodes!==null")
                    assert js('regionCodes')==[403,404,200,403,404,403,404]
                    assert js("""(()=>{
                      try{landscape.decode(new Uint8Array(12).buffer,'castle');return false}
                      catch{return true}
                    })()""")
                    for key in ['castle','peaks','village']:
                        js("$('reliefTune').click();document.querySelector('[data-place="+key+"]').click()")
                        settle()
                        assert js("checkGL()&&landscape.status[0]==='"+key+"'&&landscape.status[1]>0&&landscape.status[3]&&$('reliefPanel').hidden")
                        assert js("landscape.area.values.every(Number.isFinite)")
                        shot('sample-'+key)
                    for quality in ('low','medium','auto'):
                        js("adjust('reliefQuality','"+quality+"')")
                        settle()
                        assert js("checkGL()")
                    for opt in ['models','detail','lines','sharp']:
                        js("landButton('"+opt+"').click()")
                        settle()
                        assert js("checkGL()&&prefs(null,'/relief')."+opt+"===false")
                    assert js("!landscape.area")
                    for opt in ['sharp','lines','detail','models']:
                        js("landButton('"+opt+"').click()")
                        settle()
                        assert js("checkGL()&&prefs(null,'/relief')."+opt+"===true")
                    if assets.buildings.cells:
                        locations=js("Array.from($('townChoice').options,o=>o.value)")
                        assert len(set(locations))==18
                        for name in locations:
                            js("$('reliefTune').click();$('townChoice').value='"+name+"';$('goTown').click()")
                            settle()
                            assert js("checkGL()&&!relief.buildings.failed&&$('reliefPanel').hidden")
                            if name in ('fieldChasm','crater'):
                                if assets.ground.mouths:assert js("relief.mouths.length>0")
                            else:
                                assert js("relief.buildings.near>0&&relief.buildings.triangles>0"),(name,js('relief.buildings'))
                            assert js('relief.buildings.bytes<=58*1048576')
                            if name in assets.regions:
                                assert js('landscape.area.id')==name
                        js("landButton('models').click()")
                        settle()
                        assert js('checkGL()&&!relief.buildings.bytes&&!relief.buildings.visible')
                        js("landButton('models').click()")
                        settle()
                        assert js('checkGL()&&relief.buildings.visible>0')
                        print('PASS landmark jumps, building detail, cache budget and memory release.',flush=True)
                    if assets.ground.cliffs:
                        js("flyTo(-3620,1815,1.7)")
                        wait("!flight&&!dirty")
                        # Interrupt a page load while its terrain is being prepared.
                        for x,y in ((1270,-1850),(3305,465)):
                            js(f"flyTo({x},{y},2.6)")
                            settle()
                            assert js("checkGL()&&groundStream.background&&groundStream.triangles>10000&&!groundStream.status[2]")
                        js("landButton('detail').click()")
                        settle()
                        assert js("checkGL()&&!groundStream.triangles")
                        js("landButton('detail').click()")
                        settle()
                        assert js("checkGL()&&groundStream.triangles>10000")
                        print('PASS Dueling Peaks and Zora rock faces, unload and reload.',flush=True)
                    if assets.ground.cells:
                        assert js("groundStream.status[1]<=16&&!groundStream.status[2]")
                        js("flyTo(885,-2425,4)")
                        settle()
                        assert js("checkGL()&&groundStream.status[0]===557&&relief.anchor>14&&relief.anchor<16")
                        shot('spring-passage')
                        js("landButton('detail').click()")
                        settle()
                        assert js("checkGL()&&!groundStream.triangles&&relief.anchor>14&&relief.anchor<16")
                        js("landButton('detail').click()")
                        settle()
                        print('PASS Spring of Courage passage on both terrain grids.',flush=True)
                        if assets.ground.stonegrove or (assets.ground.supplement and assets.ground.supplement(129)):
                            js("flyTo(-2311,3062,2.6)")
                            settle()
                            assert js("checkGL()&&groundStream.status[0]===129&&!groundStream.status[2]&&relief.anchor>431&&relief.anchor<445")
                            shot('stonegrove-tower')
                            js("landButton('detail').click()")
                            settle()
                            assert js("checkGL()&&!groundStream.triangles&&relief.anchor>431&&relief.anchor<445")
                            js("landButton('detail').click()")
                            settle()
                            assert js("checkGL()&&groundStream.triangles&&relief.anchor>431&&relief.anchor<445")
                            print('PASS Pikida Stonegrove tower landing on both terrain grids.',flush=True)
                        js("flyTo(-251,-301,7)")
                        settle()
                        assert js("checkGL()&&groundStream.status[3]===16&&groundStream.status[4]===1")
                        if assets.ground.mouths:
                            assert js("relief.mouths.includes('CentralHyrule_0003')")
                        js("landButton('detail').click()")
                        settle()
                        assert js("checkGL()&&groundStream.status[1]===0")
                        js("landButton('detail').click();flyTo(4032,2174,6)")
                        settle()
                        assert js("checkGL()&&groundStream.status[3]===16")
                        if assets.ground.mouths:
                            assert js("relief.mouths.includes('Akkala_0013')")
                        print('PASS detailed surface, shaft visibility, cache release and reload.',flush=True)
                    js("$('reliefToggle').click();flyTo(3425,-2140,9)")
                    settle()
                    wait("!$('hdBadge').hidden&&landscape.area.draw.length>10")
                    assert js("!relief.active&&landscape.area.draw.some(p=>p.kind===4)")
                    shot('sample-plan')
                    js("flyTo(-2300,1600,1.4)")
                    settle()
                    assert js("!landscape.area")
                    print('PASS regional access, real buildings, switches, vector zoom and leaving preview areas.',flush=True)
                elif not real:
                    assert js("!previewAreas.length&&!cityCells.length&&!groundCells.length&&!shafts.length&&$('reliefSamples').hidden")
                with patch.object(assets.surface,'get',return_value=None):
                    js("location.reload()")
                    time.sleep(.9)
                    wait("viewReady&&atlasWorld.loaded")
                    js("$('reliefToggle').click()")
                    wait("!relief.enabled&&!relief.busy")
                    assert js("$('reliefCanvas').hidden&&$('toast').textContent.includes('地形数据')")
                js("$('reliefToggle').click()")
                wait('relief.active')
                settle()
                js("""$('reliefCanvas').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()""")
                wait("!relief.active&&$('reliefCanvas').hidden")
                assert js("!$('reliefToggle').disabled&&$('terrain').clientWidth>0")
                results.append('ok')
            except Exception:
                print(traceback.format_exc(),flush=True)
                try:
                    print(js("[relief.camera,cx,cy,k,window.issues,$('toast').textContent]"),flush=True)
                except Exception:
                    pass
            finally:
                win.destroy()
        launch(app,verify,True)
        assert results==['ok'],results
        print('PASS missing data, retry and graphics context loss return to a usable map.')


if __name__=='__main__':
    unittest.main(argv=[sys.argv[0]],exit=False).result.wasSuccessful() or sys.exit(1)
    if '--ui' in sys.argv:
        check_ui('--game' in sys.argv)
