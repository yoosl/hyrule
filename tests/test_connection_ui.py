"""Use a simulated player and a disposable WebView profile to test connection settings."""
from pathlib import Path
from unittest.mock import Mock,patch
import sys
import tempfile
import traceback

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'src'),str(BASE/'.build/deps'),str(BASE/'tests')]
from client import launch,wait_js
from realtime import Shrine,Unavailable
from service import Atlas,Resources,Tracking
from test_world_level import slot,values
from test_player_map_ui import capture


def check():
    errors=[]
    with tempfile.TemporaryDirectory(dir=BASE/'.build',prefix='connection-ui-') as tmp:
        home=Path(tmp)
        slot(home/'profile/player-1/save'/('0'*16)/'slot_01',values(),10)
        assets=Resources()
        app=Atlas(assets,home,lambda:(home/'profile',None,''))
        app.updates.change(automatic=False)
        game=Mock(pid=550000,recomp='0.6.0',version='1.4.3')
        game.transform.return_value=(45,520,300,1,0,0,0,1,0,0,0,1)
        channel=Mock(status='connected',port=7777)
        channel.read.return_value=(47,520,301,30)

        def verify(win):
            js=win.run_js
            def wait(expr):wait_js(win,expr,15)
            try:
                wait("viewReady && desk.ready && atlasWorld.loaded")
                js("window.linkErrors=[];addEventListener('error',e=>linkErrors.push(e.message));connect()")
                wait("motion.point?.x===47")
                js("showSettings('tracking')")
                wait("$('linkValue2').textContent.includes('7777') && $('linkSource').textContent==='官方定位'")
                assert js("$('linkValue4').textContent==='正常' && $('linkValue3').textContent==='大世界'")
                capture(win,'connection-zh')
                game.require_gameplay.side_effect=Unavailable('interface')
                wait("motion.point && !motion.playing && $('linkValue3').textContent==='游戏菜单'")
                game.require_gameplay.side_effect=None
                app.live.shrines=dict(app.live.shrines, Dungeon001=dict(name='Test',x=47,y=-301,h=414,l='ground'))
                game.field.side_effect=Shrine('Dungeon001')
                wait("!motion.point && motion.held && $('linkSource').textContent==='神庙入口'")
                game.field.side_effect=None
                wait("motion.playing && $('linkSource').textContent==='官方定位'")
                js("$('linkMode').value='memory';$('linkMode').onchange()")
                wait("motion.point?.x===45 && $('linkSource').textContent==='原有只读定位'")
                channel.close.assert_called()
                js("$('linkMode').value='prefer';$('linkMode').onchange()")
                wait("!$('linkPortBox').hidden && motion.point?.x===47")
                js("$('linkPort').value=8100;$('linkPort').onchange()")
                assert app.live.connection=={'mode':'prefer','port':8100}
                assert Tracking(home,assets.items).connection==app.live.connection
                for lang in ('en','ja','zh-CN'):
                    js("$('language').value='"+lang+"';$('language').onchange()")
                    wait("$('linkMode').value==='prefer' && $('linkSource').textContent.length>0")
                    assert js("$('settingsPage').scrollWidth<=$('settingsPage').clientWidth+1")
                    if lang=='en':
                        wait("$('linkSource').textContent==='Recomp API'")
                        capture(win,'connection-en')
                        assert not js("/[一-鿿]/.test($('settingsFields').innerText)")
                    if lang=='ja':
                        wait("$('linkSource').textContent==='公式 API'")
                js("document.querySelector('[data-track=realtime]').click()")
                wait("!motion.point && $('linkMode').disabled && $('linkPort').disabled")
                assert app.live.channel is None
                js("document.querySelector('[data-track=realtime]').click()")
                wait("motion.point?.x===47 && !$('linkMode').disabled")
                js("$('linkMode').value='auto';$('linkMode').onchange();showSettings('save');showSettings('tracking')")
                wait("$('linkMode').value==='auto' && $('linkPortBox').hidden && $('linkValue2').textContent.includes('7777')")
                assert not js("linkErrors.length"),js('linkErrors')
                print('PASS connection modes, diagnostics, port, persistence, opt-out and all three languages')
            except Exception:
                errors.append(traceback.format_exc())
                try:print(js("$('settingsFields')?.innerText"))
                except Exception:pass
            finally:win.destroy()
        with patch('realtime.game_processes',return_value=[game.pid]),patch('realtime.Game',return_value=game), \
                patch('companion.Companion',return_value=channel),patch('environment.read_environment',return_value=(785,'clear')):
            launch(app,verify,True)
    if errors:raise AssertionError(errors[0])


if __name__=='__main__':
    check()
