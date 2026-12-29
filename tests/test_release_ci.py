import base64
import json
import random
import time
import zipfile
import hashlib
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from ci_policy import advance, artifact_name, eligible, FLOW, merged, REPO, title, version, manifest_version
from ci_build import changelog, plan_versions
from ci_worker import Github, digest, marker, package_build
from ci_cloud import Cloud
import binary_delta as codec
from ci_policy import FILES, DOCS


def pr(commit, text='地图修复'):
    return dict(number=1,title=text,merge_commit_sha=commit,merged_at='2026-12-01',
                base=dict(ref='main',repo=dict(full_name=REPO)))


class DeltaPublisher(unittest.TestCase):
    def test_previous_asset_pinned_to_github(self):
        blob=b'old'
        item=dict(size=len(blob),sha256=codec.sha(blob))
        body=dict(version='v1.3',product='totk-atlas-win-x64',files=dict(program=item))
        raw=json.dumps(dict(payload=base64.b64encode(json.dumps(body).encode()).decode())).encode()
        def asset(i,name,data):
            return dict(id=i,name=name,state='uploaded',size=len(data),digest='sha256:'+codec.sha(data))
        program=asset(2,item['sha256']+'.bin',blob)
        worker=object.__new__(Github)
        worker.api=Mock(return_value=dict(tag_name='v1.3.0',draft=False,prerelease=False,
                                           assets=[asset(1,'latest.json',raw),program]))
        def download(*args,out,timeout):
            out.write(raw if args[-1].endswith('/1') else blob)
        worker.call=download
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(worker.previous_program(Path(tmp),'v1.3.1'),blob)
        program['digest']='sha256:'+'0'*64
        with tempfile.TemporaryDirectory() as tmp,self.assertRaises(ValueError):
            worker.previous_program(Path(tmp),'v1.3.1')

    def test_public_and_offline_layouts(self):
        prior=random.Random(30).randbytes(90000)
        target=prior[:20000]+b'insert'+prior[20000:]
        with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
            root=Path(tmp)
            for key in FILES:
                path=root/'data'/key
                path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(key.encode())
            for name in DOCS:
                (root/name).write_text(name,'utf8')
            (root/'hyrule.exe').write_bytes(b'entry')
            (root/'hyrule-v1.3.1.exe').write_bytes(target)
            meta=dict(version='v1.3.1',program=codec.sha(target),pr=1,notes=['test'],
                      resources={k:codec.sha(k.encode()) for k in FILES})
            with patch('ci_worker.sign',side_effect=lambda data,*args:data):
                dest=package_build(root,meta,FILES,int(time.time()),{},True,prior)
            raw=(dest/'latest.json').read_bytes()
            release=json.loads(raw)
            self.assertEqual(set(release['files']),{'program',*FILES})
            spec=codec.descriptor(release)
            blob=(dest/(spec['sha256']+'.bin')).read_bytes()
            self.assertEqual(codec.apply(prior,blob,spec,release['files']['program']),target)
            self.assertEqual((dest/(codec.sha(target)+'.bin')).read_bytes(),target)
            for suffix,prefix in (('','data/.hyrule/'),('-update','payload/')):
                with zipfile.ZipFile(dest/('hyrule-v1.3.1'+suffix+'.zip')) as z:
                    self.assertEqual(z.read(prefix+'atlas-release.json'),raw)
                    self.assertEqual(z.read(prefix+'hyrule-v1.3.1.exe'),target)
                    self.assertFalse(any(x.endswith('.bin') for x in z.namelist()))


