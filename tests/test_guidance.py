"""End-to-end guidance checks in an invisible WebView, using cloned saves only."""
import ctypes
import json
import time
from ctypes import wintypes


def check_guide(app, win, js, wait, click, capture, simulate, original, relocated):
    from System import Action
    from System.Windows.Forms import Application
    from System.Drawing import Bitmap
    from System.Drawing.Imaging import ImageFormat
    from service import ROOT
    from realtime import Unavailable
    def hotkey(i):
        post=ctypes.windll.user32.PostMessageW
        post.argtypes=[wintypes.HWND,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
        assert post(app.desktop.Handle.ToInt64(),0x312,0x3C10+i,0)
    def pose(x,y,h,yaw=0,l='ground'):
        app.live.point=dict(x=x,y=y,h=h,l=l,yaw=yaw,estimated=False)
        wait('motion.point?.x==='+str(x)+' && motion.point.y==='+str(y)+' && motion.point.h==='+str(h)+' && motion.point.l==='+json.dumps(l))
    def snapshot_bar():
        result=[]
        def read():
            strip=next(f for f in Application.OpenForms if f.AccessibleName=='寻宝导航悬浮条')
            result.append((strip.TopMost,strip.ShowInTaskbar,strip.Visible))
            surface=Bitmap(strip.Width,strip.Height)
            strip.DrawToBitmap(surface,strip.ClientRectangle)
            surface.Save(str(ROOT/'.build/screens/guide-strip.png'),ImageFormat.Png)
            surface.Dispose()
        win.native.Invoke(Action(read))
        assert result==[(True,False,True)]
    wait("desk.ready && atlasWorld.loaded && sync.last && !sync.error")
    js("window.guideErrors=[];window.addEventListener('error',e=>guideErrors.push(e.message))")
    assert js("""(()=>{
        const p={x:0,y:0,h:0,l:'ground',yaw:90}
        const points=[[0,50,270],[50,0,0],[0,-50,90],[-50,0,180]]
        return points.every(([x,y,a])=>guideReading(p,{...p,x,y}).angle===a)
         && !guideReading(p,{...p,l:'sky'}).close && !guideReading(p,{...p,h:90}).close
         && guideReading(p,{...p,h:10}).close && guideReading(p,{...p,h:null}).delta===null
         && segmentOffset(p,{x:100,y:0},{x:150,y:0})===50
         && rankStation(p,null,[{...p,x:5,rule:1},{...p,x:10,h:-50,rule:2},{...p,x:30,rule:3}],new Set([2,3])).p.rule===3
    })()""")
    pose(-495,594,34,15)
    js("openItem(byId.get('Armor_020_Upper'))")
    wait("!flight && activeGuide()")
    click('[data-aim=gear]')
    wait("guideRun.target?.via && currentGoal().name && $('guideCard') && guideRun.rows.length>0")
    assert js("guideRun.rows.every(r=>pointStatus(r.p)===false && r.p.l===motion.point.l && r.d<=500)")
    assert js("new Set(guideRun.rows.map(r=>r.key)).size===guideRun.rows.length")
    js("flyTo(-404,660,1.22)")
    wait("!flight && !$('guideHalo').hidden")
    assert js("""(()=>{
        const card=$('guideCard'),a=card.querySelector('[data-aim=rebase]'),b=card.querySelector('[data-aim=stop]')
        const button=el=>el && el.clientHeight>=32 && el.clientWidth>=100 && el.querySelector('svg') &&
          getComputedStyle(el).borderTopStyle!=='none' && el.scrollWidth<=el.clientWidth+1
        return button(a)&&button(b)&&!a.disabled&&a.offsetTop===b.offsetTop&&b.offsetLeft>a.offsetLeft+a.offsetWidth&&
          a.innerText.includes('重算参考线')&&b.innerText.includes('结束导航')&&$('gateStep').offsetTop<a.offsetTop
    })()""")
    # Drive the real bridge with a synthetic, non-visible camera frame.
    app.marker.frame=lambda goal:(1,.2,-.4,0.,'pin',100,16/9,goal['name'])
    assert js("!desk.marker && !desk.beacon")
    click('#navPanel [data-marker]')
    wait("desk.marker && JSON.parse(markerLink.key)?.name===currentGoal().name")
    assert app.desktop.MarkerEnabled and app.marker.goal['x']==js('currentGoal().x')
    # The same player's live fix is still valid while Recomp rotates a save.
    wait("!markerLink.sending && performance.now()-markerLink.time<900")
    assert js("""(()=>{
        const prior=sync.error
        try{sync.error='busy';sendMarker();return !markerLink.sending}
        finally{sync.error=prior}
    })()"""),'saving cleared the active game marker'
    # A stalled local request must not permanently prevent the next renewal.
    js("""window.markerFetch=window.fetch;window.markerAborted=false
     window.fetch=(url,options)=>{
      if(url==='/desktop' && options?.body?.includes('"markerGoal"')){
       window.fetch=markerFetch
       return new Promise((resolve,reject)=>options.signal?.addEventListener('abort',()=>{
        window.markerAborted=true;reject(new Error('simulated delay'))
       }))
      }
      return markerFetch(url,options)
     }
     markerLink.time=-10000;sendMarker()""")
    wait("markerAborted && !markerLink.sending && JSON.parse(markerLink.key)?.name===currentGoal().name")
    assert app.marker.goal['x']==js('currentGoal().x')
    hotkey(0)
    wait('!desk.visible')
    before=js('markerLink.time')
    wait('markerLink.time>'+str(before)+' && !markerLink.sending')
    assert app.marker.goal and not js('desk.beacon')
    hotkey(0)
    wait('desk.visible')
    capture('guide-treasure')
    click('#guidePrefs')
    wait("$('guide-radius') && all('[data-settings]').length===13")
    assert js("guideOptions.autoEnd && guideOptions.arrival===25 && $('guide-arrival').value==='25'")
    capture('guide-arrival')
    # Old files have no autoEnd. Loading must preserve customized values.
    assert js("""(()=>{
        const {autoEnd,...legacy}=guideOptions
        prefs({...legacy,arrival:17,radius:620,filters:['box']},'/guidance')
        const opts=Object.assign(defaultGuideOptions(),prefs(null,'/guidance'))
        return opts.autoEnd && opts.arrival===17 && opts.radius===620 && opts.filters.join()==='box'
    })()""")
    click('#settingsFields [data-tune=autoEnd]')
    js("window.setArrival=v=>{const b=$('guide-arrival');b.value=v;b.dispatchEvent(new Event('change'))};setArrival(12)")
    assert js("!prefs(null,'/guidance').autoEnd && prefs(null,'/guidance').arrival===12")
    for invalid in (0, 4, 101, 10.5):
        js(f"setArrival({invalid})")
        assert js("$('guide-arrival').value==='12' && guideOptions.arrival===12")
    js("setArrival(25)")
    click('#settingsFields [data-tune=radar]')
    js("$('guide-radius').value='850';$('guide-radius').dispatchEvent(new Event('change'))")
    assert js("prefs(null,'/guidance').radius===850 && guideOptions.radar && $('quickRadius').value==='850'")
    wait("$('settingsNotice').hidden")
    assert js("""document.querySelector('#settingsFields [data-marker]').getAttribute('aria-pressed')==='true'""")
    capture('guide-options')
    click('#cancel')
    click('#navPanel [data-scan=box]')
    assert js("!guideOptions.filters.includes('box') && guideRun.rows.every(r=>r.p.t.group!==5)")
    click('#navPanel [data-scan=box]')
    click('[data-strip]')
    wait("desk.beacon && guideRun.barKey.includes('士兵')")
    wait("!guideRun.notice || performance.now()>guideRun.until")
    time.sleep(.4)
    snapshot_bar()
    pose(-253.97,767.08,150)
    assert js("guideRun.target.via")
    pose(-253.97,767.08,27)
    wait("!guideRun.target.via && currentGoal()===selected")
    wait("JSON.parse(markerLink.key)?.name===guideRun.target.name")
    assert app.marker.goal['h']==js('currentGoal().h')
    pose(-267.6,637.02,-36)
    wait("guideRun.arrived")
    time.sleep(1.35)
    assert js("guideRun.target && !guideOptions.autoEnd && guideRun.arrived")
    print("PASS G1–G4/G6/G8/G9 directions, heights, arrival guards, filtered radar, entrance change, warp ranking.")
    click('[data-aim=stop]')
    wait("markerLink.key==='null'")
    assert app.marker.goal is None
    click('#guidePrefs')
    wait("$('guide-arrival')")
    click('#settingsFields [data-tune=autoEnd]')
    js("setArrival(10)")
    assert js("prefs(null,'/guidance').autoEnd && prefs(null,'/guidance').arrival===10")
    click('#cancel')
    # Check horizontal and vertical thresholds before changing the HUD state.
    js("window.beforeArrival=[...found].join();startGuide({l:'ground',x:0,y:0,h:20,title:'测试目的地'})")
    wait("JSON.parse(markerLink.key)?.name==='测试目的地' && motion.markerLive")
    assert js("""(()=>{
        const a={l:'ground',x:6,y:0,h:28}
        return guideReading(a,currentGoal()).close && !guideReading({...a,h:28.01},currentGoal()).close
    })()""")
    for args in ((0,0,20,0,'depths'),(0,0,31),(11,0,20)):
        pose(*args)
        js("guidanceTick()")
        assert js("!!guideRun.target && !guideRun.arrivalFix && !guideRun.arrived")
    pose(6,0,28)
    wait("guideRun.arrivalFix!=null")
    pose(15,0,20)
    wait("!guideRun.arrivalFix && !guideRun.arrived")
    normal_frame=app.marker.frame
    def menu(goal):
        raise Unavailable('interface')
    app.marker.frame=menu
    wait("!motion.markerLive")
    pose(0,0,20)
    time.sleep(1.3)
    assert js("!!guideRun.target && !guideRun.arrivalFix")
    app.live.point=None
    wait("!motion.point && !!guideRun.target")
    app.marker.frame=normal_frame
    pose(12,0,20)
    wait("motion.markerLive && !guideRun.arrived")
    # Clear the marker while minimized, keeping the persisted toggle enabled.
    hotkey(0)
    wait('!desk.visible')
    pose(6,0,28)
    wait("!guideRun.target && markerLink.key==='null' && guideRun.notice.includes('已结束导航')")
    assert js("desk.marker && [...found].join()===beforeArrival && $('compassCard').hidden && $('compactCompass').hidden")
    assert not app.marker.goal and app.desktop.MarkerEnabled
    assert js("""(()=>{guideRun.until=0;guidanceTick();return $('guideCard').textContent.includes('测试目的地')})()""")
    hotkey(0)
    wait('desk.visible')
    js("startGuide({l:'ground',x:6,y:10,title:'无高度图钉'})")
    wait("JSON.parse(markerLink.key)?.name==='无高度图钉' && motion.markerLive")
    assert js("!guideRun.lastArrival")
    wait("!guideRun.target && markerLink.key==='null' && guideRun.notice.includes('已到目标附近')")
    assert app.marker.goal is None
    print("PASS arrival radius, toggle, off-layer, height, brief visits, HUD, lost fixes and background auto-end.")
    click('#navPanel [data-marker]')
    wait("!desk.marker")
    assert not app.desktop.MarkerEnabled
    print("PASS in-game marker toggles, entrance, destination and removal.")
    wait("guideRun.rows.length>1 && $('radarRows').querySelector('button')")
    click('[data-radar]')
    wait("guideRun.target?.context?.at===0")
    js("document.querySelectorAll('.aimSteps button')[1].focus()")
    click('[data-step="1"]')
    wait("guideRun.target.context.at===1")
    assert js("document.activeElement.dataset.step==='1'")
    click('[data-step="-1"]')
    wait("guideRun.target.context.at===0")
    hotkey(4)
    wait("guideRun.target.context.at===1")
    hotkey(3)
    wait("guideRun.target.context.at===0")
    click('[data-aim=stop]')
    click('#navClose')
    click('#back')
    js("startGuide({l:'ground',x:0,y:500,h:20})")
    pose(0,0,20)
    js("window.rebaseButton=document.querySelector('[data-aim=rebase]');rebaseButton.focus()")
    pose(95,0,20)
    assert js("rebaseButton.isConnected && document.activeElement===rebaseButton && !rebaseButton.disabled")
    pose(185,0,20)
    wait("guideRun.off && guideRun.notice.includes('偏离')")
    click('[data-aim=rebase]')
    assert js("!guideRun.off && guideRun.from.x===185")
    hotkey(0)
    wait("!desk.visible")
    pose(50,400,20)
    wait("guideRun.barKey.includes('112 米')")
    hotkey(0)
    wait("desk.visible && desk.beacon")
    click('[data-strip]')
    wait('!desk.beacon')
    click('[data-aim=stop]')
    click('#navClose')
    print("PASS G7/G10/G12 offset, rebase, independent native strip while main window hidden, previous/next hotkeys.")
    js("""navState.stops=wearable.filter(a=>!hasMark(a)&&gearBook[a.id]&&a.points.length)
       .slice(0,3).map(a=>({id:a.id,pt:0})); planRoute(false);setNav('route')""")
    click('[data-aim=route]')
    wait('guideRun.target.route && routeIndex()===0')
    hotkey(4)
    wait("routeIndex()===1")
    hotkey(3)
    wait("routeIndex()===0")
    if js('guideRun.target.via'):
        click('#gateStep')
    destination=js("currentGoal()")
    pose(destination['x'],destination['y'],destination.get('h') or 0,0,destination['l'])
    wait("guideRun.arrived")
    time.sleep(1.25)
    assert js("guideOptions.autoEnd && guideRun.target?.route && routeIndex()===0 && !hasMark(guideRun.target.a)")
    name=js("guideRun.target.a.id")
    key=next(a for a,v in app.assets.lookup['armor'].items() if v==name)
    simulate(relocated(original,(110,324,1050),key),int(time.time())-11200)
    wait("routeIndex()===1 && hasMark(navState.legs[0].a)")
    click('#enterMini')
    wait("desk.mini && $('compactCompass').offsetWidth>0 && $('compactCompass').innerText.includes(guideRun.target.name)")
    wait("$('toast').hidden")
    capture('guide-mini')
    click('#exitMini')
    wait("!desk.mini")
    app.live.point=None
    wait("!motion.point && $('compassCard').innerText.includes('存档')")
    js("setNav('guide')")
    wait("document.querySelector('[data-aim=rebase]')?.disabled && $('aimReason')?.innerText.includes('实时定位')")
    assert js("!document.querySelector('[data-aim=stop]').disabled")
    assert js("!guideErrors.length"),js("guideErrors")
    print("PASS navigation controls, keyboard focus during movement and saved-position feedback.")
    click('[data-aim=stop]')
    js("setNav('');exploreMode(true);inspectPlace(kinds.shrine.rows[0])")
    click('[data-aim=world]')
    assert js("guideRun.target.p===kinds.shrine.rows[0]")
    click('[data-aim=stop]')
    js("setNav('');exploreMode(false);navState.pins.push({l:'ground',x:40,y:0,title:'测量参考',icon:'gem',color:0,note:''});setNav('pins')")
    click('[data-guidepin]')
    assert js("guideRun.target.name==='测量参考'")
    click('[data-aim=stop]')
    js("setNav('')")
    click('#locate')
    js("$('xy').value='-0226, 0148, 0032';$('jump').requestSubmit()")
    wait('custom && !flight')
    click('[data-aim=custom]')
    assert js("guideRun.target.p.h===32 && !guideErrors.length"),js("guideErrors")
    print("PASS world point, pin and coordinate navigation.")
    print("PASS G5 saved inventory advances to next uncollected stop, mini strip, fallback to save position.")
