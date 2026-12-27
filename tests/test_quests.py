"""Regression tests for the journal. No installation or player files required."""
from pathlib import Path
from collections import Counter
import sys
import struct
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from quests import catalog, _plain
from saves import parse_save, ARMOR, CHESTS
from atlas_data import manifest_version


class Adventure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        data, cls.fields = catalog(ROOT/'src/web')
        cls.quests, cls.shrines = data['quests'], data['shrines']

    def test_integrity(self):
        self.assertEqual(Counter(q['type'] for q in self.quests), {0:23, 1:60, 2:31, 3:139})
        self.assertEqual(len(self.fields), 253)
        ids = {q['id']:q for q in self.quests}
        self.assertEqual(len(ids), 253)
        for q in self.quests:
            self.assertTrue(all(q['name']))
            self.assertTrue(any(s['points'] for s in q['steps']))
            for key, n in q.get('requires', []):
                self.assertTrue(0 <= n <= len(ids[key]['steps']))
                self.assertNotEqual(key, q['id'])
            for key in q.get('related', []):
                self.assertIn(key, ids)
            for s in q['steps']:
                for level,x,y,h,npc in s['points']:
                    self.assertTrue(level in (0,1,2) and abs(x)<=6000 and abs(y)<=5000)
            if q['type']==2:
                self.assertEqual(self.shrines[q['shrine']]['quest'], q['id'])
        self.assertEqual([s['id'] for s in self.shrines], list(range(152)))
        for s in self.shrines:
            self.assertEqual(len(s['guide']),3)
            self.assertTrue(all(len(x)>=1 and all(x) for x in s['guide']))
            self.assertTrue(s['room']['boxes'])
            self.assertNotEqual(s['room']['start'], s['room']['goal'])

    def test_stages(self):
        def parse(rows):
            rows += [(0,17),(ARMOR,8192),(0,32),(CHESTS,8704)]
            b = bytearray(10000)
            struct.pack_into('<III', b, 0, 0x01020304, 0, 32+8*len(rows))
            for i,row in enumerate(rows):
                struct.pack_into('<II', b, 32+8*i, *row)
            struct.pack_into('<I', b, 8192, 1)
            before = bytes(b)
            result = parse_save(b, dict(armor={},chests={},quests=self.fields))
            self.assertEqual(bytes(b),before)
            return result['quests']
        for select in (0,1,2,-1):
            values = [(k, list(states)[select]) for k, (_,states) in self.fields.items()]
            expected = {q['id']:select-1 if select>=0 else len(q['steps']) for q in self.quests}
            self.assertEqual(parse([(0,6),*values]),expected)
        key = next(iter(self.fields))
        self.assertEqual(parse([(0,2),values[0],(0,6),(key,0)]),{})

    def test_wire_version(self):
        self.assertEqual(manifest_version('v1.3.0'),'v1.3')
        self.assertEqual(manifest_version('v1.0'),'v1.0')
        self.assertEqual(manifest_version('v1.3.10'),'v1.3.10')

    def test_controls(self):
        raw='前'.encode('utf-16-le')+struct.pack('<5H',14,0,3,2,0xffff)+'後'.encode('utf-16-le')
        self.assertEqual(_plain(raw),'前後')


if __name__=='__main__':
    unittest.main()
