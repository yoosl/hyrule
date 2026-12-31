"""Windows WebView2 host. Run with --check for an isolated, read-only smoke test."""
import base64, ctypes
from ctypes import wintypes
import json, os, re, sys, tempfile, threading, time, traceback
from pathlib import Path
from atlas_data import DataError
from update_sources import OFFICIAL_FEED
from updates import verify as verify_release, atomic as write_atomic
from atlas_data import manifest_version
from service import Atlas, Resources, Server, ROOT, HOME, TITLE, VERSION, DISPLAY_NAMES, window_title, language_assets, language_at

USER=Path(os.environ.get('LOCALAPPDATA',Path.home()/'AppData/Local'))/'王国之泪实时地图'

def client_size():
    user=ctypes.windll.user32
    user.SetProcessDPIAware()
    dpi=user.GetDpiForSystem() if hasattr(user,'GetDpiForSystem') else 96
    area=wintypes.RECT()
    if user.SystemParametersInfoW(48,0,ctypes.byref(area),0):
        w,h=(area.right-area.left)*96//dpi,(area.bottom-area.top)*96//dpi
        return max(640,min(1480,w-50)),max(510,min(935,h-45))
    return 1200,800

def pick(win,mode,folder,home=USER):
    lang=language_at(home)
    en,ja=lang=='en',lang=='ja'
    import webview
    from System import Action
    result=[]
    if folder.is_file():
        folder=folder.parent
    if not folder.is_dir():
        folder=Path.home()
    def invoke():
        if mode in ('folder','portable'):
            chosen=win.create_file_dialog(webview.FileDialog.FOLDER,directory=str(folder))
        elif mode=='voices':
            chosen=win.create_file_dialog(webview.FileDialog.OPEN,directory=str(folder),
                       file_types=('音声と字幕 (*.zip)' if ja else 'Voice and subtitle packs (*.zip)' if en else '语音与字幕包 (*.zip)',))
        elif mode=='zip':
            chosen=win.create_file_dialog(webview.FileDialog.OPEN,directory=str(folder),
                                          file_types=('マップ配布パッケージ (*.zip)' if ja else 'Map archive (*.zip)' if en else '地图发行包 (*.zip)',))
        elif mode=='file':
            chosen=win.create_file_dialog(webview.FileDialog.OPEN,directory=str(folder),
                                          file_types=('セーブデータ (*.sav)' if ja else 'Game save (*.sav)' if en else '王国之泪存档 (*.sav)',))
        elif mode=='single':
            chosen=win.create_file_dialog(webview.FileDialog.SAVE,directory=str(folder),
                            save_filename='hyrule.exe',file_types=('hyrule (*.exe)',))
        elif mode=='export':
            chosen=win.create_file_dialog(webview.FileDialog.SAVE,directory=str(folder),
                            save_filename='hyrule-progress.json' if en or ja else 'hyrule-收集进度.json',
                            file_types=('マップのバックアップ (*.json)' if ja else 'Map backup (*.json)' if en else '地图备份 (*.json)',))
        else:
            return
        if chosen:
            result.append(Path(chosen[0] if isinstance(chosen,(tuple,list)) else chosen))
    win.native.Invoke(Action(invoke))
    return result[0] if result else None

def window_library():
    if getattr(sys,'frozen',False):
        return ROOT/'src/AtlasWindow.dll'
    sys.path.insert(0,str(ROOT/'tools'))
    from compile_window import compile_window
    return compile_window(ROOT)

def attach_desktop(app,win,dll,hidden):
    import clr
    from System import Action,String
    clr.AddReference(str(dll))
    from AtlasDesktop import MapWindow
    def announce(message):
        try:
            core=win.native.browser.webview.CoreWebView2
            if core is not None:
                core.PostWebMessageAsString(message if message.startswith('atlas-') else 'atlas-window:'+message)
        except Exception:
            # The page also requests an initial snapshot after navigation.
            pass
    app.desktop=MapWindow(win.native,str(app.window_file),str(ROOT/'data/compass.ico'),
                          str(ROOT/'src/web/hyrule.ttf'),hidden,Action[String](announce))
    lang=language_at(app.home)
    app.desktop.SetLanguage(lang,DISPLAY_NAMES[lang],VERSION)
    app.desktop.SetVoiceEnabled(bool(app.voices.enabled))
    app.updates.exit=app.desktop.ExitForUpdate
    # Load the three small in-memory views once, never in the live sample path.
    from map_icons import local_portraits
    for key,(size,pixels) in local_portraits(HOME).items():
        app.desktop.SetVoicePortrait(key,size,base64.b64encode(pixels).decode('ascii'))

