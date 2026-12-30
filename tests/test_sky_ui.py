"""Opt-in desktop regression with a previously generated local Sky cache."""
from pathlib import Path
import json
import sys
import tempfile
import time
import traceback

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE/'src'),str(BASE/'.build/deps'),str(BASE/'tests')]
from client import launch, wait_js
from service import Atlas, Resources, VERSION
from updates import Updates
from test_relief import test_grid


def capture(win,name):
    if '--screens' not in sys.argv:
        return
    from System import Action
    from System.IO import FileStream, FileMode
    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
    directory = BASE/'.build/sky-three'
    directory.mkdir(exist_ok=True)
    time.sleep(.55)
    stream = FileStream(str(directory/(name+'.png')),FileMode.Create)
    jobs = []
    try:
        win.native.Invoke(Action(lambda:jobs.append(win.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,stream))))
        assert jobs[0].Wait(7000)
    finally:
        stream.Dispose()


def check():
    with tempfile.TemporaryDirectory(dir=BASE/'.build',prefix='sky-ui-') as tmp:
        home = Path(tmp)
        assets = Resources()
        if '--no-surface' in sys.argv:
            assets.surface.get = lambda: None
        elif '--game' not in sys.argv:
            assets.surface.data = test_grid()
        app = Atlas(assets,home,lambda:(home/'profile',None,''))
        app.updates = Updates(BASE/'.build/out',home,BASE/'.build/out',VERSION)
        app.updates.change(automatic=False)
        assert app.model_library.sky.status()['ready'], 'Generate the local sky first'
        from sky import SkyJob
        import shutil
        source = app.model_library.sky.path
        isolated = home/'data'/'.landscape-local'
        isolated.mkdir(parents=True,exist_ok=True)
        legacy = Path(sys.argv[sys.argv.index('--legacy')+1]) if '--legacy' in sys.argv else None
        shutil.copyfile(legacy or source,isolated/source.name)
        app.model_library.sky = SkyJob(BASE,isolated.parent)
        app.live.sky_near = app.model_library.sky.near
        errors = []

        def verify(win):
            js = win.run_js
            def wait(expr):
                wait_js(win,expr,35)
            def layer(name):
                js(f"document.querySelector('[data-layer={name}]').click()")
                wait(f"layer==='{name}' && !dirty && !flight")
            try:
                wait("viewReady&&desk.ready&&atlasWorld.loaded")
                js("""window.issues=[];addEventListener('error',e=>issues.push(e.message))
                   addEventListener('unhandledrejection',e=>issues.push(String(e.reason)))
                   exploreMode(true);atlasWorld.enabled=new Set(['shrine']);worldRefresh(true)""")
                if '--screens' in sys.argv:
                    win.resize(1420,920)
                layer('sky')
                assert js("!relief.active&&!$('reliefTools').hidden")
                js("$('reliefToggle').click()")
                wait("!dirty&&!relief.busy&&(!relief.enabled||relief.active)")
                assert js("relief.active && relief.buildings.sky")
                js("relief.showPanel(true)")
                if '--no-surface' in sys.argv:
                    assert js("relief.buildings.atmosphere.missing&&!relief.buildings.atmosphere.surface")
                    js("$('reliefLink').click()")
                    wait("!relief.busy&&!dirty")
                    assert js("!issues.length&&layer==='sky'&&relief.active&&!$('skyAir').hidden&&$('reliefBlend').hidden")
                    print('PASS absent surface data retains a working 3D Sky map',flush=True)
                    return
                if legacy:
                    js("$('skySolo').click()")
                    assert js("!$('toast').hidden && $('toast').textContent.includes('重新生成') && !$('map').classList.contains('skyChoosing')")
                    js("$('skySlice').click()")
                    wait("relief.buildings.range&&!dirty")
                    assert js("!issues.length && relief.buildings.atmosphere.terrain")
                    print('PASS pre-group cache: display, rebuild notice and altitude filter',flush=True)
                    return
                capture(win,'overview')
                assert js("!relief.buildings.failed&&relief.buildings.outlineCount>0")
                if '--survey' in sys.argv:
                    # Test the rendered surfaces, not just the point overlays.
                    world=json.loads((BASE/'data/world.json').read_bytes())
                    shrines=[row[1:4] for row in world['rows']['shrine'] if row[0]==1]
                    assert len(shrines)==32
                    js("relief.showPanel(false);$('reliefPitch').value='90';$('reliefPitch').oninput()")
                    misses=[]
                    for x,y,z in shrines:
                        js(f"forceFit=false;cx={x};cy={y};k=4;relief.aim(cx,cy,{z});paint()")
                        wait(f"!dirty&&!relief.busy&&Math.abs(relief.buildings.anchor-{z})<.1")
                        assert js("relief.pitch===90&&relief.buildings.visible>0&&!relief.buildings.failed")
                        points=js('''[[0,0],[0,12],[0,-12],[12,0],[-12,0]].map(([a,b])=>
                            world(w/2+a,h/2+b).h??null)''')
                        if all(t is None for t in points):
                            misses.append((x,y,z))
                    assert not misses,misses
                    print('PASS visible geometry at all 32 Sky shrine locations',flush=True)
                job=app.model_library.sky
                meta=json.loads(job.read(job.directory.revision,'catalog'))[4]
                great,thunder=meta['terrain']
                dragon,={g for g,x,y,z,X,Y,Z in meta['bounds'] if x<=1450<=X and z<=3380<=Z and y<=456<=Y}
                assert dragon!=thunder
                choices=js("Array.from($('skyChoice').options,o=>o.value)")
                assert len(choices)>=16
                for name in (*choices,'greatSky','skyTemple','awakening','rising'):
                    if name in choices:
                        js(f"relief.showPanel(true);$('skyChoice').value='{name}';$('goSky').click()")
                    else:
                        js(f"relief.showPanel(true);document.querySelector('#skySamples [data-place={name}]').click()")
                    wait("!flight&&!dirty&&!relief.busy&&relief.active")
                    print(name,js("relief.buildings"),flush=True)
                    assert js("relief.buildings.visible>0 && !relief.buildings.failed && $('reliefCanvas').getContext('webgl2').getError()===0")
                    capture(win,name)
                    if name in ('windSky','greatSky','thunder','dragonhead','waterSky'):
                        js("""relief.showPanel(true);$('skySolo').click()""")
                        assert js("$('map').classList.contains('skyChoosing')&&!$('skyScopeBar').hidden")
                        point=js("""(()=>{
                          const r=cv.getBoundingClientRect()
                          for(let d=0;d<12;d++)for(let i=-d;i<=d;i++)for(const j of [-d,d]){
                           const x=w/2+i*w/26,y=h/2+j*h/26,p=world(x,y)
                           if(p.void)continue
                           cv.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,pointerId:31,button:0,
                            clientX:r.left+x,clientY:r.top+y}))
                           return [x,y,p.h]
                          }
                        })()""")
                        assert point,name
                        wait("!dirty&&!relief.busy")
                        group=js('relief.buildings.group')
                        print('isolated',name,group,point,flush=True)
                        assert group and js("relief.buildings.visible>0&&!$('skyScopeBar').hidden")
                        if name in ('thunder','dragonhead','greatSky'):
                            assert js("relief.buildings.terrainCount>0")
                            assert group=={'thunder':thunder,'dragonhead':dragon,'greatSky':great}[name],(name,group)
                        assert js(f"Math.abs(world({point[0]},{point[1]}).h-{point[2]})<.1")
                        capture(win,'solo-'+name)
                        js("""relief.showPanel(true);$('skySlice').click()
                         $('skyHigh').value=100;$('skyHigh').oninput()""")
                        wait('!dirty&&!relief.busy&&relief.buildings.range')
                        assert js(f"world({point[0]},{point[1]}).void && !relief.inScope({{x:cx,y:cy,h:1000}})")
                        assert js("relief.buildings.visible===0 && !$('skyBand').hidden")
                        js("""$('skyHigh').value=3200;$('skyHigh').oninput()
                          $('skyLow').value=100;$('skyLow').oninput()""")
                        wait('!dirty&&!relief.busy')
                        assert js(f"!world({point[0]},{point[1]}).void")
                        js("relief.showPanel(false);$('skyScopeBar').click()")
                        wait("!dirty&&!relief.busy&&!relief.buildings.group&&!relief.buildings.range&&$('skyScopeBar').hidden")
                    if name=='courage':
                        js("""relief.showPanel(true);$('skySlice').click()
                         $('skyLow').value=1000;$('skyLow').oninput()
                         $('skyHigh').value=1500;$('skyHigh').oninput()""")
                        wait('!dirty&&!relief.busy&&relief.buildings.range')
                        assert js("""(()=>{
                         let count=0
                         for(let y=10;y<h;y+=45)for(let x=10;x<w;x+=45){
                          const p=world(x,y)
                          if(p.void)continue
                          if(p.h<1000||p.h>1500)return false
                          count++
                         }
                         return count>0
                        })()""")
                        capture(win,'slice')
                    if name=='greatSky':
                        assert js("""relief.buildings.atmosphere.surface &&
                          $('skyAir').getContext('webgl2').getError()===0""")
                        pose=js('[cx,cy,k,relief.yaw,relief.pitch,relief.buildings.anchor]')
                        for minute,kind in ((1080,'cloudy'),(1320,'thunderRain'),(720,'blizzard')):
                            js(f"""environment.open();$('envPreview').click()
                              $('envSlider').value={minute};$('envSelect').value='{kind}';$('envSelect').onchange()
                              $('cancel').click()""")
                            wait(f"""!$('modal').open&&!relief.fading&&relief.buildings.atmosphere.weather==='{kind}'""")
                            if minute==1320:
                                assert js('relief.buildings.atmosphere.night>.9')
                            capture(win,kind)
                        assert js('[cx,cy,k,relief.yaw,relief.pitch,relief.buildings.anchor]')==pose
                        js("""environment.open();$('envResume').click();$('cancel').click()
                          relief.showPanel(true);$('skyClouds').click();$('skySurface').click()""")
                        wait('!dirty&&!relief.fading&&!relief.buildings.atmosphere.clouds&&!relief.buildings.atmosphere.surface')
                        assert js("prefs(null,'/relief').skyClouds===false && prefs(null,'/relief').skySurface===false")
                        before=js("relief.buildings.atmosphere.phase")
                        time.sleep(.3)
                        assert before==js("relief.buildings.atmosphere.phase")
                        js("$('skyClouds').click();$('skySurface').click();relief.showPanel(false)")
                        wait('!dirty&&relief.buildings.atmosphere.clouds&&relief.buildings.atmosphere.surface')
                        assert js("!motionEnabled('smooth')||relief.buildings.atmosphere.moving")
                        js("""environment.receive({group:sync.last?.group,status:'live',
                          environment:{source:'live',status:'live',minute:715,weather:'rain'}})""")
                        wait("relief.buildings.atmosphere.weather==='rain'")
                        js("""environment.receive({group:sync.last?.group,status:'paused',
                          environment:{source:'held',status:'paused',minute:715,weather:'snow'}})""")
                        wait("relief.buildings.atmosphere.weather==='snow'&&!relief.buildings.atmosphere.moving")
                        js("environment.reset()")
                        wait("relief.buildings.atmosphere.weather==='clear'")
                        print('PASS Sky lighting, clouds, precipitation, preview and opt-out',flush=True)
                # Ray picking uses the same triangles as the active model level.
                assert js("""(()=>{
                  const samples=[]
                  for(let j=1;j<=12;j++)for(let i=1;i<=14;i++){
                   const x=w*i/15,y=h*j/13,p=world(x,y)
                   if(p.void)continue
                   const [u,v]=screen(p)
                   if(Math.hypot(u-x,v-y)>.05)return false
                   samples.push(p.h)
                  }
                  return samples.length>2&&Math.max(...samples)-Math.min(...samples)>60
                })()""")
                js("""motion.paused=true
                 receiveSignal({status:'live',point:{x:cx,y:cy,l:'sky',h:1150,yaw:128},group:sync.last?.group})
                 positionPlayer()""")
                wait("motion.view && !$('playerDot').hidden")
                assert js("""(()=>{
                 const [x,y]=screen(motion.view),tr=new DOMMatrixReadOnly(getComputedStyle($('playerDot')).transform)
                 return $('playerDot').classList.contains('spatial')&&$('playerArrow').offsetWidth>0&&
                  Math.hypot(x-tr.e,y-tr.f)<.3&&screen({...motion.view,h:1200})[1]<y-10
                 })()""")
                capture(win,'arrow')
                js("resetMotion();paint()")
                wait('!dirty')
                before = js('relief.buildings.anchor')
                js('panView(-460,380);paint()')
                wait('!dirty')
                assert abs(js('relief.buildings.anchor')-before)<.01
                js('panView(460,-380);paint()')
                wait('!dirty')
                layer('ground')
                js("$('reliefToggle').click()")
                wait('relief.active&&!relief.busy&&!dirty')
                layer('sky')
                wait('relief.active&&!relief.busy&&!dirty')
                assert js("relief.yaw===-32 && relief.pitch===34 && Math.abs(relief.buildings.anchor-1150)<.1")
                pose=js('[cx,cy,k,relief.yaw,relief.pitch]')
                for plane in ('ground','sky'):
                    js("relief.showPanel(true);$('reliefLink').click()")
                    wait(f"layer==='{plane}'&&relief.active&&!relief.busy&&!dirty&&$('reliefBlend').hidden")
                    assert js("[cx,cy,k,relief.yaw,relief.pitch]")==pose
                    assert js("$('skyAir').hidden")== (plane=='ground')
                    assert js("$('reliefCanvas').getContext('webgl2').getError()===0")
                    capture(win,'compare-'+plane)
                assert js('Math.abs(relief.buildings.anchor-1150)<.1')
                print('PASS same-position vertical round trip and camera altitude',flush=True)
                js("""relief.showPanel(true);$('reliefLink').click();$('reliefToggle').click()""")
                wait("!relief.active&&!relief.busy&&$('skyAir').hidden&&!dirty")
                js("$('reliefToggle').click()")
                wait("!dirty&&relief.active&&!relief.busy&&layer==='sky'")
                for plane in ('ground','sky'):
                    js(f"alignPlane({{l:'{plane}'}});paint()")
                    wait(f"layer==='{plane}'&&relief.active&&!relief.busy&&!dirty&&$('reliefBlend').hidden")
                print('PASS cancelled preload and automatic layer crossings',flush=True)
                if '--screens' in sys.argv:
                    win.resize(950,650)
                    wait('!dirty&&w<775')
                    js("relief.showPanel(true);$('skySlice').click()")
                    wait("!dirty&&!$('skyBand').hidden")
                    assert js("$('reliefPanel').scrollWidth<=$('reliefPanel').clientWidth+1")
                    js("relief.showPanel(false)")
                    wait("!$('skyScopeBar').hidden")
                    capture(win,'compact')
                    assert js("""(()=>{
                      const a=$('skyScopeBar').getBoundingClientRect()
                      return ['environmentDock','legend','readout','miniWrap'].every(key=>{
                       const b=$(key).getBoundingClientRect()
                       return !b.width||!b.height||a.right<=b.left||a.left>=b.right||a.top>=b.bottom||a.bottom<=b.top
                      })
                    })()""")
                    js("$('skyScopeBar').click()")
                    win.resize(1420,920)
                    wait("!dirty&&w>775")
                js("showSettings('models')")
                wait("$('modelSummary')&&!$('modelSummary').hidden")
                assert js("document.querySelector('[data-model=sky] .modelState').innerText==='已就绪'")
                capture(win,'models')
                for lang in ('en','ja','zh-CN'):
                    js(f"$('language').value='{lang}';$('language').onchange()")
                    wait(f"languageUI.locale==='{lang}' && document.querySelector('[data-model=sky]')")
                    if lang=='en':
                        wait("!/[一-鿿]/.test(document.querySelector('[data-model=sky]').innerText)")
                        wait("Array.from($('skyChoice').options,o=>o.textContent).every(t=>!/[一-鿿]/.test(t))")
                        wait("!/[一-鿿]/.test($('skyControls').textContent + $('reliefLink').textContent)")
                    if lang=='ja':
                        wait("$('modelName-sky').innerText.includes('空の詳細モデル')")
                        wait("$('skyChoice').options[0].textContent.includes('風の神殿')")
                        wait("$('skySolo').textContent.includes('島群を選択')")
                js("$('cancel').click()")
                wait("!$('modal').open")
                js("$('reliefToggle').click()")
                wait("!relief.active&&$('reliefCanvas').hidden&&!dirty")
                js("showSettings('models')")
                wait("$('modelSummary')&&!$('modelSummary').hidden")
                wait("document.querySelector('[data-model=sky] [data-model-action=remove]:enabled')?.offsetHeight>0")
                js("document.querySelector('[data-model=sky] [data-model-action=remove]').click()")
                wait("document.querySelector('[data-model=sky] [data-model-action=clear]:enabled')?.offsetHeight>0")
                assert app.model_library.sky.path.is_file()
                js("document.querySelector('[data-model=sky] [data-model-action=clear]').click()")
                wait("document.querySelector('[data-model=sky] .modelState').innerText==='未生成'")
                assert not app.model_library.sky.path.exists() and source.exists()
                js("$('cancel').click();$('reliefToggle').click()")
                wait("!relief.active&&!relief.busy&&!$('reliefPanel').hidden&&$('skyBuild').offsetHeight>0")
                assert js("!$('reliefBuild').offsetHeight&&!$('depthBuild').offsetHeight&&!$('skySamples').offsetHeight")
                assert not js('issues'),js('issues')
                print('PASS projection, live arrow, layer switching, view recall, languages, removal and fallback')
            except Exception:
                errors.append(traceback.format_exc())
                print(js("[window.issues,document.querySelector('[data-model=sky]')?.innerText,layer,relief.active,relief.busy,relief.buildings]"),flush=True)
            finally:
                win.destroy()
        launch(app,verify,True)
        assert not errors,errors


if __name__=='__main__':
    check()
