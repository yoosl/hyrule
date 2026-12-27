"""Offline world data and in-memory progress fixtures. No game installation required."""
import json
from pathlib import Path
import sys,struct,unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
from service import Resources
from saves import ARMOR,CHESTS,parse_save


class Exploration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets=Resources()
        doc=json.loads(cls.assets.world)
        cls.rows=doc['rows']
        cls.strings=doc['strings']
        cls.rules=json.loads((ROOT/'data/world_state.json').read_text('utf8'))

    def test_totals(self):
        counts={'shrine':152,'root':120,'tower':15,'well':58,'cave':197,'frog':147,
                'carry':100,'friend':100,'korok':800,'device':30,'tear':12,'memory':6,
                'chest':1341,'inside':166,'zgwbox':159,'lynel':34,'gleeok':14}
        for key,n in counts.items():
            self.assertEqual(len(self.rows[key]),n,key)
        for layer,n in enumerate((120,32,0)):
            self.assertEqual(sum(p[0]==layer for p in self.rows['shrine']),n)
        self.assertEqual(len({p[-1] for p in self.rows['cave']}),147)
        self.assertEqual({p[-1] for p in self.rows['carry']},{p[-1] for p in self.rows['friend']})
        self.assertEqual(len({p[-1] for p in self.rows['korok']}),800)
        self.assertEqual(len({tuple(p[:3]) for p in self.rows['inside']}),152)
        self.assertTrue(all('产出' in self.strings[r[5]] for r in self.rows['device']))
        self.assertTrue(any('松达' in self.strings[r[4]] for r in self.rows['important']))
        self.assertEqual(len({p[-1] for p in self.rows['chest']+self.rows['inside']+self.rows['zgwbox']}),1666)

    def test_references(self):
        seen=set()
        for k,items in self.rows.items():
            self.assertTrue(items,k)
            for l,x,y,h,name,detail,idx in items:
                self.assertIn(l,(0,1,2))
                self.assertTrue(-6000<=x<=6000 and -5000<=y<=5000)
                self.assertTrue(self.strings[name] and 0<=detail<len(self.strings))
                if idx:
                    seen.add(idx)
        self.assertEqual(seen,set(range(1,len(self.rules)+1)))

    def test_typed_fields_and_sparse_flags(self):
        reference={};sparse=[]
        for i,(kind,key,value) in enumerate(self.rules,1):
            if kind==32:sparse.append((int(key),i))
            else:reference.setdefault(kind,[]).append((int(key),value,i))
        # Give one shrine the activated-but-uncleared state. Its location alone must not count.
        shrine=self.rows['shrine'][0][-1]
        entries=[]
        for kind,blocks in reference.items():
            entries.append((0,kind))
            for key,value,idx in blocks:
                entries.append((key,404286466 if idx==shrine else value))
        entries.extend([(0,17),(ARMOR,65536),(0,32),(CHESTS,66048)])
        b=bytearray(90000)
        struct.pack_into('<III',b,0,0x01020304,0,32+len(entries)*8)
        for i,row in enumerate(entries):struct.pack_into('<II',b,32+i*8,*row)
        struct.pack_into('<I',b,65536,1)
        for i,(key,_) in enumerate(sparse):struct.pack_into('<Q',b,66048+i*8,key)
        before=bytes(b)
        got=parse_save(b,self.assets.lookup)
        self.assertEqual(b,before)
        self.assertEqual(got['unknown'],[])
        self.assertNotIn(shrine,got['world'])
        self.assertEqual(len(got['world']),len(self.rules)-1)
        struct.pack_into('<Q',b,66048,0)
        self.assertEqual(len(parse_save(b,self.assets.lookup)['world']),len(self.rules)-1-len(sparse))


if __name__=='__main__':
    unittest.main()
