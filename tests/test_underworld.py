"""Local Depths cache, generation failure handling and landmark placement."""
import hashlib
import json
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE/'src'), str(BASE/'.build/deps')]
from depths import Depths
from underworld import (Bundle, Directory, UnderworldJob, ground_rocks,
                        support_decks, ACTORS, EXCLUDE, HEADER)


class DetailTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root/'data'
        self.depths = Depths(self.root, self.data)
        self.grid = struct.pack('<h', -2080)*1200000
        self.depths.save(self.grid)
        self.path = self.depths.file.with_name('depths-detail-v1.bin')
        with self.path.open('wb') as stream:
            dst = Bundle(stream)
            for i in range(1280):
                dst.put('h'+str(i), b'sample')
            dst.put('catalog', b'[[],[],[]]')
            dst.finish(dict(roots=120, pages=1280, cells=0, models=0),
                       hashlib.sha256(self.grid).hexdigest())
        self.job = UnderworldJob(self.root, self.data, self.depths)
        self.addCleanup(self.job.close)

    def test_revisions_clear_and_mismatched_base(self):
        rev = self.job.status()['version']
        self.assertTrue(rev)
        self.assertEqual(self.job.read(rev,'h1279'), b'sample')
        self.assertIsNone(self.job.read('old','h0'))
        self.assertIsNone(self.job.read(rev,'../../something'))
        self.depths.grid = bytes(len(self.grid))
        self.assertEqual(self.job.status()['version'], '')
        self.assertIsNone(self.job.read(rev, 'catalog'))
        self.depths.grid = self.grid
        self.assertEqual(self.job.status()['version'], rev)
        with self.assertRaises(ValueError):
            self.job.command({'action':'clear','file':'other'},None)
        self.assertFalse(self.job.command({'action':'clear'},None)['ready'])
        self.assertFalse(self.path.exists())
        self.assertEqual(Depths(self.root, self.data).get(), self.grid)

    def test_corrupt_record_and_index(self):
        rev = self.job.status()['version']
        raw = bytearray(self.path.read_bytes())
        raw[HEADER.size+1] ^= 1
        self.path.write_bytes(raw)
        self.assertIsNone(self.job.read(rev, 'h0'))
        self.assertEqual(self.job.status()['issue'], 'invalid')
        self.assertEqual(self.job.read(rev, 'h1'), b'sample')
        raw[-1] ^= 1
        self.path.write_bytes(raw)
        with self.assertRaises(ValueError):
            Directory(self.path)

    def test_cancel_and_missing_install_keep_last_good_data(self):
        before = self.path.read_bytes()
        with patch('underworld.local_folders',return_value=[]):
            self.job.run(None,None)
        self.assertEqual(self.job.status()['issue'], 'missing')
        self.job.stop.set()
        with patch.object(self.job, 'game',return_value=(self.root,self.grid)):
            self.job.run(None,None)
        self.assertEqual(self.job.status()['issue'], 'cancelled')
        self.assertTrue(self.job.status()['ready'])
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(self.depths.get(), self.grid)

    def test_ceiling_rock_and_gallery(self):
        def at(y, x=0):
            return [x,y,0,0,0,0,1,1,1]
        stones = 'MinusObj_Rock_A_01'
        posts = 'DgnObj_Zonau_A_64'
        scene = {stones:[at(-519),at(-200)], posts:[],
                 'MinusObj_UDSpot_C_01':[at(-520)],
                 'DgnObj_Zonau_A_09':[at(-485,60),at(-485,900)]}
        self.assertEqual(ground_rocks(scene,self.grid), 1)
        self.assertEqual(scene[stones], [at(-519)])
        self.assertEqual(support_decks(scene),8)
        self.assertEqual(min(row[1] for row in scene[posts]), -505)
        self.assertEqual(max(row[1]+10*row[7] for row in scene[posts]), -485)
        self.assertTrue(ACTORS.match('MiunsObj_LargeDungeonFire_A_01'))
        self.assertTrue(EXCLUDE.search('DgnObj_Zonau_A_56'))

    def test_local_detail(self):
        path = BASE/'data'/'.landscape-local'/self.path.name
        if not path.is_file():
            self.skipTest('No personal map generated')
        d = Directory(path)
        with path.open('rb') as f:
            models, zones, anchors = json.loads(d.read(f,'catalog'))
            self.assertEqual(len(models),d.counts['models'])
            self.assertEqual(len(zones),d.counts['cells'])
            self.assertEqual(sum(1 for a in anchors if a[-1]=='arena'),6)
            self.assertEqual(sum(1 for a in anchors if a[-1]=='mine'),10)
            self.assertEqual(sum(1 for a in anchors if a[-1]=='foot'),120+d.counts['camps'])
            self.assertIn('MiunsObj_LargeDungeonFire_A_01',{m[0] for m in models})
            self.assertNotIn('DgnObj_Zonau_A_56',{m[0] for m in models})
            for i in range(1280):
                self.assertEqual(len(d.read(f,'h'+str(i))), 135200)
            for i, (_, hi, lo, *bounds) in enumerate(models):
                self.assertGreater(hi,lo)
                self.assertTrue(all(map(math.isfinite,bounds)))
                self.assertTrue(d.read(f,'m'+str(i*2)))
                if lo:
                    self.assertTrue(d.read(f,'m'+str(i*2+1)))
            total = 0
            for key, count, *bounds in zones:
                data = d.read(f,'s'+str(key))
                self.assertEqual(len(data),40*count)
                for model, *row in struct.iter_unpack('<I9f',data):
                    self.assertLess(model,len(models))
                    self.assertTrue(all(map(math.isfinite,row)))
                    self.assertTrue(all(bounds[j]<=row[j]<=bounds[j+3] for j in range(3)))
                    total += 1
            self.assertEqual(total,d.counts['objects'])


if __name__=='__main__':
    unittest.main()
