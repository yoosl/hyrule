"""K12. Test the actual release writer and resolver against disposable fixture files."""
import base64, json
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

    def test_paired_archives_are_immutable(self):
        out=self.root/'out'
        out.mkdir()
        (out/publish.ENTRY).write_bytes(b'MZ'+b'x'*2046)
        base=dict(self.base,archive_sha256='a'*64)
        (self.root/'更新日志.md').write_text('# hyrule\n\n## '+publish.VERSION+'\n','utf8')
        (self.data/'land.json').write_bytes(b'updated')
        inputs={'program':self.exe,**{k:self.data/k for k in FILES}}
        files={k:dict(size=p.stat().st_size,sha256=publish.sha(p)) for k,p in inputs.items()}
        info=dict(version=publish.VERSION,brand='hyrule',files=files,entryHashes={
            'hyrule.exe':publish.sha(out/publish.ENTRY),
            **{n:publish.sha(self.root/n) for n in ('使用说明.md','更新日志.md')}})
        raw=json.dumps(dict(payload=base64.b64encode(json.dumps(info).encode()).decode())).encode()
        (out/publish.ACTIVE).write_bytes(raw)
        full=self.root/'发行包'/(publish.NAME+'.zip')
        record=self.root/'versions'/(publish.VERSION+'.json')
        with patch.object(publish,'target',self.install), patch.multiple(publish,
                ROOT=self.root,WORK=self.root,OUT=out,exe=self.exe,
                manifest=record,archive=full,licenses=lambda:b'test',
                check_client=lambda:inventory(self.data),choose_base=lambda v:base):
            publish.publish(update_from='v1.0',with_full=True)
            meta=json.loads(record.read_bytes())
            self.assertEqual(meta['changed'],['land.json'])
            self.assertEqual(meta['full_archive_sha256'],publish.sha(full))
            self.assertEqual(meta['archive_sha256'],publish.sha(self.root/meta['archive']))
            with zipfile.ZipFile(full) as z:
                self.assertEqual([k for k in z.namelist() if '/' not in k and k.lower().endswith('.exe')],['hyrule.exe'])
                self.assertEqual(z.read('hyrule.exe'),(out/publish.ENTRY).read_bytes())
                self.assertEqual(z.read('data/.hyrule/'+self.exe.name),self.exe.read_bytes())
                self.assertEqual(z.read('data/land.json'),b'updated')
            from release_archives import check_archive
            from update_sources import Package
            for archive,delta in ((full,False),(self.root/meta['archive'],True)):
                received,recorded=check_archive(archive,publish.VERSION,delta,lambda *_:info,
                                                publish.sha(out/publish.ENTRY),meta['changed'],meta['changelog_sha256'])
                self.assertEqual(received,raw)
            complete=Package(full)
            self.assertEqual(complete.manifest(),raw)
            self.assertEqual(complete.member(info,'program'),'data/.hyrule/'+self.exe.name)
            for key in FILES:
                self.assertEqual(complete.member(info,key,True),'data/'+key)
            pkg=Package(self.root/meta['archive'])
            self.assertEqual(pkg.manifest(),raw)
            self.assertEqual(pkg.member(info,'program'),'payload/'+self.exe.name)
            self.assertTrue(pkg.member(info,'land.json').startswith('payload/data/updates/'))
            with zipfile.ZipFile(self.root/meta['archive']) as z:
                self.assertFalse(any(n.endswith('.exe') and '/' not in n for n in z.namelist()))
                self.assertEqual(len([n for n in z.namelist() if n.startswith('payload/data/')]),1)
            with self.assertRaises(SystemExit):
                publish.publish(update_from='v1.0',with_full=True)

    def test_reject_legacy_reference(self):
        location=self.root/'versions'
        location.mkdir()
        (location/'v0.1.json').write_text(json.dumps(dict(version='v0.1')),'utf8')
        with patch.object(publish,'manifest',location/'latest.json'):
            with self.assertRaises(SystemExit):
                publish.choose_base('v0.1')


if __name__=='__main__':
    unittest.main()
