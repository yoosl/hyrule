"""0.5.4 and 0.6.0 compatibility checks. No game or real player profile required."""
import io
import json
from pathlib import Path
import socket
import sys
import tempfile
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

BASE = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BASE/'src'), str(BASE/'.build/deps')]
import companion
from realtime import Game, LiveTracker, Shrine, Unavailable, MAIN
from service import Tracking


class Support(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.player = self.home/'profile/player-2'
        self.account = self.player/'save'/'0ad1'
        self.log = self.home/'logs/totk.log'
        self.log.parent.mkdir()

    def identify(self, version, game='1.4.3', account=None, valid=True):
        self.log.write_text(f'[host] version: TotK Recomp {version}, game {game}\n'
                            f'[host] loaded main     at {MAIN:#x} size 0x3adf000\n'
                            '[host] patches: active (page 0x7003adf000)\n'
                            f'[host] host save storage: {self.account}\n', 'utf8')
        g = SimpleNamespace(folder=self.home, guard=lambda: valid)
        Game.identify(g, self.player, account or self.account)
        return g

    def test_both_releases_keep_guards(self):
        for v in ('0.5.4+9cca9c9a','0.6.0+934ff4c1','0.6.0'):
            g = self.identify(v)
            self.assertEqual((g.recomp,g.base,g.projection_page),(v.split('+')[0],MAIN,MAIN+0x3adf000))
            with self.assertRaisesRegex(Unavailable,'profile'):
                self.identify(v, account=self.player/'save/another')
            with self.assertRaisesRegex(Unavailable,'version'):
                self.identify(v, game='1.1.1')
            with self.assertRaisesRegex(Unavailable,'version'):
                self.identify(v, valid=False)
        for v in ('0.6.0-rc4','0.7.0','0.6.01'):
            with self.assertRaisesRegex(Unavailable,'version'):
                self.identify(v)

    def test_log_ini_and_switch_off(self):
        ini = self.home/'totk.ini'
        self.assertEqual(companion.discover(self.home),0)
        ini.write_text('# control = 1\n[companion apps]\ncontrol = 8123\n')
        self.assertEqual(companion.discover(self.home),8123)
        lines = '[host] control: listening on 127.0.0.1:7777 (read only)\n'
        self.log.write_text(lines+'a'*600000)
        self.assertEqual(companion.discover(self.home),7777)
        with self.log.open('a') as out:out.write('\n[host] control: stopped listening\n')
        self.assertEqual(companion.discover(self.home),0)

    def test_prefs_keep_tracking_and_gain_history(self):
        t = Tracking(self.home,[dict(status='base',id='demo')])
        t.log.append(dict(id='demo',scope='p2',slot='slot_01',ms=1))
        opts = dict(t.options,follow=True)
        t.preferences(opts)
        choice = dict(mode='prefer',port=8123)
        t.preferences({'connection':choice})
        v = Tracking(self.home,[dict(status='base',id='demo')])
        self.assertEqual((v.options,v.connection,v.log),(opts,choice,t.log))
        for bad in (None,[],{'port':8080},dict(choice,mode='evil'),dict(choice,port=True),
                    dict(choice,port=-1),dict(choice,port=65536),dict(choice,host='remote')):
            with self.assertRaises(ValueError):
                v.preferences(dict(connection=bad))
        v.preferences(dict(opts,record=False))
        self.assertEqual(Tracking(self.home,[]).connection,choice)

    def make_tracker(self, version):
        game = Mock(pid=142,recomp=version,version='1.4.3',build=version+'+6b0',folder=self.home)
        game.transform.return_value=(300,180,-38,1,0,0,0,1,0,0,0,1)
        t = LiveTracker()
        t.game = game
        t.scope = self.player,self.account
        self.addCleanup(t.close)
        self.args=('auto',self.account/'slot_01/progress.sav',dict(source='save',group='p2u1')),'auto',None
        return t, game

    @patch('companion.Companion')
    def test_legacy_never_connects(self, channel):
        t, g = self.make_tracker('0.5.4')
        for mode in ('auto','prefer','memory'):
            t.configure(dict(mode=mode,port=7777))
            self.assertEqual(t.sample(*self.args)['point']['x'],300)
            self.assertEqual(t.method,'memory')
        channel.assert_not_called()

    @patch('companion.Companion')
    def test_fallback_shrine_pause_and_switch(self, channel):
        t,g = self.make_tracker('0.6.0')
        s = channel.return_value
        s.read.return_value=(301,180,-38,207.5)
        first=t.sample(*self.args)
        self.assertEqual(first['point'],dict(x=301,y=38,h=74,yaw=207.5,l='ground',estimated=True))
        self.assertEqual(t.method,'official')
        g.transform.assert_not_called()
        s.read.return_value=None
        self.assertEqual(t.sample(*self.args)['point']['x'],300)
        self.assertEqual(t.method,'memory')
        g.field.side_effect=Shrine('Dungeon001')
        self.assertNotIn('point',t.sample(*self.args))
        s.invalidate.assert_called()
        self.assertEqual(t.method,'none')
        g.field.side_effect=None
        g.require_gameplay.side_effect=Unavailable('interface')
        self.assertEqual(t.sample(*self.args)['status'],'shrine')
        g.require_gameplay.side_effect=None
        s.read.return_value=(310,190,-41,45)
        self.assertEqual(t.sample(*self.args)['point']['yaw'],45)
        g.require_gameplay.side_effect=Unavailable('interface')
        t.hud_at=None
        self.assertFalse(t.sample(*self.args)['playing'])
        self.assertEqual(t.diagnostics()['scene'],'interface')
        t.configure(dict(mode='memory',port=7777))
        s.close.assert_called_once()
        self.assertEqual(t.sample(*self.args)['point']['x'],300)
        self.assertIsNone(t.channel)

    def test_malformed_and_stale(self):
        point=dict(x=12,y=45,z=-85,heading=360)
        self.assertEqual(companion.location(point),(12,45,-85,0))
        for bad in (dict(point,heading=None),dict(point,x=True),dict(point,z=float('nan')),
                    dict(point,heading=-20),dict(point,y=10000),dict(point,y=0,x=0,z=0)):
            with self.assertRaises(ValueError):companion.location(bad)
        class Stream(io.BytesIO):
            def write(self,msg):return len(msg)
        for bad in (b'{}\n',b'x'*2100+b'\n',b'{"ok":false}\n',b'{"ok":true,"data":{}}'):
            with self.assertRaises(ValueError):companion.request(Stream(bad),b'pos')
        s=object.__new__(companion.Companion)
        s.manual=0
        s.barrier=1
        s.latest=2,point
        self.assertIsNone(s.read(2.15))
        self.assertEqual(s.read(2.03),point)
        s.barrier=2
        self.assertIsNone(s.read(2.03))
        s.invalidate()
        s.latest=2,point
        self.assertIsNone(s.read(2.04))

    def test_pending_room_reply_is_discarded_on_exit(self):
        t,g=self.make_tracker('0.6.0')
        s=object.__new__(companion.Companion)
        s.manual=s.barrier=0
        s.stop=threading.Event()
        s.status,s.port='connected',7777
        t.channel=s
        t.shrines['Dungeon001']=dict(name='Test',x=301,y=38,h=74,l='ground')
        g.field.side_effect=Shrine('Dungeon001')
        self.assertEqual(t.sample(*self.args)['status'],'shrine')
        self.assertEqual(t.diagnostics()['link'],'idle')
        g.field.side_effect=None
        s.latest=time.monotonic(),(750,200,320,45)
        self.assertEqual(t.sample(*self.args)['point']['x'],300)
        self.assertEqual(t.method,'memory')
        self.assertIsNone(s.latest)
        s.latest=s.barrier+.001,(305,180,-41,45)
        self.assertEqual(t.sample(*self.args)['point']['x'],305)
        self.assertEqual(t.method,'official')

    def test_real_loopback_reconnect_and_peer_identity(self):
        # Drop the first connection. Refuse another version. Then serve normal
        # samples and let the client recover without reselecting a slot.
        t,g=self.make_tracker('0.6.0')
        with socket.socket() as listener:
            listener.bind(('127.0.0.1',0))
            listener.listen(1)
            listener.settimeout(4)
            port=listener.getsockname()[1]
            t.configure(dict(mode='prefer',port=port))
            commands=[]
            def serve():
                try:
                    for i in range(3):
                        conn,_=listener.accept()
                        with conn,conn.makefile('rwb',buffering=0) as stream:
                            conn.settimeout(2)
                            commands.append(stream.readline(64))
                            if i==0:continue
                            info=dict(game='1.4.3',recomp='0.5.4' if i==1 else g.build,in_world=True)
                            msg=json.dumps(dict(ok=True,data=info)).encode()+b'\n'
                            stream.write(msg[:9])
                            stream.write(msg[9:])
                            if i==1:continue
                            while stream.readline(64)==b'pos\n':
                                commands.append(b'pos\n')
                                stream.write(b'{"ok":true,"data":{"x":310,"y":300,"z":-40,"heading":45}}\n')
                except OSError:
                    return
            th=threading.Thread(target=serve,daemon=True)
            th.start()
            with patch('companion.owns_socket',return_value=True) as own:
                statuses=set()
                until=time.monotonic()+5
                while time.monotonic()<until:
                    value=t.sample(*self.args)
                    statuses.add(t.channel.status)
                    if t.method=='official':break
                    self.assertEqual(value['point']['x'],300)
                    time.sleep(.02)
                self.assertEqual(t.method,'official')
                self.assertIn('mismatch',statuses)
                self.assertEqual(value['point']['x'],310)
                self.assertEqual(commands[:4],[b'state\n']*3+[b'pos\n'])
                own.assert_any_call(g.pid,port)
                self.assertTrue(any(len(c.args)==3 for c in own.call_args_list))
                worker=t.channel.worker
                t.close()
                worker.join(1)
                self.assertFalse(worker.is_alive())
            th.join(1)

    @patch('companion.socket.create_connection')
    @patch('companion.owns_socket',return_value=False)
    def test_wrong_owner_sends_nothing(self,owner,connect):
        t,g=self.make_tracker('0.6.0')
        t.configure(dict(mode='prefer',port=7777))
        self.assertEqual(t.sample(*self.args)['point']['x'],300)
        until=time.monotonic()+1
        while time.monotonic()<until and t.channel.status=='connecting':time.sleep(.01)
        self.assertEqual(t.channel.status,'unavailable')
        t.close()
        connect.assert_not_called()


if __name__=='__main__':
    unittest.main()
