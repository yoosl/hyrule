"""Projection, process lifetime, camera validation and navigation isolation."""
import math
from pathlib import Path
import struct
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from marker import MarkerFeed, screen_point, validate_goal
from realtime import Game, Unavailable, MAIN, SCREEN_MGR_SLOT

NORTH = ((0, 106, 0), (0, 106, -1), (0, 1, 0), math.pi/2, 16/9)
PLAYER = dict(x=0, y=0)
TARGET = dict(x=0, y=100, h=0, name='目标', group='p1u1')


class MarkerTest(unittest.TestCase):
    def test_center_side_and_height(self):
        self.assertEqual(screen_point(NORTH, PLAYER, TARGET), (0, 0, 0, 'pin', 100))
        for x in (-1, 1):
            u, v, _, mode, d = screen_point(NORTH, PLAYER, dict(TARGET,x=x*80,h=50))
            self.assertAlmostEqual(u, x*.45)
            self.assertAlmostEqual(v, -.5)
            self.assertEqual((mode, d), ('pin', 128))

    def test_turn_without_player_movement(self):
        east = (NORTH[0], (1, 106, 0), *NORTH[2:])
        west = (NORTH[0], (-1, 106, 0), *NORTH[2:])
        for camera, sign in ((east,-1), (west,1)):
            x, y, turn, mode, distance = screen_point(camera, PLAYER, TARGET)
            self.assertEqual((x, mode, distance), (sign, 'edge', 100))
            self.assertAlmostEqual(turn, sign*90, delta=.01)
        behind = dict(TARGET,y=-30)
        self.assertEqual(screen_point(NORTH, PLAYER, behind)[1:4], (1,180,'edge'))
        for dx in (-20, 20):
            x, y, angle, mode, _ = screen_point(NORTH, PLAYER, dict(behind,x=dx))
            self.assertGreater(dx*x, 0)
            self.assertGreater(dx*angle, 0)
            self.assertEqual(mode, 'edge')
        self.assertEqual(screen_point(NORTH, PLAYER, dict(TARGET,h=300))[1:4], (-1,0,'edge'))

    def test_unknown_altitude_and_invalid_data(self):
        self.assertEqual(screen_point(NORTH, PLAYER, dict(TARGET,h=None))[3], 'bearing')
        validate_goal(dict(TARGET,h=None))
        for invalid in (dict(TARGET,x=True), dict(TARGET,y=float('nan')), dict(TARGET,h=9000),
                        dict(TARGET,name='\n'), dict(TARGET,pid=1), [], False):
            self.assertRaises(ValueError, validate_goal, invalid)
        self.assertRaises(Unavailable,screen_point,(NORTH[0],NORTH[0],*NORTH[2:]),PLAYER,TARGET)

    def test_component(self):
        g = object.__new__(Game)
        g.projection_page = 0x7003adf000
        g.ptr = lambda addr: 0x10000
        def pose(eye,look):
            return struct.pack('<3d16x3d7f',*eye,*look,0,1,0,.1,30000,1.,16/9)
        data = pose(*NORTH[:2])
        g.read = lambda addr,n: data if n==92 else struct.pack('<ff',2.,1.1)
        *_,fov,aspect = g.camera(0)
        self.assertAlmostEqual(fov,1.1)
        self.assertEqual(aspect,2.)
        for eye,look in (((0,0,10),(0,0,0)),((0,106,0),(0,106,0)),((math.nan,0,0),(0,0,0))):
            data=pose(eye,look)
            self.assertRaises(Unavailable,g.camera,0)

    @staticmethod
    def screen_table(layouts):
        # Small synthetic ScreenMgr with sparse slots. Recreate the pointer
        # chain, so these tests also cover the state offsets and batch reads.
        game = object.__new__(Game)
        game.base = MAIN
        table = {}
        def ptr(at, value):
            table[at] = struct.pack('<Q', value)
        ptr(MAIN+SCREEN_MGR_SLOT, 0x10000)
        table[0x10008] = struct.pack('<i4xQ', len(layouts), 0x20000)
        slots = []
        for i, (name, state) in enumerate(layouts):
            p = 0x30000+0x1000*i
            slots.append(p if name else 0)
            table[p+0x16e] = bytes([state])
            ptr(p+0x28, p+0x200)
            ptr(p+0x230, p+0x300)
            table[p+0x300] = name.encode().ljust(48, b'\0')
        for i in range(0, len(slots), 128):
            table[0x20000+8*i] = b''.join(struct.pack('<Q', x) for x in slots[i:i+128])
        def read(at, size):
            if at not in table or len(table[at]) != size or size > 1024:
                raise Unavailable('loading')
            return table[at]
        game.read = read
        return game

    def test_world_hud_and_menus(self):
        hud = [('PlayerStatus3D_00', 2), ('PlayerStatus_00', 2), ('AppMap_00', 2),
               ('EnemyInfo_00', 2), ('DoCommand_00', 1), ('Location_00', 3),
               ('SaveLoadIcon_00', 2), ('Pouch_00', 0)]
        self.screen_table(hud).require_gameplay()
        # Seen while aiming or receiving a quick notification during exploration.
        for state in (1, 2, 3):
            self.screen_table(hud+[('Pointer_00', state), ('SimpleInfo_00', state)]).require_gameplay()
        hud += [('Pointer_00', 2), ('SimpleInfo_00', 2)]
        for menu in ('Pouch_00', 'PauseMenuBG_00', 'AppMenuBG_00', 'AppMenuOverlay_00',
                     'ShortCutBG_00', 'ShortCutMainItem_00', 'ChallengeLog_00', 'AppAlbum_00',
                     'MessageDialog_00', 'MessageLog_01', 'GetWindow_00', 'EventFade_00', 'NewScreen_00'):
            for state in (1, 2, 3):
                with self.subTest(menu=menu, state=state):
                    game = self.screen_table(hud+[('', 0)]*123+[(menu, state)])
                    with self.assertRaisesRegex(Unavailable, 'interface'):
                        game.require_gameplay()
        for rows in (hud[1:], [('PlayerStatus3D_00', 1)]+hud[1:],
                     [('EnemyInfo_00', 2)], hud+[('AppMap_00', 4)]):
            with self.assertRaisesRegex(Unavailable, 'interface'):
                self.screen_table(rows).require_gameplay()
        for count in (0, 1025):
            with self.assertRaisesRegex(Unavailable, 'loading'):
                self.screen_table([('', 0)]*count).require_gameplay()

    def test_focus_identity_expiry_and_stop(self):
        desktop = Mock(MarkerEnabled=True)
        game = Mock(pid=77)
        game.view.return_value = ((0.,106.,0.,1.,0.,0.,0.,1.,0.,0.,0.,1.), NORTH)
        app = SimpleNamespace(lock=threading.Lock(),desktop=desktop,
                current=(('auto',Path('player/save/account/slot/progress.sav'),dict(group='p1u1',source='save')),'auto',None),
                tracking=SimpleNamespace(options={'realtime':True}),
                live=SimpleNamespace(lock=threading.Lock(),game=game,connect=Mock()))
        feed = MarkerFeed(app)
        try:
            self.assertRaises(Unavailable,feed.frame,dict(TARGET,group='other'))
            desktop.MarkerForeground.return_value = False
            self.assertRaises(Unavailable,feed.frame,TARGET)
            game.view.assert_not_called()
            desktop.MarkerForeground.return_value = True
            self.assertEqual(feed.frame(TARGET),(77,0,0,0,'pin',100,16/9,'目标'))
            game.require_gameplay.side_effect = Unavailable('interface')
            with self.assertRaisesRegex(Unavailable, 'interface'):
                feed.frame(TARGET)
            game.view.assert_called_once()
            game.require_gameplay.side_effect = None
            app.tracking.options['realtime']=False
            self.assertRaises(Unavailable,feed.frame,TARGET)
            app.tracking.options['realtime']=True
            event=threading.Event()
            desktop.SetMarker.side_effect=lambda *args:event.set()
            # Recovery must also cover a native worker that has already exited.
            feed.worker=threading.Thread(target=lambda: None)
            feed.worker.start()
            feed.worker.join()
            feed.set_goal(TARGET)
            self.assertTrue(event.wait(2))
            self.assertTrue(feed.has_live_frame())
            # Enter a menu with navigation active. It must clear the last
            # frame, then resume on the same goal without a WebView refresh.
            hidden = threading.Event()
            desktop.ClearMarker.side_effect = hidden.set
            game.require_gameplay.side_effect = Unavailable('interface')
            self.assertTrue(hidden.wait(2))
            self.assertEqual(feed.status, 'interface')
            self.assertFalse(feed.has_live_frame())
            event.clear()
            game.require_gameplay.side_effect = None
            self.assertTrue(event.wait(2))
            self.assertEqual(feed.status, 'live')
            with feed.lock:
                feed.until=time.monotonic()-1
                worker=feed.worker
            worker.join(1)
            self.assertIsNone(feed.goal)
            self.assertFalse(feed.has_live_frame())
            desktop.ClearMarker.assert_called()
            feed.set_goal(TARGET)
            feed.set_goal(None)
            self.assertIsNone(feed.goal)
        finally:
            feed.close()


if __name__=='__main__':
    unittest.main()
