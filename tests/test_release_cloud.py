"""Exercise cloud delivery without publishing anything or loading the release key."""
import base64
import datetime as dt
import json
import random
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'tools'),str(ROOT/'src')]
from ci_policy import APPROVAL, ASSEMBLY, CLOUD_FILES, FILES, REPO
from ci_worker import Github, draft_ok, inventory, jsonbytes, marker, prepare, validate_assets
from ci_cloud import authorize, make_archives, verified
import binary_delta as codec


def asset(name,raw):
    return dict(name=name,state='uploaded',digest='sha256:'+codec.sha(raw),size=len(raw))


def ticket():
    source=dict(version='v1.6.2',pr=15,sha='a'*64,run=36,attempt=1,preview=False)
    return dict(kind=APPROVAL,repo=REPO,ref='b'*64,baseline='v1.6.1',draft=99,
                artifact=88,source=source,workflow_id=61,workflow='c'*64)


class CloudRelease(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work=Path(tmp.name)
        self.job=ticket()
        self.env=dict(GITHUB_REPOSITORY=REPO,GITHUB_REF='refs/heads/main',GITHUB_ACTOR='yoosl',
                      GITHUB_TRIGGERING_ACTOR='yoosl',GITHUB_SHA=self.job['ref'],
                      GITHUB_EVENT_NAME='workflow_dispatch')

    def fixture(self,with_delta=True):
        w=self.work
        prior=b'MZ'+random.Random(42).randbytes(62000)
        target=prior[:18000]+b'new build'+prior[18000:]
        (w/'hyrule-v1.6.2.exe').write_bytes(target)
        (w/'hyrule.exe').write_bytes(b'MZ launcher')
        (w/'使用说明.md').write_bytes(b'guide')
        (w/'更新日志.md').write_bytes(b'# log\n\n## v1.6.2\n\n- Change\n')
        (w/'第三方许可.txt').write_bytes(b'licenses')
        self.changed={FILES[1]}
        for k in FILES:
            p=w/('data' if k in self.changed else 'base')/k
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(k.encode())
        self.meta=dict(self.job['source'],program=codec.sha(target),notes=['Change'],
                       resources={k:codec.sha(k.encode()) for k in FILES})
        issued=int(time.time())
        self.art=dict(id=88,digest='sha256:'+'d'*64,
                      created_at=dt.datetime.fromtimestamp(issued,dt.timezone.utc).isoformat())
        with patch('ci_worker.HOME',w),patch('ci_worker.sign',side_effect=lambda msg,*_:msg):
            self.handoff,self.data,_=prepare(w,self.meta,self.changed,issued,{},False,
                                             prior if with_delta else None)
        self.raw=(self.handoff/'latest.json').read_bytes()
        self.delta=(self.handoff/(self.data['delta']['sha256']+'.bin')).read_bytes() if with_delta else None

    def test_cloud_layout_and_small_handoff(self):
        self.fixture()
        self.assertEqual(len(list(self.handoff.iterdir())),2)
        self.assertFalse((self.work/'assets').exists())
        self.assertLess(len(self.delta),1024)
        dest,items=make_archives(self.work,self.meta,self.changed,self.art,self.work/'base',
                                 self.raw,self.data,self.delta)
        self.assertEqual(len(items),28)
        self.assertEqual(set(items),set(p.name for p in dest.iterdir()))
        self.assertEqual((dest/'latest.json').read_bytes(),self.raw)

    def test_no_patch_is_supported(self):
        self.fixture(False)
        self.assertEqual([p.name for p in self.handoff.iterdir()],['latest.json'])
        _,items=make_archives(self.work,self.meta,self.changed,self.art,self.work/'base',
                              self.raw,self.data,None)
        self.assertEqual(len(items),27)

    def test_refuse_changed_resources_and_patch(self):
        self.fixture()
        args=(self.work,self.meta,self.changed,self.art,self.work/'base',self.raw,self.data)
        p=self.work/'data'/FILES[1]
        p.write_bytes(b'different')
        with self.assertRaises(ValueError):make_archives(*args,self.delta)
        p.write_bytes(FILES[1].encode())
        with self.assertRaises(ValueError):make_archives(*args,b'bad patch')

    def test_cloud_gate(self):
        gh=object.__new__(Github)
        gh.cfg=dict(cloud={k:'a'*64 for k in CLOUD_FILES})
        tree=dict(truncated=False,tree=[dict(path=k,type='blob',mode='100644',sha='a'*64)
                                        for k in CLOUD_FILES])
        gh.api=lambda path:tree if 'trees/' in path else dict(object=dict(sha='b'*64))
        self.assertEqual(gh.cloud_ref(),'b'*64)
        tree['tree'][0]['sha']='0'*64
        with self.assertRaises(ValueError):gh.cloud_ref()
        tree['tree'][0]['sha']='a'*64
        tree['truncated']=True
        with self.assertRaises(ValueError):gh.cloud_ref()

    @patch('ci_worker.time.sleep')
    def test_upload_allowlist_resume_and_dispatch(self,_sleep):
        self.fixture()
        gh=object.__new__(Github)
        gh.cfg=dict(workflow_id=61,workflow='c'*64)
        gh.latest=lambda:self.job['baseline']
        gh.cloud_ref=lambda:self.job['ref']
        gh.staging=Mock(return_value=99)
        remote=[asset('latest.json',self.raw)]
        gh.assets=lambda rid:remote
        draft=dict(id=99,draft=True,prerelease=False,tag_name='v1.6.2',name='hyrule v1.6.2',
                   target_commitish=self.meta['sha'],body=marker(self.meta,88))
        gh.api=lambda _:draft
        gh.wait_for_release=Mock()
        def call(*args,**kwargs):
            if args[:2]==('release','upload'):
                self.assertEqual(len(args),6)
                p=args[-1]
                self.assertEqual(p.name,self.data['delta']['sha256']+'.bin')
                remote.append(asset(p.name,p.read_bytes()))
            else:
                self.assertIn('repos/'+REPO+'/actions/workflows/'+Path(ASSEMBLY).name+'/dispatches',args)
                claim=json.loads(base64.b64decode(args[-1].split('=',1)[1]))
                self.assertEqual(claim['manifest'],codec.sha(self.raw))
                self.assertEqual(claim['source'],self.job['source'])
                return b'{"workflow_run_id":777}'
        gh.call=Mock(side_effect=call)
        args=(self.handoff,self.data,self.meta,self.art,gh.cloud_ref(),gh.latest())
        bad=self.handoff/'private.key'
        bad.write_bytes(b'unexpected')
        with self.assertRaises(ValueError):gh.handoff(*args)
        gh.call.assert_not_called()
        bad.unlink()
        with patch('ci_worker.sign',side_effect=lambda msg,*_:msg):
            gh.handoff(*args)
            self.assertEqual(gh.call.call_count,2)
            self.assertEqual(gh.wait_for_release.call_args.args[-1],777)
            gh.handoff(*args)
            self.assertEqual(gh.call.call_count,3)
        for bad in (dict(draft=False),dict(tag_name='v1.6.3'),dict(body='conflict')):
            with self.assertRaises(ValueError):draft_ok(dict(draft,**bad),self.meta,88)
        for altered in (remote+remote,remote+[asset('unexpected',b'data')],
                        [dict(remote[0],size=5)],[dict(remote[0],digest='wrong')]):
            with self.assertRaises(ValueError):validate_assets(altered,inventory(self.data,self.raw))

    def test_cache_hit_and_bad_cache(self):
        blob=b'MZ base'
        h=codec.sha(blob)
        body=dict(version='v1.6.1',product='totk-atlas-win-x64',
                  files=dict(program=dict(sha256=h,size=len(blob))))
        raw=jsonbytes(dict(payload=base64.b64encode(jsonbytes(body)).decode()))
        gh=object.__new__(Github)
        gh.api=Mock(return_value=dict(tag_name='v1.6.1',draft=False,prerelease=False,
            assets=[dict(asset('latest.json',raw),id=1),dict(asset(h+'.bin',blob),id=2)]))
        def download(*args,out,**kwargs):
            out.write(raw if args[-1].endswith('/1') else blob)
        gh.call=Mock(side_effect=download)
        with patch('ci_worker.HOME',self.work):
            for data,calls in ((blob,1),(b'corrupt',2)):
                (self.work/'last-program.bin').write_bytes(data)
                gh.call.reset_mock()
                with tempfile.TemporaryDirectory() as tmp:
                    self.assertEqual(gh.previous_program(Path(tmp),'v1.6.2'),blob)
                    self.assertEqual(gh.call.call_count,calls)

    def test_untrusted_dispatch(self):
        for key in self.env:
            with self.assertRaises(ValueError):authorize('YQ==',None,dict(self.env,**{key:'other'}))
        for altered in [dict(kind='other'),dict(repo='other'),dict(ref='1'*64),
                        dict(source=dict(self.job['source'],preview=True)),
                        dict(source=dict(self.job['source'],pr=0)),dict(baseline='v1.6.2')]:
            with patch('ci_cloud.verified',return_value=dict(self.job,**altered)):
                with self.assertRaises(ValueError):authorize('YQ==',None,self.env)

    @unittest.skipUnless(shutil.which('pwsh.exe'),'Windows PowerShell 7 required')
    def test_detached_signature(self):
        # Ephemeral test identity, never exported.
        payload=jsonbytes(self.job)
        result=subprocess.check_output(['pwsh.exe','-NoProfile','-NonInteractive','-Command',"""
        $ErrorActionPreference='Stop'
        $rsa=[Security.Cryptography.RSA]::Create(3072)
        try {
            $rsa.ToXmlString($false)
            [Convert]::ToBase64String($rsa.SignData([Convert]::FromBase64String([Console]::In.ReadToEnd()),
                [Security.Cryptography.HashAlgorithmName]::SHA256,
                [Security.Cryptography.RSASignaturePadding]::Pkcs1))
        } finally { $rsa.Dispose() }
        """],input=base64.b64encode(payload),timeout=30)
        public,sig=result.decode().splitlines()
        key=self.work/'test.xml'
        key.write_text(public,'utf8')
        msg=dict(payload=base64.b64encode(payload).decode(),signature=sig)
        self.assertEqual(authorize(base64.b64encode(jsonbytes(msg)),key,self.env),self.job)
        msg['payload']=base64.b64encode(jsonbytes(dict(self.job,draft=1))).decode()
        with self.assertRaises(ValueError):verified(jsonbytes(msg),key)


if __name__=='__main__':
    unittest.main()
