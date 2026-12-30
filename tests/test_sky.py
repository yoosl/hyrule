"""Sky scene math, cache isolation and compatibility with pre-Sky views."""
import math
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

BASE=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(BASE/'src'),str(BASE/'.build/deps')]
from navigation import Navigation
from realtime import LiveTracker
from sky import IDENTITY, SkyJob, SkyDirectory, Bundle, transform, page_origin, align_temple, outline


class SkyTests(unittest.TestCase):
    def test_nested_prefab(self):
        parent = transform(IDENTITY,dict(Translate=[60,1300,20],Rotate=[0,math.pi/2,0],Scale=[2,3,4]))
        child = transform(parent,dict(Translate=[2,3,4],Rotate=[0,0,math.pi/2],Scale=[1,2,3]))
        for want,got in zip([76,1309,16,0,3,0,0,0,4,12,0,0],child):
            self.assertAlmostEqual(want,got,5)
        with self.assertRaises(ValueError):
            transform(parent,dict(Translate=[math.inf,0,10]))

    def test_child_at_prefab_origin(self):
        frame=transform(IDENTITY,dict(Translate=[-4042,550,3204],Rotate=[0,.9,0]))
        self.assertEqual(transform(frame,{}),frame)

    def test_temple_local_basis_and_check(self):
        a=dict(Gyaml='a',Translate=[5,5,2],Rotate=[math.pi,-.2,math.pi])
        b=dict(Gyaml='b',Translate=[11,8,-4])
        # Apply a quarter turn around Y and a translation to the two markers.
        m=dict(Gyaml='a',Translate=[102,505,195],Rotate=[0,math.pi*1.5+.2,0])
        n=dict(Gyaml='b',Translate=[96,508,189],Rotate=[0,math.pi/2,0])
        frame=align_temple([a,b],[m,n],['a','b'])
        for v,w in zip(transform(frame,a),transform(IDENTITY,m)):
            self.assertAlmostEqual(v,w,5)
        n['Translate'][2]+=1
        with self.assertRaises(ValueError):
            align_temple([a,b],[m,n],['a','b'])

    def test_distant_mesh_does_not_fill_air(self):
        left=[(0,0,0),(10,0,0),(0,0,10)]
        top=[(x,y+40,z) for x,y,z in left]
        points=left+top+left+[left[0]]*3
        raw=struct.pack('<I1sI',1,b'a',len(points))+b''.join(
            struct.pack('<fff4x',*point) for point in points)
        vertices,faces=outline(raw,4)
        self.assertEqual(len(faces),6)
        for i in (0,3):
            self.assertEqual(len({vertices[j][1] for j in faces[i:i+3]}),1)

    def test_two_quadtree_origins(self):
        self.assertEqual(page_origin(b'1300000000.hght'),(4,4))
        self.assertEqual(page_origin(b'130000003F.hght'),(11,11))
        self.assertEqual(page_origin(b'240000002F.hght'),(3,7))
        for tag in [b'1300000040.hght',b'2400000100.hght',b'5600000000.hght']:
            with self.assertRaises(ValueError):
                page_origin(tag)

    def test_empty_cache_and_confined_removal(self):
        with tempfile.TemporaryDirectory() as temp:
            home=Path(temp)
            job=SkyJob(home,home)
            job.store.mkdir()
            other=job.store/'depths-detail-v1.bin'
            other.write_bytes(b'other')
            with job.path.open('wb') as f:
                dst=Bundle(f,SkyDirectory.magic)
                dst.put('catalog',b'[]')
                dst.finish({},'0'*64)
            invalid=SkyJob(home,home)
            self.assertEqual(invalid.status()['issue'],'invalid')
            self.assertIsNone(invalid.read('1'*20,'catalog'))
            self.assertFalse(invalid.command({'action':'clear'},None)['ready'])
            self.assertFalse(job.path.exists())
            self.assertEqual(other.read_bytes(),b'other')

    def test_sky_preferences(self):
        nav=Navigation(BASE, SimpleNamespace(items=[],categories=set()))
        old=dict(quality='auto',gain=1,depthDetail=True)
        nav.check_relief(old)
        nav.check_relief(dict(old,skyClouds=False,skySurface=True))
        for key in ('skyClouds','skySurface'):
            with self.assertRaises(ValueError):
                nav.check_relief(dict(old,**{key:1}))

    def test_old_view_and_altitude(self):
        nav=Navigation(BASE, SimpleNamespace(items=[],categories=set()))
        view=dict(enabled=True,yaw=0,pitch=32)
        scene=dict(x=1,y=2,k=1,l='sky',fit=False,mode='list',library='all',route='all',
                   source='all',slot='全部',state='all',onlyHere=False,favs=False,q='',
                   exploring=False,category='',worldQ='',here=False,expanded=[],page=0,
                   views={'ground':view,'depths':view})
        saved=dict(remember=True,mini=True,scene=scene)
        nav.check_view(saved)
        cam=dict(view,center=dict(x=1,y=2,k=1,h=1470,fit=False))
        scene['views']['sky']=cam
        nav.check_view(saved)
        cam['center']['h']=float('nan')
        with self.assertRaises(ValueError):
            nav.check_view(saved)
        point=dict(l='sky',x=1,y=2,title='A',icon='pin',color=0,note='')
        plan=dict(pins=[point],stops=[],warp=True,show=True)
        nav.check_plan(plan)
        point['h']=1468.5
        nav.check_plan(plan)
        point['l']='ground'
        with self.assertRaises(ValueError):
            nav.check_plan(plan)

    def test_low_island_and_surface(self):
        job=SkyJob(BASE,BASE/'.build/sky-test-empty')
        job.directory=SimpleNamespace(revision='test')
        grid=bytearray(2400000)
        struct.pack_into('<h',grid,(500*1200+600)*2,710*4)
        job.read=Mock(return_value=grid)
        self.assertTrue(job.near(5,-5,717,'ground'))
        self.assertFalse(job.near(5,-5,745,'ground'))
        self.assertTrue(job.near(5,-5,745,'sky'))
        self.assertFalse(job.near(40,-50,710,'sky'))
        job.read.assert_called_once()
        tracker=LiveTracker({},job.near)
        tracker.game=Mock(pid=101)
        tracker.scope=(BASE,BASE/'save'/'user')
        last=('auto',BASE/'save'/'user'/'slot_00'/'progress.sav',dict(group='p1u1',source='save'))
        for height,plane in [(710,'sky'),(400,'ground')]:
            tracker.game.transform.return_value=(5,height+106,5,1,0,0,0,1,0,0,0,1)
            self.assertEqual(tracker.sample(last,'auto',None)['point']['l'],plane)


if __name__=='__main__':
    unittest.main()
