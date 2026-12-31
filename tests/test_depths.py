"""Depths terrain. --game reads the local game, --ui exercises WebView2, --audit scans the local model."""
from pathlib import Path
import json
import struct
import sys
import tempfile
import traceback
import unittest
from unittest.mock import patch
from types import SimpleNamespace

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE/'src'), str(BASE/'.build/deps')]
from depths import EMPTY, UNDERGROUND, Depths, unpack_depths
from navigation import Navigation
from underworld import Directory, UnderworldJob
from terrain import HEADER, entries


def synthetic():
    empty = HEADER + struct.pack('<ff', 0, 0) * 10000
    normal = HEADER + struct.pack('<ff', -550.25, 1) * 10000
    sample = bytearray(normal)
    struct.pack_into('<8f', sample, 16, -3100, 1, -480, 0, -700, 1, -405, 1)
    return unpack_depths((x, y, sample if (x, y)==(5, 4) else
                          normal if 1 <= x <= 10 and 1 <= y <= 8 else empty)
                         for y in range(10) for x in range(12))


class DepthTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.grid = synthetic()

    def test_datum_coordinates_and_void(self):
        self.assertEqual(len(self.grid), 2400000)
        self.assertEqual(struct.unpack_from('<h', self.grid)[0], EMPTY)
        self.assertEqual(struct.unpack_from('<5h', self.grid, (400*1200+500)*2),
                         (EMPTY, EMPTY, -3224, -2044, -2625))
        for z, flag in [(float('nan'), 0), (-400, -1), (-500, 0)]:
            with self.assertRaises(ValueError):
                unpack_depths([(0, 0, HEADER + struct.pack('<ff', z, flag)*10000)])

    def test_disjoint_tiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            index = folder/'index.json'
            table = [dict(path=f'UI/Map/HeightMap/{layer}_{x:02}-{y:02}.bhtmp.zs',
                          offset=1 if layer=='G' else 2, size=128)
                     for layer in 'GU' for x in range(12) for y in range(10)]
            index.write_text(json.dumps(table))
            self.assertEqual(set(entries(folder, UNDERGROUND).values()), {(2, 128)})
            self.assertEqual(set(entries(folder).values()), {(1, 128)})
            for invalid in (table[:-1], table + [table[-1]]):
                index.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    entries(folder, UNDERGROUND)

    def test_local_cache_and_recovery(self):
        with tempfile.TemporaryDirectory() as tmp, patch('depths.local_folders', return_value=[]):
            root = Path(tmp)
            cache = Depths(root, root/'data')
            def do(action, selection=None):
                return cache.command(dict(action=action), lambda *_:selection)
            self.assertEqual(do('open')['issue'], 'missing')
            self.assertFalse(cache.file.exists())
            self.assertEqual(do('folder', root)['issue'], 'folder')
            self.assertFalse(do('folder')['ready'])
            folder = root/'romfs'
            folder.mkdir()
            for name in ('romfs.bin', 'index.json'):
                (folder/name).touch()
            self.assertEqual(do('folder', folder)['issue'], 'incompatible')
            with patch('depths.read_grid', return_value=self.grid) as decode:
                self.assertTrue(do('folder', root)['saved'])
                self.assertEqual(decode.call_args.args, (folder, UNDERGROUND, unpack_depths))
                self.assertTrue(do('open')['ready'])
                decode.assert_called_once()
            self.assertEqual(cache.file.stat().st_size, 2400036)
            self.assertEqual(do('rebuild')['issue'], 'incompatible')
            self.assertEqual(Depths(root, root/'data').get(), self.grid)
            with patch('depths.read_grid', return_value=self.grid), patch('depths.os.replace', side_effect=OSError):
                self.assertEqual(do('rebuild')['issue'], 'disk')
                self.assertEqual(Depths(root, root/'data').get(), self.grid)
            other = cache.file.with_name('ground-data')
            other.write_bytes(b'untouched')
            cache.file.write_bytes(cache.file.read_bytes()[:-1]+b'\x00')
            self.assertIsNone(Depths(root, root/'data').get())
            self.assertFalse(do('clear')['ready'])
            self.assertEqual(other.read_bytes(), b'untouched')
            self.assertFalse(cache.file.exists())
            with patch('depths.read_grid', return_value=self.grid), patch.object(cache, 'save', side_effect=OSError):
                result = do('rebuild')
                self.assertTrue(result['ready'])
                self.assertFalse(result['saved'])
                self.assertEqual(result['issue'], 'disk')
            for bad in (None, {'action':'clear','path':'other'}, {'action':'bad'}):
                with self.assertRaises(ValueError):
                    cache.command(bad, None)

    def test_preferences(self):
        nav = Navigation(BASE, SimpleNamespace(items=[], categories=set()))
        for valid in (60, 100, 150):
            nav.check_relief(dict(quality='auto', gain=1, brightness=valid))
        for bad in (59, 151, 91.2, True, '100'):
            with self.assertRaises(ValueError):
                nav.check_relief(dict(quality='auto', gain=1, brightness=bad))
        scene = dict(x=1, y=-200, k=1, l='depths', fit=False, mode='list', library='all',
                     route='all', source='all', slot='全部', state='all', onlyHere=False,
                     favs=False, q='', exploring=False, category='', worldQ='', here=False, expanded=[], page=0)
        view = dict(enabled=True, yaw=-100, pitch=80, center=dict(x=1,y=2,k=3,fit=False))
        scene['views'] = dict(ground=view, depths=view)
        payload = dict(remember=True, mini=True, scene=scene)
        nav.check_view(payload)
        for change in (dict(yaw=181), dict(pitch=91), dict(center=dict(view['center'], k=20)), dict(enabled=1)):
            scene['views']['depths'] = dict(view, **change)
            with self.assertRaises(ValueError):
                nav.check_view(payload)