def launch(app,verify=None,hidden=False,show_intro=None):
    import webview
    dll=window_library()
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID('hyrule.Desktop')
    app.intro.visible=not hidden if show_intro is None else show_intro
    with Server(app) as server:
        worker=threading.Thread(target=server.serve_forever,args=(.25,),daemon=True)
        worker.start()
        try:
            width,height=client_size()
            win=webview.create_window(window_title(language_at(app.home)),server.url,width=width,height=height,
                     min_size=(min(width,750),min(height,550)),hidden=hidden,
                     background_color='#102322',text_select=True)
            app.choose=lambda action,folder:pick(win,action,folder,app.home)
            app.updates.pick=lambda mode:pick(win,mode,Path.home()/'Desktop' if mode in ('single','portable') else HOME/'发行包' if mode=='zip' and (HOME/'发行包').is_dir() else HOME,app.home)
            def prepare_window():
                try:
                    attach_desktop(app,win,dll,hidden)
                except Exception:
                    app.desktop_error=traceback.format_exc()
            win.events.before_show+=prepare_window
            def run_test():
                # Hidden WebView2 windows pause requestAnimationFrame. Let the
                # compositor paint the test window without showing it to the user.
                if hidden:
                    from System import Action
                    def enable_frames():
                        win.native.Opacity=0.0
                        win.native.ShowInTaskbar=False
                        win.native.Show()
                    try:
                        win.run_js('document.readyState')
                        win.native.Invoke(Action(enable_frames))
                    except Exception:
                        win.destroy()
                        raise
                verify(win)
            webview.start(func=run_test if verify else None,gui='edgechromium',
                          icon=str(ROOT/'data'/'compass.ico'),private_mode=True)
        finally:
            server.shutdown()
            worker.join(2)
            app.marker.close()
            app.live.close()

def wait_js(win,expression,seconds=16):
    until=time.monotonic()+seconds
    while time.monotonic()<until:
        if win.run_js('Boolean('+expression+')'):
            return
        time.sleep(.13)
    raise TimeoutError(expression+' / '+str(win.run_js("document.body?.innerText.slice(0,180)")))

