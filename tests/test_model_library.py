"""Model management tests. Use isolated storage and an in-memory download."""
import hashlib
import io
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'.build/deps')]

import landscape_job as job
import model_library as library
from depths import BYTES, Depths
from underworld import UnderworldJob


class Models(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.data = self.home/'data'
        self.store = self.data/'.landscape-local'
        self.store.mkdir(parents=True)
        assets = SimpleNamespace(landscape=job.load_snapshot(self.home,self.data))
        assets.set_landscape = lambda s:setattr(assets,'landscape',s)
        base = Depths(self.home,self.data)
        self.atlas = SimpleNamespace(assets=assets,depths=base,
            landscape_job=job.LandscapeJob(assets,self.home,self.data),
            underworld=UnderworldJob(self.home,self.data,base))
        self.models = library.ModelLibrary(self.atlas,self.home,self.data)
        self.addCleanup(self.models.tools.close)

    def command(self, key, action='clear', choose=None):
        return self.models.command(dict(target=key,action=action),choose)

    def test_allowlist_and_shared_job_lock(self):
        for payload in [None, {}, {'target':'../data','action':'clear'},
                        dict(target='tools',action='clear',path='data'),
                        dict(target='ground',action='offline')]:
            with self.assertRaises(ValueError):
                self.models.command(payload,None)
        self.atlas.depths.save(bytes(BYTES))
        self.atlas.underworld.busy=True
        self.command('base')
        self.assertTrue(self.atlas.depths.file.exists())
        with self.assertRaises(ValueError):
            self.models.legacy('ground',{'action':'start'},None)
        self.command('depths','cancel')
        self.assertTrue(self.atlas.underworld.stop.is_set())

    def test_keep_unrelated_files_and_remove_both_surface_formats(self):
        key='b'*32
        active=self.store/key
        (self.store/'current').write_text(key)
        (self.data/'map.bin').write_bytes(b'atlas')
        unrelated=[]
        for folder in [self.data/'.landscape',active/'.landscape']:
            (folder/'ground').mkdir(parents=True)
            (folder/'ground/index.json').write_text('{"format":"HGT1","cells":[7]}')
            (folder/'ground/7.bin').write_bytes(b'tile')
            (folder/'castle.bin').write_bytes(b'HYL1region')
            (folder/library.GROVE_CACHE).write_bytes(library.GROVE_MAGIC+b'rocks')
            for f in [folder/'ground/8.bin',folder/'village.bin',folder/'notes.txt']:
                f.write_bytes(b'unrelated')
                unrelated.append(f)
        (active/'grid.sha256').write_bytes(b'f'*64)
        (active/'.landscape/surface.bin').write_bytes(b'grid')
        self.atlas.depths.save(bytes(BYTES))
        result=self.models.command({'action':'status'},None)
        self.assertGreater(result['ground']['size'],64)
        result=self.command('ground')
        self.assertEqual(result['ground']['size'],0)
        self.assertFalse(result['ground']['issue'])
        self.assertTrue(result['base']['ready'])
        self.assertTrue(self.atlas.depths.file.exists())
        self.assertFalse((self.store/'current').exists())
        self.assertEqual((self.data/'map.bin').read_bytes(),b'atlas')
        for f in unrelated:
            self.assertEqual(f.read_bytes(),b'unrelated')
        for folder in [self.data/'.landscape',active/'.landscape']:
            self.assertFalse((folder/'ground/7.bin').exists())
            self.assertFalse((folder/'castle.bin').exists())
            self.assertFalse((folder/library.GROVE_CACHE).exists())
        self.assertFalse(list(self.store.glob('remove-*')))

    def test_locked_region_restores_map(self):
        folder=self.data/'.landscape'
        folder.mkdir()
        files=[folder/'castle.bin',folder/'peaks.bin']
        for path in files:
            path.write_bytes(b'HYL1region')
        original=Path.rename
        def fail_one(path,dest):
            if path==files[1]:
                raise PermissionError()
            return original(path,dest)
        with patch.object(Path,'rename',fail_one):
            self.assertEqual(self.command('ground')['ground']['issue'],'disk')
        for path in files:
            self.assertEqual(path.read_bytes(),b'HYL1region')
        self.assertFalse(list(self.store.glob('remove-*')))

    def test_verified_download_invalid_import_and_independent_clear(self):
        raw=b'pinned tools'
        expected=dict(SIZE=len(raw),SHA256=hashlib.sha256(raw).hexdigest())
        package=self.models.tools
        response=io.BytesIO(raw)
        response.status=200
        with patch.multiple(job,**expected),patch.multiple(library,**expected),patch.object(job,'build_opener') as net:
            net.return_value.open.return_value=response
            self.command('tools','start')
            package.thread.join(5)
            self.assertTrue(package.status()['ready'])
            invalid=self.home/'invalid.zip'
            invalid.write_bytes(bytes(len(raw)))
            self.command('tools','offline',lambda *_:invalid)
            package.thread.join(5)
            self.assertEqual(package.status()['issue'],'integrity')
            self.assertEqual(package.path.read_bytes(),raw)
            self.assertEqual(net.call_count,1)
            self.atlas.depths.save(bytes(BYTES))
            self.command('tools')
            self.assertFalse(package.path.exists())
            self.assertTrue(self.atlas.depths.file.exists())
            self.assertTrue(invalid.exists())


if __name__=='__main__':
    main()
