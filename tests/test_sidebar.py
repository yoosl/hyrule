"""Desktop sidebar layout and persistence, using a disposable profile."""
from pathlib import Path
import json,sys,tempfile,time,traceback
BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'src'),str(BASE/'.build/deps')]
from client import launch,wait_js
from service import Atlas,Resources,VERSION
from updates import Updates

def check():
 with tempfile.TemporaryDirectory(dir=BASE/'.build',prefix='sidebar-') as f:
    home=Path(f)
    app=Atlas(Resources(),home,lambda:(home/'empty',None,''))
    app.updates=Updates(BASE/'.build/out',home,BASE/'.build/out',VERSION)
    def stored():return app.command('/sidebar',None)
    default=dict(width=None,hidden=False)
    assert stored()==default
    for bad in ([],{},dict(width=661,hidden=False),dict(width=True,hidden=False),
                dict(width=329,hidden=True),dict(width=500,hidden=1),dict(default,extra=True)):
        try:app.command('/sidebar',bad)
        except ValueError:continue
        raise AssertionError(bad)
    app.sidebar.write_text('{bad','utf8')
    assert stored()==default
    result=[]
    def run(win):
        from System import Action
        from System.Drawing import Size
        js=win.run_js
        def wait(expr):wait_js(win,expr,15)
        def click(id):js("$('"+id+"').click()")
        def key(id,key,ctrl=False):
            js("$('"+id+"').dispatchEvent(new KeyboardEvent('keydown',{bubbles:true,key:'"+key+"',ctrlKey:"+json.dumps(ctrl)+"}))")
        def capture(name):
            if '--screens' not in sys.argv:return
            from System.IO import FileStream,FileMode
            from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
            time.sleep(.45)
            folder=BASE/'.build/screens'
            folder.mkdir(parents=True,exist_ok=True)
            stream=FileStream(str(folder/('hyrule-sidebar-'+name+'.png')),FileMode.Create)
            jobs=[]
            def take():jobs.append(win.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,stream))
            win.native.Invoke(Action(take))
            assert jobs[0].Wait(7000)
            stream.Dispose()
        def layout(width):
            wait(f"$('side').offsetWidth==={width} && $('map').clientWidth===w && Math.abs(innerWidth-w-{width})<=1")
            assert js("""(()=>{
                const b=$('sidebarToggle').getBoundingClientRect(),s=$('side').offsetWidth
                return b.width>0 && Math.abs(b.left-s)<1 && $('sidebarToggle').getAttribute('aria-expanded')===String(s>0)
                && $('sidebarResize').hidden===!s && document.elementFromPoint(b.left+10,b.top+15).closest('button')===$('sidebarToggle')
            })()""")
        def reload():
            js("window.beforeReload=true;location.reload()")
            wait("!window.beforeReload && typeof viewReady!=='undefined' && viewReady && desk.ready && atlasWorld.loaded")
        try:
            wait("viewReady && desk.ready && atlasWorld.loaded && document.querySelector('.mk')")
            assert js("$('syncBar').getBoundingClientRect().top>=$('side').querySelector('header').getBoundingClientRect().bottom+4")
            oldsize=win.native.ClientSize
            js_dpi=js('devicePixelRatio')
            print('Initial viewport',js("[innerWidth,innerHeight,devicePixelRatio,w,$('side').offsetWidth]"))
            start=js("$('side').offsetWidth")
            layout(start)
            assert js("document.elementFromPoint($('side').offsetWidth+4,80)===$('sidebarResize')")
            # Synthetic events have no physical pointer to capture in WebView2.
            js("""window.sendSplit=(name,x)=>$('sidebarResize').dispatchEvent(new PointerEvent('pointer'+name,{pointerId:5,clientX:x,button:0,bubbles:true}));
                  $('sidebarResize').setPointerCapture=()=>{}
                  window.initialSplit=$('side').offsetWidth
                  sendSplit('down',initialSplit);sendSplit('move',500)""")
            layout(500)
            assert stored()==default
            js("sendSplit('cancel',500)")
            layout(start)
            js("sendSplit('down',initialSplit);sendSplit('move',500);sendSplit('up',500)")
            layout(500)
            assert stored()==dict(width=500,hidden=False)
            js("document.querySelector('#catalogModes [data-mode=grid]').click()")
            wait("document.querySelector('.gearCard img')?.naturalWidth>0")
            layout(500)
            capture('wide')
            click('sidebarToggle')
            layout(0)
            capture('hidden')
            click('sidebarToggle')
            layout(500)
            js("forceFit=false;cx=132;cy=412;k=.2;paint()")
            click('sidebarToggle')
            layout(0)
            assert js("cx===132 && cy===412 && k===.2")
            assert stored()==dict(width=500,hidden=True)
            reload()
            layout(0)
            key('terrain','b',True)
            layout(500)
            key('search','b',True)
            layout(500)
            key('sidebarResize','ArrowLeft')
            layout(490)
            key('sidebarResize','Home')
            layout(330)
            for lang in ['zh-CN','en','ja']:
                js("languageUI.use('"+lang+"')")
                wait("document.documentElement.lang==='"+lang+"'")
                time.sleep(.15)
                overflow=js("""['side','views','list','syncBar','catalogModes'].map(id=>$(id)).concat(
                        ['header','.brand','.tally','.filters'].map(s=>document.querySelector(s)))
                        .filter(n=>n.scrollWidth>n.clientWidth+1).map(n=>[n.id||n.className,n.scrollWidth,n.clientWidth])""")
                assert not overflow,(lang,overflow)
                assert js("$('help').getBoundingClientRect().right<=$('side').getBoundingClientRect().right")
                if lang=='ja':capture('narrow-ja')
            js("languageUI.use('zh-CN')")
            key('sidebarResize','End')
            layout(660)
            win.native.Invoke(Action(lambda:setattr(win.native,'ClientSize',Size(round(920*js_dpi),oldsize.Height))))
            wait("innerWidth<950 && innerWidth>890 && w===450")
            assert stored()['width']==660
            capture('map-min')
            win.native.Invoke(Action(lambda:setattr(win.native,'ClientSize',Size(round(1130*js_dpi),oldsize.Height))))
            wait("innerWidth>1120 && innerWidth<1140")
            for lang in ['en','ja','zh-CN']:
                js("languageUI.use('"+lang+"')")
                time.sleep(.12)
                collision=js("""(()=>{
                  const grid=$('side').parentNode,before=grid.style.cssText,hits={}
                  const ids=['mapActions','layers','playerDock','navBar','north','tools','sidebarToggle','legend','readout']
                  for(let width=470;width<=800;width+=10){
                    grid.style.setProperty('--sidebar-width',(innerWidth-width)+'px')
                    const boxes=ids.map(id=>$(id).getBoundingClientRect())
                    boxes.forEach((a,i)=>boxes.slice(0,i).forEach((b,j)=>{
                     if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>2&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>2){
                      const key=ids[i]+'-'+ids[j]
                      hits[key]??=[width,width];hits[key][1]=width
                     }
                    }))
                  }
                  grid.style.cssText=before
                  return hits
                })()""")
                assert not collision,(lang,collision)
            win.native.Invoke(Action(lambda:setattr(win.native,'ClientSize',Size(round(760*js_dpi),oldsize.Height))))
            wait("mobile() && !$('sidebarToggle').offsetWidth && $('side').offsetHeight>0")
            click('hideList')
            wait("!$('side').offsetWidth && $('showList').offsetWidth")
            click('showList')
            win.native.Invoke(Action(lambda:setattr(win.native,'ClientSize',oldsize)))
            layout(660)
            js("$('sidebarResize').dispatchEvent(new MouseEvent('dblclick'))")
            assert stored()==default
            js("document.querySelector('#catalogModes [data-mode=list]').click()")
            layout(start)
            click('sidebarToggle')
            key('terrain','/')
            layout(start)
            assert js("document.activeElement===$('search')")
            click('sidebarToggle')
            js("openItem(byId.get('Armor_020_Upper'))")
            layout(start)
            assert js("!$('record').hidden && $('back').offsetWidth>0")
            js("back(true);showSettings('appearance')")
            wait("$('sidebarVisible')?.offsetWidth>0")
            js("$('sidebarWidth').value=460;$('sidebarWidth').dispatchEvent(new Event('input'));$('sidebarWidth').dispatchEvent(new Event('change'))")
            assert stored()==dict(width=460,hidden=False)
            click('sidebarVisible')
            assert js("$('sidebarWidth').disabled && $('sidebarVisible').getAttribute('aria-pressed')==='false'")
            click('sidebarVisible')
            js("$('settingsPage').scrollTop=$('settingsPage').scrollHeight")
            capture('settings')
            click('sidebarAuto')
            assert js("w===$('map').clientWidth"),'Canvas width still reflects the manual split'
            assert stored()==default
            click('cancel')
            layout(start)
            click('sidebarToggle')
            js("desktopChange('mini',true)")
            wait("desk.mini && !$('sidebarToggle').offsetWidth && !$('side').offsetWidth")
            click('exitMini')
            wait("!desk.mini && innerWidth>1000")
            layout(0)
            click('sidebarToggle')
            layout(start)
            result.append('ok')
        except Exception:
            print('Layout at failure',js("[innerWidth,w,$('side').offsetWidth,$('sidebarToggle').getBoundingClientRect().left,$('side').className]"))
            result.append(traceback.format_exc())
        finally:win.destroy()
    launch(app,run,True)
    assert result==['ok'],result
    print('PASS sidebar drag, cancel, hide, reload, keys, locales, automatic layout, drawer, settings, details and mini mode')
if __name__=='__main__':check()