def smoke(app):
    # Never change the user's terrain cache as a side effect of --check.
    from depths import Depths
    app.depths = Depths(HOME, app.home/'check-cache')
    app.underworld.depths = app.depths
    status=dict(version=VERSION,ok=False,shared=app.assets.shared,resources=app.assets.manifest)
    def verify(win):
        try:
            wait_js(win,'document.querySelector(".mk") && document.querySelector("#syncTitle")?.textContent!=="正在读取存档"')
            wait_js(win,'typeof sync!=="undefined" && (sync.last || (sync.error && sync.error!=="checking"))')
            wait_js(win,"[...tileCache.values()].some(i=>i.complete&&i.naturalWidth>0) && [...document.querySelectorAll('.thumb img')].some(i=>i.naturalWidth>0)")
            status['title']=win.run_js("document.title")
            status['landmarks']=win.run_js("land.length")
            wait_js(win,"all('.mk .mapGlyph').some(img=>img.complete && img.naturalWidth>0)")
            status['nativeIcons']=win.run_js("MapSymbols.nativeCount")
            if app.desktop_error:
                raise RuntimeError(app.desktop_error)
            wait_js(win,"desk.ready && desk.screens.length>0")
            status['displays']=win.run_js("desk.screens.map(x=>x.label)")
            status['testHotkeys']=win.run_js("desk.bound.filter(Boolean).length")
            win.run_js("$('pinWindow').click()")
            wait_js(win,"desk.pinned && desk.top")
            win.run_js("$('pinWindow').click()")
            wait_js(win,"!desk.pinned && !desk.top")
            wait_js(win,"viewReady && !navState.planError && navState.stations.length===287 && all('#navBar [data-nav]').length===4")
            status['stations']=win.run_js("navState.stations.length")
            status['unlocked']=win.run_js("navState.unlocked.size")
            win.run_js("setNav('measure');addMeasure({x:0,y:0,l:layer});addMeasure({x:300,y:400,l:layer})")
            wait_js(win,"measureLength()===500 && all('.measureNode').length===2")
            win.run_js("$('measureClear').click();$('navClose').click()")
            win.run_js("document.querySelector('[data-mode=grid]').click()")
            wait_js(win,"all('#list .gearCard').length===312")
            win.run_js("document.querySelector('[data-mode=sets]').click()")
            wait_js(win,"all('#list .gearCard').length===312 && all('#list .outfit').length>90")
            status['outfits']=win.run_js("all('#list .outfit').length")
            status['guides']=win.run_js("Object.values(gearBook).filter(x=>x.guide).length")
            win.run_js("document.querySelector('#list [data-go=Armor_020_Upper]').click()")
            wait_js(win,"!flight && activeGuide()?.entries.length===3 && !$('entrancePin').hidden")
            win.run_js("document.querySelector('[data-aim=gear]').click()")
            wait_js(win,"guideRun.target?.a===chosen && !!$('guideCard') && !!$('radarRows')")
            win.run_js("document.querySelector('#navPanel [data-marker]').click()")
            wait_js(win,"desk.marker && !desk.beacon && document.querySelector('[data-marker]').getAttribute('aria-pressed')==='true'")
            status['marker']=bool(app.desktop.MarkerEnabled)
            win.run_js("document.querySelector('#navPanel [data-marker]').click()")
            wait_js(win,"!desk.marker")
            status['guidance']=win.run_js("[guideRun.target.name,guideOptions.arrival,guideOptions.radius,Object.keys(radarTypes).length]")
            win.run_js("document.querySelector('[data-strip]').click()")
            wait_js(win,"desk.beacon && !!guideRun.barKey")
            status['strip']=True
            win.run_js("document.querySelector('[data-strip]').click()")
            wait_js(win,"!desk.beacon")
            win.run_js("document.querySelector('[data-aim=stop]').click();$('navClose').click()")
            win.run_js("$('enterMini').click()")
            wait_js(win,"desk.mini && desk.pinned && $('side').offsetWidth===0 && innerWidth<750 && document.querySelector('.mk.target') && !$('entrancePin').hidden")
            status['miniSize']=win.run_js("[innerWidth,innerHeight]")
            win.run_js("$('exitMini').click()")
            wait_js(win,"!desk.mini && !desk.pinned && $('side').offsetWidth>0")
            win.run_js("$('toggleStop').click()")
            wait_js(win,"navState.legs.length===1 && prefs(null,'/navigation').stops.length===1 && !!document.querySelector('[data-warp]')")
            win.run_js("$('toggleStop').click();setNav('')")
            wait_js(win,"!navState.stops.length && !$('miniWrap').hidden")
            win.run_js("$('upgrades').click()")
            wait_js(win,"$('modal').open && all('#upgradeSheet .level').length===5")
            win.run_js("$('cancel').click();$('back').click();document.querySelector('[data-mode=list]').click();$('reset').click()")
            wait_js(win,"!chosen && !$('modal').open && catalogMode==='list' && $('guidePins').hidden")
            win.run_js("$('forgeView').click()")
            wait_js(win,"forge.open && !!$('addEquipment')")
            status['workshop']=win.run_js("({materials:forgeData.materials.length,sites:forgeData.sources.reduce((n,s)=>n+s.points.length,0),stock:forge.bag?.stock?Object.keys(forge.bag.stock).length:null,money:Number.isInteger(forge.bag?.rupees),gear:Object.keys(forge.bag?.ranks||{}).length})")
            win.run_js("openForge('sites','琥珀')")
            wait_js(win,"forgeMapActive() && forge.map.pins.length>0 && !!$('plotGather')")
            win.run_js("$('plotGather').click()")
            wait_js(win,"forge.route.length>0 && !!$('guideGather')")
            status['workshop']['route']=win.run_js("forge.route.length")
            win.run_js("$('wardrobeView').click()")
            wait_js(win,"!forge.open && !$('browser').hidden")
            win.run_js("$('handbookOpen').click()")
            wait_js(win,"all('#handbook .hbTabs button').length===6 && $('hbDetail').querySelector('img')?.naturalWidth>0")
            status['handbook']=win.run_js('handbook.counts')
            win.run_js("document.querySelector('#handbook [data-bv=fuse]').click()")
            wait_js(win,"document.querySelector('.hbCalc b')?.innerText==='9'")
            win.run_js("$('cancel').click()")
            win.run_js("$('settingsButton').click()")
            wait_js(win,"settingsOpen() && $('saveChoice') && all('[data-settings]').length===13")
            status['settings']=win.run_js("all('[data-settings]').map(b=>b.textContent)")
            # Verify the installed location index with or without optional packs.
            win.run_js("showSettings('voices')")
            wait_js(win,"$('vmVolume') && $('vmTotal').textContent.endsWith('/ 240')")
            win.run_js("document.querySelector('[data-vcmd=\"tab:book\"]').click()")
            wait_js(win,"all('#vmList .vmName').length===6 && $('vmList').innerText.includes('240 / 240')")
            win.run_js("document.querySelector('[data-vcmd=\"tab:packs\"]').click()")
            wait_js(win,"all('#vmView .vmRow').length===6")
            status['voicePortraits']=app.desktop.VoicePortraitCount
            status['voicePacks']=win.run_js("Object.fromEntries(Object.entries(prefs(null,'/voices').packs).map(([k,v])=>[k,v.ids.length]))")
            win.run_js("showSettings('save')")
            # Exercise the packaged QR encoder without listening on a LAN interface.
            app.phone.interfaces=lambda:['127.0.0.1']
            win.run_js("$('introAgain').click()")
            wait_js(win,"$('firstRun') && all('#firstRun .introSteps span').length===4")
            win.run_js("$('cancel').click()")
            wait_js(win,"!$('modal').open")
            win.run_js("showSettings('phone')")
            wait_js(win,"$('phoneOn')")
            win.run_js("$('phoneOn').click()")
            wait_js(win,"$('phoneQR')?.naturalWidth>0 && $('phoneOff')")
            win.run_js("$('phoneOff').click()")
            wait_js(win,"$('phoneOn')")
            assert app.phone.server is None
            status['companion']=True
            win.run_js("document.querySelector('[data-settings=updates]').click()")
            wait_js(win,"$('updateCheck') && updateView.state?.phase==='latest'")
            wait_js(win,"$('updateBackground') && $('singleExport') && $('portableExport') && $('rollback')")
            if app.updates.portable:
                wait_js(win,"!$('diskStats').hidden && !!$('diskMaps').textContent")
                status['portable']=True
            if getattr(sys,'frozen',False):
                wait_js(win,"!$('singleSettings').hidden && updateView.state.canExport")
            status['singleFile']=win.run_js("Boolean(updateView.state.canExport)")
            status['updates']=win.run_js("[updateView.state.current,updateView.state.latest,updateView.state.automatic]")
            for key,check in [('models',"$('modelSummary') && !$('modelSummary').hidden && ['sky','ground','depths','base','tools'].every(id=>$('modelName-'+id))"),('environment',"$('envView') && $('envSelect').options.length===11 && all('[data-env]').length===5 && $('envStrength')"),('guidance',"$('guide-radius') && all('#settingsFields [data-scan]').length===6"),('window',"$('screenPick')&&$('range-opacity')"),('motion',"$('range-speed')"),('keys',"all('[data-bind]').length===5")]:
                win.run_js("document.querySelector('[data-settings="+key+"]').click()")
                wait_js(win,check)
            win.run_js("document.querySelector('[data-settings=backup]').click()")
            wait_js(win,"$('backupFacts') && $('export') && !$('import') && $('sharedFiles')")
            win.run_js("document.querySelector('[data-settings=appearance]').click()")
            wait_js(win,"$('themePanel') && $('settingsLabels') && all('.themeChoice').length===6")
            status['themes']=win.run_js("all('.themeChoice').map(c=>c.textContent)")
            win.run_js("document.querySelector('[data-choice=snow]').click()")
            wait_js(win,"document.documentElement.dataset.theme==='snow' && prefs(null,'/theme').theme==='snow'")
            win.run_js("$('themeReset').click();$('cancel').click()")
            wait_js(win,"!$('modal').open && document.documentElement.dataset.theme==='forest' && prefs(null,'/theme').theme==='forest'")
            status['slots']=win.run_js('sync.slots.length')
            status['active']=win.run_js("document.querySelector('#syncTitle').textContent")
            status['total']=win.run_js("document.querySelector('#total').textContent")
            status['catalog']=win.run_js('[wearable.length,baseItems.length,zgwItems.length]')
            status['origin']=win.run_js('sync.origin')
            status['source']=win.run_js("sync.last?.source || ''")
            status['positionLayer']=win.run_js("sync.position?.l || ''")
            wait_js(win,"$('playerDock') && $('activity') && $('gainCard').hidden")
            if win.run_js('!!sync.last'):
                wait_js(win,"motion.status!=='waiting'")
            status['telemetry']=win.run_js("motion.status")
            if win.run_js('!!activePoint()'):
                win.run_js("$('playerLocate').click()")
                wait_js(win,"!flight && !$('playerDot').hidden && layer===activePoint()?.l")
            if win.run_js('motion.point?.yaw!=null'):
                wait_js(win,"$('playerDot').classList.contains('live') && !$('locationStrip').hidden")
                status['heading']=True
            win.run_js("$('trailToggle').click()")
            wait_js(win,"trail.open && !$('trailPanel').hidden && (!sync.last || trail.loaded || !!trail.error)")
            status['footprintPoints']=win.run_js("trail.rows.length")
            win.run_js("$('liveTrail').click()")
            wait_js(win,"trail.mode==='live' && (!sync.last || trail.loaded) && !$('trailRecord').hidden")
            status['livePoints']=win.run_js("trail.rows.length")
            win.run_js("$('trailClose').click()")
            win.run_js("$('worldView').click()")
            wait_js(win,"atlasWorld.loaded && kinds.shrine.total===152 && kinds.root.total===120 && kinds.korok.total===800 && kinds.device.total===30")
            status['categories']=win.run_js("Object.keys(kinds).length")
            status['explorationPoints']=win.run_js("atlasWorld.all.length")
            status['completed']=win.run_js("['shrine','root','tower','korok','carry','frog','well'].map(id=>kinds[id].num)")
            win.run_js("$('wardrobeView').click()")
            win.run_js("document.querySelector('#release').click()")
            wait_js(win,"$('modal').open && $('dialogTitle').textContent==='更新日志' && all('.releaseNote').length===changelog.length")
            status['notes']=win.run_js("changelog.map(r=>r.version)")
            win.run_js("$('cancel').click()")
            status['layers']=[]
            for layer in ('sky','depths','ground'):
                win.run_js('document.querySelector("[data-layer='+layer+']").click()')
                wait_js(win,'layer==="'+layer+'" && [...tileCache].some(([k,i])=>k.startsWith("'+layer+'/") && i.naturalWidth)')
                win.run_js('flyTo(135,175,2.5)')
                wait_js(win,"!flight && cx===135 && cy===175 && !$('hdBadge').hidden && hdCache.get('/hd/'+layer+'/30_24.webp')?.naturalWidth===600")
                status['layers'].append(layer)
            # Check the optional local terrain using the codecs and shaders
            # bundled in this build. A 2D-only installation must still start.
            win.run_js("$('reliefToggle').click()")
            wait_js(win,"!relief.busy && !dirty && (!relief.enabled || relief.active)",25)
            status['surface3D']=win.run_js("relief.active")
            if status['surface3D']:
                win.run_js("$('reliefTune').click();$('reliefYaw').value=30;$('reliefYaw').oninput()")
                wait_js(win,"!dirty && relief.yaw===30 && !$('reliefCanvas').hidden && !relief.busy")
                status['surfaceHD']=win.run_js("!$('hdBadge').hidden")
                win.run_js("$('reliefTime').click();$('envPreview').click();$('envSlider').value=1320;$('envSlider').oninput()")
                wait_js(win,"relief.active && !relief.fading && relief.lighting==='1320@100'")
                status['nightPreview']=win.run_js("$('envTime').textContent")
                assert status['nightPreview']=='22:00'
                win.run_js("$('envResume').click();$('cancel').click()")
                wait_js(win,"relief.active && !relief.fading && environment.reading.source!=='preview'")
                if 'castle' in app.assets.regions:
                    win.run_js("""document.querySelector('[data-place=castle]').click()""")
                    wait_js(win,"!flight&&!dirty&&!relief.busy&&relief.active",25)
                    status['landscape']=win.run_js("landscape.status")
                    status['terrainGrid']=win.run_js("groundStream.status")
                    status['cliffTriangles']=win.run_js("groundStream.triangles")
                    status['terrainWorker']=win.run_js("groundStream.background")
                    status['mouths']=win.run_js("shafts.length")
                    if not win.run_js("landscape.status?.[0]==='castle' && landscape.status[1]>0 && landscape.status[3] && $('reliefCanvas').getContext('webgl2').getError()===0"):
                        raise RuntimeError('城堡地形与建筑自检失败')
                    if app.assets.buildings.cells:
                        status['buildings']=win.run_js("relief.buildings")
                        if not status['buildings']['triangles'] or status['buildings']['failed']:
                            raise RuntimeError('地表建筑分区自检失败')
                win.run_js("$('reliefToggle').click()")
                wait_js(win,"!dirty && !relief.active && $('reliefCanvas').hidden")
            if app.model_library.sky.status()['ready']:
                win.run_js("document.querySelector('[data-layer=sky]').click();$('reliefToggle').click()")
                wait_js(win,"!dirty&&!relief.busy&&relief.active&&relief.buildings?.sky",35)
                win.run_js("document.querySelector('#skySamples [data-place=greatSky]').click()")
                wait_js(win,"!dirty&&!flight&&!relief.busy&&relief.active",35)
                status['sky3D']=win.run_js("relief.buildings")
                assert win.run_js("relief.buildings.visible>0&&relief.buildings.terrainCount>0&&!relief.buildings.failed&&$('reliefCanvas').getContext('webgl2').getError()===0")
                for place in ('windSky','waterSky','mazeNorth','thunder'):
                    win.run_js(f"$('skyChoice').value='{place}';$('goSky').click()")
                    wait_js(win,"!dirty&&!flight&&!relief.busy&&relief.active",35)
                    check=win.run_js("relief.buildings")
                    if not check['visible'] or check['failed'] or not check['triangles']:
                        raise RuntimeError('天空地标自检失败 '+place)
                    status.setdefault('skyLandmarks',{})[place]=check['visible']
                win.run_js("$('reliefToggle').click()")
            win.run_js("document.querySelector('[data-layer=depths]').click();$('reliefToggle').click()")
            wait_js(win,"!relief.busy && !dirty && (!relief.enabled || relief.active)",25)
            status['depths3D']=win.run_js("relief.active")
            if status['depths3D']:
                win.run_js("document.querySelector('#depthSamples [data-place=mine]').click()")
                wait_js(win,"!dirty && !relief.busy && !flight && relief.active",25)
                status['depthsHD']=win.run_js("!$('hdBadge').hidden")
                status['depthsLight']=win.run_js("relief.lighting")
                status['depthDetails']=win.run_js("relief.buildings||null")
                if status['depthDetails'] and (status['depthDetails']['failed'] or
                        not status['depthDetails'].get('triangles')):
                    raise RuntimeError('地底精细地图自检失败')
                assert win.run_js("layer==='depths' && !relief.surface && (!relief.buildings||relief.buildings.depths) && $('reliefCanvas').getContext('webgl2').getError()===0")
                win.run_js("$('reliefToggle').click()")
            win.run_js("document.querySelector('[data-layer=ground]').click()")
            wait_js(win,"layer==='ground' && !dirty && !relief.active")
            status['hdTiles']=len(app.assets.hd)
            status['tilesFailed']=win.run_js('failedTiles')
            win.run_js("document.querySelector('#syncBar').click()")
            wait_js(win,"document.querySelector('#saveChoice') && document.querySelectorAll('#sources button').length===3")
            win.run_js("document.querySelector('[data-settings=tracking]').click()")
            wait_js(win,"all('[data-track]').length===5 && tracking.record && !tracking.follow && tracking.autoLayer && tracking.popup && tracking.realtime")
            win.run_js("document.querySelector('[data-track=realtime]').click()")
            wait_js(win,"!motion.point && motion.status==='off' && !tracking.realtime")
            win.run_js("$('language').value='en';$('language').onchange()")
            wait_js(win,"document.documentElement.lang==='en' && $('dialogTitle').textContent==='Settings' && $('wardrobeView').textContent==='Wardrobe'")
            assert win.run_js("document.title")==window_title('en')
            assert win.run_js("document.querySelector('.ts-title').textContent")==DISPLAY_NAMES['en']
            assert win.run_js("getComputedStyle(document.querySelector('.ts-title')).fontFamily.includes('Hyrule Heading')")
            status['language']=win.run_js("[languageUI.locale,languageUI.text('监视堡垒'),languageUI.text('典雅发辫')]")
            win.run_js("$('language').value='ja';$('language').onchange()")
            wait_js(win,"document.documentElement.lang==='ja' && $('dialogTitle').textContent==='設定' && $('wardrobeView').textContent==='防具図鑑'")
            assert win.run_js("document.title")==window_title('ja')
            status['japanese']=win.run_js("[languageUI.brand,languageUI.text('监视堡垒'),languageUI.text('典雅发辫')]")
            assert status['japanese']==['ハイラル大陸','監視砦','優雅な三つ編み']
            win.run_js("$('language').value='zh-CN';$('language').onchange()")
            wait_js(win,"$('dialogTitle').textContent==='设置中心' && $('wardrobeView').textContent==='服装图鉴'")
            # A collapsed sidebar may defer the face until it is opened.
            wait_js(win,"Array.from(document.fonts).filter(f=>f.family.includes('Hyrule Heading') && f.status==='loaded').length===3")
            status['typeface']=win.run_js("getComputedStyle(document.body).fontFamily")
            assert 'Hyrule Heading' in status['typeface']
            assert app.desktop.Typeface=='Hyrule Heading'
            status['appHeading']=win.run_js("document.querySelector('.ts-title').textContent")
            status['ok']=(status['appHeading']==DISPLAY_NAMES['zh-CN'] and win.run_js('document.title')==TITLE and status['title']==TITLE and status['catalog']==[312,135,177] and
                         status['handbook']==[175,111,251,27] and
                         status['notes'][0]==VERSION and 'v0.1' in status['notes'] and status['hdTiles']==9000 and
                         not status['tilesFailed'] and win.run_js('sync.error!=="offline"'))
        except Exception:
            status['error']=traceback.format_exc()
        finally:
            win.destroy()
    launch(app,verify,True)
    return status

