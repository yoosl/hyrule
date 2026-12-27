"""Isolated desktop WebView test. Only synthetic player progress is shown."""
from pathlib import Path
import sys
import tempfile
import time
import traceback
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'.build/deps')]
from service import Atlas, Resources
from client import launch, wait_js


def test():
    with tempfile.TemporaryDirectory(dir=ROOT/'.build') as name:
        home=Path(name)
        app=Atlas(Resources(),home,lambda:(home/'empty',None,'test'))
        results=[]
        def run(win):
            js=win.run_js
            def wait(expr):
                wait_js(win,expr,15)

            def shot(label):
                if '--screens' not in sys.argv:
                    return
                from System import Action
                from System.IO import FileStream,FileMode
                from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
                time.sleep(.4)
                folder=ROOT/'.build/screens'
                folder.mkdir(exist_ok=True)
                stream=FileStream(str(folder/('journal-'+label+'.png')),FileMode.Create)
                jobs=[]
                try:
                    def take():
                        jobs.append(win.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,stream))
                    win.native.Invoke(Action(take))
                    assert jobs[0].Wait(7000)
                finally:
                    stream.Dispose()

            try:
                wait("viewReady && atlasWorld.loaded && desk.ready")
                js("sync.mode='manual';$('questOpen').click()")
                wait("all('.qRow').length===253")
                js("""window.testState={active:{group:'demo',id:'demo'},quests:{GetCamera:2,LookingForLightSpot:3,
                    HyruleCastleIncident:7,IceMaking:1,FindWithSensors:0},inventory:{stock:{'金苹果':2}},
                    owned:[],opened:[],world:[],unknown:[],warps:[]};worldState(testState)
                    journal.returnTo('GetCamera')""")
                wait("document.querySelector('.qNow')?.dataset.index==='2' && all('.qLink').length>0")
                if '--native' in sys.argv:
                    wait("document.querySelector('.qNow p').textContent.length>16")
                shot('quest')
                js("document.querySelector('[data-qlink=HyruleCastleIncident]').click()")
                wait("document.querySelector('.qHead h3').textContent.includes('海拉鲁城堡')")
                js("document.querySelector('[data-qprev]').click();document.querySelector('.qNow .qDest').click()")
                wait("!$('modal').open && currentGoal()?.step===2 && document.querySelector('.qMarker')")
                js("stepGuide(1)")
                wait("currentGoal()?.step===3 && layer===currentGoal().l && document.querySelector('.qMarker')")
                js("document.querySelector('.qMarker').click()")
                wait("$('modal').open && document.querySelector('.qNow')?.dataset.index==='2'")
                js("testState.quests.GetCamera=4;worldState(testState)")
                wait("document.querySelector('.qHead .qs2')")
                js("worldState(null)")
                wait("!currentGoal() && document.querySelector('.qHead .qs3')")
                js("""worldState(testState);journal.returnTo('Korok_CarryToShrine')""")
                wait("document.querySelector('[data-qmat]')?.textContent.includes('2')")
                js("document.querySelector('[data-qmat]').click()")
                wait("currentGoal() && !$('modal').open")
                js("stopGuide();journal.returnTo('IceMaking');document.querySelector('[data-qlink]').click()")
                wait("document.querySelector('.qDiagram') && all('.qGuide li').length>=3")
                shot('blessing')
                js("""$('modal').close();exploreMode(true);inspectPlace(kinds.shrine.rows[0]);$('shrineWalkthrough').click()""")
                wait("document.querySelector('.qDiagram') && all('.qRow').length===152")
                shot('shrine')
                js("testState.world=[kinds.shrine.rows[0].rule];worldState(testState)")
                wait("document.querySelector('.qHead .qs2')")
                js("testState.world=[];testState.unknown=[kinds.shrine.rows[0].rule];worldState(testState)")
                wait("document.querySelector('.qHead .qs3')")
                js("testState.unknown=[];worldState(testState)")
                wait("document.querySelector('.qHead .qs0')")
                for locale in ('en','ja','zh-CN'):
                    js(f"""languageUI.use('{locale}');journal.returnTo('GetCamera')""")
                    wait("document.querySelector('.qHead h3').textContent.length>1")
                    js("""$('qSearch').value='Josha';$('qSearch').dispatchEvent(new Event('input'))""")
                    wait("all('.qRow').length>=1 && all('.qRow').length<253")
                    js("""$('qSearch').value='';$('qSearch').dispatchEvent(new Event('input'));$('qType').value='2';$('qType').dispatchEvent(new Event('change'))""")
                    wait("all('.qRow').length===31")
                    js("""document.querySelector('[data-qfilter="1"]').click()""")
                    wait("all('.qRow').length===1")
                    assert js("!all('#qDetail,#qList,#views,.qTabs').some(e=>e.scrollWidth>e.clientWidth+2)")
                results.append('ok')
            except Exception:
                results.append(traceback.format_exc())
                print(js("""[document.querySelector('.qHead')?.innerText,all('.qRow').length,currentGoal()?.name,
                    document.querySelector('.qNow p')?.innerText?.slice(0,42),$('modal').open,layer]"""))
            finally:
                win.destroy()
        if '--offline' in sys.argv:
            with patch('quests.local_log',return_value={}):
                launch(app,run,True)
        else:
            launch(app,run,True)
        assert results==['ok'],results
        print('PASS journal, step progression, route controls, material, quest links, shrine diagrams, locales')


if __name__=='__main__':
    test()
