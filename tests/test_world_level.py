"""World XP rules, typed save fields and automatic slot selection. No game required."""
from pathlib import Path
import os
import runpy
import shutil
import struct
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / 'src'))
from saves import ARMOR, CHESTS, SIZES, Monitor, parse_save
from world_level import ACTORS, COUNTERS, LADDERS, calculate, milestones, valid_options

INDEX = {'armor': {}, 'chests': {}}
IDS = {record[0]: record[-1] for record in ACTORS}


def values(**enemies):
    counters = dict.fromkeys(COUNTERS, 0)
    for name, row in enemies.items():
        counters.update(zip(IDS[name], row, strict=True))
    return counters


def fixture(counters, extra=()):
    # Minimal synthetic progress record. Reverse key order and add a field of
    # the wrong type with the same hash to catch order/offset-based readers.
    fields = [(0, 6), (IDS['Enemy_Lynel_Dark'][0], 99), (0, 2)]
    fields += sorted(counters.items(), reverse=True) + list(extra)
    end = 32 + 8 * (len(fields) + 4)
    fields += [(0, 17), (ARMOR, end), (0, 32), (CHESTS, end + 72)]
    data = bytearray(SIZES[0])
    struct.pack_into('<III', data, 0, 0x01020304, 0, end)
    for n, pair in enumerate(fields):
        struct.pack_into('<II', data, 32 + 8*n, *pair)
    struct.pack_into('<I', data, end, 1)
    return bytes(data)


def slot(folder, counters, age):
    folder.mkdir(exist_ok=True, parents=True)
    p = folder / 'progress.sav'
    p.write_bytes(fixture(counters))
    os.utime(p, (time.time()-age, time.time()-age))
    return p


class WorldLevel(unittest.TestCase):
    def test_packaged_rules_location(self):
        with tempfile.TemporaryDirectory() as directory:
            archive = Path(directory)
            module = archive / 'world_level.py'
            shutil.copyfile(BASE/'src/world_level.py', module)
            (archive/'src/web').mkdir(parents=True)
            shutil.copyfile(BASE/'src/web/world-level.json', archive/'src/web/world-level.json')
            with patch.object(sys, 'frozen', True, create=True), patch.object(sys, '_MEIPASS', directory, create=True):
                self.assertEqual(runpy.run_path(str(module))['COUNTERS'], COUNTERS)

    def test_complete_zero_and_incomplete(self):
        self.assertEqual((len(ACTORS), len(COUNTERS)), (65, 325))
        self.assertEqual(parse_save(fixture(values()), INDEX)['level']['total'], 0)
        raw = values()
        key, _ = raw.popitem()
        partial = parse_save(fixture(raw), INDEX)
        self.assertEqual(partial['level'], dict(state='incomplete', read=324, expected=325))
        self.assertEqual(partial['owned'], [])
        for broken in (fixture(values(), [(key, 0)]), fixture({**raw, key: 0xffffffff})):
            level = parse_save(broken, INDEX)['level']
            self.assertEqual(level['state'], 'invalid')
            self.assertNotIn('total', level)

    def test_weighting_and_local_caps(self):
        raw = values(Enemy_Wizzrobe_Electric=(1, 0, 0, 1, 0),
                     Enemy_Bokoblin_Senior=(4, 1, 1, 0, 1),
                     Enemy_Lynel_Dark=(3, 2, 0, 13, 1),
                     Enemy_DungeonBoss_Gerudo=(1, 0, 0, 5, 1),
                     Enemy_DungeonBoss_Gerudo_Underground=(7, 1, 0, 0, 0),
                     Enemy_Ganondorf_Miasma=(1, 1, 0, 0, 0))
        d = parse_save(fixture(raw), INDEX)['level']
        self.assertEqual(d['base'], 5+60+360+300+200+800)
        self.assertEqual(d['bonus'], 2.5+37.5+360+90+100+80)
        self.assertEqual(d['total'], d['base']+d['bonus'])
        self.assertEqual(calculate(values(Enemy_Lynel_Dark=(0, 2, 3, 50, 0)))['total'], 0)
        self.assertEqual(calculate(values(Enemy_Lynel_Dark=(30, 0, 0, 45, 0)))['total'], 2400)

    def test_thresholds_and_ties(self):
        self.assertEqual(milestones(6608)[0]['remaining'], 59)
        self.assertEqual(milestones(6666.5)[0]['remaining'], .5)
        tied = milestones(6666)[0]['entries']
        self.assertIn(['Weapon_Lsword_124', 'Weapon_Lsword_124', 2], tied)
        self.assertIn(['Weapon_Shield_103', 'Weapon_Shield_103', 1], tied)
        self.assertGreater(milestones(6667)[0]['gate'], 6667)
        self.assertIn(3401, dict(LADDERS['enemy']))
        for kind, ladder in LADDERS.items():
            for gate, entries in ladder:
                self.assertEqual(len(entries), len(set(map(tuple, entries))))
                for start in (gate-1, gate):
                    item = next(m for m in milestones(start) if m['kind']==kind)
                    self.assertTrue(item['gate'] > start or item['remaining']==0)
                    if start < gate:
                        self.assertEqual(item['gate'], gate)
        d = calculate(dict.fromkeys(COUNTERS, 100))
        self.assertEqual(d['limit'], 14001)
        self.assertGreater(d['total'], d['limit'])
        self.assertTrue(all(not m['remaining'] for m in d['milestones']))

    def test_records_follow_current_save(self):
        with tempfile.TemporaryDirectory() as folder:
            home = Path(folder)
            a = home/'player-1'/'save'/('0'*16)/'slot_00'
            b = home/'player-2'/'save'/('1'*16)/'slot_02'
            c = home/'player-2'/'save-tx'/'ready-01'/'slot_02'
            p = slot(a, values(Enemy_Lynel_Dark=(1, 0, 0, 1, 0)), 30)
            slot(b, values(Enemy_Lynel_Dark=(4, 0, 0, 0, 0)), 20)
            slot(c, values(Enemy_Lynel_Dark=(2, 0, 0, 0, 0)), 10)
            reader = Monitor(INDEX, lambda: (home, None, ''))
            self.assertEqual(reader.get('auto')['level']['total'], 240)
            self.assertEqual(reader.get('p1u1')['level']['total'], 180)
            self.assertEqual(reader.get('p2u1s02')['level']['total'], 240)
            slot(c, values(), 6)
            self.assertEqual(reader.get('auto')['level']['total'], 0)
            self.assertEqual(reader.get('p1u1s00')['level']['total'], 180)
            self.assertEqual(reader.get('p3u1s00')['error'], 'missing')
            reader.select('file', p)
            self.assertEqual(reader.get('auto')['level']['total'], 180)
            self.assertEqual(p.read_bytes(), fixture(values(Enemy_Lynel_Dark=(1, 0, 0, 1, 0))))

    def test_options(self):
        self.assertTrue(valid_options(dict(show=False, position=None)))
        self.assertTrue(valid_options(dict(show=True, position=[0, 300])))
        for invalid in (None, {}, dict(show=1, position=None), dict(show=True, position=[-1, 10]),
                        dict(show=True, position=[False, 80]), dict(show=False, position=[100])):
            self.assertFalse(valid_options(invalid))


if __name__ == '__main__':
    unittest.main()
