"""Regression tests for outdoor fixes at shrine transitions. No live game required."""
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import Mock, patch

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'src'),str(BASE/'.build/deps')]
from realtime import Game, LiveTracker, Shrine, Unavailable
from service import Resources


def transform(x,y,h):
    return (x,h+106,-y,1,0,0,0,1,0,0,0,1)


class ShrineTracking(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog=Resources().shrines

    def setUp(self):
        self.game=Mock(pid=101)
        self.game.transform.return_value=transform(917.98,-260.4,34)
        self.tracker=LiveTracker(self.catalog)
        self.tracker.game=self.game
        self.tracker.scope=(BASE,BASE/'save'/'user')
        self.last=('auto',BASE/'save'/'user'/'slot_00'/'progress.sav',dict(group='p1u1',source='save'))

    def read(self,saved=None):
        return self.tracker.sample(self.last,'auto',saved)

    def test_scene_pair(self):
        game=Mock()
        game.base=0
        game.ptr.return_value=0x100000
        def sample(a,b):
            game.read.side_effect=[struct.pack('<i4xQQII',1,1,2,0,1),
                                   struct.pack('<II',0x1D6189DA,0),a.ljust(80,b'\0')+b.ljust(64,b'\0')]
            return Game.field(game)
        self.assertIsNone(sample(b'MainField',b'MainField'))
        with self.assertRaisesRegex(Unavailable,'loading'):
            sample(b'MainField',b'Dungeon022')
        with self.assertRaisesRegex(Unavailable,'interior'):
            sample(b'Other',b'Other')
        with self.assertRaises(Shrine) as exc:
            sample(b'Dungeon022',b'Dungeon022')
        self.assertEqual(str(exc.exception),'shrine')
        self.assertEqual(exc.exception.room,'Dungeon022')

    def test_air_and_ground_catalog(self):
        self.assertEqual(set(self.catalog),{f'Dungeon{i:03}' for i in range(152)})
        self.assertEqual(sum(p['l']=='sky' for p in self.catalog.values()),32)
        for room,ref in self.catalog.items():
            self.game.field.side_effect=Shrine(room)
            fix=self.read(dict(x=0,y=0,h=2500,l='sky',entrance=True))
            self.assertEqual(fix['shrineName'],ref['name'])
            self.assertEqual(fix['entrance'],{k:v for k,v in dict(ref,entrance=True,estimated=False).items() if k!='name'})
            self.assertNotIn('point',fix)
        self.game.transform.assert_not_called()

    def test_enter_held_loading_exit(self):
        outside=self.read()['point']
        self.game.field.side_effect=Unavailable('loading')
        self.assertEqual(self.read()['status'],'loading')
        self.game.field.side_effect=Shrine('Dungeon022')
        saved=dict(x=915,y=-251,h=36,l='ground',entrance=True)
        held=self.read(saved)
        self.assertEqual(held['status'],'shrine')
        self.assertNotIn('point',held)
        self.assertEqual(held['entrance'],dict(x=outside['x'],y=outside['y'],h=outside['h'],
                                               l='ground',estimated=False,entrance=True))
        self.assertEqual(self.read(dict(saved,x=930)),held)
        self.game.field.side_effect=Unavailable('loading')
        self.assertEqual(self.read(),held)
        # Reproduce the observed premature MainField report during the exit.
        self.game.field.side_effect=None
        self.game.transform.return_value=transform(137.02,-96.03,-104)
        self.game.require_gameplay.side_effect=Unavailable('interface')
        with patch('realtime.time.monotonic',return_value=10**9):
            self.assertEqual(self.read(),held)
        self.assertEqual(self.game.transform.call_count,1)
        self.game.transform.return_value=transform(915.08,-249.34,34)
        self.game.require_gameplay.side_effect=None
        fresh=self.read()
        self.assertEqual((fresh['status'],fresh['point']['x']),('live',915.08))
        self.game.field.side_effect=Shrine('Dungeon022')
        self.assertEqual(self.read()['entrance']['x'],915.08)

    def test_warp_cold_start_and_player_change(self):
        self.game.transform.return_value=transform(-2000,3210,670)
        self.read()
        self.game.field.side_effect=Shrine('Dungeon022')
        saved=dict(x=916,y=-258,h=34,l='ground',entrance=True)
        self.assertEqual(self.read(saved)['entrance']['x'],916)
        self.game.pid=102
        self.assertEqual(self.read()['entrance']['x'],915.5)
        self.last[2]['group']='p1u2'
        self.assertEqual(self.read(saved)['entrance']['x'],916)
        self.game.field.side_effect=Unavailable('interior')
        self.assertEqual(self.read(),dict(status='interior'))
        self.game.field.side_effect=Shrine('Dungeon999')
        self.assertIsNone(self.read(saved)['entrance'])
        self.last=('p1u2s00',*self.last[1:])
        self.assertEqual(self.read(),dict(status='pinned'))
        self.assertIsNone(self.tracker.visit)

    def test_race_during_actor_read(self):
        self.read()
        self.game.transform.return_value=transform(920,-262,33)
        self.game.field.side_effect=[None,Shrine('Dungeon022')]
        self.assertEqual(self.read()['entrance']['x'],917.98)


if __name__=='__main__':
    unittest.main()