def trial(nonce,diagnostic):
    # A trial never changes the active pointer. The external host commits only after WebView is ready.
    with tempfile.TemporaryDirectory(prefix='atlas-probe-') as test:
        app=Atlas(Resources(),Path(test) if diagnostic else USER,update_source='' if diagnostic else OFFICIAL_FEED)
        app.updates.block_install=True
        app.updates.started=True
        def ready(win):
            try:
                wait_js(win,"desk.ready && viewReady && atlasWorld.loaded && document.querySelector('#settingsButton') && !!$('map')",25)
                wait_js(win,"[...tileCache.values()].some(i=>i.complete&&i.naturalWidth>0)",12)
                if app.desktop_error:raise RuntimeError(app.desktop_error)
                write_atomic(HOME/'Update'/(nonce+'.ready'),manifest_version(VERSION).encode('utf8'))
                end=time.monotonic()+12
                while time.monotonic()<end:
                    if verify_release((HOME/'atlas-release.json').read_bytes(),False)['version']==manifest_version(VERSION):
                        app.updates.block_install=False
                        if not diagnostic:
                            app.updates.after_upgrade(lambda:win.run_js("updateTask('status');showUpdateNotice()"))
                        if diagnostic:win.destroy()
                        else:win.run_js("updateTask('status');notify('更新成功 · '+changelog[0].version)")
                        return
                    time.sleep(.2)
            except Exception:
                pass
            if app.desktop:app.desktop.ExitForUpdate()
            else:win.destroy()
        launch(app,ready,diagnostic)

