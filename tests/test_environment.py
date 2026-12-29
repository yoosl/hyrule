"""Deterministic samples. No game process, personal profile or network required."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from environment import (CLOCK_TABLE, DEFAULTS, ENV_TABLE, Environment, WEATHER,
                         WEATHER_TABLE, WORLD_SLOT, WORLD_TABLE, read_environment)
from realtime import LiveTracker, Unavailable


class Field:
    base = 0x100000
    world, env, clock = 0x10000, 0x11000, 0x12000
    skies = (0x13000, 0x14000, 0x15000)
    paused = False

    def __init__(self):
        self.scene = Mock(return_value=7)
        self.field = Mock()
        self.ptrs = {self.base + WORLD_SLOT: self.world, self.world: self.base + WORLD_TABLE,
                     self.world + 184: self.env, self.env: self.base + ENV_TABLE,
                     self.env + 16: self.clock, self.clock: self.base + CLOCK_TABLE}
        self.data = {self.env + 244: struct.pack('<ff', 0, 0)}
        for i, sky in enumerate(self.skies):
            self.ptrs[self.env + 576 + 8*i] = sky
            self.ptrs[sky] = self.base + WEATHER_TABLE
            self.data[sky + 68] = struct.pack('<i', i)
        self.set_clock(82017.56)

    def set_clock(self, seconds, override=None):
        raw = bytearray(84)
        struct.pack_into('<f', raw, 32, seconds)
        if override is not None:
            raw[2] = 2
            struct.pack_into('<f', raw, 80, override)
        self.data[self.clock + 8] = raw

    def ptr(self, address):
        return self.ptrs[address]

    def read(self, address, length):
        raw = self.data[address]
        assert len(raw) == length
        return raw

    def require_gameplay(self):
        if self.paused:
            raise Unavailable('interface')


class Reading(unittest.TestCase):
    def setUp(self):
        self.game = Field()

    def test_clock_and_override(self):
        for seconds, expected in [(0,0), (299.9,0), (300,5), (82017.56,1365), (86399,1435)]:
            self.game.set_clock(seconds)
            self.assertEqual(read_environment(self.game), (expected, 'cloudy'))
        self.game.set_clock(350, 43200)
        self.assertEqual(read_environment(self.game), (720, 'cloudy'))
        for invalid in [-1, 86400, float('inf'), float('nan')]:
            self.game.set_clock(invalid)
            with self.assertRaisesRegex(Unavailable, 'loading'):
                read_environment(self.game)

    def test_local_weather(self):
        g = self.game
        for a, b, expected in [(.5,.5,'cloudy'), (.6,.4,'clear'), (.9,.6,'rain')]:
            g.data[g.env + 244] = struct.pack('<ff', a, b)
            self.assertEqual(read_environment(g)[1], expected)
        for code, name in enumerate(WEATHER):
            g.data[g.skies[2] + 68] = struct.pack('<i', code)
            self.assertEqual(read_environment(g)[1], name)
        for code in (-1, len(WEATHER)):
            g.data[g.skies[2] + 68] = struct.pack('<i', code)
            with self.assertRaisesRegex(Unavailable, 'loading'):
                read_environment(g)
        for weight in (float('nan'), -1, 1.1):
            g.data[g.env + 244] = struct.pack('<ff', weight, 0)
            with self.assertRaisesRegex(Unavailable, 'loading'):
                read_environment(g)

    def test_version_and_scene_guards(self):
        g = self.game
        for ptr in (g.world, g.env, g.clock, g.skies[1]):
            g.ptrs[ptr] += 8
            with self.assertRaisesRegex(Unavailable, 'version'):
                read_environment(g)
            g.ptrs[ptr] -= 8
        g.scene.side_effect = [7, 8]
        with self.assertRaisesRegex(Unavailable, 'loading'):
            read_environment(g)

    def test_disabled_fields_are_not_read(self):
        g = self.game
        del g.data[g.clock + 8]
        self.assertEqual(read_environment(g, clock=False), (None, 'cloudy'))
        g.set_clock(0)
        del g.data[g.env + 244]
        self.assertEqual(read_environment(g, weather=False), (0, None))


class Sync(unittest.TestCase):
    def setUp(self):
        profile = tempfile.TemporaryDirectory()
        self.addCleanup(profile.cleanup)
        self.home = Path(profile.name)
        self.env = Environment(self.home)
        self.live = LiveTracker()
        self.game = self.live.game = Field()
        self.now = time.monotonic()

    def sample(self, elapsed, status='live', scope='alice'):
        self.env.observe(self.live, scope, status, self.now + elapsed)
        return self.env.snapshot(self.now + elapsed)

    def configure(self, preview=False, **options):
        self.env.configure(dict(options=dict(DEFAULTS, **options),preview=preview),
                           lambda path, obj: path.write_text(json.dumps(obj), encoding='utf8'))

    def test_paused_and_reconnected(self):
        self.game.paused = True
        start = self.sample(0)
        self.assertEqual(start, dict(minute=1365,weather='cloudy',source='held',status='paused'))
        self.game.set_clock(0)
        self.assertEqual(self.sample(1), start)
        self.game.paused = False
        self.assertEqual(self.sample(2)['minute'], 0)
        self.game.set_clock(7200)
        self.assertEqual(self.sample(2.1)['minute'], 0)
        self.assertEqual(self.sample(3)['minute'], 120)
        self.assertEqual(self.env.snapshot(self.now + 7)['status'], 'disconnected')
        for status in ('shrine','interior','loading','offline'):
            r = self.sample(8, status)
            self.assertEqual((r['source'],r['status'],r['minute']), ('held',status,120))
        self.game.set_clock(300)
        self.assertEqual(self.sample(9), dict(minute=5,weather='cloudy',source='live',status='live'))

    def test_invalid_or_switched_profile(self):
        self.sample(0)
        self.assertEqual(self.env.public('bob'), {})
        self.assertEqual(self.sample(1, 'offline', 'bob')['source'], 'example')
        self.assertEqual(self.env.public('bob'), {})
        self.sample(2)
        self.game.ptrs[self.game.clock] += 8
        self.assertEqual(self.sample(3)['status'], 'version')
        self.assertEqual(self.env.public('alice'), {})
        self.game.ptrs[self.game.clock] -= 8
        self.game.field.side_effect = Unavailable('loading')
        self.assertEqual(self.sample(4)['source'], 'example')
        self.game.field.side_effect = None
        for status in ('pinned','profile','denied','version','waiting','off'):
            self.assertEqual(self.sample(5)['source'], 'live')
            self.assertEqual(self.sample(5, status)['source'], 'example')

    def test_controls_and_phone(self):
        self.sample(0)
        self.assertEqual(set(self.env.public('alice')['environment']), {'source','status','minute','weather'})
        self.configure(weather=False)
        self.assertIsNone(self.env.public('alice')['environment']['weather'])
        self.configure(clock=False, weather=False)
        self.assertEqual(self.env.public('alice'), {})
        self.game.scene.reset_mock()
        self.assertEqual(self.sample(1)['status'], 'off')
        self.game.scene.assert_not_called()
        self.configure(preview=True, kind='snow', minute=1127)
        self.assertEqual(self.env.public(None)['environment'],
                         dict(minute=1127,weather='snow',source='preview',status='preview'))
        fresh = Environment(self.home)
        self.assertFalse(fresh.preview)
        self.assertEqual(fresh.options['minute'], 1127)
        self.configure(preview=True, share=False)
        self.assertEqual(self.env.public('alice'), {})
        self.configure()
        self.assertEqual(self.sample(2)['minute'], 1365)

    def test_lighting_upgrade_and_persistence(self):
        old = dict(visible=False, clock=True, weather=False, share=False, minute=312, kind='snow')
        self.env.path.write_text(json.dumps(old), encoding='utf8')
        restored = Environment(self.home)
        self.assertEqual(restored.options, dict(old, lighting=True, strength=100))
        self.configure(lighting=False, strength=55)
        self.assertEqual(Environment(self.home).options, dict(DEFAULTS, lighting=False, strength=55))
        self.assertEqual(self.sample(0)['minute'], 1365)
        self.assertEqual(set(self.env.public('alice')['environment']), {'source','status','minute','weather'})

    def test_settings_validation(self):
        for opts in [dict(minute=True), dict(minute=1440), dict(kind='invalid'), dict(share=1), dict(other=1),
                     dict(lighting=1), dict(strength=True), dict(strength=9), dict(strength=101)]:
            with self.assertRaises(ValueError):
                self.configure(**opts)
        self.env.path.write_text('{"clock":', encoding='utf8')
        self.assertEqual(Environment(self.home).options, DEFAULTS)


if __name__ == '__main__':
    unittest.main()
