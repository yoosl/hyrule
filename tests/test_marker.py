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
from realtime import Game, Unavailable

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
            app.tracking.options['realtime']=False
            self.assertRaises(Unavailable,feed.frame,TARGET)
            app.tracking.options['realtime']=True
            event=threading.Event()
            desktop.SetMarker.side_effect=lambda *args:event.set()
            feed.set_goal(TARGET)
            self.assertTrue(event.wait(2))
            with feed.lock:
                feed.until=time.monotonic()-1
                worker=feed.worker
            worker.join(1)
            self.assertIsNone(feed.goal)
            desktop.ClearMarker.assert_called()
            feed.set_goal(TARGET)
            feed.set_goal(None)
            self.assertIsNone(feed.goal)
        finally:
            feed.close()


if __name__=='__main__':
    unittest.main()
