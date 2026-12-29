"""Optional Windows acceptance test while playing on the main map. No input is sent to the game."""
from pathlib import Path
import sys,tempfile,time,traceback
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from client import launch,wait_js
from service import Resources,Atlas

def run():
    errors=[]
    def verify(win):
        js=win.run_js
        try:
            wait_js(win,"typeof motion!=='undefined' && motion.status!=='waiting'")
            print('Connection:',js('motion.status'),flush=True)
            wait_js(win,"motion.point?.yaw!=null",seconds=22)
            wait_js(win,"['live','paused'].includes(environment.reading.status) && !$('environmentDock').hidden")
            reading=js("environment.reading")
            assert reading['weather'] and reading['minute'] in range(0,1440,5)
            assert js("$('environmentDock').innerText.includes(weatherArt.clock(environment.reading.minute))")
            print('Environment:',reading,flush=True)
            js("if(!tracking.follow)$('followPlayer').click()")
            wait_js(win,"!flight && tracking.follow && $('playerDot').classList.contains('live') && !$('playerDot').hidden")
            frames=[]
            for _ in range(65):
                frame=js("""motion.point && [motion.lastAt,motion.point.x,motion.point.y,motion.point.yaw,
                    Math.hypot(motion.view.x-cx,motion.view.y-cy),layer===motion.point.l,
                    $('playerDot').classList.contains('live'),$('locationStrip').textContent.includes('°')]""")
                if frame:
                    frames.append(frame)
                time.sleep(.105)
            assert len(frames)>10,'No usable live samples'
            assert all(f[5] and f[6] and f[7] for f in frames),'Live overlay missing'
            assert max(f[4] for f in frames)<2,'Map did not follow the displayed position'
            print('Window observations:',len(frames),'unique samples:',len(set(f[0] for f in frames)),
                  'unique positions:',len({tuple(f[1:3]) for f in frames}),'unique headings:',len({f[3] for f in frames}),
                  'max displayed offset (m):',max(f[4] for f in frames))
            js("$('trailToggle').click()")
            wait_js(win,"trail.loaded && !trail.error")
            print('Saved points:',js('trail.rows.length'))
            js("$('liveTrail').click()")
            wait_js(win,"trail.loaded && trail.rows.length>0 && !!trail.rows.at(-1)[4]")
            print('Live points:',js('trail.rows.length'))
            js("$('trailClose').click();$('syncBar').click();document.querySelector('[data-settings=tracking]').click();document.querySelector('[data-track=realtime]').click()")
            wait_js(win,"motion.status==='off' && !motion.point && $('locationStrip').hidden")
            assert js("environment.reading.status==='off' && environment.reading.source==='example'")
            print('PASS real-process live overlay, environment, following, footprint, recording and release.')
        except Exception:
            errors.append(traceback.format_exc())
        finally:
            win.destroy()
    with tempfile.TemporaryDirectory(prefix='atlas-real-window-') as t:
        app=Atlas(Resources(),Path(t))
        launch(app,verify,True)
        assert app.live.game is None
    if errors:
        raise AssertionError(errors[0])

if __name__=='__main__':
    run()
