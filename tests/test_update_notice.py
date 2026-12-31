"""About page receipts, using only a disposable installation and user profile."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from updates import Updates


class Notice(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.home=self.root/'profile'
        self.result=self.root/'Update/result.txt'
        self.result.parent.mkdir()
        self.success='升级成功，已从 v1.3.2 更新到 v1.3.3。'

    def client(self,version='v1.3.3'):
        return Updates(self.root,self.home,self.root,version)

    def notice(self,app):
        return app.command({'action':'notice'})['result']

    def test_only_visits_count(self):
        self.result.write_text(self.success,'utf8')
        app=self.client()
        app.change(phase='checking')
        for _ in range(3):
            self.assertNotIn('result',app.command({'action':'status'}))
        self.assertFalse(self.home.exists())
        self.assertEqual(self.notice(app),self.success)
        self.assertEqual(self.notice(app),'')
        self.assertEqual(self.notice(self.client()),'')
        self.assertEqual(self.result.read_text('utf8'),self.success)
        self.assertFalse(app.pref.exists())

    def test_newer_offer_supersedes_unread_success(self):
        for phase in ('available','downloading','paused','ready','installing'):
            with self.subTest(phase=phase):
                self.result.write_text(self.success,'utf8')
                app=self.client()
                app.change(phase=phase,latest='v1.3.4')
                self.assertEqual(self.notice(app),'')
                app.change(phase='idle')
                self.assertEqual(self.notice(app),'')
                self.assertEqual(self.notice(self.client()),'')
        fresh='升级成功，已从 v1.3.3 更新到 v1.3.4。'
        self.result.write_text(fresh,'utf8')
        self.assertEqual(self.notice(self.client('v1.3.4')),fresh)
        self.assertEqual(self.notice(self.client('v1.3.4')),'')

    def test_new_install_after_rollback(self):
        self.result.write_text(self.success,'utf8')
        self.assertEqual(self.notice(self.client()),self.success)
        later=self.result.stat().st_mtime_ns+2_000_000_000
        self.result.write_text(self.success,'utf8')
        os.utime(self.result,ns=(later,later))
        self.assertEqual(self.notice(self.client()),self.success)
        self.assertEqual(self.notice(self.client()),'')

    def test_unrelated_legacy_messages(self):
        app=self.client()
        for text in ('升级成功，已从 v1.3.1 更新到 v1.3.2','已回退到 v1.2。','更新失败，已保留 v1.3.2。'):
            self.result.write_text(text,'utf8')
            self.assertEqual(self.notice(app),'')
        self.result.write_text('更新成功，当前版本为 v1.3.3。','utf8')
        self.assertEqual(self.notice(app),'更新成功，当前版本为 v1.3.3。')

    def test_trial_and_stale_receipt(self):
        app=self.client('v1.4.0')
        self.assertEqual(self.notice(app),'')
        self.result.write_text(self.success,'utf8')
        self.assertEqual(self.notice(app),'')
        app.block_install=True
        new='升级成功，已从 v1.3.3 更新到 v1.4。'
        self.result.write_text(new,'utf8')
        self.assertEqual(self.notice(app),'')
        app.block_install=False
        self.assertEqual(self.notice(app),new)
        self.assertEqual(self.notice(self.client('v1.4.0')),'')

    def test_failure_and_rollback_remain_visible(self):
        for text in ('更新失败，已保留 v1.3.3。','已回退到 v1.3.3。','更新取消，旧版仍在运行。'):
            self.result.write_text(text,'utf8')
            app=self.client()
            self.assertEqual(self.notice(app),text)
            self.assertEqual(self.notice(app),text)


if __name__=='__main__':
    unittest.main()
