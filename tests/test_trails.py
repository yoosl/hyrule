"""A7 regression checks. All fixtures and the recording database are temporary."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from trails import Trails,decode_footprint
from service import Atlas,Server


def packed(x,y,l=1,flags=0):
    return abs(x)<<6 | (32 if x<0 else 0) | abs(y)<<20 | (524288 if y>0 else 0) | (l<<3) | flags


def footprint(words,last=None):
    data=bytearray(68+4*len(words))
    struct.pack_into('<3I',data,0,0x01020304,0,64)
    struct.pack_into('<9I',data,32,0,2,0x08e8c243,len(words)-1 if last is None else last,
                     0,21,0x25ecbbfc,64,len(words))
    struct.pack_into('<%dI'%len(words),data,68,*words)
    return data


class FootprintTest(unittest.TestCase):
    def test_decode(self):
        data=footprint([packed(-200,344),packed(-198,344,1,4),packed(-140,343),
                        packed(-142,344,2),packed(-142,344,2),packed(444,-333,2),packed(444,-332,0),0,0],6)
        self.assertEqual(decode_footprint(data),[[-200,344,1,1],[-198,344,1,0],[-140,343,1,1],
                                         [-142,344,2,1],[444,-333,2,1],[444,-332,0,1]])
        self.assertEqual(decode_footprint(footprint([0]*5,0)),[])
        loop=decode_footprint(footprint([packed(i,8) for i in (3,4,1,2)],1))
        self.assertEqual([v[0] for v in loop],[1,2,3,4])
        for bad in [data[:30],data[:-1],footprint([packed(1,1)],10),bytes(len(data))]:
            with self.assertRaises(ValueError):
                decode_footprint(bad)

    def test_database(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)
            track=Trails(home)
            native=home/'footprint.sav'
            original=footprint([packed(8,2)])
            native.write_bytes(original)
            def player(name):
                track.bind(name,('auto',home/'progress.sav',dict(group=name,id=name+'s00',ms=100)))
            def sample(t,x,l='ground',group='p1',status='live'):
                track.observe(dict(status=status,group=group,point=dict(x=x,y=300,l=l)),t)
            try:
                player('p1')
                sample(.1,20)
                first=track.cursor
                sample(.2,20.2)
                sample(.4,23)
                sample(.7,800)
                sample(.95,798,'sky')
                sample(1.2,0,group='p2')
                sample(1.4,0,status='offline')
                sample(1.6,795,'sky')
                sample(9,793,'sky')
                self.assertEqual([r[3] for r in track.read('live',0)['rows']],[1,0,1,1,1,1])
                self.assertEqual(len(track.read('live',first)['rows']),5)
                player('p2')
                sample(10,7,group='p2')
                with self.assertRaises(ValueError):
                    track.clear({'scope':'p1'})
                self.assertEqual(len(track.read('live',0)['rows']),1)
                track.close()
                track=Trails(home)
                player('p1')
                sample(11,794,'sky')
                history=track.read('live',0)['rows']
                self.assertEqual(len(history),7)
                self.assertEqual(history[-1][3],1)
                self.assertTrue(track.clear({'scope':'p1'})['ok'])
                self.assertEqual(track.read('live',0)['rows'],[])
                player('p2')
                self.assertEqual(len(track.read('live',0)['rows']),1)
                self.assertEqual(track.read('game',0)['rows'],[[8,2,1,1]])
                self.assertEqual(native.read_bytes(),original)
            finally:
                track.close()

    def test_without_browser_polling(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory)
            assets=SimpleNamespace(lookup={},items=[],categories=set(),wardrobe={})
            app=Atlas(assets,home,lambda:(home,None,'测试目录'))
            current=('auto',home/'progress.sav',dict(group='p1',id='p1s00',ms=100))
            app.trail.bind('a',current)
            app.current=(current,'测试目录',None)
            point=dict(x=200,y=300,l='ground')
            app.live=SimpleNamespace(sample=lambda *_:dict(status='live',point=point,group='p1'),close=lambda:None)
            with Server(app) as server:
                server.service_actions()
                self.assertEqual(len(app.trail.read('live',0)['rows']),1)
                app.command('/tracking',dict(app.tracking.options,record=False))
                point['x']=230
                app.next_sample=0
                server.service_actions()
                self.assertEqual(len(app.trail.read('live',0)['rows']),1)
                app.command('/tracking',dict(app.tracking.options,record=True))
                server.service_actions()
                self.assertEqual([p[3] for p in app.trail.read('live',0)['rows']],[1,1])
                app.command('/release-player',{})
                server.service_actions()
                self.assertIsNone(app.trail.scope)


if __name__=='__main__':
    unittest.main()
