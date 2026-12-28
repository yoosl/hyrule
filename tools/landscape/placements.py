"""Inventory the whole surface independently of the player's progress."""
from collections import Counter
from functools import lru_cache
from byml_io import parse_byml
from map_icons import _archive
import json
import re


def placements(game, dst, accept=None):
    main = re.compile(r'Banc/MainField/(?:[A-J]-[1-8]|Castle/Set_HyruleCastle_IslandGround_A|LargeDungeon/LargeDungeonThunder)_(?:Static|Dynamic)\.bcett\.byml\.zs$')
    sectors = [k for k in game.index if main.fullmatch(k)]
    if len(sectors)<160:
        raise ValueError('Incomplete surface scenes')
    names = set(game.models)
    names.update(k[4:] for k in game.models if k.startswith('Far_'))
    names.update(('DgnObj_ZonauShrineEntrance_A_01','FldObj_Cannon_A_01'))
    out, children = [], []
    without = Counter()
    aliases={}
    @lru_cache(maxsize=None)
    def reference(name):
        # Scene ids and model ids can differ even for structural components.
        # Only accept the model referenced by this actor's own local pack.
        if not accept or not accept(name):return
        k=f'Pack/Actor/{name}.pack.zs'
        if k not in game.index:return
        refs=set()
        for f,buf in _archive(game.read(k)):
            if not f.startswith(b'Component/ModelInfo/'):continue
            info=parse_byml(bytes(buf))[2]
            actual=info.get('FmdbName')
            if actual in names and accept(actual):refs.add(actual)
        if len(refs)==1:
            aliases[name]=refs.pop()
            return aliases[name]
    def record(actors,parent,source):
        for a in actors:
            name=a['Gyaml']
            if 'Translate' not in a:continue
            point=[v+t for v,t in zip(parent,a['Translate'])]
            if name.startswith('MergedActor') and 'BancPath' in a.get('Dynamic',{}):
                k=a['Dynamic']['BancPath']+'.zs'
                if k in game.index:children.append((game.index[k]['offset'],k,point))
            elif name.endswith('_Far'):
                continue
            elif name in names:
                out.append((name,point,a.get('Rotate'),a.get('Scale'),source))
            elif 'Obj_' in name:
                actual=reference(name)
                if actual:
                    out.append((actual,point,a.get('Rotate'),a.get('Scale'),source))
                else:without[name]+=1
    for key in sectors:
        record(game.actors(key),[0,0,0],0)
    print('surface',len(sectors),'files,',len(out),'placements,',len(children),'sets',flush=True)
    while children:
        queue=sorted(children)
        children=[]
        for _,key,point in queue:
            record(game.actors(key),point,1)
    print('total',len(out),'mapped placements',len(set(row[0] for row in out)),'unique assets',flush=True)
    dst.with_suffix('.aliases.json').write_text(json.dumps(aliases,indent=1),encoding='utf8')
    dst.write_text(json.dumps(out,separators=(',',':')),encoding='utf8')
    dst.with_suffix('.unmapped.json').write_text(json.dumps(without),encoding='utf8')
    return out
