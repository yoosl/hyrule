"""Match the local map's records to the installed Japanese messages by key."""
from pathlib import Path
import json,sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
import scan_world as game
from msbt_io import parse_msbt

web=Path('src/web')

def clean(text):
    # Skip ruby annotations and inline formatting, keeping the underlying kanji.
    out=[]
    i=0
    while i<len(text):
        if text[i]=='\x0e' and i+3<len(text):
            i+=4+ord(text[i+3])//2
        elif text[i]=='\x0f':
            i+=3
        else:
            out.append(text[i])
            i+=1
    return ' '.join(''.join(out).replace('\0','').split())

def save(name,values):
    (web/name).write_text(json.dumps(values,ensure_ascii=False,sort_keys=True,indent=1)+'\n','utf8',newline='\n')

def main():
    cn=game.load(game.WORK/'cn.json')
    book=game.load(web/'handbook.json')
    names=set(game.load(web/'names.en.json'))
    for group in ('weapons','monsters','materials','devices'):
        for item in book[group]:
            names.add(item['zh'])
            names.update(v[0] for v in item.get('other',[]))
            names.update(z[0] for z in item.get('zones',[]))
    names.update(v[0] for v in book['dishes'].values())
    ja={}
    for file,blob in game.arc(game.dec(game.raw(game.paths('Mals/JPja')[0]))):
        if file not in cn:continue
        t=parse_msbt(blob)
        ja[file]={k:clean(t['texts_raw'][i].decode('utf-16-le','ignore')) for i,k in t['labels'].items()}
    pairs={}
    for file,table in ja.items():
        for key,v in table.items():
            zh=clean(cn[file].get(key,''))
            if zh in names and v and v.isprintable():
                pairs[zh]=v
    tables=['ActorMsg/PictureBook.msbt','ActorMsg/PouchContent.msbt']
    def index(d):
        return {k:clean(v) for f in tables for k,v in d[f].items()}
    z,j=index(cn),index(ja)
    captions={v:j[k] for k,v in z.items() if k.endswith('_Caption') and j.get(k)}
    entries={}
    for group in ('weapons','monsters','materials','devices'):
        for rec in book[group]:
            ident=rec['id']
            name=j.get(ident+'_Name') or pairs.get(rec['zh'])
            desc=j.get(ident+'_Caption') or captions.get(rec['desc'][0])
            if name and desc:
                entries[ident]=[name,desc]
                pairs[rec['zh']]=name
    for ident,(label,_) in book['dishes'].items():
        if j.get(ident+'_Name'):pairs[label]=j[ident+'_Name']
    save('names.ja.json',pairs)
    save('handbook.ja.json',entries)
    print('Matched',len(pairs),'names and',len(entries),'guide entries.')

if __name__=='__main__':
    main()
