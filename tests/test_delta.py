"""Exercise only disposable program fixtures. No signing keys or network needed."""
import hashlib
import random
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
import binary_delta as codec
from updates import ACTIVE, Updates, UpdateError, program_name


def item(data):
    return {'sha256': hashlib.sha256(data).hexdigest(), 'size': len(data)}


class Format(unittest.TestCase):
    def test_round_trip(self):
        original = random.Random(131).randbytes(180000)
        for target in (original[:-500], original[1:]+b'new',
                       b'hello'+original[:90000]+b'world'+original[90000:],
                       original[50000:]+original[:15000]*2):
            spec, blob = codec.build(original, target)
            self.assertLess(len(blob), len(target)//2)
            self.assertEqual(codec.apply(original, blob, spec, item(target)), target)
            self.assertEqual(codec.build(original, target), (spec, blob))
            with self.assertRaises(ValueError):
                codec.apply(original[:-1], blob, spec, item(target))
        self.assertIsNone(codec.build(original, original))
        self.assertIsNone(codec.build(original, random.Random(99).randbytes(32000)))

    def test_bad_instructions(self):
        source = b'a'*2000
        word = codec.WORD.pack
        copy = word(codec.COPY+1000)+word(0)
        for ops in (word(0), word(1), word(codec.COPY+1000)+word(1999),
                    word(codec.COPY+5000), copy+b'x', word(1000)+b'z'*1000,
                    b'x'*(codec.MAX_RUNS*8+2048)):
            blob = codec.MAGIC+zlib.compress(ops)
            spec = dict(item(blob), format=codec.FORMAT, base=codec.sha(source))
            with self.assertRaises(ValueError):
                codec.apply(source, blob, spec, item(source[:1000]))
        valid = codec.MAGIC+zlib.compress(copy)
        for blob in (valid[:-1], valid+b'junk', b'other'+valid[5:]):
            spec = dict(item(blob), format=codec.FORMAT, base=codec.sha(source))
            with self.assertRaises(ValueError):
                codec.apply(source, blob, spec, item(source[:1000]))


class Transfer(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=ROOT)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.old = random.Random(2).randbytes(350000)
        self.new = self.old[:150000]+random.Random(3).randbytes(100000)+self.old[150000:]
        self.spec, self.blob = codec.build(self.old, self.new)
        self.previous = dict(version='v1.3.1', brand='hyrule', files={'program':item(self.old)})
        self.release = dict(version='v1.3.2', brand='hyrule', notes=['fixture'],
                            files={'program':item(self.new)}, delta=self.spec)
        self.feed = self.root/'UpdateFeed'
        self.objects = self.feed/'objects'
        self.objects.mkdir(parents=True)
        self.program = self.root/program_name(self.previous)
        self.program.write_bytes(self.old)
        self.full = self.objects/codec.sha(self.new)
        self.patchfile = self.objects/self.spec['sha256']
        self.full.write_bytes(self.new)
        self.patchfile.write_bytes(self.blob)
        (self.root/ACTIVE).write_bytes(b'old')
        (self.feed/'latest.json').write_bytes(b'new')
        # Isolate transport logic from the native signature verifier. The
        # portable client tests exercise the real signer and installer.
        self.verifier = patch('updates.verify', side_effect=lambda raw, fresh:
                              {b'old': self.previous, b'new': self.release}[raw])
        self.verifier.start()
        self.addCleanup(self.verifier.stop)
        self.client = Updates(self.root,self.root/'prefs',self.root,'v1.3.1')
        self.stage = self.client.stage(b'new')

    def ready(self):
        self.assertEqual(self.client.view['phase'],'ready')
        self.assertEqual(self.client.view['total'],self.client.view['done'])
        self.assertEqual((self.stage/codec.sha(self.new)).read_bytes(),self.new)
        self.assertEqual(self.program.read_bytes(),self.old)
        self.assertEqual((self.root/ACTIVE).read_bytes(),b'old')

    def test_patch_only_and_missing_resource(self):
        self.release['files']['land.json'] = item(b'new map')
        (self.objects/codec.sha(b'new map')).write_bytes(b'new map')
        self.full.unlink()
        self.client.check()
        self.assertTrue(self.client.view['delta'])
        self.assertEqual(self.client.view['savedBytes'],len(self.new)-len(self.blob))
        self.assertEqual(self.client.view['total'],len(self.blob)+7)
        self.client.download()
        self.ready()
        self.assertEqual((self.stage/codec.sha(b'new map')).read_bytes(),b'new map')
        self.assertFalse((self.stage/self.spec['sha256']).exists())
        self.client.check()
        self.assertFalse(self.client.view['delta'])
        self.assertEqual(self.client.view['done'],self.client.view['total'])

    def test_unsuitable(self):
        for change in (dict(base='0'*64),dict(format='other'),dict(size=len(self.new)),
                       dict(size=True),dict(sha256='../unsafe'),dict(sha256=codec.sha(self.new))):
            self.release['delta'] = dict(self.spec,**change)
            self.client.check()
            self.assertFalse(self.client.view['delta'])
        self.release.pop('delta')
        self.client.check()
        self.assertFalse(self.client.view['delta'])
        self.client.download()
        self.ready()

    def test_prefer_resumed_full(self):
        self.stage.mkdir(parents=True)
        (self.stage/(codec.sha(self.new)+'.part')).write_bytes(self.new[:-10])
        self.client.check()
        self.assertFalse(self.client.view['delta'])
        self.assertEqual(self.client.view['total']-self.client.view['done'],10)
        self.client.download()
        self.ready()

    def test_pause_resume(self):
        self.client.check()
        original = self.client.change
        def pause(**fields):
            original(**fields)
            if fields.get('done',0)>=65536:self.client.stop.set()
        with patch.object(self.client,'change',side_effect=pause):
            self.client.change(phase='downloading')
            self.client.run(self.client.download)
        self.assertEqual(self.client.view['phase'],'paused')
        self.assertEqual(self.client.view['done'],65536)
        self.client.stop.clear()
        self.client.check()
        self.assertEqual(self.client.view['done'],65536)
        with patch.object(self.client,'stream',wraps=self.client.stream) as stream:
            self.client.download()
            self.assertEqual(stream.call_args.args[2],65536)
        self.ready()

    def test_patch_corruption(self):
        self.client.check()
        self.patchfile.write_bytes(self.blob[:-1]+bytes([self.blob[-1]^1]))
        self.client.download()
        self.ready()
        self.assertTrue(self.client.view['fallback'])
        self.assertEqual(self.client.view['total'],len(self.new))

    def test_reconstruction_failure(self):
        self.client.check()
        with patch.object(codec,'apply',side_effect=ValueError('bad target')):
            self.client.download()
        self.ready()
        self.assertTrue(self.client.view['fallback'])

    def test_missing_patch(self):
        self.patchfile.unlink()
        self.client.check()
        self.client.download()
        self.ready()
        self.assertTrue(self.client.view['fallback'])

    def test_wrong_base(self):
        self.program.write_bytes(self.old[::-1])
        self.client.check()
        self.assertFalse(self.client.view['delta'])
        self.assertEqual(self.client.view['total'],len(self.new))

    def test_invalid_full_fails_closed(self):
        self.patchfile.unlink()
        self.full.write_bytes(b'bad')
        self.client.check()
        with self.assertRaises(UpdateError):
            self.client.download()
        self.assertFalse((self.stage/codec.sha(self.new)).exists())
        self.assertEqual(self.program.read_bytes(),self.old)

    def test_offline_package(self):
        class Offline:
            path = Path('update.zip')
            def manifest(self):return b'new'
            def member(self,release,k,repair=False):return 'payload/app.exe'
            def open(obj,name):return self.full.open('rb')
        self.client.check(Offline())
        self.assertFalse(self.client.view['delta'])
        self.client.download()
        self.ready()


if __name__=='__main__':
    unittest.main()
