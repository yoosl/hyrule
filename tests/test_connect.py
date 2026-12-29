"""Disposable onboarding, QR and browser map tests. LAN sockets stay on loopback."""
import http.client
import json
from pathlib import Path
import sys
import tempfile
import time
import traceback
from urllib.parse import urlsplit

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'src'),str(BASE/'.build/deps')]
from client import launch,wait_js
from service import Atlas,Resources,language_at
from phone import BrowserServer,public_point

def make(res,home):
    app=Atlas(res,home,lambda:(home/'empty',None,''))
    app.phone.interfaces=lambda:['127.0.0.1']
    return app

def run_http(res,tmp):
    # Emulate a system assigning a WebView-restricted port on the first try.
    class RetryServer(BrowserServer):
        attempts=0
        def server_bind(self):
            super().server_bind()
            self.attempts+=1
            if self.attempts==1:self.server_port=1720
    with RetryServer('127.0.0.1',None) as browser:
        assert browser.attempts>=2 and browser.server_port!=1720
    app=make(res,tmp)
    assert app.intro.status()['first']
    assert not app.phone.server
    assert app.command('/intro',{'preview':'auto'})['issue']=='empty'
    for obj in [{'path':'fake','mode':'file'},dict(mode='file',slot='auto',layer='sky',edition='all'),
                dict(mode='auto',slot='other',layer='ground',edition='base')]:
        try:app.command('/intro',obj)
        except ValueError:pass
        else:raise AssertionError('Unexpected setup source')
    app.command('/intro',dict(skip=True))
    assert not make(res,tmp).intro.first
    legacy=tmp/'existing'
    legacy.mkdir()
    (legacy/'language.json').write_text('{"language":"en"}')
    assert not make(res,legacy).intro.first
    try:app.command('/phone',dict(action='start',ip='0.0.0.0'))
    except ValueError:pass
    else:raise AssertionError('Wildcard address accepted')
    share=app.command('/phone',dict(action='start',ip='127.0.0.1'))
    try:
        info=urlsplit(share['url'])
        def fetch(path,token=info.fragment,method='GET',**headers):
            c=http.client.HTTPConnection(info.hostname,info.port,timeout=4)
            c.request(method,path,headers={'X-Hyrule-Key':token,**headers})
            r=c.getresponse()
            data=r.read()
            c.close()
            return r.status,data
        assert share['qr'].startswith('data:image/svg+xml')
        assert info.fragment.encode() not in fetch('/')[1]
        for filename in ('font.css','heading.woff','hyrule.ttf','hyrule-bold.woff','OFL.txt'):
            assert fetch('/fonts/'+filename,'')==(200,(BASE/'src/web'/filename).read_bytes())
        assert fetch('/fonts/../en.json','')[0]==403
        assert fetch('/fonts/../en.json')[0]==404
        assert b'data:image/png;base64,' not in fetch('/map.js','')[1]
        assert fetch('/position','')[0]==403
        assert fetch('/position',Host='not-local')[0]==403
        assert fetch('/position',Origin='https://example.org')[0]==403
        assert fetch('/position',method='POST')[0]==405
        for path in ['/state','/language','/desktop','/intro','/environment','/phone','/select','/prefs','/world','/trail','/guide/NormalArrow.webp']:
            assert fetch(path)[0]==404,path
        assert fetch('/hd/ground/1_1.webp')[0]==200
        assert fetch('/image/tiles/sky/3/0_0.webp')[0]==200
        assert len(json.loads(fetch('/places')[1]))==598
        assert json.loads(fetch('/position')[1])=={'source':'wait','point':None}
        saved=dict(x=300,y=-400,h=8,l='sky',private='not-shared')
        active=('auto',tmp/'unused',{'group':'p0u0'})
        app.current=(active,'secret',saved)
        assert json.loads(fetch('/position')[1])=={'source':'save','point':public_point(saved)}
        app.live.sample=lambda *args:dict(status='live',group='p0u0',point=dict(saved,x=456,yaw=45,slot='unused'))
        app.tracking.options['record']=False
        app.player(background=True)
        assert json.loads(fetch('/position')[1])==dict(source='live',point=dict(x=456,y=-400,h=8,l='sky',yaw=45))
        original=app.command('/environment',None)['options']
        preview=dict(original,kind='thunderRain',minute=1125)
        app.command('/environment',dict(options=preview,preview=True))
        reading=json.loads(fetch('/position')[1])['environment']
        assert reading==dict(source='preview',status='preview',minute=1125,weather='thunderRain')
        app.command('/environment',dict(options=dict(preview,share=False),preview=True))
        assert 'environment' not in json.loads(fetch('/position')[1])
        app.command('/environment',dict(options=original,preview=False))
        app.tracking.options['realtime']=False
        assert json.loads(fetch('/position')[1])==dict(source='save',point=public_point(saved))
        app.current=None
        assert app.command('/phone',dict(action='status'))['connected']
        old=app.phone.server
        new=app.command('/phone',dict(action='refresh'))
        assert new['url']!=share['url'] and not old.active
        port=urlsplit(new['url']).port
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=4)
        c.request('GET','/position',headers={'X-Hyrule-Key':info.fragment})
        assert c.getresponse().status==403
        c.close()
        assert not app.command('/phone',dict(action='stop'))['active']
        assert not app.phone.server
    finally:app.phone.close()
    print('PASS first launch, skip, legacy profile, private snapshot, allowed routes, tiles, refresh and shutdown')

