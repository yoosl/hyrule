"""Player overlays, simulated scene changes and phone sharing with an isolated profile."""
from pathlib import Path
import sys
import tempfile
import time
import traceback

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'src'),str(BASE/'.build/deps'),str(BASE/'tests')]
from client import launch,wait_js
from service import Atlas,Resources,VERSION
from updates import Updates
from test_world_level import slot,values
from test_relief import test_grid


def capture(win,name):
    if '--screens' not in sys.argv:return
    from System import Action
    from System.IO import FileStream,FileMode
    from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
    directory=BASE/'.build/player-171'
    directory.mkdir(exist_ok=True)
    time.sleep(.65)
    stream=FileStream(str(directory/(name+'.png')),FileMode.Create)
    jobs=[]
    try:
        win.native.Invoke(Action(lambda:jobs.append(win.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,stream))))
        assert jobs[0].Wait(7000)
    finally:
        stream.Dispose()


def check():
    with tempfile.TemporaryDirectory(dir=BASE/'.build',prefix='player-map-') as tmp:
        home=Path(tmp)
        player=home/'profile'/'player-1'/'save'/('0'*16)
        slot(player/'slot_01',values(),10)
        assets=Resources()
        if '--game' not in sys.argv:assets.surface.data=test_grid()
        app=Atlas(assets,home,lambda:(home/'profile',None,''))
        app.updates=Updates(BASE/'.build/out',home,BASE/'.build/out',VERSION)
        app.updates.change(automatic=False)
        app.command('/tracking',dict(follow=True,autoLayer=True,popup=False,realtime=True,record=True))
        p=dict(x=917.98,y=-260.4,h=34,l='ground',yaw=65,estimated=False)
        reading=dict(status='live',point=p)
        app.live.sample=lambda last,*_:dict(reading,group=last[2]['group'])
        errors=[]
        def verify(win):
            nonlocal reading
            js=win.run_js
            def wait(expr):wait_js(win,expr,20)
            def orient(yaw,pitch):
                js(f"""$('reliefTune').click();$('reliefYaw').value={yaw};$('reliefYaw').oninput()
                     $('reliefPitch').value={pitch};$('reliefPitch').oninput();relief.showPanel(false)""")
                wait(f'relief.pitch==={pitch} && relief.yaw==={yaw} && !dirty')
            try:
                wait('viewReady && desk.ready && atlasWorld.loaded')
                js("""window.issues=[];addEventListener('error',e=>issues.push(e.message))
                   connect();exploreMode(true);atlasWorld.enabled=new Set(['tower','shrine']);worldRefresh(true)""")
                wait("motion.point && !flight && cx===917.98 && !$('playerDot').hidden")
                assert js("!$('playerArrow').offsetWidth && $('playerDot').querySelector('svg').getBoundingClientRect().width>0")
                js("$('reliefToggle').click()")
                wait("relief.active && $('playerArrow').offsetWidth>0 && !dirty")
                js("flyTo(cx,cy,3.8,false,true)")
                wait("!flight && !dirty")
                orient(24,43)
                wait("!relief.busy && !dirty")
                assert js("""(()=>{
                   const [x,y]=screen(activePoint()),r=$('playerArrow').getBoundingClientRect(),m=$('map').getBoundingClientRect()
                   return Math.hypot(x+m.left-r.left-40,y+m.top-r.top-50)<1 && !$('playerDot').querySelector('svg').getClientRects().length
                    && $('playerDot').style.getPropertyValue('--yaw')==='41deg'
                })()""")
                capture(win,'player-3d')
                js("window.firstArrow=$('playerArrow').toDataURL()")
                orient(65,12)
                assert js("$('playerArrow').toDataURL()!==firstArrow")
                capture(win,'player-low')
                orient(-25,90)
                assert js("$('playerDot').style.getPropertyValue('--yaw')==='90deg'")
                orient(24,43)
                # A small step across north must not spin the marker around or
                # leave the camera at the previous fix for another frame.
                reading=dict(status='live',point=dict(p,x=918.25,yaw=355))
                wait("!motion.pending && cx===918.25 && motion.view?.yaw===355")
                reading=dict(status='live',point=dict(p,x=918.75,yaw=5))
                wait("motion.point?.x===918.75 && !motion.pending")
                assert js("""(()=>{
                    const mid=playerView((motion.start+motion.end)/2)
                    if(motionEnabled('smooth') &&
                       (Math.abs(mid.x-918.5)>.001||Math.abs(mid.yaw-360)>.001))return false
                    return motion.end-motion.lastAt<50 && motion.point.x===cx &&
                     motion.view===motion.point && playerView(motion.end+500)===motion.point
                })()""")
                wait("!$('reliefCanvas').style.transform && !dirty")
                assert js("""(()=>{
                    const r=$('reliefCanvas').getBoundingClientRect(),m=cv.getBoundingClientRect()
                    return r.left<=m.left && r.right>=m.right && r.top<=m.top && r.bottom>=m.bottom
                })()""")
                reading=dict(status='live',point=p)
                wait("!motion.pending && cx===917.98 && motion.view.yaw===65")
                reading=dict(status='loading')
                wait("motion.status==='transition' && !motion.point && activePoint().x===917.98")
                entry={k:v for k,v in p.items() if k!='yaw'}
                reading=dict(status='shrine',room='Dungeon022',shrineName='兹卡罗克神庙',entrance=dict(entry,entrance=True))
                wait("motion.status==='shrine' && $('locationStrip').innerText.includes('兹卡罗克神庙')")
                assert js("""!motion.point && !$('playerDot').hidden && !$('playerArrow').offsetWidth
                     && $('playerDot').querySelector('b').offsetWidth && guidePlayer()===activePoint()
                     && activePoint().entrance && activePoint().yaw==null""")
                capture(win,'player-shrine')
                for lang in ('en','ja','zh-CN'):
                    js("languageUI.use('"+lang+"')")
                    wait("""$('playerDot').querySelector('b').textContent===languageUI.text('神庙中') &&
                      $('locationStrip').innerText.includes(languageUI.text('兹卡罗克神庙')) &&
                      $('locationStrip').innerText.includes('0918')""")
                fix=app.phone_location()
                assert fix['source']=='shrine' and fix['point']['x']==entry['x'] and 'shrineName' not in fix
                slot(player/'slot_02',values(),0)
                wait("sync.last.id.endsWith('s02') && !sync.busy && !flight")
                assert js("activePoint().x===917.98 && cx===917.98 && cy===-260.4 && !motion.point")
                assert app.phone_location()['source']=='shrine'
                assert js("""(()=>{
                    motion.lastAt=performance.now()-60000
                    receiveSignal({status:'loading'})
                    return motion.status==='shrine' && activePoint().x===917.98 && !motion.point
                })()""")
                js("pauseFollow();flyTo(cx+20,cy,1.5)")
                wait("!flight && motion.paused")
                reading=dict(status='live',point=dict(p,x=915.08,y=-249.34,yaw=346))
                wait("motion.point?.yaw===346 && motion.view.y===-249.34 && $('playerArrow').offsetWidth>0")
                assert js("cx!==915.08 && !$('playerDot').querySelector('b').offsetWidth && $('locationStrip').innerText.includes('346°')")
                js("$('playerLocate').click()")
                wait("!motion.paused && !flight && cx===915.08 && cy===-249.34")
                js("$('reliefToggle').click()")
                wait("!relief.active && !$('playerArrow').offsetWidth && $('playerDot').style.getPropertyValue('--yaw')==='346deg'")
                reading=dict(status='shrine',room='Dungeon022',shrineName='兹卡罗克神庙',entrance=dict(entry,entrance=True))
                wait("motion.held && !flight && $('playerDot').classList.contains('shrine')")
                js("setTracking('realtime')")
                wait("motion.status==='off' && !motion.held && $('locationStrip').hidden")
                assert not js("issues"),js("issues")
                print('PASS live 2D, terrain projection, camera, shrine, mobile, changing saves, pause, exit and disable.',flush=True)
            except Exception:
                errors.append(traceback.format_exc())
                print(js("""[motion.status,motion.point,activePoint(),sync.last?.id,cx,cy,layer,relief.active,
                    relief.yaw,relief.pitch,$('playerDot').className,window.issues]"""),flush=True)
            finally:
                win.destroy()
        launch(app,verify,True)
        assert not errors,errors


if __name__=='__main__':
    check()
