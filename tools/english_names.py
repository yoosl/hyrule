"""Import names for the local map by matching message IDs across the two installed locales."""
import json,re,sys
from pathlib import Path

def collect():
    data=Path('data')
    load=lambda name:json.loads((data/(name+'.json')).read_bytes())
    keys=set()
    def visit(node):
        if isinstance(node,str):
            keys.update(re.findall('[一-鿿]+',node))
        elif isinstance(node,list):
            for v in node:visit(v)
        elif isinstance(node,dict):
            for k,v in node.items():
                visit(k)
                visit(v)
    for source in ('land','wardrobe','workshop','items'):visit(load(source))
    visit(load('world')['strings'])
    return keys,load('items')

if __name__=='__main__':
    sys.path.insert(0,str(Path(__file__).resolve().parent))
    import scan_world as game
    from msbt_io import parse_msbt
    keys,items=collect()
    cn=game.load(game.WORK/'cn.json')
    names={}
    for file,blob in game.arc(game.dec(game.raw(game.paths('Mals/USen')[0]))):
        if file not in cn:continue
        table=parse_msbt(blob)
        for i,key in table['labels'].items():
            zh=cn[file].get(key,'').strip()
            if len(zh)<2 or zh not in keys:continue
            en=table['texts_raw'][i].decode('utf-16-le').strip('\0 \n')
            if en and en.isprintable():names[zh]=en
    for item in items:
        for gear in (item,item.get('base',{})):
            if gear.get('en'):names[gear['name']]=gear['en']
    print('Matched',len(names),'of',len(keys),'tokens, including compound entries.')
    Path('src/web/names.en.json').write_text(json.dumps(names,sort_keys=True,indent=1,ensure_ascii=False)+'\n','utf8',newline='\n')
