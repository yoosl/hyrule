"""Run only from test_atlas inside an invisible window with a disposable profile."""
import ctypes
import json
import time
from ctypes import wintypes

def check_desktop(app,win,js,wait,click,capture):
    from System import Action,String
    from System.Windows.Forms import Screen,Form
    from AtlasDesktop import Placement,MapWindow
    from service import ROOT
    from System.Drawing import Rectangle, Size
    assert app.desktop is not None,app.desktop_error
    host=app.desktop
    user=ctypes.windll.user32
    post=user.PostMessageW
    post.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
    def hotkey(i):
        # Post the registered notification only to the test host. Never generate input.
        assert post(host.Handle.ToInt64(),0x312,0x3C10+i,0)
    def state():
        return app.command('/desktop',None)
    def native(f):
        results=[]
        win.native.Invoke(Action(lambda:results.append(f(win.native))))
        return results[0]
    def flags():
        return user.GetWindowLongW(win.native.Handle.ToInt32(),-20)
    def set_value(id,value,evt='change'):
        js("$('"+id+"').value="+json.dumps(str(value))+";$('"+id+"').dispatchEvent(new Event('"+evt+"',{bubbles:true}))")
    def change(key,value):
        result=app.command('/desktop',{'key':key,'value':value})
        assert not result.get('warning'),result
        return result
    def wait_host(key,value):
        for _ in range(60):
            if state()[key]==value:return
            time.sleep(.07)
        raise AssertionError((key,value,state()))
    wait("desk.ready && !flight && atlasWorld.loaded")
    initial=state()
    assert initial['keys']==['7:130','7:131','7:132','7:133','7:134'] and all(initial['bound']),initial
    original=native(lambda f:(f.Left,f.Top,f.Width,f.Height))
    assert native(lambda f:f.Visible and f.Opacity==0)
    assert Placement.Fit(Rectangle(-2160,-600,2160,3840),Size(900,600),
        Placement(Rectangle(100,100,1200,760),Screen.PrimaryScreen,False)).Right<=0
    click('#pinWindow')
    wait("desk.top && desk.pinned")
    assert flags()&8 and native(lambda f:f.TopMost)
    click('#settingsButton')
    wait("settingsOpen() && all('[data-settings]').length===11")
    set_value('settingsQuery','透明','input')
    assert js("all('[data-settings]:not([hidden])').map(b=>b.dataset.settings)")==['window']
    click('[data-settings=window]')
    click('#clearSettingsSearch')
    set_value('range-opacity',72,'input')
    wait("desk.opacity===72 && !rangeJobs.opacity.busy && $('value-opacity').textContent==='72%'")
    assert state()['opacity']==72 and flags()&0x80000
    real=['6:119','6:120','6:121','6:117','6:118']
    def example(name):
        try:
            for i,combo in enumerate(real):
                app.command('/desktop',dict(key='key'+str(i),value=combo))
            if name=='desktop-keys':
                click('[data-settings=keys]')
            capture(name)
        finally:
            for i,combo in enumerate(initial['keys']):
                change('key'+str(i),combo)
    example('desktop-window')
    screens=initial['screens']
    if len(screens)>1:
        target=next(s['id'] for s in screens if s['id']!=initial['screen'])
        set_value('screenPick',target)
        wait('desk.screen==='+json.dumps(target))
        assert native(lambda f:Screen.FromControl(f).DeviceName)==target
        set_value('screenPick',initial['screen'])
        wait('desk.screen==='+json.dumps(initial['screen']))
    click('#centerWindow')
    click('[data-desk=remember]')
    wait("!desk.remember")
    assert json.loads(app.window_file.read_text('utf8'))['normal'] is None
    click('[data-desk=remember]')
    wait("desk.remember")
    click('[data-settings=motion]')
    click('[data-desk=flight]')
    wait("!desk.flight")
    js("flyTo(834,764,1.32)")
    assert js("!flight && cx===834 && cy===764")
    click('[data-desk=wheel]')
    click('[data-desk=inertia]')
    click('[data-desk=smooth]')
    set_value('range-speed',140,'input')
    wait("!motionEnabled('smooth') && !desk.wheel && !desk.inertia && desk.speed===140")
    js("$('map').dispatchEvent(new WheelEvent('wheel',{deltaY:12}))")
    assert js("!glide && k<1.32 && motionTime(140)===100")
    capture('desktop-motion')
    click('#resetMotionPrefs')
    wait("desk.smooth && desk.inertia && desk.flight && desk.wheel && desk.speed===100")
    click('[data-settings=keys]')
    set_value('keyCode0',131)
    click('[data-bind="0"]')
    wait("$('keyNote').textContent.includes('另一项') && desk.keys[0]==='7:130'")
    assert state()['bound'][0]
    set_value('keyMod2',0)
    click('[data-bind="2"]')
    wait("desk.keys[2]==='' && !desk.bound[2]")
    assert app.command('/desktop',{'key':'pass','value':True})['warning']
    assert not state()['pass']
    set_value('keyMod2',7)
    set_value('keyCode2',132)
    click('[data-bind="2"]')
    wait("desk.keys[2]==='7:132' && desk.bound[2]")
    example('desktop-keys')
    click('[data-settings=window]')
    click('[data-desk=pass]')
    assert not state()['pass']
    click('#yesPass')
    wait("desk.pass && !$('modal').open && !$('throughHint').hidden")
    assert flags() & 0x8080020 == 0x8080020,hex(flags())
    hotkey(2)
    wait("!desk.pass")
    assert not flags() & 0x8000020
    print("PASS E1/E2/E4/E5/E6/E8 native flags, shortcut conflict, pass recovery, displays:",len(screens))
    click('#pinWindow')
    wait("!desk.top")
    click('#reset')
    click('#list [data-go=Armor_020_Upper]')
    wait("chosen?.id==='Armor_020_Upper'&&!flight")
    click('#enterMini')
    wait("desk.mini && innerWidth<750 && document.body.classList.contains('miniMode') && !dirty")
    assert js("['side','navStack','tools','layers','miniWrap'].every(id=>$(id).offsetWidth===0) && $('map').offsetHeight===innerHeight")
    assert state()['pinned'] and flags()&8
    wait("!!document.querySelector('.mk.target') && !$('entrancePin').hidden")
    capture('desktop-mini')
    click('#miniSettings')
    wait("settingsOpen() && $('settingsPage').dataset.page==='window'")
    for section in ['window','motion','keys','save','appearance','guidance']:
        click('[data-settings='+section+']')
        assert js("['settingsPage','settingsNav','settingsCenter'].every(id=>$(id).scrollWidth<=$(id).clientWidth+1)"),section
    click('#cancel')
    win.resize(482,366)
    time.sleep(.55)
    change('center',True)
    small=native(lambda f:(f.Left,f.Top,f.Width,f.Height))
    click('#exitMini')
    wait("!desk.mini && innerWidth>750 && chosen?.id==='Armor_020_Upper'")
    assert not state()['pinned']
    full=native(lambda f:(f.Left,f.Top,f.Width,f.Height))
    hotkey(1)
    wait('desk.mini && innerWidth<750')
    assert small==native(lambda f:(f.Left,f.Top,f.Width,f.Height)),(small,state())
    hotkey(1)
    wait('!desk.mini && innerWidth>750')
    assert full==native(lambda f:(f.Left,f.Top,f.Width,f.Height))
    hotkey(0)
    wait_host('visible',False)
    hotkey(0)
    wait_host('visible',True)
    wait("!document.hidden")
    click('#back')
    click('#fit')
    change('tray',True)
    try:
        native(lambda f:f.Close())
        wait_host('visible',False)
        hotkey(0)
        wait_host('visible',True)
    finally:
        change('tray',False)
    change('recover',True)
    wait('!desk.tray && desk.opacity===100 && !desk.mini && !desk.pass && !desk.pinned')
    assert native(lambda f:f.Opacity==0)
    assert native(lambda f:(f.Width,f.Height))==original[2:],(original,full,state())
    saved=json.loads(app.window_file.read_text('utf8'))
    assert saved['normal']['device']==initial['screen'] and saved['compact']['width']==small[2]
    assert not {'mini','pass','visible'}.intersection(saved)
    def reopen(_):
        # Verify actual alpha on a never-shown surface, without making the test map visible.
        second=Form()
        second.MinimumSize=Size(510,380)
        other=None
        try:
            other=MapWindow(second,str(app.window_file),str(ROOT/'data/compass.ico'),str(ROOT/'src/web/hyrule.ttf'),True,Action[String](lambda s:None))
            loaded=json.loads(other.Command('read',''))
            normal=(second.Left,second.Top,second.Width,second.Height)
            other.Command('mini','True')
            tiny=(second.Left,second.Top,second.Width,second.Height)
            MapWindow.SetAppearance(second,False,72,False)
            alpha=ctypes.c_ubyte()
            ok=user.GetLayeredWindowAttributes(second.Handle.ToInt32(),None,ctypes.byref(alpha),None)
            return normal,tiny,loaded['bound'],ok,alpha.value
        finally:
            if other is not None:other.Dispose()
            second.Dispose()
    snap=native(reopen)
    assert snap==(full,small,[False]*5,1,184),(snap,full,small)
    print('PASS saved placements on reopen, actual registered-key contention and 72 percent native window alpha.')
    print('PASS E3/E7 compact controls, separate window bounds, hide, reveal and close to tray.')
