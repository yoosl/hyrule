"""Desktop WebView regression with synthetic saves and a disposable profile."""
from pathlib import Path
import sys
import tempfile
import traceback

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE/'src'), str(BASE/'.build/deps'), str(BASE/'tests')]
from client import launch, wait_js
from service import Atlas, Resources, VERSION
from updates import Updates
from test_world_level import slot, values


def check():
    with tempfile.TemporaryDirectory(dir=BASE/'.build', prefix='level-') as tmp:
        home = Path(tmp)
        player = home/'profile'/'player-1'/'save'/('0'*16)
        large = values(Enemy_Lynel_Dark=(3, 2, 0, 13, 1), Enemy_DungeonBoss_Gerudo=(1, 0, 0, 5, 1))
        slot(player/'slot_01', large, 10)
        slot(player/'slot_02', values(), 20)
        slot(player/'slot_03', {}, 30)
        slot(player/'slot_04', dict.fromkeys(values(), 100), 40)
        app = Atlas(Resources(), home, lambda: (home/'profile', None, ''))
        app.updates = Updates(BASE/'.build/out', home, BASE/'.build/out', VERSION)
        app.updates.change(automatic=False)
        app.command('/tracking', dict(follow=False, autoLayer=True, popup=True, realtime=False, record=False))
        result = []

        def run(win):
            js = win.run_js
            def wait(expr):
                wait_js(win, expr, 14)

            def click(key):
                js("$('"+key+"').click()")

            def layout():
                issues = js("""['syncRow','levelOpen','worldLevel','wlBody','dialogBody','wlSource','wlRows','wlRules','wlHow']
                    .map(id=>$(id)).filter(n=>n&&n.scrollWidth>n.clientWidth+2).map(n=>n.id)""")
                assert not issues, issues
                assert js("""(()=>{
                    const link=$('wlHow').getBoundingClientRect(), note=document.querySelector('.wlFoot span').getBoundingClientRect()
                    const panel=$('worldLevel').getBoundingClientRect()
                    return link.width>0 && link.left-panel.left<30 && link.bottom<=panel.bottom+1 &&
                        (link.right<=note.left || link.bottom<=note.top) &&
                        (innerWidth<=660 || Math.abs(note.left+note.width/2-panel.left-panel.width/2)<2)
                })()""")

            try:
                wait("viewReady && desk.ready && atlasWorld.loaded && window.levelUI")
                js("window.wlErrors=[]; window.addEventListener('error',e=>wlErrors.push(e.message));connect()")
                wait("sync.last && sync.level?.total===1110 && !sync.error")
                click('levelOpen')
                wait("$('wlScore')?.innerText==='1,110'")
                layout()
                assert js("all('.wlGate').length===3 && !$('worldLevel').innerText.includes('未收录')")
                assert js("$('wlHow').textContent==='怎么计算的' && !!$('wlHow').querySelector('svg')")
                click('wlHow')
                assert js("$('wlHow').getAttribute('aria-expanded')==='true' && !$('wlRules').hidden && $('wlBody').hidden")
                assert js("all('.wlFormula b').map(n=>n.textContent).join('|')==='660|450|1,110'")
                assert js("$('wlRules').innerText.includes('(2 + 13 × 0.5 + 1 × 0.5) × 120 = 1,080 → 360')")
                assert js("$('wlRules').innerText.includes('14,001')")
                assert js("!$('modal').dispatchEvent(new Event('cancel',{cancelable:true}))")
                assert js("$('modal').open && $('wlRules').hidden && !$('wlBody').hidden && document.activeElement===$('wlHow')")
                click('wl-details')
                wait("all('.wlEnemy').length===65")
                assert js("!$('wlRows').innerText.includes('未收录')")
                js("""document.querySelector('[data-actor="Enemy_DungeonBoss_Gerudo"]').open=true
                      $('wlBody').scrollTop=100;window.beforeRules=$('wlBody').scrollTop""")
                click('wlHow')
                assert js("document.querySelector('.wlExample').innerText.includes('300 + 90 = 390')")
                assert js("$('wlRules').innerText.includes('× 300 × 10% = 90')")
                click('wlHow')
                assert js("beforeRules>0 && Math.abs($('wlBody').scrollTop-beforeRules)<1")
                js("""window.enterWL=(id,value,ev='change')=>{
                    $(id).value=value;$(id).dispatchEvent(new Event(ev,{bubbles:true}))
                };enterWL('wlSearch','莱尼尔','input')""")
                assert js("all('.wlEnemy').length===4")
                js("enterWL('wlstatus','earned');document.querySelector('.wlEnemy').open=true")
                wait("all('.wlEnemy').length===1 && !!document.querySelector('.wlEnemy[open]')")
                click('wlHow')
                # A new save arriving during a search must update the score, without clearing the search.
                changed = {**large}
                changed.update({k:v for k,v in values(Enemy_Lynel_Dark=(4,2,0,13,1)).items() if v})
                slot(player/'slot_01', changed, 4)
                wait("!$('wlRules').hidden && document.querySelector('.wlExample').innerText.includes('480 + 480 = 960')")
                click('wlHow')
                wait("sync.level.total===1350 && document.querySelector('.wlEnemy strong').innerText==='960'")
                assert js("$('wlSearch').value==='莱尼尔' && !!document.querySelector('.wlEnemy[open]')")
                js("enterWL('wlSearch','','input');enterWL('wlstatus','all');enterWL('wlsort','left');enterWL('wlgroup','boss')")
                assert js("all('.wlEnemy').length>1 && all('.wlEnemy').length<65")
                click('wl-overview')
                click('wlSource')
                wait("$('saveChoice')?.options.length>4")
                js("enterWL('saveChoice','p1u1s02')")
                wait("!sync.error && sync.level.total===0 && $('levelOpen').innerText.includes('0')")
                click('levelFromSettings')
                wait("$('wlScore')?.innerText==='0'")
                click('wlHow')
                assert js("all('.wlFormula b').every(n=>n.textContent==='0') && $('wlRules').innerText.includes('假设')")
                click('wl-overview')
                assert js("$('wlRules').hidden && !$('wlBody').hidden")
                js("connect('p1u1s04')")
                wait("!!$('wlScore') && all('.wlGate.done').length===3")
                assert js("sync.level.total>14001 && $('worldLevel').innerText.includes('100%')")
                js("connect('p1u1s03')")
                wait("sync.level?.state==='incomplete' && !!$('wlConnect') && !$('wlScore')")
                js("stopSync(false)")
                wait("!sync.last && !!$('wlConnect') && !$('wlScore')")
                click('wlHow')
                assert js("!$('wlRules').hidden && !document.querySelector('.wlFormula b') && !$('wlRules').innerText.includes('undefined')")
                click('wlHow')
                click('wlConnect')
                click('levelToggle')
                assert js("$('levelOpen').hidden")
                assert app.command('/world-level',None)['show'] is False
                click('levelToggle')
                click('cancel')
                js("connect('p1u1s01')")
                wait("sync.level?.total===1350 && !sync.error && !$('levelOpen').hidden")
                for lang in ['en','ja','zh-CN']:
                    click('syncBar')
                    js("enterWL('language','"+lang+"')")
                    click('levelFromSettings')
                    wait("!!$('wlScore')")
                    layout()
                    if lang=='en':
                        assert js("$('levelOpen').textContent.includes('World level') && !/[一-龥]/.test($('worldLevel').innerText)"), js("$('worldLevel').innerText")
                    if lang=='ja':
                        assert js("$('levelOpen').textContent.includes('ワールドレベル')")
                    click('wlHow')
                    layout()
                    if lang=='en':
                        assert js("!/[一-龥]/.test($('wlRules').innerText) && $('wlRules').innerText.includes('Skill XP')")
                    if lang=='ja':
                        assert js("$('wlRules').innerText.includes('技巧ボーナス')")
                    click('wl-details')
                    assert js("$('wlRules').hidden && !$('wlBody').hidden")
                    layout()
                    assert js("!$('wlRows').innerText.match(/undefined|未收录|Unknown|未登録/)")
                    click('cancel')
                click('levelOpen')
                # Synthetic pointer capture is unavailable in a hidden WebView.
                js("""window.dragWL=()=>{
                    const head=$('dialogHead'), r=head.getBoundingClientRect()
                    head.setPointerCapture=()=>{}
                    for(const [type,offset] of [['down',0],['move',-67],['up',-67]])
                       head.dispatchEvent(new PointerEvent('pointer'+type,{pointerId:5,isPrimary:true,
                         button:0,bubbles:true,clientX:r.left+90+offset,clientY:r.top+28}))
                };dragWL()""")
                point = app.command('/world-level',None)['position']
                assert point, point
                click('cancel')
                click('levelOpen')
                assert abs(js("$('modal').getBoundingClientRect().left")-point[0])<2
                js("""const rWL=$('dialogHead').getBoundingClientRect()
                    $('dialogHead').dispatchEvent(new MouseEvent('dblclick',{bubbles:true,
                      clientX:rWL.left+80,clientY:rWL.top+30}))""")
                assert app.command('/world-level',None)['position'] is None
                assert not js("wlErrors"), js("wlErrors")
                result.append('ok')
            except Exception:
                result.append(traceback.format_exc())
            finally:
                win.destroy()
        launch(app, run, True)
        assert result==['ok'], result
        print('PASS world level UI, live save changes, filters, slot changes, missing data, language, preferences and drag')


if __name__ == '__main__':
    check()
