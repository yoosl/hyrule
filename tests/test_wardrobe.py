"""Offline checks for version-specific equipment and surface/depth guidance."""
import json
import unittest
from pathlib import Path
from collections import Counter,defaultdict

DATA=Path(__file__).resolve().parents[1]/'data'
def load(key):
    return json.loads((DATA/(key+'.json')).read_text('utf8'))

class Wardrobe(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.index=load('wardrobe')
        cls.items={x['id']:x for x in load('items')}

    def test_coverage_and_groups(self):
        self.assertEqual(set(self.index),{k for k,v in self.items.items() if v['status'] in ('base','zgw')})
        for style,distribution in [('base',{3:35}),('zgw',{2:4,3:94,4:5})]:
            groups=defaultdict(list)
            for id,row in self.index.items():
                item=self.items[id]
                self.assertEqual('base' in item,'base' in row)
                if style not in row:continue
                view=item['base'] if style=='base' else item
                # The old catalog left the vanilla hair band's zero defense blank.
                defense=view['defense']
                if style=='base' and id=='Armor_1151_Head' and defense is None:
                    defense=0
                self.assertEqual(row[style]['defense'],defense,id)
                if view['group']:groups[view['group']].append(item['slot'])
            self.assertEqual(Counter(len(g) for g in groups.values() if len(set(g))>1),distribution)
        zgw=[a for a in self.items.values() if a['status']=='zgw']
        self.assertEqual(Counter(i['via'] for i in zgw),{'特制宝箱':159,'外部抽卡':18})
        self.assertTrue(all(not i['points'] for i in zgw if i['method']=='gacha'))

    def test_recipes(self):
        for style,n,dye,enhance in [('base',135,75,103),('zgw',312,297,310)]:
            rows=[v[style] for v in self.index.values() if style in v]
            self.assertEqual((len(rows),sum(a['dye'] for a in rows),sum(bool(a['levels']) for a in rows)),(n,dye,enhance))
            for record in rows:
                self.assertIn(len(record['levels']),(0,4))
                last=record['defense']
                for level in record['levels']:
                    self.assertGreater(level['price'],0)
                    self.assertGreaterEqual(level['defense'],last)
                    self.assertTrue(level['items'])
                    for name,count in level['items']:
                        self.assertRegex(name,r'[\u3400-\u9fff]')
                        self.assertGreater(count,0)
                    last=level['defense']
        hood=self.index['Armor_001_Head']['base']['levels']
        self.assertEqual(sum(r['price'] for r in hood),760)
        self.assertEqual(hood[0]['items'],[['波克布林的犄角',5]])
        self.assertFalse(self.index['Armor_176_Head']['base']['levels'])
        self.assertTrue(self.index['Armor_176_Head']['zgw']['levels'])

    def test_entrances(self):
        world=load('world')
        surface={(round(x,1),round(y,1),h) for k in ('cave','well') for l,x,y,h,*_ in world['rows'][k] if l==0}
        tally=Counter()
        for id,row in self.index.items():
            scene=self.items[id]['scene']
            if scene in ('洞窟','地底'):self.assertIn('guide',row)
            if 'guide' not in row:continue
            g=row['guide']
            tally['depth' if g['kind']=='深穴' else 'near' if g['reference'] else 'exact']+=1
            self.assertTrue(g['entries'])
            for e in g['entries']:
                self.assertEqual(e['l'],'ground')
                if g['kind']=='深穴':
                    self.assertTrue(g['reference'])
                    self.assertEqual(scene,'地底')
                    self.assertIn('深穴',e['name'])
                else:
                    # Scene export uses a single decimal, wardrobe coordinates retain two.
                    self.assertTrue(any(abs(e['x']-x)<.06 and abs(e['y']-y)<.06 and e['h']==h for x,y,h in surface),id)
        self.assertEqual(tally,dict(exact=36,depth=61,near=5))
        self.assertEqual(len(self.index['Armor_171_Lower']['guide']['entries']),12)
        self.assertEqual(self.index['Armor_1151_Head']['guide']['kind'],'井口')
        self.assertEqual(self.index['Armor_180_Upper']['guide']['entries'][0]['name'],'洛美岛的深穴')

if __name__=='__main__':
    unittest.main()
