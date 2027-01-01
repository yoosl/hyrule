"""Run with --game for a complete offline build using the packaged worker."""
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import threading
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/'src'), str(ROOT/'.build/deps')]
import landscape_job as job
import stonegrove


def fake_archive(key='Landscape.exe'):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        z.writestr(key, b'no code')
    return buf.getvalue()


def pinned(data):
    return patch.multiple(job, SIZE=len(data), SHA256=hashlib.sha256(data).hexdigest())


class BuildTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.data = Path(temp.name)
        self.assets = SimpleNamespace(landscape=SimpleNamespace(complete=False))
        self.task = job.LandscapeJob(self.assets, ROOT, self.data)
        self.addCleanup(self.task.close)

    def finish(self):
        self.task.thread.join(10)
        self.assertFalse(self.task.busy)
        return self.task.issue

    def test_session_api(self):
        for value in (None, [], {}, {'action':'open'}, {'action':'folder','path':'a'}):
            with self.assertRaises(ValueError):
                self.task.command(value, None)
        self.assertFalse(self.task.command({'action':'folder'}, lambda *_:None)['busy'])
        self.assertIsNone(self.task.thread)

    def test_missing_game_never_downloads(self):
        with patch.object(job,'local_folders',return_value=[]), patch.object(job,'build_opener') as net:
            self.task.command({'action':'start'}, None)
            self.assertEqual(self.finish(), 'missing')
            self.task.command({'action':'folder'}, lambda *_:self.data)
            self.assertEqual(self.finish(), 'folder')
            net.assert_not_called()
        self.assertFalse(self.task.store.exists())

    def test_manual_selection_and_auto_fallback(self):
        folder = self.data/'游戏目录 with spaces'/'romfs'
        folder.mkdir(parents=True)
        for name in ('romfs.bin','index.json'):
            (folder/name).touch()
        with patch.object(job,'read_surface',return_value=b'grid'), \
             patch.object(job,'local_folders',return_value=[self.data,folder]):
            for path in (None, folder, folder.parent):
                self.assertEqual(job.game_folder(ROOT, path)[0], folder)

    def test_tool_integrity(self):
        data = fake_archive()
        target = self.data/'asset.zip'
        with pinned(data):
            for payload in (b'', data[:-1], data+b'!', bytes(len(data))):
                with self.assertRaisesRegex(job.Problem,'integrity'):
                    job.receive(io.BytesIO(payload), target, self.task.tick)
                target.unlink()
            job.receive(io.BytesIO(data), target, self.task.tick)
            job.unpack(target, self.data/'clean', self.task.check)
            target.write_bytes(bytes(len(data)))
            with self.assertRaisesRegex(job.Problem,'integrity'):
                job.unpack(target, self.data/'bad', self.task.check)
            self.assertFalse((self.data/'bad').exists())

    def test_stonegrove_cache(self):
        folder = self.data/'.landscape'
        folder.mkdir()
        surface = SimpleNamespace(home=self.data, get=lambda:b'base')
        def cache():
            return stonegrove.GroveCache(self.data, folder, surface)
        rocks = cache()
        self.assertIsNone(rocks(557))
        self.assertIsNone(rocks.pages)
        self.assertIsNone(rocks(129))  # No tools installed.
        self.task.store.mkdir()
        pages = {cell: str(cell).encode() for cell in stonegrove.CELLS}
        archive = fake_archive('ReadMesh.exe')
        rocks.archive.write_bytes(archive)
        with pinned(archive), patch.object(stonegrove,'local_folders',return_value=[self.data]), \
             patch.object(stonegrove,'read_surface',return_value=b'base'), \
             patch.object(stonegrove,'build',return_value=pages) as generate:
            self.assertEqual(rocks(129),b'129')
            self.assertEqual(rocks(218),b'218')
            self.assertEqual(cache()(96),b'96')
            generate.assert_called_once()
            rocks.path.write_bytes(stonegrove.MAGIC+b'broken')
            self.assertEqual(cache()(129),b'129')
            self.assertEqual(generate.call_count,2)
        rocks.archive.unlink()
        self.assertEqual(cache()(129),b'129')  # Offline restart.
        surface.get = lambda:b'other base'
        self.assertIsNone(cache()(129))
        rocks.path.write_bytes(b'unrelated')
        stonegrove._save(rocks.path, 'a'*64, pages)
        self.assertEqual(rocks.path.read_bytes(),b'unrelated')

    def test_archive_paths(self):
        for name in ('../escape','x/../outside','C:/bad','/bad','..\\escape','x:alternate'):
            raw = fake_archive(name)
            path = self.data/'tools.zip'
            path.write_bytes(raw)
            with pinned(raw), self.assertRaisesRegex(job.Problem, 'integrity'):
                job.unpack(path, self.data/'dest', self.task.check)

    def test_failed_rebuild_keeps_original(self):
        store = self.task.store
        old = store/('a'*32)
        old.mkdir(parents=True)
        (store/'current').write_text(old.name)
        (old/'sentinel').write_bytes(b'original')
        with patch.object(job,'game_folder',return_value=(ROOT,'b'*64)), \
             patch.object(job,'build_opener',side_effect=TimeoutError):
            self.task.command({'action':'start'}, None)
            self.assertEqual(self.finish(),'network')
            self.assertEqual(job.current(store),old)
            with patch.object(self.task,'tools'), patch.object(self.task,'build'):
                self.task.command({'action':'start'}, None)
                self.assertEqual(self.finish(),'invalid')
        self.assertEqual(job.current(store),old)
        self.assertEqual((old/'sentinel').read_bytes(),b'original')
        self.assertFalse(list(store.glob('job-*')))
        (store/'current').write_text('../bad')
        self.assertIsNone(job.current(store))

    def test_cancel_and_exclusive_job(self):
        waiting = threading.Event()
        def wait(*args):
            waiting.set()
            self.task.stop.wait(5)
            self.task.check()
        with patch.object(job,'game_folder',return_value=(ROOT,'0'*64)), \
             patch.object(self.task,'tools',side_effect=wait) as tools:
            self.task.command({'action':'start'},None)
            self.assertTrue(waiting.wait(4))
            for action in ('start','folder','offline'):
                self.assertTrue(self.task.command({'action':action},None)['busy'])
            self.task.command({'action':'cancel'},None)
            self.assertEqual(self.finish(),'cancelled')
            tools.assert_called_once()
        self.assertFalse(list(self.task.store.glob('job-*')))

    def test_cached_worker_and_offline_import(self):
        data = fake_archive()
        self.task.store.mkdir()
        supplied = self.data/'supplied.zip'
        supplied.write_bytes(data)
        with pinned(data), patch.object(job,'build_opener') as net:
            for n, archive in enumerate((supplied,None)):
                loc = self.data/str(n)
                loc.mkdir()
                self.assertEqual(self.task.tools(loc,archive).read_bytes(),b'no code')
            net.assert_not_called()