def read_game(root):
    check = Depths(BASE, root)
    assert check.command({'action':'open'}, None)['saved']
    grid = check.get()
    heights = memoryview(grid).cast('h')
    roots = json.loads((BASE/'data/world.json').read_bytes())['rows']['root']
    assert len(roots) == 120
    for layer, x, y, *_ in roots:
        i, j = int((6000+x)//10), int((5000-y)//10)
        assert layer == 2 and heights[1200*j+i] != EMPTY
    print('Depths coverage:', sum(v!=EMPTY for v in heights), 'samples, 120/120 Lightroots.')
    return grid

def check_ui(root, grid):
    from client import launch, wait_js
    from service import Atlas, Resources
    assets = Resources()
    assets.page = assets.page.replace(b'<title ', b"""<script>window.errors=[];
      addEventListener("error",e=>errors.push(e.message));
      addEventListener("unhandledrejection",e=>errors.push(String(e.reason)))</script><title """)
    assets.surface.data = struct.pack('<h', 160)*1200000
    app = Atlas(assets, root/'profile', lambda:(root/'empty',None,''))
    app.depths = Depths(BASE, root/'isolated')
    with_details = '--detail' in sys.argv
    app.underworld = UnderworldJob(BASE, root/'isolated', app.depths)
    if with_details:
        # Every delete/rebuild in this test must target the isolated copy.
        import shutil
        app.underworld.store.mkdir(exist_ok=True,parents=True)
        source = BASE/'data'/'.landscape-local'/app.underworld.path.name
        shutil.copyfile(source, app.underworld.path)
        app.underworld = UnderworldJob(BASE, root/'isolated', app.depths)
    ready = []

    def run(win):
        js = win.run_js
        def wait(expr):
            wait_js(win, expr, 22)
        def layer(key):
            js("document.querySelector('[data-layer="+key+"]').click()")
            settle()
        def settle():
            wait("!flight&&!glide&&!dirty&&!relief.busy")
        def active():
            settle()
            assert js("relief.active&&$('reliefCanvas').getContext('webgl2').getError()===0&&!errors.length")
        try:
            wait("typeof viewReady!=='undefined' && viewReady && desk.ready && atlasWorld.loaded")
            layer('depths')
            js("$('reliefToggle').click()")
            wait("!relief.busy&&!$('reliefPanel').hidden")
            assert js("!relief.enabled&&!relief.active&&$('depthBuild').offsetWidth&&!$('reliefBuild').offsetWidth")
            app.depths.save(grid)
            js("$('reliefClose').click();$('reliefToggle').click()")
            active()
            assert js("!relief.surface && !relief.mouths.length && relief.lighting==='depths@100'")
            if with_details:
                assert js("relief.buildings?.depths&&relief.buildings.rims>0")
                js("relief.showPanel(true)")
                wait("$('modelManage').offsetWidth>0")
                assert js("""(()=>{
                  const buttons=all('#reliefPrefs [data-land]')
                  if(buttons.map(b=>b.dataset.land).join()!=='sharp,depthRocks,depthDetail,depthBuildings')return false
                  const [a,b,c,d]=buttons.map(x=>x.getBoundingClientRect())
                  return a.top===b.top && c.top===d.top && c.top>=a.bottom && a.left===c.left && b.left===d.left
                })()""")
                # Validate the base mesh at every landmark datum and the atlas
                # session boundary, independently of the current camera.
                js("""(async()=>{
                  const s=await request('/depth-detail',{action:'status'})
                  const url='/terrain/under/'+s.version+'/'
                  const a=await (await fetch(url+'catalog',{headers:auth})).json()
                  const raw=await (await fetch('/terrain/depths',{headers:auth})).arrayBuffer()
                  const field=reliefField(raw,true,s.version,true,a,true)
                  const errors=a[2].filter(([x,y,z])=>Math.abs(field.height(x,-z)-y)>9)
                  const tiles=new Float32Array(1200000).fill(-600)
                  const i=600*1200+300
                  tiles[i]=tiles[i+1200]=-510
                  for(let k=0;k<5;k++)tiles[i+5+k]=-460
                  trimDepthNeedles(tiles,new Uint8Array(1200000).fill(255))
                  window.groundAudit=[errors.length,tiles[i],tiles[i+1200],tiles[i+7],
                    (await fetch(url+'catalog')).status,(await fetch(url+'h1280',{headers:auth})).status]
                })()""")
                wait('!!window.groundAudit')
                assert js("groundAudit")==[0,-600,-600,-460,403,404],js("groundAudit")
                for place in ('root','mine','spirit','colosseum','factory','bargainer','yiga','fire'):
                    js("$('deepChoice').value='"+place+"';$('goDeep').click()")
                    active()
                    stats=js("relief.buildings")
                    assert stats['triangles']>0 and stats['failed']==0, (place,stats)
                    assert stats['cells']<=36 and stats['bytes']<=64*1048576, stats
                    if js("k>=.58"):
                        assert 25<=stats['pages']<=42 and stats['samples']>500000, stats
                        assert stats['spacing'] in (.3125,.625,1.25,2.5,5), stats
                js("""$('reliefPitch').value=75;$('reliefPitch').oninput();flyTo(343,-1008,9)""")
                active()
                for quality in ('high','low','auto'):
                    js("(()=>{const q=document.querySelector('#reliefPrefs .reliefQuality');q.value='"+quality+"';q.onchange()})()")
                    active()
                    stats=js("relief.buildings")
                    assert stats['failed']==0 and stats['pages']>=25, stats
                    projected,linear=js("""(()=>{
                      const canvas=$('reliefCanvas')
                      return [k*canvas.width/w*Math.sqrt(Math.sin(relief.pitch*Math.PI/180)),
                        !!canvas.getContext('webgl2').getExtension('OES_texture_float_linear')]
                    })()""")
                    if linear and quality=='high' and projected>4.3:
                        assert stats['spacing']==.3125, stats
                    if not linear or quality=='low':
                        assert stats['spacing']>=.625, stats
                    assert js("""[[0,0],[2.25,.7],[-1.3,-2.72]].every(([x,y])=>{
                      const p={x:cx+x,y:cy+y},r=world(...screen(p))
                      return Math.hypot(r.x-p.x,r.y-p.y)<.1
                    })"""), (quality,stats)
                    print('PASS close picking:',quality,stats['spacing'],'m',flush=True)
                for key,probe in [('depthBuildings','!relief.buildings.triangles'),
                                  ('depthDetail','!relief.buildings.pages'),
                                  ('depthRocks','!relief.buildings.rims')]:
                    action="document.querySelector('#reliefPrefs [data-land="+key+"]').click()"
                    js(action)
                    active()
                    assert js(probe), key
                    js(action)
                    active()
                assert js("relief.buildings.triangles>0 && relief.buildings.rims>0")
                print('PASS local Depths streaming, 8 landmark views, 3 independent options and memory budgets.',flush=True)
            else:
                assert js("!relief.buildings")
            js("performance.setResourceTimingBufferSize(2500);performance.clearResourceTimings();$('reliefTune').click();document.querySelector('#depthSamples [data-place=mine]').click()")
            active()
            assert js("!$('hdBadge').hidden")
            assert js("performance.getEntriesByType('resource').some(i=>i.name.includes('/hd/depths/'))")
            js("""$('reliefTune').click();$('reliefPitch').value=86;$('reliefPitch').oninput();
              const slider=document.querySelector('#depthBuild input');slider.value=125;slider.oninput();slider.onchange()""")
            active()
            assert js("!$('reliefTime').offsetWidth&&!$('reliefBuild').offsetWidth&&relief.lighting==='depths@125'")
            assert js("""(()=>{const p={x:cx,y:cy},r=world(...screen(p));return Math.hypot(r.x-cx,r.y-cy)<.1})()""")
            assert js("prefs(null,'/relief').brightness===125")
            js("""window.checkPose=()=>[cx,cy,k,relief.yaw,relief.camera.pitch];saveView()""")
            pose = js("checkPose()")
            assert pose[:2]==[-809,-1962] and pose[-2:]==[24,86]
            layer('ground')
            assert not js("relief.active")
            js("$('reliefToggle').click()")
            active()
            js("""$('reliefTune').click();$('reliefYaw').value=-64;$('reliefYaw').oninput();flyTo(500,400,1.6)""")
            active()
            ground = js("checkPose()")
            layer('sky')
            assert js("!relief.active&&!$('reliefTools').hidden")
            layer('depths')
            active()
            assert js("checkPose()")==pose
            # Both views are now in 3D. The outgoing terrain should cover the
            # asynchronous load even if another layer is selected immediately.
            js("""window.choosePlane=name=>document.querySelector('[data-layer='+name+']').click()
                window.switchMotion=motionEnabled('flight')
                choosePlane('ground')""")
            assert js("!switchMotion || (!$('reliefBlend').hidden && $('reliefBlend').width>1)")
            active()
            wait("$('reliefBlend').hidden")
            assert js("checkPose()")==ground
            assert js("""(()=>{
              choosePlane('depths');choosePlane('ground');choosePlane('depths')
              return layer==='depths' && (!switchMotion || relief.covered)
            })()""")
            active()
            wait("!relief.covered && $('reliefBlend').width===1")
            assert js("checkPose()")==pose
            js("window.beforeFlight=desk.flight;desk.flight=false;choosePlane('ground')")
            assert js("!relief.covered && $('reliefBlend').hidden")
            active()
            assert js("checkPose()")==ground
            js("desk.flight=beforeFlight;saveView();location.reload()")
            wait("typeof viewReady!=='undefined'&&viewReady&&desk.ready&&layer==='ground'&&relief.active")
            active()
            layer('depths')
            active()
            assert js("[cx,cy,k,relief.yaw,relief.camera.pitch]")==pose
            assert js("relief.lighting==='depths@125'")
            print('PASS independent cameras, HD tiles, cache, picking below -500 m, brightness and reload.',flush=True)
            assert js("""(()=>{
              resetMotion();sync.mode='auto';tracking.follow=false
              const p={x:cx-30,y:cy+7,l:layer,h:-600,yaw:112},q={x:cx+35,y:cy,l:layer,h:-485}
              receiveSignal({status:'live',point:p,group:sync.last?.group})
              positionPlayer()
              navState.tab='measure';navState.measure=[p,q];drawNavigation()
              const [x,y]=screen(p),tr=new DOMMatrixReadOnly(getComputedStyle($('playerDot')).transform)
              const ok=!$('playerDot').hidden&&$('playerDot').style.getPropertyValue('--yaw')==='88deg'
                &&$('playerDot').classList.contains('spatial')&&$('playerArrow').offsetWidth>0
                &&!$('playerDot').querySelector('svg').getClientRects().length
                &&Math.hypot(x-tr.e,y-tr.f)<.2&&guideReading(activePoint(),q).delta===115
                &&$('navMarks').querySelectorAll('.measureNode').length===2
              navState.tab='';navState.measure=[];resetMotion();paint();return ok
            })()""")
            # A high-gain closeup of the shaft's southern lip must not lose
            # its target, even if the smoothed datum is far below the rim.
            js("""const gain=document.querySelector('#reliefPrefs input')
              gain.value=3;gain.oninput();$('reliefPitch').value=28;$('reliefPitch').oninput()
              flyTo(-251,591,7)""")
            active()
            assert js("Math.abs(screen({x:cx,y:cy})[1]-h/2)<h*.17")
            js("showSettings('models')")
            wait("$('modelSummary') && !$('modelSummary').hidden")
            js("document.querySelector('[data-model=base] [data-model-action=remove]').click()")
            assert app.depths.file.exists()
            js("document.querySelector('[data-model=base] [data-model-action=clear]').click()")
            wait("!relief.active && !dirty && $('reliefCanvas').hidden")
            assert not app.depths.file.exists()
            js("$('cancel').click()")
            layer('ground')
            active()
            js("""document.querySelector('[data-layer=depths]').click();$('reliefToggle').click();
                  document.querySelector('[data-layer=ground]').click()""")
            active()
            assert js("layer==='ground' && relief.surface && relief.yaw===-64 && !errors.length")
            app.depths.save(grid)
            layer('depths')
            if not js("relief.enabled"):
                js("$('reliefToggle').click()")
            active()
            js("""$('reliefCanvas').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext()""")
            wait("!relief.active&&!relief.busy&&!dirty&&$('reliefCanvas').hidden")
            assert js("!$('reliefToggle').disabled&&$('terrain').clientWidth>0&&!errors.length")
            print('PASS telemetry replay, navigation, shaft focus, cache clearing, interrupted load and 2D fallback.',flush=True)
            ready.append(True)
        except Exception:
            traceback.print_exc()
            try:
                print(js("[window.errors,layer,relief.views,relief.active,relief.busy,$('toast').textContent]"),flush=True)
            except Exception:
                pass
        finally:
            win.destroy()

    with patch('depths.local_folders', return_value=[]):
        launch(app,run,True)
    assert ready


def check_whole_map():
    """Read the verified local model once. No network or live cache writes."""
    import hashlib
    import subprocess
    store=BASE/'data'/'.landscape-local'
    grid=Depths(BASE, BASE/'data').get()
    path=store/'depths-detail-v1.bin'
    index=Directory(path)
    assert grid and index.source==hashlib.sha256(grid).hexdigest()
    with tempfile.TemporaryDirectory(dir=BASE/'.build',prefix='depth-survey-') as name:
        root=Path(name)
        (root/'grid.bin').write_bytes(grid)
        with path.open('rb') as f, (root/'pages.bin').open('wb') as pages:
            (root/'catalog.json').write_bytes(index.read(f,'catalog'))
            for i in range(1280):
                page=index.read(f,'h'+str(i))
                assert len(page)==135200
                pages.write(page)
        subprocess.run(['node',str(BASE/'tests/test_depth_terrain.cjs'),name],check=True)


if __name__=='__main__':
    if not unittest.main(argv=[sys.argv[0]], exit=False).result.wasSuccessful():
        sys.exit(1)
    if '--audit' in sys.argv:
        check_whole_map()
    if '--ui' in sys.argv or '--game' in sys.argv:
        with tempfile.TemporaryDirectory(dir=BASE/'.build', prefix='depths-') as tmp:
            root = Path(tmp)
            grid = read_game(root) if '--game' in sys.argv else synthetic()
            if '--ui' in sys.argv:
                check_ui(root,grid)
