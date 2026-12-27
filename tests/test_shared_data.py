"""K12. Test the actual release writer and resolver against disposable fixture files."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'src'),str(ROOT/'tools')]
from atlas_data import FILES,DataError,data_folder,inventory,resolve_files,update_path
import publish


class SharedData(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.data=self.root/'data'
        (self.data/'hd').mkdir(parents=True)
        for key in FILES:
            (self.data/key).write_bytes(key.encode())
        for n in ('使用说明.md','更新日志.md'):
            (self.root/n).write_text(n,'utf8')
        self.exe=self.root/publish.exe.name
        self.exe.write_bytes(b'test')
        self.original=inventory(self.data)
        self.base=dict(resources=self.original,version='v1.0')
        self.install=self.root/'target'

    def pack(self,name,base=None):
        with patch.multiple(publish,ROOT=self.root,exe=self.exe,licenses=lambda:b'test'):
            path=self.root/name
            included=publish.write_package(path,inventory(self.data),base)
        with zipfile.ZipFile(path) as archive:
            self.assertIsNone(archive.testzip())
            archive.extractall(self.install if base else self.root/'full')
        return included

    def test_portable_and_no_change(self):
        (self.data/'unrelated.sav').write_bytes(b'not a resource')
        self.assertEqual(set(self.pack('all.zip')),set(FILES))
        dest=self.root/'full'/publish.NAME
        self.assertTrue((dest/self.exe.name).is_file())
        self.assertFalse((dest/'data/unrelated.sav').exists())
        self.assertEqual(len(resolve_files(data_folder(dest),self.original)),23)
        self.assertEqual(self.pack('update.zip',self.base),{})
        self.assertFalse((self.install/'data').exists())

    def test_one_changed_tile_and_one_json_old_version_still_runs(self):
        self.pack('full.zip')
        self.install=self.root/'full'/publish.NAME
        for key in ('hd/sky-1.zip','land.json'):
            (self.data/key).write_bytes(b'new data')
        new=inventory(self.data)
        self.assertEqual(set(self.pack('patch.zip',self.base)),{'hd/sky-1.zip','land.json'})
        folder=self.install/'data'
        older=resolve_files(folder,self.original)
        current=resolve_files(folder,new)
        self.assertEqual(older['land.json'].read_bytes(),b'land.json')
        self.assertEqual(current['land.json'].read_bytes(),b'new data')
        self.assertEqual(older['images.zip'],current['images.zip'])
        current['land.json'].write_bytes(b'bad data')
        with self.assertRaisesRegex(DataError,'land.json'):
            resolve_files(folder,new)
        self.assertEqual(resolve_files(folder,self.original),older)

    def test_missing_corrupted_and_fallback(self):
        self.assertEqual(data_folder(self.root/'elsewhere'),self.root/'elsewhere/data')
        with self.assertRaisesRegex(DataError,'23'):
            resolve_files(self.root/'absent',self.original)
        key='hd/ground-4.zip'
        with self.assertRaises(ValueError):
            update_path('../fake','a'*64)
        other=self.data/update_path(key,self.original[key])
        other.parent.mkdir(parents=True)
        other.write_bytes(b'bad')
        self.assertEqual(resolve_files(self.data,self.original)[key],self.data/key)
        (self.data/key).write_bytes(b'bad')
        with self.assertRaisesRegex(DataError,key):
            resolve_files(self.data,self.original)

    def test_reject_legacy_reference(self):
        location=self.root/'versions'
        location.mkdir()
        (location/'v0.1.json').write_text(json.dumps(dict(version='v0.1')),'utf8')
        with patch.object(publish,'manifest',location/'latest.json'):
            with self.assertRaises(SystemExit):
                publish.choose_base('v0.1')


if __name__=='__main__':
    unittest.main()