def installed():
    from service import Resources
    from stonegrove import CACHE, CELLS, GroveIndex
    with tempfile.TemporaryDirectory(dir=ROOT/'.build') as path:
        data = Path(path)
        assets = Resources()
        task = job.LandscapeJob(assets, ROOT, data)
        try:
            with patch.object(job,'build_opener') as network:
                task.command({'action':'offline'},lambda *_:ROOT/'.build'/job.PACKAGE)
                task.thread.join(1800)
                assert task.stage == 'done', task.status()
                network.assert_not_called()
            with patch.object(job, 'local_folders',return_value=[]):
                result = job.load_snapshot(ROOT,data)
                assert result.complete and len(result.surface.get()) == 2400000
                assert len(result.ground.cells)==750 and len(result.regions)==17
                if not result.ground.stonegrove:
                    cache = result.ground.folder.parent/CACHE
                    assert GroveIndex(cache).source == hashlib.sha256(result.surface.get()).hexdigest()
                    with patch('stonegrove.local_folders', return_value=[]):
                        assert all(result.ground.supplement(cell) for cell in CELLS)
                assert not list(task.store.glob('job-*'))
            print('PASS packaged offline generator, full validation and cached startup')
        finally:
            task.close()


if __name__=='__main__':
    if '--game' in sys.argv:
        sys.argv.remove('--game')
        installed()
    main()