def recover(home=HOME,user=USER,verify=None):
    """Start independently of all map assets, including the shared ZIPs."""
    import webview,clr,subprocess
    from updates import Updates
    clr.AddReference(str(window_library()))
    updates=Updates(home,user,ROOT,VERSION,default_source='' if verify else OFFICIAL_FEED)
    updates.recovery=updates.block_install=True

    class Bridge:
        def command(self,action):
            if action not in ('startup','status','scan','repairZip','download','pause','folder','reopen'):
                raise ValueError()
            return updates.command(dict(action=action))

    def reopen():
        # A single-file entry can be renamed or moved. Restart the running
        # verified client after repair, not a guessed path beside the assets.
        entry=Path(sys.executable) if getattr(sys,'frozen',False) and ((home/'.hyrule-single').is_file() or home.name=='.hyrule') else home/'hyrule.exe'
        subprocess.Popen([entry],cwd=home,creationflags=subprocess.CREATE_NO_WINDOW,
                         env=dict(os.environ,PYINSTALLER_RESET_ENVIRONMENT='1'))
        win.destroy()

    html=(ROOT/'src/web/recovery.html').read_text('utf8')
    html=html.replace('@@recoveryfont@@',base64.b64encode((ROOT/'src/web/recovery.woff').read_bytes()).decode('ascii'))
    lang=language_at(user)
    html=html.replace('<!--locale-->',language_assets(False)+'<script>languageUI.use('+json.dumps(lang)+')</script>')
    win=webview.create_window(window_title(lang)+(' · マップデータの修復' if lang=='ja' else ' · Asset recovery' if lang=='en' else ' · 地图资源修复'),html=html,js_api=Bridge(),width=620,height=470,
                         min_size=(490,380),hidden=bool(verify),background_color='#102322',text_select=True)
    updates.pick=lambda mode:pick(win,mode,home/'发行包' if mode=='zip' and (home/'发行包').is_dir() else home,user)
    updates.reopen=reopen
    webview.start(func=(lambda:verify(win)) if verify else None,gui='edgechromium',
                  icon=str(ROOT/'data/compass.ico'),private_mode=True)