def run_ui(res,tmp):
    app=make(res,tmp)
    errors=[]
    def exercise(win):
        js=win.run_js
        def wait(expr):wait_js(win,expr,24)
        def click(sel):
            code='document.querySelector('+json.dumps(sel)+')'
            wait(code+' && !'+code+'.disabled')
            js(code+'.click()')
        def capture(label):
            if '--screens' not in sys.argv:return
            from System import Action
            from System.IO import FileStream,FileMode
            from Microsoft.Web.WebView2.Core import CoreWebView2CapturePreviewImageFormat as Format
            time.sleep(.35)
            folder=BASE/'.build/screens'
            folder.mkdir(parents=True,exist_ok=True)
            stream=FileStream(str(folder/('hyrule-'+label+'.png')),FileMode.Create)
            try:
                jobs=[]
                win.native.Invoke(Action(lambda:jobs.append(win.native.browser.webview.CoreWebView2.CapturePreviewAsync(Format.Png,stream))))
                assert jobs[0].Wait(7000)
            finally:stream.Dispose()
        try:
            wait("typeof startupGuide!=='undefined' && $('modal').open && $('firstRun')")
            capture('setup')
            click('[data-intro=lang][data-value=ja]')
            wait("$('firstRun').innerText.includes('ハイラルへようこそ')")
            capture('setup-ja')
            click('[data-intro=lang][data-value=en]')
            click('[data-intro=next]')
            click('[data-intro=source][data-value=manual]')
            click('[data-intro=next]')
            wait("$('introBuild')")
            js("$('introBuild').value='save';$('introBuild').dispatchEvent(new Event('change',{bubbles:true}))")
            js("$('introEdition').value='base';$('introEdition').dispatchEvent(new Event('change',{bubbles:true}))")
            click('[data-intro=next]')
            js("$('introLayer').value='sky';$('introLayer').dispatchEvent(new Event('change',{bubbles:true}))")
            click('[data-value=labels]')
            capture('setup-map')
            click('[data-intro=next]')
            wait("!$('modal').open && languageUI.locale==='en' && !tracking.realtime && library==='base' && layer==='sky' && !labels && !isLinked()")
            assert language_at(tmp)=='en'
            restored=make(res,tmp)
            assert restored.intro.status()==dict(first=False,slot='auto',mode='manual',edition='base',layer='sky')
            js("location.reload()")
            wait("typeof viewReady!=='undefined' && viewReady && !$('modal').open && !isLinked() && library==='base' && !labels")
            js("showSettings('save')")
            click('#introAgain')
            click('[data-intro=skip]')
            wait("!$('modal').open")
            js("showSettings('phone')")
            wait("$('phoneOn')")
            assert not app.phone.server
            js("$('language').value='zh-CN';$('language').onchange()")
            click('#phoneOn')
            wait("$('phoneQR')?.naturalWidth>0 && $('phoneURL').value.includes('127.0.0.1')")
            capture('share-test')
            link=js("$('phoneURL').value")
            click('#phoneRotate')
            wait("$('phoneURL').value!=="+json.dumps(link))
            click('#phoneOff')
            wait("$('phoneOn')")
            assert not app.phone.server
            click('#phoneOn')
            wait("$('phoneQR')?.naturalWidth>0")
            sample={'source':'live','point':dict(x=-298.9,y=142.9,l='ground',h=18,yaw=132),
                    'environment':dict(source='live',status='live',minute=1365,weather='clear')}
            app.phone.server.location=lambda:sample
            from System import Action
            from System.Drawing import Size
            def portrait():
                win.native.MinimumSize=Size(320,420)
                win.native.ClientSize=Size(585,1200)
            win.native.Invoke(Action(portrait))
            win.load_url(js("$('phoneURL').value"))
            wait("typeof places!=='undefined' && places.length===598 && player?.x===-298.9 && [...cache.values()].some(v=>v.image)")
            wait("Array.from(document.fonts).filter(f=>f.family.includes('Hyrule Heading') && f.status==='loaded').length===3")
            assert js("mapTypeface.includes('Hyrule Heading') && ctx.font.includes('Hyrule Heading') && getComputedStyle($('lookup')).fontFamily.includes('Hyrule Heading')")
            assert js("location.hash==='' && !document.querySelector('#settingsButton')")
            assert js("document.documentElement.scrollWidth<=innerWidth&&innerWidth<=480"),js('innerWidth')
            assert js("""(()=>{
                const old=canvas.setPointerCapture, before=k
                canvas.setPointerCapture=()=>{}
                const finger=(id,xx)=>({pointerId:id,button:0,clientX:xx,clientY:300,type:'pointerup'})
                canvas.onpointerdown(finger(1,110));canvas.onpointerdown(finger(2,200))
                canvas.onpointermove(finger(2,250));canvas.onpointerup(finger(1,110));canvas.onpointerup(finger(2,250))
                canvas.setPointerCapture=old
                const ok=k>before&&!following&&!goal
                k=before;recenter();return ok
            })()""")
            wait("drawn.length>0 && !$('mobileEnvironment').hidden && $('mobileEnvironment').innerText.includes('22:45')")
            assert js("$('mobileEnvironment').querySelector('svg')!==null")
            capture('mobile')
            # Keep the icon in the default view, draw its name on explicit selection.
            assert js("""(()=>{
                const shrine=places.find(p=>p.names[0]==='塔吉卡兹神庙')
                const name=t(...shrine.names),fill=ctx.fillText,old=[x,y,k,floor,goal,filter]
                const names=[]
                try{
                    x=shrine.x;y=shrine.y;floor=shrine.floor;k=2
                    ctx.fillText=s=>names.push(s)
                    draw()
                    if(!drawn.some(d=>d.p===shrine)||names.includes(name))return false
                    goal=shrine;draw()
                    if(names.filter(s=>s===name).length!==1)return false
                    names.length=0;goal=null;filter='shrine';draw()
                    return names.includes(name)
                }finally{
                    ctx.fillText=fill;[x,y,k,floor,goal,filter]=old;draw()
                }
            })()"""),'Unexpected shrine label visibility on the mobile map'
            click('[data-floor="2"]')
            assert js("floor===2&&!following")
            click('#lookup')
            js("$('query').value='343, -1009';$('query').oninput()")
            click('#matches button')
            assert js("goal.floor===2 && goal.x===343")
            click('#follow')
            wait("following && floor===0 && !$('guide').hidden")
            click('#lookup')
            js("$('query').value='塔吉卡兹';$('query').oninput()")
            click('#matches button')
            click('#follow')
            click('#minus')
            wait("goal.type==='shrine' && !!$('distance').textContent")
            sample['point']=dict(x=190,y=-803,l='ground',h=40,yaw=160)
            wait("x===190 && y===-803 && cache.size>0")
            time.sleep(.7)
            capture('mobile-guide')
            for _ in range(3):
                if js("document.documentElement.lang==='ja'"):break
                click('#lang')
            wait("$('brand').textContent==='ハイラル大陸' && $('goalName').textContent.endsWith('の祠')")
            assert js("document.querySelector('.bar').scrollWidth<=document.querySelector('.bar').clientWidth+1")
            wait("$('mobileEnvironment').innerText.includes('晴れ')")
            capture('mobile-ja')
            sample['environment']=dict(source='held',status='paused',minute=0,weather='snow')
            wait("$('mobileEnvironment').innerText.includes('一時停止') && $('mobileEnvironment').innerText.includes('00:00')")
            sample.pop('environment')
            wait("$('mobileEnvironment').hidden")
            click('#lookup')
            js("$('query').value='監視砦';$('query').oninput()")
            wait("$('matches').innerText.includes('監視砦')")
            click('#close')
            sample.update(source='save',point=dict(x=100,y=100,h=-320,l='depths'))
            wait("source==='save' && floor===2")
            click('#dismiss')
            click('#lang')
            assert js("$('guide').hidden && !goal")
            app.command('/phone',dict(action='stop'))
            wait("(source==='lost'||source==='ended')&&!player")
            print('PASS wizard, persisted preferences, relaunch, QR controls, mobile map, search, movement, layers, connection loss')
        except Exception:
            errors.append(traceback.format_exc())
            try:print(str(js("document.body.innerText"))[:380])
            except Exception:pass
        finally:win.destroy()
    launch(app,exercise,True,show_intro=True)
    if errors:raise AssertionError(errors[0])

if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=BASE/'.build',prefix='companion-') as tmp:
        res=Resources()
        run_http(res,Path(tmp))
        if '--ui' in sys.argv:run_ui(res,Path(tmp)/'new')
