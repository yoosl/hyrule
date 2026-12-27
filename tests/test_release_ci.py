import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
from ci_policy import advance, artifact_name, eligible, FLOW, merged, REPO, title, version
from ci_build import changelog, plan_versions


def pr(commit, text='地图修复'):
    return dict(number=1,title=text,merge_commit_sha=commit,merged_at='2026-12-01',
                base=dict(ref='main',repo=dict(full_name=REPO)))


class Policy(unittest.TestCase):
    def test_numbers(self):
        self.assertEqual(advance('v1.2.2','v1.2.2'),'v1.2.3')
        self.assertEqual(advance('v1.2.2','v1.3'),'v1.3')
        self.assertEqual(advance('v1.3','v1.2.2'),'v1.3.1')
        self.assertEqual(advance('v1.2.999','v1.2'),'v1.3')
        for bad in ('v1.0.0','v0.2','v1.02','v3.4.10.exe'):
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


if __name__=='__main__':
    unittest.main()