class Policy(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(advance('v1.2.2','v1.2.2'),'v1.2.3')
        self.assertEqual(advance('v1.2.2','v1.3'),'v1.3')
        self.assertEqual(advance('v1.3','v1.2.2'),'v1.3.1')
        self.assertEqual(advance('v1.2.999','v1.2'),'v1.3')
        self.assertEqual(advance('v1.2.9','v1.3.0'),'v1.3.0')
        self.assertEqual(advance('v1.3.0','v1.3'),'v1.3.1')
        self.assertEqual(manifest_version('v1.3.0'),'v1.3')
        self.assertEqual(manifest_version('v1.0'),'v1.0')
        self.assertEqual(manifest_version('v1.3.10'),'v1.3.10')
        for bad in ('v1.0.00','v0.2','v1.02','v3.4.10.exe'):
            with self.assertRaises(ValueError):version(bad)

    def test_offline_backlog_and_retries(self):
        commits=['base','a','b','c','d']
        prs={k:pr(k,k) for k in 'abd'}
        def requested(k):return 'v1.5' if k=='b' else 'v1.2.2'
        expected=['v1.2.3','v1.5','v1.5.1']
        for tags in ({},{'a':'v1.2.3'},{'a':'v1.2.3','b':'v1.5'}):
            last,items=plan_versions(commits,prs,tags,requested)
            self.assertEqual([v for v,_ in items],expected)
            self.assertEqual(last,expected[-1])
            text=changelog('# hyrule\n\n## v1.2.2\n\n- test\n',items)
            self.assertEqual(text.splitlines()[2],'## v1.5.1')
            self.assertEqual(changelog(text,items),text)
            custom=changelog('# hyrule\n\n## v1.5.1\n\n- 新的导航\n\n## v1.2.2\n\n- test\n',items)
            self.assertTrue(custom.startswith('# hyrule\n\n## v1.5.1\n\n- 新的导航\n\n## v1.5\n'))

    def test_untrusted_events(self):
        self.assertFalse(merged(pr('a'),'other'))
        self.assertFalse(merged(dict(pr('a'),merged_at=None),'a'))
        ok=dict(head_branch='main',event='push',conclusion='success',status='completed',
                path=FLOW,head_repository=dict(full_name=REPO),head_sha='a'*64)
        self.assertTrue(eligible(ok))
        for diff in [dict(event='workflow_dispatch'),dict(event='pull_request'),dict(path='other'),
                     dict(head_branch='fork'),dict(conclusion='failure'),dict(head_repository=None)]:
            self.assertFalse(eligible(dict(ok,**diff)))
        self.assertNotEqual(artifact_name(True,'v1.3',2,1),artifact_name(False,'v1.3',2,1))
        self.assertNotIn('@',title('R14 @everyone <test>\n## v1.3'))
        self.assertNotIn('R14',title('R14 更新导航'))


class Publisher(unittest.TestCase):
    def setUp(self):
        self.worker=object.__new__(Github)
        self.worker.cfg=dict(workflow_id=7,workflow=hashlib.sha256(b'trusted').hexdigest())
        self.sha='a'*64
        self.run=dict(id=55,run_attempt=1,workflow_id=7,head_sha=self.sha,head_branch='main',
                      event='push',path=FLOW,repository=dict(full_name=REPO),
                      head_repository=dict(full_name=REPO),status='completed',conclusion='success')
        self.art=dict(id=88,name='candidate-v1.2.3-55-1',expired=False,workflow_run=self.run)
        self.answers={
            'actions/runs/55': self.run,
            'compare/'+self.sha+'...main':dict(status='identical'),
            'contents/'+FLOW+'?ref='+self.sha:dict(content=base64.b64encode(b'trusted')),
            'contents/VERSION?ref='+self.sha:dict(content=base64.b64encode(b'v1.2.2')),
            'commits/'+self.sha+'/pulls':[pr(self.sha)],
            'pulls/1':pr(self.sha),
            'releases/latest':dict(tag_name='v1.2.2'),
        }
        self.worker.api=self.answers.__getitem__

    def test_merge_provenance(self):
        self.assertEqual(self.worker.check_source(self.art,False)['pr'],1)
        for field,bad in [('event','pull_request'),('head_branch','other'),('conclusion','failure'),
                          ('workflow_id',8),('run_attempt',2)]:
            self.answers['actions/runs/55']=dict(self.run,**{field:bad})
            with self.assertRaises(ValueError):self.worker.check_source(self.art,False)
        self.answers['actions/runs/55']=self.run
        self.answers['commits/'+self.sha+'/pulls']=[]
        with self.assertRaises(ValueError):self.worker.check_source(self.art,False)

    def test_backlog(self):
        def item(v,run,preview=False):
            return dict(self.art,name=artifact_name(preview,v,run,1),workflow_run=dict(self.run,id=run))
        batch=[item('v1.2.4',56),item('v1.2.2',52),item('v1.2.5',57,True),self.art]
        self.answers['actions/artifacts?per_page=100&page=1']=dict(artifacts=batch)
        self.assertEqual(self.worker.candidates('v1.2.2'),[self.art,batch[0]])

    @patch('ci_worker.time.sleep')
    def test_draft_resume_and_digest_gate(self,sleep):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)/'assets'
            d.mkdir()
            (d.parent/'Release.md').write_text('notes','utf8')
            (d/'a.bin').write_bytes(b'data')
            (d/'latest.json').write_bytes(b'test')
            v='v1.2.3'
            draft=dict(id=90,draft=True,prerelease=False,name='hyrule '+v,body='notes',
                       tag_name=v,target_commitish=self.sha)
            draft['body']=marker(dict(version=v,sha=self.sha),88)
            self.answers['git/matching-refs/tags/'+v]=[]
            self.answers['releases?per_page=100']=[draft]
            self.answers['releases/90']=draft
            def asset(p):
                return dict(name=p.name,digest='sha256:'+digest(p),size=4,state='uploaded')
            remote=[asset(d/'a.bin')]
            self.answers['releases/90/assets?per_page=100']=remote
            meta=dict(version=v,sha=self.sha,pr=1)
            cloud=object.__new__(Cloud)
            cloud.api=self.worker.api
            cloud.call=Mock()
            job=dict(source=meta,artifact=88,draft=90,baseline='v1.2.2')
            items={p.name:(p.stat().st_size,digest(p)) for p in d.iterdir()}
            remote[0]['digest']='wrong'
            with self.assertRaises(ValueError):cloud.complete(job,d,items)
            cloud.call.assert_not_called()
            remote[0]=asset(d/'a.bin')
            def respond(*args,**kwargs):
                if args[1]=='upload':
                    self.assertEqual(args[5:],(d/'latest.json',))
                    remote.append(asset(d/'latest.json'))
                else:
                    self.assertEqual(args[:3],('api','--method','PATCH'))
                    request=json.loads(args[-1].read_bytes())
                    self.assertEqual(request,dict(body='notes',draft=False,make_latest='true'))
                    draft['body']=request['body']
                    self.answers['commits/'+v]=dict(sha=self.sha)
                    self.assertEqual(len(remote),2)
                    draft['draft']=False
                    self.answers['releases/latest']['tag_name']=v
            cloud.call.side_effect=respond
            cloud.complete(job,d,items)
            self.assertFalse(draft['draft'])
            with self.assertRaises(ValueError):cloud.complete(job,d,items)


if __name__=='__main__':
    unittest.main()