def main():
    if len(sys.argv) in (3,4) and sys.argv[1]=='--trial' and re.fullmatch('[a-f0-9]{32}',sys.argv[2]):
        trial(sys.argv[2],sys.argv[3:]==['--check'])
        return
    if sys.argv[1:]==['--check']:
        try:
            with tempfile.TemporaryDirectory(prefix='totk-map-check-') as t:
                report=smoke(Atlas(Resources(),Path(t)))
        except Exception:
            report=dict(ok=False,error=traceback.format_exc())
        (HOME/'客户端自检.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        if not report.get('ok'):
            sys.exit(1)
        return
    try:
        launch(Atlas(Resources(),USER,update_source=OFFICIAL_FEED))
    except DataError as error:
        try:recover()
        except Exception:
            ctypes.windll.user32.MessageBoxW(0,str(error),window_title(language_at(USER))+(' · 共有データの確認' if language_at(USER)=='ja' else ' · 共享资源检查'),16)
    except Exception as error:
        prompt='マップを起動できません。Microsoft Edge WebView2 ランタイムを確認してください。' if language_at(USER)=='ja' else 'Cannot open the map. Check the Microsoft Edge WebView2 runtime.' if language_at(USER)=='en' else '无法启动地图。请检查 Windows 的 Microsoft Edge WebView2 运行时。'
        ctypes.windll.user32.MessageBoxW(0,prompt+'\n\n'+str(error)[:400],window_title(language_at(USER)),16)

if __name__=='__main__':
    main()
